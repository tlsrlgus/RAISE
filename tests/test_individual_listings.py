"""Production single-part catalogue, independent cost, and approval regressions."""
import unittest
from itertools import product
from time import monotonic
import random
from pathlib import Path
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

from rescue_agent import ProviderError, parse_assembly_goal, run_agent
from rescue_gemini import schema_for
from rescue_scale import search, relation_reader
from rescue_build import AssemblyMarket, SLOTS
from test_decisions import Scripted


class IndividualListingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def test_catalog_excludes_bundles_and_preserves_store_ids(self):
        self.assertEqual(set(self.market.offers.kind), set(SLOTS))
        self.assertTrue({"cpu", "board", "cooler"} <= set(self.market.offers.kind))
        self.assertFalse(self.market.bundles)
        self.assertEqual(set(self.market.offers.loc[["L-CPU0001-1", "L-MB0001-1", "L-CL0001-1"], "platform"]),
                         {"당근마켓", "번개장터", "중고나라"})

    def test_small_exhaustive_cost_and_single_component_reuse(self):
        # Expected subset computed from independently entered listing amounts.
        subsets = {
            "cpu": {"L-CPU0001-1":33000, "L-CPU0001-2":35000},
            "board": {"L-MB0001-1":62000, "L-MB0001-2":57000},
            "cooler": {"L-CL0001-1":27000, "L-CL0001-2":25000},
            "gpu": {"L-G01":58000}, "ram":{"L-R01":50000}, "storage":{"L-S01":34000},
            "psu":{"L-P01":33000}, "case":{"L-C01":18000},
        }
        for owned in (False, True):
            goal = parse_assembly_goal({"type":"goal","game_id":"valorant","budget_krw":350000}, self.market)
            if owned:
                goal.update(owned_inventory={"cpu":"CPU09"}, eligible_reuse=["cpu"])
            options = self.market.options(goal)
            domains = {k: {**options[k]} for k in SLOTS}
            expected_costs = {k:dict(rows) for k, rows in subsets.items()}
            if owned:
                expected_costs["cpu"]["OWN-CPU"] = 0
            for k in domains:
                domains[k] = {ref: domains[k][ref] for ref in expected_costs[k]}
            _, rules = self.market.required_rules(goal)
            result = self.market.optimize_builds(domains, goal, rules, monotonic()+15)
            expected = min(sum(expected_costs[k][ref] for k,ref in zip(SLOTS, refs, strict=True))
                           for refs in product(*(expected_costs[k] for k in SLOTS)))
            self.assertTrue(result["rows"], result)
            best = result["rows"][0]
            self.assertEqual(best["total"],expected)
            self.assertEqual(best["plan"]["cpu"], "OWN-CPU" if owned else "L-CPU0001-1")
            self.assertEqual(best["plan"]["board"], "L-MB0001-2")
            self.assertEqual(best["checks"]["BIOS 지원"], "PASS")

    def test_board_bios_is_bound_to_each_listing(self):
        goal = parse_assembly_goal({"type":"goal","mode":"compatibility",
                                    "compatibility_plan":{"cpu":"CPU09","board":"L-MB0001-1"}}, self.market)
        _,rules = self.market.required_rules(goal)
        selection = self.market.inspection_selection(goal)
        report = self.market.build_report(selection,goal,rules,partial=True)
        self.assertEqual(report["status"],"PASS")
        selection["board"]["installed_bios"] = "unknown"
        report = self.market.build_report(selection,goal,rules,partial=True)
        self.assertEqual(report["checks"]["BIOS 지원"],"UNKNOWN")
        selection["board"]["product"] = "MBX0002"
        report = self.market.build_report(selection,goal,rules,partial=True)
        self.assertEqual(report["checks"]["CPU 소켓"],"FAIL")

    def test_budget_comparison_keeps_unknown_and_rechecks_exact_threshold(self):
        # 33 + 62 + 27 + 58 + 50 + 34 + 33 + 18 = 315 thousand won.
        refs = ["L-CPU0001-1", "L-MB0001-1", "L-CL0001-1", "L-G01",
                "L-R01", "L-S01", "L-P01", "L-C01"]
        goal = parse_assembly_goal(dict(type="goal", game_id="valorant", budget_krw=307000), self.market)
        options = self.market.options(goal)
        subset = {k:{ref:options[k][ref]} for k, ref in zip(SLOTS, refs, strict=True)}
        board = subset["board"][refs[1]]
        subset["board"]["other"] = dict(board, ref="other", price=25000, installed_bios="unknown")
        rules = self.market.required_rules(goal)[1]
        result = self.market.optimize_builds(subset, goal, rules, monotonic()+5)
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["status"], "NEEDS_INFO")
        self.assertEqual(result["budget_comparison"], {"total":315000, "gap":8000})
        self.assertEqual(result["unknown"][0]["reasons"], ["BIOS 지원"])
        self.assertEqual(goal["budget_krw"], 307000)
        revised = dict(goal, budget_krw=315000)
        result = self.market.optimize_builds(subset, revised, rules, monotonic()+5)
        self.assertIsNone(result["budget_comparison"])
        self.assertEqual(result["rows"][0]["status"], "PASS")
        self.assertEqual(result["rows"][0]["total"], 315000)
        self.assertEqual(result["status"], "NEEDS_INFO")
        del subset["board"][refs[1]]
        result = self.market.optimize_builds(subset, goal, rules, monotonic()+5)
        self.assertIsNone(result["budget_comparison"])
        self.assertFalse(result["rows"])

    def test_random_budget_and_unknown_ranking_against_full_product(self):
        rng = random.Random(456)
        domains = {key: list(range(4)) for key in "abc"}
        for _ in range(80):
            costs = {k:[rng.randrange(20) for _ in vals] for k, vals in domains.items()}
            states = {k:rng.choices(["UNKNOWN","PASS","PASS","FAIL"], k=4) for k in domains}
            pairs = {pair:rng.choice(["PASS","FAIL","UNKNOWN"]) for pair in product(range(4), repeat=2)}
            budget = rng.randrange(50)
            def unary(k, item):
                return {k:states[k][item]}
            def check(selection):
                result = {k:states[k][item] for k,item in selection.items()}
                if "a" in selection and "c" in selection:
                    result["ac"] = pairs[selection["a"], selection["c"]]
                return result
            read = relation_reader({"a":"a","b":"b","c":"c","ac":"ac"}, tuple(domains), check, lambda k,v:v)
            valid, pending = [], []
            for a,b,c in product(*domains.values()):
                status = [states["a"][a], states["b"][b], states["c"][c], pairs[a,c]]
                if "FAIL" not in status:
                    total = costs["a"][a] + costs["b"][b] + costs["c"][c]
                    (pending if "UNKNOWN" in status else valid).append((total,3,(a,b,c)))
            result = search(domains, tuple(domains), read, check, lambda k,v:costs[k][v],
                            lambda k,v:v, lambda k,v:False, budget, monotonic()+3,
                            unary=unary, probe_budget=True, limit=3)
            within = sorted(key for key in valid if key[0] <= budget)
            self.assertEqual([key for key,_,_ in result["best"]], within[:3])
            cutoff = within[0][0] if within else budget
            self.assertEqual([key for key,_,_ in result["unknown"] if key[0]<=cutoff],
                             sorted(key for key in pending if key[0]<=cutoff)[:10])
            self.assertEqual(result["evaluated"] + result["pruned"], 64)
            if valid and not within:
                self.assertEqual(sum(costs[k][v] for k,v in result["comparison"].items()), min(valid)[0])
            else:
                self.assertIsNone(result["comparison"])

    def test_compatibility_result_survives_missing_final_and_keeps_bios_unconfirmed(self):
        q = "CPU09랑 AB01 같이 쓸 수 있어?"
        class Interrupted(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action" and state["final_ready"]:
                    raise ProviderError("offline")
                if phase == "action" and "check_compatibility" in state["available_tools"]:
                    self.schema = schema_for(state, phase)
                return super().__call__(prompt, state, timeout, phase)
        client = Interrupted(dict(type="goal", mode="compatibility", compatibility_plan={"cpu":"CPU09","board":"AB01"},
                                  intent={"action":"continue","quote":q}))
        result = run_agent(self.market, client, q)
        self.assertEqual(client.schema["properties"]["arguments"]["properties"]["target"]["enum"], [0])
        self.assertEqual(result["status"], "NEEDS_INFO")
        self.assertTrue(result["narration_unavailable"])
        report = result["rows"][0]
        self.assertEqual(report["checks"]["CPU 소켓"], "PASS")
        self.assertEqual(report["checks"]["BIOS 지원"], "UNKNOWN")
        self.assertEqual(report["bios_reference"]["version"], "0310")
        self.assertIsNone(report["total"])

    def test_game_evidence_gap_does_not_become_hardware_failure(self):
        question = "롤 최소로 40만원 안에 전부 살게"
        raw = dict(type="goal", game_id="league_of_legends", target_level="minimum", budget_krw=400000,
                   intent={"action":"continue","quote":question,"inventory":"none"})
        result = run_agent(self.market, Scripted(raw), question)
        self.assertEqual(result["status"], "NEEDS_INFO")
        self.assertFalse(result["rows"])
        self.assertIsNone(result["budget_comparison"])
        self.assertIn("DirectX Feature Level 11_0", result["os_scenario"])
        self.assertFalse(any("DirectX Feature Level 11_0" in check
                            for b in result["blockers"] for check in b["checks"]))
        self.assertTrue(result["requirement_evidence"])
        facts = result["game_requirements"][0]
        self.assertIn(facts["rule_id"], {r["rule_id"] for r in result["requirement_evidence"]})
        self.assertIn("Core i3-530", facts["cpu"])
        self.assertNotIn("plan", facts)
        self.assertTrue(result["complete"])

    def test_budget_change_requires_user_action_and_new_validation(self):
        q = "발로란트 1만원으로 전부 구입할래"
        class Reword(Scripted):
            adaptive_dialogue = True

            def __call__(self, prompt, state, timeout, phase):
                if phase == "action" and state["final_ready"]:
                    return dict(type="final", reference=state["result_reference"], message="잘못된 금액 7원")
                if phase == "dialogue":
                    return dict(type="dialogue", message="확인한 금액과 예산을 함께 비교해 보세요.")
                return super().__call__(prompt, state, timeout, phase)
        client = MagicMock()
        client.return_value.__enter__.return_value = Reword(
            dict(type="goal",game_id="valorant",budget_krw=10000,
                 intent=dict(action="continue",quote=q,inventory="none")))
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=45)
        app.secrets["GEMINI_API_KEY"] = "test-placeholder"
        with patch("rescue_gemini.Gemini", client):
            app.run()
            app.chat_input[0].set_value(q).run()
            self.assertFalse(app.exception)
            reply = app.session_state.turns[0][1]
            self.assertEqual(reply["goal"]["budget_krw"], 10000)
            self.assertFalse(reply["rows"])
            self.assertEqual(reply["status"], "INFEASIBLE")
            self.assertEqual(reply["narration"], "확인한 금액과 예산을 함께 비교해 보세요.")
            self.assertNotIn("quote", app.session_state)
            comparison = reply["budget_comparison"]
            self.assertGreater(comparison["gap"], 0)
            calls = client.call_count
            from test_testlist import decide_conditions
            decide_conditions(app)
            self.assertEqual(client.call_count, calls)
            self.assertEqual(app.session_state.goal["budget_krw"], 10000)
            self.assertNotIn("quote", app.session_state)
            app.chat_input[0].set_value(q).run()
            decide_conditions(app, 0)
            self.assertFalse(app.exception)
            revised = app.session_state.turns[-1][1]
            self.assertEqual(revised["goal"]["budget_krw"], comparison["total"])
            self.assertEqual(revised["rows"][0]["total"], comparison["total"])
            self.assertEqual(revised["rows"][0]["status"], "PASS")
            self.assertIn("check_compatibility", {log["tool"] for log in revised["logs"]})
            self.assertNotIn("quote", app.session_state)

    def test_inventory_is_required_in_gemini_and_controls_survive_wording_outage(self):
        schema = schema_for({"task":"assembly"}, "goal")
        self.assertIn("inventory", schema["anyOf"][0]["properties"]["intent"]["required"])
        class NoWording(Scripted):
            adaptive_dialogue = True

            def __call__(self, prompt, state, timeout, phase):
                if phase == "dialogue":
                    raise ProviderError("offline")
                return super().__call__(prompt, state, timeout, phase)
        question = "배그용으로 30만원에 맞춰줘"
        model = NoWording(dict(type="goal",game_id="pubg",budget_krw=300000,
                               intent=dict(action="continue",quote=question,inventory="unchanged")))
        reply = run_agent(self.market, model, question, ask_about_inventory=True)
        self.assertEqual((reply["status"], reply["needs"]), ("NEEDS_INFO","inventory"))
        self.assertTrue(reply["narration_unavailable"])
        self.assertEqual(reply["goal"]["budget_krw"],300000)
        self.assertFalse(reply.get("rows"))

    def test_incomplete_slot_rows_and_missing_part_question_do_not_crash(self):
        app = AppTest.from_string("""
from app import render_choices
render_choices("price_kind", {}, 1)
render_choices("part_model", {}, 2)
""").run()
        self.assertFalse(app.exception)
        self.assertEqual({b.key for b in app.button}, {f"price_1_{k}" for k in SLOTS})

    def test_equivalent_publisher_labels_do_not_lose_capacity_or_suffix(self):
        from rescue_games import requirement_keys
        from rescue_model_families import says_model
        self.assertTrue(says_model("Intel Core i7-8700", "Intel® Core™ i7 8700"))
        self.assertEqual(requirement_keys("Intel® Core™ i7-8700 | AMD Ryzen™ 5 3600", "cpu"),
                         {"i78700","ryzen53600"})
        self.assertEqual(requirement_keys("GeForce™ GTX 1060 (6GB VRAM)／AMD Radeon™ RX 580", "gpu"),
                         {"gtx10606gb","rx580"})
        self.assertNotIn("i78700", requirement_keys("Intel® Core™ i7-8700K", "cpu"))
        self.assertNotIn("gtx10603gb", requirement_keys("GTX 1060 6GB", "gpu"))
        self.assertNotIn("ryzen51600", requirement_keys("AMD Ryzen 5 1600 | CPU with AVX support required", "cpu"))

    def test_recovery_options_propose_only_explicit_changes(self):
        from app import recovery_options
        goal = {"mode":"optimize", "budget_krw":250000, "locked_options":{"gpu":"L-G01"},
                "purchase_conditions":{"ram":["used"]}}
        reply = {"status":"INFEASIBLE","goal":goal,"complete":True,"rows":[]}
        proposals = [patch for _, patch in recovery_options(reply)]
        self.assertEqual(proposals, [{"locked_options":{"gpu":None}}, {"purchase_conditions":{"ram":None}}])
        self.assertEqual(goal["locked_options"], {"gpu":"L-G01"})
        self.assertEqual(recovery_options({**reply, "complete":False}), [])

    def test_app_approval_and_quote_without_seller_chat(self):
        q = "배그 본체 50만원, 가진 부품 없이 견적 부탁"
        client = MagicMock()
        def decide(prompt, state, timeout, phase):
            fields = dict(type="goal",game_id="pubg",budget_krw=500000,
                          intent=dict(action="continue",quote=q,inventory="none"))
            return Scripted(fields)(prompt,state,timeout,phase)
        decide.decision_protocol = True
        client.return_value.__enter__.return_value = decide
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=45)
        app.secrets["GEMINI_API_KEY"] = "test-placeholder"
        with patch("rescue_gemini.Gemini", client):
            app.run()
            app.chat_input[0].set_value(q).run()
            self.assertFalse(app.exception)
            answer = app.session_state.turns[0][1]
            self.assertEqual(answer["status"], "NEEDS_INFO")
            self.assertEqual(answer["rows"][0]["status"], "PASS")
            self.assertEqual(set(answer["rows"][0]["plan"]),set(SLOTS))
            app.button(key="choose_0").click().run()
            self.assertNotIn("quote",app.session_state)
            next(b for b in app.button if b.label == "아니요").click().run()
            self.assertNotIn("quote",app.session_state)
            app.button(key="choose_0").click().run()
            next(b for b in app.button if b.label == "예, 견적서 확정").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state.quote["build_id"], answer["rows"][0]["build_id"])
            next(b for b in app.button if b.label == "내 PC 견적서 열기").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(len([cap for cap in app.caption if "시연 매물 번호" in cap.value]),len(SLOTS))
            self.assertFalse(app.text_area)


if __name__ == "__main__":
    unittest.main()
