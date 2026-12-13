"""Harness invariants. Scripted intent is independent of the user wording."""
import unittest
from copy import deepcopy

from rescue_agent import ProviderError, run_agent, safe_text
from rescue_build import AssemblyMarket, SLOTS
from rescue_context import recent_history
from rescue_decisions import session_view
from rescue_gemini import schema_for
from test_decisions import Scripted


class ExecutionControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def run_turn(self, q, *, previous=None, client=Scripted, action="continue", intent=None, **changes):
        decision = dict(type="goal", intent=dict(action=action, quote=q, **(intent or {})), **changes)
        return run_agent(self.market, client(decision), q, previous_goal=previous, ask_about_inventory=True)

    def assert_build(self, result):
        self.assertTrue(result.get("rows"), result.get("message"))
        best = result["rows"][0]
        self.assertEqual(best["status"], "PASS")
        self.assertEqual(set(best["plan"]), set(SLOTS))
        self.assertLessEqual(best["total"], result["goal"]["budget_krw"])
        self.assertTrue(result["chart"])
        tools = [x["tool"] for x in result["logs"] if x["validation"] != "차단"]
        for tool in ("filter_hardware", "optimize_upgrade", "draw_comparison", "check_compatibility"):
            self.assertEqual(tools.count(tool), 1)
        self.assertIn("search_documents", tools)

    def test_ask_and_early_exit_cannot_displace_ready_estimate(self):
        class Early(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action" and not state["observations"]:
                    return dict(type="clarify", question="모니터도 필요하신가요?")
                return super().__call__(prompt, state, timeout, phase)
        first = self.run_turn("배틀그라운드용 컴퓨터를 사려고 해", game_id="pubg")
        self.assertEqual(first["needs"], "budget")
        second = self.run_turn("본체만 50만원이야", previous=first["goal"], budget_krw=500000)
        self.assertEqual(second["needs"], "inventory")
        result = self.run_turn("가진 건 전혀 없어", previous=second["goal"], client=Early,
                               action="ask", intent=dict(inventory="none", need="constraint",
                                                            question="모니터는 어떻게 할까요?"))
        self.assert_build(result)
        self.assertEqual(result["goal"]["game_id"], "pubg")
        self.assertEqual(result["logs"][0]["observation"], "EXECUTION_REQUIRED")

    def test_promised_revision_reclassifies_and_runs_same_turn(self):
        first = self.run_turn("발로란트 예산 상한 없이 권장 사양", game_id="valorant",
                              unlimited_budget=True, intent={"inventory": "none"})
        self.assertTrue(first.get("rows"))
        question = "더 좋은 성능으로 100만원까지 맞춰줘"
        class PromiseThenGoal(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "goal" and not state.get("goal_repair"):
                    return dict(type="conversation", message="새 견적을 확인해 드릴게요.")
                return super().__call__(prompt, state, timeout, phase)
        result = self.run_turn(question, previous=first["goal"], client=PromiseThenGoal,
                               budget_krw=1000000, intent={"objective": "performance"})
        self.assertEqual(result["goal"]["budget_krw"], 1000000)
        self.assertFalse(result["goal"]["unlimited_budget"])
        self.assertEqual(result["goal"]["game_id"], "valorant")
        self.assertEqual(result["goal"]["target_level"], "high")
        self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])
        if result.get("rows"):
            self.assert_build(result)

    def test_explicit_high_replaces_stale_recommended_profile(self):
        first = self.run_turn("발로란트 100만원 권장 사양", game_id="valorant",
                              budget_krw=1000000, intent={"inventory": "none"})
        self.assertTrue(first.get("rows"))
        result = self.run_turn("발로란트 공식 고사양으로 비교해줘", previous=first["goal"],
                               game_id="valorant", target_level="recommended")
        self.assertEqual(result["goal"]["budget_krw"], 1000000)
        self.assertEqual(result["goal"]["target_level"], "high")
        self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])

    def test_unlimited_revision_removes_old_cap(self):
        first = self.run_turn("발로란트 30만원", game_id="valorant", budget_krw=300000,
                              intent={"inventory": "none"})
        result = self.run_turn("예산 상한 없이 다시 찾아줘", previous=first["goal"],
                               unlimited_budget=True)
        self.assertIsNone(result["goal"]["budget_krw"])
        self.assertTrue(result["goal"]["unlimited_budget"])
        self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])

    def test_read_only_aside_preserves_pending_question(self):
        turns = [("견적", {"needs": "budget", "message": "예산이 얼마인가요?", "status": "NEEDS_INFO"}),
                 ("CPU가 뭐야?", {"read_only": True, "needs": "budget", "message": "중앙처리장치입니다."})]
        session = session_view(turns)
        self.assertEqual(session["need"], "budget")
        self.assertEqual(session["pending_question"], "예산이 얼마인가요?")

    def test_performance_intent_survives_missing_budget(self):
        first = self.run_turn("발로란트 성능 가장 좋게 맞춰줘. 가진 부품 없어.",
                              game_id="valorant", intent={"objective": "performance", "inventory": "none"})
        self.assertEqual(first["needs"], "budget")
        self.assertTrue(first["goal"]["pending_performance"])
        result = self.run_turn("100만원까지", previous=first["goal"], budget_krw=1000000)
        self.assertEqual(result["goal"]["target_level"], "high")
        self.assertEqual(result["goal"]["budget_krw"], 1000000)
        self.assertFalse(result["goal"].get("pending_performance"))
        self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])

    def test_repeated_performance_request_rechecks_instead_of_promising(self):
        first = self.run_turn("발로란트 공식 고사양 100만원. 가진 부품 없어.",
                              game_id="valorant", target_level="high", budget_krw=1000000,
                              intent={"inventory": "none"})
        result = self.run_turn("더 좋은 성능으로 120만원까지 찾아줘",
                               previous=first["goal"], budget_krw=1200000,
                               intent={"objective": "performance"})
        self.assertEqual(result["goal"]["budget_krw"], 1200000)
        self.assertEqual(result["goal"]["target_level"], "high")
        self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])
        self.assertEqual(result["goal"]["performance_basis"], "current_verified_profile")

    def test_redundant_null_withdrawals_from_live_turn(self):
        first = self.run_turn("배그 50만원", game_id="pubg", budget_krw=500000)
        q = "가진 건 전혀 없어"
        r = self.run_turn(q, previous=first["goal"], budget_krw=500000,
                          owned_inventory=dict.fromkeys(SLOTS), ownership_quotes=dict.fromkeys(SLOTS, q),
                          intent={"inventory":"none", "facts":dict.fromkeys(SLOTS, "withdrawn")})
        self.assert_build(r)
        self.assertEqual(r["goal"]["owned_inventory"], {})

    def test_optional_unknown_does_not_block_delegation(self):
        q = "발로 30만원인데 내 그래픽카드는 이름을 몰라"
        first = self.run_turn(q, game_id="valorant", budget_krw=300000, owned_inventory={"gpu":"unknown"},
                              ownership_quotes={"gpu": q}, intent={"facts":{"gpu":"owned"}})
        self.assertEqual(first["needs"], "part_model")
        result = self.run_turn("그건 네가 판단해서 견적 내", previous=first["goal"], intent={"execution":"delegate"})
        self.assert_build(result)
        self.assertEqual(result["goal"]["owned_inventory"]["gpu"], "unknown")
        self.assertNotIn("OWN-GPU", result["rows"][0]["plan"].values())
        required = self.run_turn("그래픽카드는 꼭 쓰고 새로 사지 마", previous=result["goal"],
                                 intent={"reuse":{"gpu":"required"}})
        self.assertEqual(required["needs"], "part_model")
        self.assertFalse(required.get("rows"))

    def test_owned_required_excluded_and_unconfirmed(self):
        q = "발로 30만원에 RAM01 갖고 있어"
        first = self.run_turn(q, game_id="valorant", budget_krw=300000, owned_inventory={"ram":"RAM01"},
                              ownership_quotes={"ram":"RAM01"}, intent={"facts":{"ram":"owned"}})
        self.assertEqual(first["needs"], "confirm_parts")
        prior = {**first["goal"], "confirmed_parts":{"ram":"RAM01"}}
        for policy in ("optional", "required", "exclude"):
            options = self.market.options({**prior, "reuse":{"ram":policy}, "eligible_reuse":["ram"]})["ram"]
            self.assertEqual("OWN-RAM" in options, policy != "exclude")
            self.assertEqual(bool(set(options)-{"OWN-RAM"}), policy != "required")
        self.assertNotIn("OWN-RAM", self.market.options({**prior,"eligible_reuse":[]})["ram"])

    def test_final_transport_failure_preserves_checked_build(self):
        class Offline(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action" and state["final_ready"]:
                    raise ProviderError("offline")
                return super().__call__(prompt, state, timeout, phase)
        r = self.run_turn("발로 30만원 재사용 없이 부탁", client=Offline, game_id="valorant",
                          budget_krw=300000, intent={"inventory":"none"})
        self.assert_build(r)
        self.assertTrue(r["narration_unavailable"])
        self.assertNotIn("narration", r)

    def test_price_result_survives_final_transport_failure(self):
        class Offline(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action" and state["final_ready"]:
                    raise ProviderError("offline")
                return super().__call__(prompt, state, timeout, phase)
        r = self.run_turn("그래픽카드 가격 비교해줘", client=Offline,
                          mode="price_compare", price_kind="gpu")
        self.assertTrue(r["rows"])
        self.assertTrue(r["chart"])
        self.assertTrue(r["narration_unavailable"])
        self.assertIn(r["status"], ("VERIFIED", "NEEDS_INFO"))

    def test_stalled_actions_stop_without_false_success(self):
        class Stuck(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action":
                    return dict(type="tool", tool="draw_comparison", arguments={"top_n":len(state["observations"])+1},
                                reason="검증")
                return super().__call__(prompt, state, timeout, phase)
        r = self.run_turn("발로 30만원으로 모두 구매", client=Stuck, game_id="valorant", budget_krw=300000,
                          intent={"inventory":"none"})
        self.assertEqual(r["status"], "ERROR")
        self.assertEqual(len(r["logs"]), 3)
        self.assertFalse(r.get("rows"))

    def test_same_query_only_fetches_remaining_rules(self):
        seen = set()
        class Repeat(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action":
                    if state["observations"]:
                        last = state["observations"][-1]
                        if last["tool"] == "search_documents":
                            added = last["data"]["new_rules"]
                            if not added or seen.intersection(added):
                                raise AssertionError("Repeated document evidence")
                            seen.update(added)
                    if "search_documents" in state["available_tools"]:
                        return dict(type="tool", tool="search_documents", arguments={"query":"게임", "top_k":2},
                                    reason="남은 근거")
                return super().__call__(prompt, state, timeout, phase)
        r = self.run_turn("배그 50만원으로 전부 구매", client=Repeat, game_id="pubg", budget_krw=500000,
                          intent={"inventory":"none"})
        self.assert_build(r)
        self.assertGreater(sum(x["tool"] == "search_documents" for x in r["logs"]),1)
        self.assertTrue(set(self.market.required_rules(r["goal"])[0]) <= seen)

    def test_no_final_or_budget_leak_on_early_failure(self):
        first = self.run_turn("배그 50만원", game_id="pubg", budget_krw=500000)
        previous = deepcopy(first["goal"])
        class Offline(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "action":
                    raise TimeoutError
                return super().__call__(prompt, state, timeout, phase)
        r = self.run_turn("40만원까지로 낮춰서 네가 골라줘", previous=previous, client=Offline,
                          budget_krw=400000, change_quotes={"budget_krw":"40만원"}, intent={"execution":"delegate"})
        self.assertEqual(r["status"], "ERROR")
        self.assertTrue(r["retain_goal"])
        self.assertEqual(r["goal"]["budget_krw"], 400000)
        self.assertEqual(previous, first["goal"])
        self.assertFalse(r.get("rows"))
        bad = self.run_turn("조건 그대로", previous=r["goal"], budget_krw=900000)
        self.assertEqual(bad["goal"]["budget_krw"],400000)

    def test_aside_keeps_state_and_rejects_forged_fields(self):
        q = "배그용 컴퓨터 살래"
        first = self.run_turn(q, game_id="pubg")
        turns = [(q,first)]
        answer = {"type":"conversation","message":"본체는 부품들이 들어 있는 상자예요."}
        for raw in (answer, {**answer, "budget_krw": 1}):
            r = run_agent(self.market, Scripted(raw), "본체가 뭔데?", previous_goal=first["goal"],
                          session=session_view(turns), history=recent_history(turns,{},safe_text))
            self.assertEqual(r["goal"], first["goal"])
            self.assertEqual(r["status"], "NEEDS_INFO" if raw == answer else "ERROR")
            self.assertFalse(r.get("rows"))

    def test_executable_schema_has_only_remaining_tools(self):
        state = dict(execute_required=True, final_ready=False, candidate_count=2,
                     available_tools=["check_compatibility","draw_comparison"])
        variants = schema_for(state, "action")["anyOf"]
        self.assertEqual([v["properties"]["type"]["enum"] for v in variants],
                         [["tool"], ["tool"], ["batch"]])
        self.assertEqual(variants[0]["properties"]["arguments"]["properties"]["target"]["enum"],[1])
