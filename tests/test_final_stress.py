"""Independent expectations for final stress cases, with no paid or live calls."""
import csv
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from google.genai import errors

from rescue_agent import Limits, ProviderError, run_agent
from rescue_build import AssemblyMarket
from rescue_gemini import Gemini
from test_decisions import Scripted
from test_gemini_fast import event
from test_testlist import decision


ROOT = Path(__file__).resolve().parents[1]


class FinalStressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def run_goal(self, text, raw, previous=None, **options):
        return run_agent(self.market, Scripted(raw), text, previous_goal=previous,
                         ask_about_inventory=True, **options)

    def test_budget_delta_and_unlimited_keep_game_across_turns(self):
        first = "발로 본체 전부 살게. 보유 부품 없어."
        goal = self.run_goal(first, decision(first, "none", game_id="valorant"))
        self.assertEqual(goal["needs"], "budget")
        self.assertFalse(goal.get("rows"))
        turns = (
            ("상한을 50만원으로 할게.", 500000, False),
            ("5만원 더 올려줘.", 550000, False),
            ("10만원 줄여줘.", 450000, False),
            ("가격 한도 없이 찾아줘.", None, True),
        )
        for text, budget, unlimited in turns:
            with self.subTest(input=text):
                raw = decision(text, budget_krw=budget, unlimited_budget=unlimited,
                               change_quotes={"budget_krw": text, "unlimited_budget": text})
                goal = self.run_goal(text, raw, goal["goal"])
                self.assertEqual(goal["goal"]["game_id"], "valorant")
                self.assertEqual(goal["goal"]["budget_krw"], budget)
                self.assertEqual(goal["goal"]["unlimited_budget"], unlimited)
                self.assertEqual(goal["rows"][0]["status"], "PASS")
                self.assertTrue(goal["complete"])

    def test_read_only_decision_with_game_and_money_gets_one_model_review(self):
        request = "PUBG 권장 본체를 처음부터 주문한다고 가정하고 5만원 안에서 찾아줘. 가진 부품은 없어."
        aside = "배그 50만원 견적 보는데 SSD라는 말은 무슨 뜻이야?"
        outside = "배그 본체 50만원으로 대신 주문하고 결제까지 해줘."
        goal = decision(request, "none", game_id="pubg", budget_krw=50000)
        examples = (
            (request, "conversation", "그 예산으로는 주요 부품도 구하기 어려워요.", goal),
            (request, "unsupported", "그 예산으로는 권장 사양을 맞추기 어려워요.", goal),
            (aside, "conversation", "SSD는 프로그램과 파일을 저장하는 부품이에요.", None),
            (outside, "unsupported", "가상 매물을 찾아볼 수 있어요. 결제는 직접 하셔야 해요.", None),
        )
        for question, kind, message, corrected_goal in examples:
            with self.subTest(input=question, decision=kind):
                read_only = {"type": kind, "message": message}
                phases = []

                class ReviewModel(Scripted):
                    def __call__(self, prompt, state, timeout, phase):
                        if phase == "goal":
                            repair = state.get("goal_repair", {})
                            phases.append(repair.get("code"))
                            if repair and corrected_goal:
                                return super().__call__(prompt, state, timeout, phase)
                            return dict(read_only)
                        return super().__call__(prompt, state, timeout, phase)

                result = run_agent(self.market, ReviewModel(corrected_goal), question, ask_about_inventory=True)
                self.assertEqual(phases, [None, "CHECK_READ_ONLY_SCOPE"])
                if corrected_goal:
                    self.assertEqual(result["status"], "INFEASIBLE")
                    self.assertEqual(result["goal"]["budget_krw"], 50000)
                    self.assertGreater(result["budget_comparison"]["gap"], 0)
                    self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])
                else:
                    self.assertEqual(result["status"], "UNSUPPORTED" if kind == "unsupported" else "NEEDS_INFO")
                    self.assertTrue(result["read_only"])
                    self.assertEqual(result["message"], message)
                    self.assertFalse(result["logs"])

    def test_goal_repair_cannot_bypass_read_only_review(self):
        question = "가진 건 없는데 5만원 이내로 PUBG 권장 사양 PC를 전부 사고 싶어."
        goal = decision(question, "none", game_id="pubg", budget_krw=50000)
        invalid = dict(goal, intent={**goal["intent"], "quote": "다른 창의 발언"})
        declined = {"type": "unsupported", "message": "그 돈으로는 본체를 구성하기 어려워요."}
        observed = []

        class RepairModel(Scripted):
            def __call__(self, prompt, state, timeout, phase):
                if phase == "goal":
                    code = state.get("goal_repair", {}).get("code")
                    observed.append(code)
                    if code == "INVALID_INTENT":
                        return dict(declined)
                    if code is None:
                        return {**invalid, "intent": dict(invalid["intent"])}
                return super().__call__(prompt, state, timeout, phase)

        result = run_agent(self.market, RepairModel(goal), question, ask_about_inventory=True)
        self.assertEqual(observed, [None, "INVALID_INTENT", "CHECK_READ_ONLY_SCOPE"])
        self.assertEqual(result["status"], "INFEASIBLE")
        self.assertEqual(result["goal"]["budget_krw"], 50000)
        self.assertGreater(result["budget_comparison"]["gap"], 0)
        self.assertIn("optimize_upgrade", [step["tool"] for step in result["logs"]])

    def test_three_publisher_rules_make_it_to_validation_and_chart(self):
        # Independently transcribed requirements from publisher specs tables.
        pubg_reference = ("RULE_PROFILE_PUBG__RECOMMENDED", "support.pubg.com", None)
        cases = (
            ("배그 권장 본체 50만원, 보유품 없어.", "pubg", pubg_reference),
            ("발로란트 권장 본체 50만원, 보유품 없어.", "valorant",
             ("RULE_VALORANT_RECOMMENDED_RAM", "riotgames.com", 4)),
            ("포트나이트 권장 본체 50만원, 보유품 없어.", "fortnite",
             ("RULE_FORTNITE_RECOMMENDED_SSD", "epicgames.com", "NVMe")),
        )
        tables = {}
        for name, id_field in (("assembly/listings", "listing_id"), ("storage", "storage_id"), ("ram", "ram_id")):
            with (ROOT / "data" / (name + ".csv")).open(encoding="utf-8-sig", newline="") as src:
                tables[name] = {row[id_field]: row for row in csv.DictReader(src)}
        for text, game, (rule, source, value) in cases:
            with self.subTest(input=text):
                result = self.run_goal(text, decision(text, "none", game_id=game, budget_krw=500000))
                build = result["rows"][0]
                self.assertEqual(build["status"], "PASS")
                evidence = next(item for item in build["evidence"] if item["rule_id"] == rule)
                self.assertIn(source, evidence["url"])
                self.assertTrue(evidence["location"])
                if value is not None:
                    self.assertEqual(evidence["value"], value)
                listings = tables["assembly/listings"]
                ram = tables["ram"][listings[build["plan"]["ram"]]["product_id"]]
                storage = tables["storage"][listings[build["plan"]["storage"]]["product_id"]]
                self.assertGreaterEqual(int(ram["total_gb"]), 4 if game == "valorant" else 16)
                if game == "fortnite":
                    self.assertEqual(storage["interface"], "NVMe")
                independent = {slot: int(listings[ref]["price_krw"]) for slot, ref in build["plan"].items()}
                self.assertEqual(result["chart"][0]["costs"], independent)
                self.assertEqual(build["total"], sum(independent.values()))
                self.assertEqual(result["chart"][0]["total"], sum(independent.values()))

    def test_same_component_queries_use_different_tool_paths(self):
        question = "MSI B450M PRO-VDH MAX에 Kingston DDR5 RAM06 쓸 수 있어?"
        checked = self.run_goal(question, decision(
            question, mode="compatibility", compatibility_plan={"board": "MB01", "ram": "RAM06"}))
        self.assertEqual(checked["rows"][0]["checks"]["RAM 규격"], "FAIL")
        self.assertTrue(any("msi.com/Motherboard/B450M-PRO-VDH-MAX" in src["url"]
                            for src in checked["rows"][0]["sources"]))
        self.assertEqual([row["tool"] for row in checked["logs"]], ["search_documents", "check_compatibility"])

        price = "그래픽카드 매물 가격만 비교해줘."
        listed = self.run_goal(price, decision(price, mode="price_compare", price_kind="gpu"))
        self.assertTrue(listed["rows"])
        self.assertEqual([row["tool"] for row in listed["logs"]], ["filter_hardware", "draw_comparison"])

    def test_gemini_transport_faults_and_next_response(self):
        faults = (
            ("burst_429", errors.ClientError(429, {"message": "Rate limit"}), True),
            ("daily_429", errors.ClientError(429, {"message": "GenerateRequestsPerDay"}), False),
            ("daily_quota_description", errors.ClientError(429, {
                "message": "Generate content requests per day limit exceeded on Free Tier."
            }), False),
            ("503", errors.ServerError(503, {"message": "Service unavailable"}), True),
            ("timeout", httpx.ReadTimeout("network timeout"), False),
            ("empty", [], False),
            ("invalid_json", [event("{", finish="STOP")], True),
        )
        for name, fault, retryable in faults * 3:
            with self.subTest(fault=name):
                staged = iter((fault, [event('{"type":"dialogue","message":"계속 확인할게요."}', finish="STOP")]))
                def stream(**_):
                    value = next(staged)
                    if isinstance(value, Exception):
                        raise value
                    return iter(value)
                sdk = SimpleNamespace(models=SimpleNamespace(generate_content_stream=stream))
                with patch("rescue_gemini.genai.Client", return_value=sdk), patch(
                    "rescue_gemini._wait_for_request_slot", side_effect=lambda value: value
                ), patch("rescue_gemini._record_request_end"):
                    adapter = Gemini("fake")
                    with self.assertRaises(ProviderError) as raised:
                        adapter("설명", {}, 10, "dialogue")
                    self.assertEqual(raised.exception.retryable, retryable)
                    self.assertEqual(adapter("설명", {}, 10, "dialogue")["type"], "dialogue")

    def test_gemini_short_client_deadline_does_not_shorten_server_header(self):
        sent = []

        def stream(**kwargs):
            sent.append(kwargs["config"].http_options)
            return iter([event('{"type":"dialogue","message":"확인했어요."}', finish="STOP")])

        sdk = SimpleNamespace(models=SimpleNamespace(generate_content_stream=stream))
        with patch("rescue_gemini.genai.Client", return_value=sdk), patch(
            "rescue_gemini._wait_for_request_slot", return_value=9
        ), patch("rescue_gemini._record_request_end"):
            Gemini("fake")("설명", {}, 10, "dialogue")
        self.assertEqual(sent[0].timeout, 9000)
        self.assertEqual((sent[0].headers or {}).get("X-Server-Timeout"), "10")

    def test_gemini_honors_retry_info_in_429_response_body(self):
        detail = {"error": {"code": 429, "message": "quota", "details": [
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "47.625s"},
        ]}}

        def stream(**_):
            raise errors.ClientError(429, detail)

        sdk = SimpleNamespace(models=SimpleNamespace(generate_content_stream=stream))
        with patch("rescue_gemini.genai.Client", return_value=sdk), patch(
            "rescue_gemini._wait_for_request_slot", side_effect=lambda value: value
        ), patch("rescue_gemini._record_request_end"):
            with self.assertRaises(ProviderError) as raised:
                Gemini("fake")("설명", {}, 10, "dialogue")
        self.assertTrue(raised.exception.retryable)
        self.assertEqual(raised.exception.delay, 47.625)

    def test_final_explanation_faults_preserve_revalidated_quote(self):
        text = "재사용 없이 배그 권장 본체 50만원 견적."
        raw = decision(text, "none", game_id="pubg", budget_krw=500000)
        faults = (
            ProviderError("rate limit", retryable=True, delay=0),
            ProviderError("unavailable", retryable=True, delay=0),
            TimeoutError(), None, {},
        )
        for fault in faults:
            with self.subTest(fault=type(fault).__name__):
                class LateFailure(Scripted):
                    def __call__(self, prompt, state, timeout, phase):
                        if state.get("final_ready"):
                            if isinstance(fault, Exception):
                                raise fault
                            return fault
                        return super().__call__(prompt, state, timeout, phase)
                result = run_agent(self.market, LateFailure(raw), text,
                                   limits=Limits(15, 25, 12, 10), ask_about_inventory=True)
                self.assertEqual(result["rows"][0]["status"], "PASS")
                self.assertTrue(result["narration_unavailable"])
                self.assertLessEqual(result["calls"], 12)

    def test_long_rate_limit_wait_respects_turn_deadline_and_can_resume(self):
        text = "배그 권장용 전부 살게. 가진 거 없고 50만원."
        raw = decision(text, "none", game_id="pubg", budget_krw=500000)
        original = self.run_goal(text, raw)
        prior = original["goal"]
        change = "예산을 45만원으로 낮춰줘."
        patch_goal = decision(change, budget_krw=450000, change_quotes={"budget_krw": change})

        class RateLimited(Scripted):
            def __call__(self, *args):
                raise ProviderError("가입한 모델의 분당 한도", retryable=True, delay=47.625)

        with patch("rescue_agent.sleep") as wait:
            blocked = run_agent(self.market, RateLimited(patch_goal), change, previous_goal=prior,
                                limits=Limits(10, 15, 8, 7), ask_about_inventory=True)
        wait.assert_not_called()
        self.assertEqual(blocked["status"], "ERROR")
        self.assertEqual(blocked["calls"], 1)
        self.assertEqual(blocked["goal"]["budget_krw"], 500000)
        self.assertFalse(blocked.get("rows"))
        resumed = self.run_goal(change, patch_goal, blocked["goal"])
        self.assertEqual(resumed["goal"]["budget_krw"], 450000)
        self.assertEqual(resumed["rows"][0]["status"], "PASS")

