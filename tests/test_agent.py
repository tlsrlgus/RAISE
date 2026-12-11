import json
import unittest
from pathlib import Path
from time import monotonic

import httpx
from google import genai
from google.genai import types
from streamlit.testing.v1 import AppTest

from rescue_agent import RequestError, Run, run_agent
from rescue_gemini import Gemini
from rescue_market import Market


def goal(mode="optimize", game="fortnite", budget=400000, pcs=None, excluded=None, plan=None):
    return dict(mode=mode, game_id=game, target_level="recommended" if game else None,
                budget_krw=budget, pc_ids=pcs or [], excluded_parts=excluded or [],
                upgrade_plan=plan or {}, top_n=5)


def model_for(target):
    """Script different legal tool paths from their returned IDs, without calling a provider."""
    def respond(instructions, payload, timeout, phase):
        if phase == "goal":
            return {"type": "goal", **target}
        observations = {o["tool"]: o["data"] for o in payload["observations"] if o["ok"]}
        current = {"goal_id": payload["goal_id"]}

        def tool(name, **args):
            return dict(type="tool", tool=name, args=args, reason="테스트용 도구 선택")

        def finish(key):
            return dict(type="final", result_id=key, summary="가격 1원이라는 비신뢰 모델 텍스트")

        if target["mode"] == "price_compare":
            if "filter_hardware" not in observations:
                return tool("filter_hardware", **current)
            key = observations["filter_hardware"]["candidate_set_id"]
            return finish(key) if "draw_comparison" in observations else tool("draw_comparison", candidate_set_id=key)

        if "search_documents" not in observations:
            return tool("search_documents", query=payload["required_topics"])
        current["rule_ids"] = observations["search_documents"]["rule_ids"]
        if target["mode"] == "compatibility":
            if "check_compatibility" not in observations:
                return tool("check_compatibility", **current, pc_id=target["pc_ids"][0],
                            upgrade_plan=target["upgrade_plan"])
            return finish(observations["check_compatibility"]["validation_id"])
        if "filter_hardware" not in observations:
            return tool("filter_hardware", goal_id=current["goal_id"])
        if "optimize_upgrade" not in observations:
            return tool("optimize_upgrade", **current, candidate_set_id=observations["filter_hardware"]["candidate_set_id"])
        result = observations["optimize_upgrade"]
        if result["top_build_id"]:
            if "check_compatibility" not in observations:
                return tool("check_compatibility", **current, build_id=result["top_build_id"])
            if "draw_comparison" not in observations:
                return tool("draw_comparison", result_id=result["result_id"])
        return finish(result["result_id"])
    return respond


class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = Market()

    def result(self, target):
        return run_agent(self.market, model_for(target), "테스트 요청")

    def test_normal_fixed_pc(self):
        # PC003 already meets the profile at 320000. A nonempty upgrade costs more.
        result = self.result(goal(pcs=["PC003"], budget=320000))
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual((result["rows"][0]["pc_id"], result["rows"][0]["total"], result["rows"][0]["plan"]),
                         ("PC003", 320000, {}))
        self.assertEqual(result["chart"][0]["total"], 320000)
        self.assertEqual(result["calls"], 7)

    def test_budget_and_psu_constraint(self):
        # PC002 240000 + GPU11 45000 = 285000, existing PSU02. Stock GPU is unreviewed for this game.
        result = self.result(goal(pcs=["PC002"], budget=285000, excluded=["psu"]))
        self.assertEqual(result["rows"][0]["total"], 285000)
        self.assertEqual(result["rows"][0]["plan"], {"gpu": "GPU11"})
        self.assertEqual(result["status"], "NEEDS_INFO")

    def test_infeasible(self):
        result = self.result(goal(budget=10000))
        self.assertEqual((result["status"], result["count"], result["rows"]), ("INFEASIBLE", 0, []))

    def test_unknown_os(self):
        result = self.result(goal(pcs=["PC007"], budget=230000))
        self.assertEqual(result["status"], "NEEDS_INFO")
        self.assertEqual(result["rows"], [])
        self.assertIn("운영체제", result["unknown"][0]["reasons"])

    def test_harness_blocks_unregistered_action(self):
        target = goal()
        def forbidden(_, payload, timeout, phase):
            if phase == "goal":
                return {"type":"goal", **target}
            return dict(type="tool", tool="delete_data", args={"path":"data/used_pcs.csv"}, reason="가상 침투 테스트")
        result = run_agent(self.market, forbidden, "가상 공격 테스트")
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual([log["observation"] for log in result["logs"]], ["TOOL_NOT_ALLOWED"] * 2)

    def test_evidence_gate_and_cross_run_id(self):
        one = Run(self.market, goal(), monotonic()+10)
        two = Run(self.market, goal(), monotonic()+10)
        rid = "RULE_FORTNITE_RECOMMENDED_RAM"
        with self.assertRaisesRegex(RequestError, "INVALID_IDS"):
            one.checked_rules([rid])
        with self.assertRaisesRegex(RequestError, "MISSING_EVIDENCE"):
            one.checked_rules([])
        cid = one.execute("filter_hardware", {"goal_id": one.id})["candidate_set_id"]
        with self.assertRaisesRegex(RequestError, "INVALID_RUN_ID"):
            two.execute("optimize_upgrade", {"goal_id":two.id, "candidate_set_id":cid, "rule_ids":[]})
        with self.assertRaisesRegex(RequestError, "GOAL_SCOPE_MISMATCH"):
            one.execute("filter_hardware", {"goal_id":one.id, "max_budget":10000})

    def test_single_fit_and_price_take_different_paths(self):
        fit = self.result(goal("compatibility", None, None, ["PC004"], plan={"gpu":"GPU11"}))
        self.assertEqual(fit["rows"][0]["total"], 255000)
        self.assertEqual(fit["rows"][0]["checks"]["GPU 길이"], "FAIL")
        price = self.result(goal("price_compare", None, None))
        self.assertEqual(price["chart"][0]["pc_id"], "PC001")
        self.assertEqual(price["chart"][0]["total"], 180000)
        self.assertEqual([log["tool"] for log in price["logs"]], ["filter_hardware", "draw_comparison"])

    def test_price_chart_retry_preserves_scope(self):
        target = goal("price_compare", None, None)
        model = model_for(target)
        def wrong_selector_first(instructions, payload, timeout, phase):
            response = model(instructions, payload, timeout, phase)
            if response.get("tool") != "draw_comparison":
                return response
            if payload["observations"][-1]["error"] == "INVALID_CHART_SELECTOR":
                response["args"] = payload["observations"][-1]["data"]["retry_args"]
            else:
                response["args"] = {"result_id": response["args"]["candidate_set_id"]}
            return response
        result = run_agent(self.market, wrong_selector_first, "본체 가격 비교")
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["logs"][1]["observation"], "INVALID_CHART_SELECTOR")
        self.assertEqual(result["chart"][0]["total"], 180000)

    def test_index_and_rules_drive_checks(self):
        cases = [
            ("VALORANT high RAM 4GB", "valorant", "high", "RULE_VALORANT_HIGH_RAM", 4, "PC008", {}, "게임 RAM", "PASS"),
            ("Fortnite recommended NVMe", "fortnite", "recommended", "RULE_FORTNITE_RECOMMENDED_SSD", "NVMe",
             "PC009", {}, "게임 저장장치", "FAIL"),
            ("GPU PSU connector", None, None, "RULE_HW_PSU_CONN", None,
             "PC001", {"gpu":"GPU11"}, "GPU 전원 커넥터", "FAIL"),
        ]
        for query, game, level, rid, value, pc, plan, check, expected in cases:
            with self.subTest(rule_id=rid):
                target = {**goal("compatibility", game, None, [pc], plan=plan), "target_level":level}
                hits = self.market.search(query, target, 1)
                found = {r["rule_id"]:r for hit in hits for r in hit["evidence"]}
                self.assertEqual(found[rid]["value"], value)
                run = Run(self.market, target, monotonic()+10)
                search = run.search_documents({"query":query + " 메인보드 CPU DDR SSD GPU PSU 케이스"})
                rules = run.checked_rules(search["rule_ids"])
                report = self.market.report(pc, plan, target, rules)
                self.assertEqual(report["checks"][check], expected)

    def test_sdk_auth_error_is_sanitized(self):
        def denied(_):
            return httpx.Response(403, json={"error":{"message":"private-credential","code":403}})
        with httpx.Client(transport=httpx.MockTransport(denied)) as transport:
            with genai.Client(api_key="local-test-placeholder", vertexai=False,
                              http_options=types.HttpOptions(httpx_client=transport)) as sdk:
                adapter = Gemini.__new__(Gemini)
                adapter.client, adapter.model = sdk, "gemini-3.5-flash-lite"
                result = run_agent(self.market, adapter, "테스트 질문")
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual(result["calls"], 1)
        self.assertIn("권한", result["message"])
        self.assertNotIn("private-credential", json.dumps(result))

    def test_sdk_json_message_transport(self):
        def respond(request):
            self.assertIn("models/gemini-3.5-flash-lite:generateContent", str(request.url))
            body = json.loads(request.content)
            self.assertEqual(body["generationConfig"]["responseMimeType"], "application/json")
            self.assertNotIn("local-test-placeholder", request.content.decode())
            message = {"type": "clarify", "question": "총예산을 알려주세요."}
            return httpx.Response(200, json={"candidates":[{"content":{"role":"model",
                                  "parts":[{"text":json.dumps(message, ensure_ascii=False)}]}}]})
        with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
            with genai.Client(api_key="local-test-placeholder", vertexai=False,
                              http_options=types.HttpOptions(httpx_client=transport)) as sdk:
                adapter = Gemini.__new__(Gemini)
                adapter.client, adapter.model = sdk, "gemini-3.5-flash-lite"
                result = run_agent(self.market, adapter, "발로란트 PC 맞춰줘")
        self.assertEqual(result["status"], "NEEDS_INFO")
        self.assertEqual(result["message"], "총예산을 알려주세요.")

    def test_streamlit_chat_with_secret_and_mock_model(self):
        from unittest.mock import MagicMock, patch

        root = Path(__file__).resolve().parents[1]
        app = AppTest.from_file(str(root / "app.py"), default_timeout=30)
        app.secrets["GEMINI_API_KEY"] = "local-test-placeholder"
        fake = MagicMock()
        def followup_model(instructions, payload, timeout, phase):
            if phase == "goal" and payload["previous_goal"]:
                self.assertEqual(payload["previous_goal"]["budget_krw"], 320000)
                return {"type": "goal", **{**payload["previous_goal"], "excluded_parts": ["psu"]}}
            return model_for(goal(pcs=["PC003"], budget=320000))(instructions, payload, timeout, phase)
        fake.return_value.__enter__.return_value = followup_model
        with patch("rescue_gemini.Gemini", fake):
            app.run()
            self.assertFalse(app.exception)
            app.chat_input[0].set_value("32만원으로 PC003 포트나이트 가능해?").run()
            app.chat_input[0].set_value("그럼 파워는 그대로 써").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.chat_message), 4)
        self.assertEqual(app.metric[0].value, "320,000원")
        self.assertEqual(app.session_state.goal["excluded_parts"], ["psu"])
        self.assertTrue(app.get("plotly_chart"))
