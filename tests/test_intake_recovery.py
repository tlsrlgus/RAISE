"""Offline regressions for semantic intake recovery, not keyword classification."""
import csv
from pathlib import Path
import unittest
from copy import deepcopy

from rescue_activity import Activity
from rescue_agent import ProviderError, RequestError, run_agent
from unittest.mock import patch
from rescue_build import AssemblyMarket
from rescue_decisions import apply_intent


class Model:
    supports_dialogue = decision_protocol = True

    def __init__(self, decision):
        self.decision = decision

    def __call__(self, prompt, state, timeout, phase):
        if phase == 'goal':
            return deepcopy(self.decision)
        if phase == 'dialogue':
            return {'type': 'dialogue', 'message': '확인된 조건을 기준으로 안내합니다.'}
        if state['final_ready']:
            return {'type': 'final', 'reference': state['result_reference'], 'message': '비용을 비교했어요.'}
        for tool in state['available_tools']:
            if tool == 'filter_hardware' and any(o['ok'] and o['tool'] == tool for o in state['observations']):
                continue
            args = {'search_documents': {'query': ' '.join(state['missing_topics']), 'top_k': 5},
                    'filter_hardware': {'focus': 'all'}, 'optimize_upgrade': {},
                    'draw_comparison': {'top_n': min(state['goal']['top_n'], state['candidate_count'])},
                    'check_compatibility': {'target': 1}}
            return {'type': 'tool', 'tool': tool, 'arguments': args[tool], 'reason': '검증'}
        raise AssertionError(state['available_tools'])


class IntakeRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def run_turn(self, text, previous=None, *, intent=None, session=None, **fields):
        decision = {'type': 'goal', 'intent': {'action': 'continue', 'quote': text, **(intent or {})}, **fields}
        return run_agent(self.market, Model(decision), text, previous_goal=previous,
                         ask_about_inventory=True, session=session)

    def test_multi_turn_optional_unknown_can_be_purchased(self):
        first = self.run_turn('배틀그라운드용 컴퓨터를 사고 싶어요', game_id='pubg')
        self.assertEqual(first['needs'], 'budget')
        second = self.run_turn('200만원', first['goal'], budget_krw=2000000)
        self.assertEqual(second['needs'], 'inventory')
        text = '아수스의 gtx 1060 3gb를 가지고 있어'
        third = self.run_turn(text, second['goal'], owned_inventory={'gpu': 'ASUS GTX 1060 3GB DUAL'},
                              ownership_quotes={'gpu': text}, intent={'facts': {'gpu': 'owned'}})
        self.assertEqual(third['goal']['owned_inventory'], {'gpu': 'unknown'})
        self.assertEqual(third['goal']['reported_inventory']['gpu'].casefold(), 'gtx 1060 3gb')
        self.assertEqual(third['needs'], 'part_model')
        fourth = self.run_turn('다른 부품은 없습니다', third['goal'],
                               intent={'inventory': 'include_missing', 'action': 'ask', 'need': 'constraint',
                                       'question': '선호하는 브랜드가 있나요?'}, session={'need': 'part_model'})
        self.assertEqual(fourth['goal']['owned_inventory'], {'gpu': 'unknown'})
        self.assertEqual(fourth['goal']['budget_krw'], 2000000)
        self.assertEqual(fourth['goal']['game_id'], 'pubg')
        self.assertTrue(fourth.get('rows'), fourth.get('message'))
        self.assertEqual(fourth['rows'][0]['status'], 'PASS')
        self.assertNotIn('OWN-GPU', fourth['rows'][0]['plan'].values())
        self.assertTrue(fourth.get('verified_note'))
        self.assertIn('optimize_upgrade', [log['tool'] for log in fourth['logs']])
        self.assertFalse(fourth.get('goal_validation_errors'))
        required = self.run_turn('그래픽카드는 반드시 재사용해 주세요', fourth['goal'],
                                 intent={'reuse': {'gpu': 'required'}})
        self.assertEqual(required['needs'], 'part_model')
        self.assertFalse(required.get('rows'))

    def test_ungrounded_model_does_not_become_owned(self):
        q = '부품 이름은 아직 모르겠어요'
        prior = {'mode':'optimize','owned_inventory':{},'budget_krw':500000}
        raw = {'type':'goal','owned_inventory':{'gpu':'GPU02'},'ownership_quotes':{'gpu':q}}
        patch, state, response = apply_intent({'action':'continue','quote':q,'facts':{'gpu':'owned'}},
                raw, prior, q, self.market, {}, RequestError, '')
        self.assertFalse(patch.get('owned_inventory'))
        self.assertEqual(state['budget_krw'], 500000)
        self.assertEqual(response['unresolved'], ['gpu'])

    def test_unrelated_include_missing_does_not_grant_permission(self):
        q = '컴퓨터 견적을 알려주세요'
        patch, state, response = apply_intent({'action':'continue','quote':q,'inventory':'include_missing'},
                {'type':'goal'}, {}, q, self.market, {}, RequestError, '')
        self.assertFalse(state.get('inventory_confirmed'))
        self.assertFalse(state.get('allow_missing_purchases'))

    def test_stale_repeated_ownership_does_not_erase_prior(self):
        q = '성능을 우선해 주세요'
        prior = {'owned_inventory':{'gpu':'unknown'},'reported_inventory':{'gpu':'GTX 1060 3GB'}}
        patch,state,response = apply_intent({'action':'continue','quote':q,'facts':{'gpu':'owned'},'objective':'performance'},
                {'type':'goal','owned_inventory':{'gpu':'unknown'},'ownership_quotes':{'gpu':'이전 발언'}},
                prior,q,self.market,{},RequestError,'')
        self.assertIsNone(response)
        self.assertEqual(state['owned_inventory'],prior['owned_inventory'])
        self.assertEqual(state['reported_inventory'],prior['reported_inventory'])
        self.assertTrue(state['pending_performance'])

    def test_delegated_repeated_family_keeps_unknown_and_runs(self):
        prior = dict(game_id="pubg", budget_krw=2000000, owned_inventory={"gpu": "unknown"},
                     reported_inventory={"gpu": "ASUS GTX 1060 3GB"})
        q = "나머지는 판단해서 해주세요"
        patch, state, response = apply_intent(
            dict(action="continue", execution="delegate", quote=q, facts={"gpu": "owned"}),
            dict(type="goal", owned_inventory={"gpu": "GTX 1060"},
                 ownership_quotes={"gpu": "이전 상담에서 확인"}), prior, q, self.market, {}, RequestError, "")
        self.assertIsNone(response)
        self.assertFalse(patch.get("owned_inventory"))
        self.assertEqual(state["owned_inventory"]["gpu"], "unknown")
        self.assertEqual(state["budget_krw"], 2000000)

    def test_quote_uses_hardware_only_and_matches_original_rows(self):
        root = Path(__file__).resolve().parents[1] / "data"

        def rows(name):
            with (root / (name + ".csv")).open(encoding="utf-8-sig", newline="") as source:
                return list(csv.DictReader(source))

        offers = {r["listing_id"]: r for r in rows("assembly/listings")}
        result = self.run_turn("롤 권장, 50만원에 전부 사요.", game_id="league_of_legends",
                               budget_krw=500000, intent={"inventory": "none"})
        best = result["rows"][0]
        self.assertEqual(best["status"], "PASS")
        self.assertIn("DirectX Feature Level 11_0", result["os_scenario"])
        self.assertIn("Windows 11", result["os_scenario"])
        for key in best["checks"]:
            self.assertNotIn(key.split(" · ")[-1], {"운영체제", "Windows 빌드", "TPM 2.0",
                             "DirectX Feature Level 11_0", "설치 여유 공간"})
        selected = {slot: offers[ref] for slot, ref in best["plan"].items()}
        self.assertEqual(len(selected), 8)
        cost = {slot: int(r["price_krw"]) for slot, r in selected.items()}
        self.assertEqual(sum(cost.values()), best["total"])
        self.assertEqual(cost, result["chart"][0]["costs"])
        self.assertLessEqual(best["total"], 500000)

        def part(slot, table):
            catalog = rows(table)
            if slot == "board":
                catalog.extend(rows("motherboards"))
            return next(r for r in catalog if r[slot + "_id"] == selected[slot]["product_id"])

        gpu, cpu = part("gpu", "gpus"), part("cpu", "cpus")
        board, cooler = part("board", "assembly/boards"), part("cooler", "assembly/coolers")
        ram, psu = part("ram", "ram"), part("psu", "psus")
        case, disk = part("case", "assembly/cases"), part("storage", "storage")
        self.assertIn(cpu["model"], {"AMD Ryzen 3 1200", "Intel Core i5-8250"})
        # Independently recover the measured ranges from the original local evidence.
        import json
        bands = json.loads((root / "gpu_performance.json").read_text(encoding="utf8"))["bands"]
        index = {label: int(band) for band, names in bands.items() for label in names}
        self.assertNotEqual(gpu["gpu_chip"], "GeForce GTX 560")
        self.assertGreaterEqual(index[gpu["gpu_chip"]] * 1000, 1.1 * (index["GeForce GTX 560"] + 1) * 1000)
        self.assertIn("PassMark", result["os_scenario"])
        self.assertTrue(any(r["rule_id"].startswith("RULE_G3D_") for r in best["evidence"]))
        self.assertGreaterEqual(int(gpu["vram_gb"]), 2)
        self.assertGreaterEqual(int(gpu["directx_major"]), 11)
        self.assertIn("SSE4.2", cpu["instruction_support"].split(","))
        self.assertEqual(cpu["socket"], board["socket"])
        self.assertEqual(cpu["socket"], cooler["socket"])
        self.assertTrue(any(r["cpu_id"] == cpu["cpu_id"] and r["board_id"] == board["board_id"]
                            and r["supported_bios"] == selected["board"]["installed_bios"]
                            for r in rows("assembly/cpu_board_support")))
        self.assertTrue(any(r["cpu_id"] == cpu["cpu_id"] and r["cooler_id"] == cooler["cooler_id"]
                            for r in rows("assembly/cpu_cooler_support")))
        self.assertGreaterEqual(int(ram["total_gb"]), 4)
        self.assertEqual(ram["ddr_type"], board["supported_ddr"])
        self.assertLessEqual(int(ram["module_count"]), int(board["ram_slots"]))
        self.assertLessEqual(int(ram["total_gb"]), int(board["max_ram_gb"]))
        self.assertGreaterEqual(int(disk["capacity_gb"]), 16)
        self.assertIn(disk["interface"], {"NVMe", "SATA"})
        self.assertGreaterEqual(int(psu["rated_w"]), int(gpu["required_system_w"]))
        self.assertLessEqual(int(gpu["length_mm"]), int(case["gpu_clearance_mm"]))
        self.assertLessEqual(int(cooler["height_mm"]), int(case["cooler_height_limit_mm"]))
        self.assertIn(board["form_factor"], case["supported_board_form"].split(","))
        # The smaller variant still fails even with a suitable operating system.
        small = next(r for r in rows("gpus") if r["gpu_chip"] == "GeForce GTX 560" and r["vram_gb"] == "1")
        checks = self.market.profile_checks.check("league_of_legends.recommended",
                    {"gpu": small["gpu_id"]}, {"os": "Windows 11"}, hardware_only=True)
        self.assertEqual(checks["VRAM"], "FAIL")

    def test_gpu_comparison_is_data_driven_and_bounded(self):
        from rescue_games import ProfileChecks
        from copy import copy
        library = copy(self.market.games)
        library.games = {"fixture": {}}
        profile = dict(level="recommended", game_id="fixture", gpu=["TestCard 990 4GB"],
                       cpu=[], ram_gb=8, directx=12, vram_gb=2)
        library.profiles = {"fixture.recommended": profile}
        library.gpu_bands = {"testcard990": 4, "sample100": 6, "sample200": 5}
        cards = {key: dict(gpu_chip=label, vram_gb=gb, directx_major=dx) for key, label, gb, dx in (
            ("fast", "Sample 100", 4, 12), ("little", "Sample 100", 2, 12),
            ("old", "Sample 100", 4, 11), ("close", "Sample 200", 8, 12),
            ("unlisted", "Sample 9000", 16, 12), ("mobile", "Sample 100 Mobile", 4, 12))}
        catalog = dict(cpu={}, gpu=cards, ram={}, storage={})
        checks = ProfileChecks(library, catalog)
        pid = "fixture.recommended"
        self.assertEqual(checks.compare_part(pid, "gpu", "fast"), "PASS")
        for key in ("little", "close", "unlisted", "mobile"):
            self.assertEqual(checks.compare_part(pid, "gpu", key), "UNKNOWN")
        self.assertEqual(checks.check(pid, {"gpu": "old"}, {}, hardware_only=True)["DirectX"], "FAIL")
        self.assertIsNone(checks.gpu_label_comparison(pid, "Sample 100"))
        library.gpu_bands["sample100"] = 1
        self.assertEqual(ProfileChecks(library, catalog).compare_part(pid, "gpu", "fast"), "UNKNOWN")
        self.assertFalse(library.gpu_references(dict(profile, fps=120)))

    def test_gpu_evidence_required_and_multiple_vendors(self):
        pc = self.market.profile_checks
        pid = "league_of_legends.recommended"
        accepted = {r["gpu_chip"] for key, r in self.market.catalog["gpu"].items()
                    if pc.gpu_comparison(pid, key)}
        self.assertTrue({"GeForce GTX 1060", "GeForce GTX 1050 Ti", "Radeon RX 6600"} <= accepted)
        goal = dict(game_id="league_of_legends", game_targets=[dict(profile_id=pid)])
        _, rules = self.market.required_rules(goal)
        without = {k: v for k, v in rules.items() if not k.startswith("RULE_G3D_")}
        with self.assertRaisesRegex(ValueError, "MISSING_EVIDENCE"):
            self.market.game_checks({}, {"gpu": "GPU02"}, goal, without, hardware_only=True)

    def test_inferred_preset_does_not_block_reoptimization(self):
        first = self.run_turn("배그 권장 사양으로 200만원 안에서 다 사줘", game_id="pubg",
                              budget_krw=2000000, intent={"inventory": "none"})
        result = self.run_turn("성능을 중시해서 다시 골라줘", first["goal"],
                               intent={"objective": "performance"}, target_level="high")
        self.assertEqual(result["goal"]["budget_krw"], 2000000)
        self.assertEqual(result["goal"]["game_targets"], first["goal"]["game_targets"])
        self.assertTrue(result.get("rows"), result.get("message"))
        self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])

    def test_omitted_duplicate_fact_keeps_only_label_in_inventory_reply(self):
        q = "ASUS GTX 1060 3GB를 갖고 있어요"
        patch, state, response = apply_intent(
            dict(action="continue", quote=q), dict(type="goal", owned_inventory={"gpu": "ASUS GTX 1060 3GB"}),
            {}, q, self.market, {"need": "inventory"}, RequestError, "")
        self.assertIsNone(response)
        self.assertEqual(patch["owned_inventory"], {"gpu": "unknown"})
        self.assertEqual(state["reported_inventory"]["gpu"], "ASUS GTX 1060 3GB")
        self.assertFalse(state.get("confirmed_parts"))
        patch, _, _ = apply_intent(
            dict(action="continue", quote=q, facts={"gpu": "hypothetical"}),
            dict(type="goal", owned_inventory={"gpu": "ASUS GTX 1060 3GB"}),
            {}, q, self.market, {"need": "inventory"}, RequestError, "")
        self.assertFalse(patch.get("owned_inventory"))

    def test_inventory_completion_preserves_required_reuse(self):
        prior = {"owned_inventory": {"gpu": "unknown"}, "reuse": {"gpu": "required"}}
        question = "다른 건 없어요"
        _, state, _ = apply_intent({"action": "continue", "quote": question, "inventory": "none"},
                                     {"type": "goal"}, prior, question, self.market, {}, RequestError, "")
        self.assertTrue(state["inventory_confirmed"])
        self.assertEqual(state["reuse"]["gpu"], "required")

    def test_overload_backoff_is_bounded_and_recovers(self):
        q = "롤 권장, 50만원에 전부 사요."
        decision = dict(type="goal", game_id="league_of_legends", budget_krw=500000,
                        intent=dict(action="continue", quote=q, inventory="none"))
        for failures in (2, 3):
            def temporary(*args):
                nonlocal remaining
                if remaining:
                    remaining -= 1
                    raise ProviderError("503", retryable=True, cause="overload")
                return Model(decision)(*args)
            remaining = failures
            temporary.supports_dialogue = temporary.decision_protocol = True
            with patch("rescue_agent.sleep") as wait:
                result = run_agent(self.market, temporary, q)
            self.assertEqual([call.args[0] for call in wait.call_args_list], [3, 6])
            if failures == 2:
                self.assertEqual(result["rows"][0]["status"], "PASS")
            else:
                self.assertEqual(result["status"], "ERROR")
                self.assertEqual(result["calls"], 3)

    def test_retry_categories_are_distinguishable(self):
        activity = Activity(lambda _: None)
        for cause, label in (("quota", "호출 한도"), ("overload", "과부하"), ("output", "출력 한도"), ("json", "JSON")):
            activity("retry", cause=cause, delay=1)
            self.assertIn(label, activity.steps[-1]["detail"])

    def test_activity_specific_reason(self):
        activity=Activity(lambda _: None)
        activity('rejected', tool='goal', code='INVALID_INVENTORY')
        self.assertIn('추가 구매',activity.steps[-1]['detail'])


if __name__ == '__main__':
    unittest.main()
