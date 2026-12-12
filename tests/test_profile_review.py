"""A reference is only a suggestion until the user accepts it."""
import json
from pathlib import Path
from time import monotonic
import unittest
from unittest.mock import MagicMock, patch

import httpx
from google import genai
from google.genai import types
from streamlit.testing.v1 import AppTest

from rescue_agent import AssemblyRun, Limits, RequestError, parse_assembly_goal, run_agent
from rescue_build import AssemblyMarket
from rescue_gemini import Gemini
from test_assembly import choose


def search(query, top_k=5):
    return dict(type="tool", tool="search_documents", arguments=dict(query=query, top_k=top_k),
                reason="같은 게임의 비교 가능한 설정 확인")


class ProfileReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket(legacy_bundles=True)

    def review(self, message, previous=None, **fields):
        result = run_agent(self.market, choose(fields), message, previous_goal=previous, ask_about_inventory=True)
        self.assertEqual((result["status"], result.get("needs")), ("NEEDS_INFO", "profile"), result.get("message"))
        self.assertEqual({step["tool"] for step in result["logs"]}, {"search_documents"})
        self.assertFalse(result.get("rows"))
        return result

    def test_first_request_preserves_budget_and_ownership(self):
        result = self.review("램 16GB 있어. 사펑 4K 풀옵 120FPS 안정적으로. 60만원 견적",
                             game_id="cyberpunk_2077", target_level="unavailable", budget_krw=600000)
        self.assertIsNone(result["goal"]["game_id"])
        self.assertEqual(result["goal"]["budget_krw"], 600000)
        self.assertEqual(result["goal"]["reported_inventory"], {"ram": "램 16GB"})
        self.assertEqual(result["profile_choices"][0]["target"]["profile_id"], "cyberpunk_2077.high")
        for fact in ("4K 울트라", "평균 60 FPS", "120 FPS", "20GB", "4GB 더"):
            self.assertIn(fact, result["message"])
        self.assertTrue(all(ref["url"].startswith("https://www.cyberpunk.net/") and ref["location"]
                            for ref in result["profile_evidence"]))

    def test_measured_limit_and_alternative_are_different(self):
        result = self.review("배그 4K 풀옵 240FPS 안정적으로. 가진 부품 없이 50만원",
                             game_id="pubg", budget_krw=500000)
        self.assertIn("159.3 FPS", result["message"])
        self.assertIn("257.2 FPS", result["message"])
        first = result["profile_choices"][0]["target"]
        self.assertTrue(first["profile_id"].endswith("qhd_ultra"))
        self.assertEqual((first["fps"], first["fps_metric"]), (240, "percentile_1"))
        self.assertTrue(result["profile_limit"]["rule_id"].endswith("UHD_ULTRA"))
        self.assertTrue(result["goal"]["inventory_confirmed"])
        subsequent = run_agent(self.market, choose({}), "그럼 QHD로", previous_goal=result["goal"],
                               ask_about_inventory=True)
        self.assertNotIn("pending_profile", subsequent["goal"])
        self.assertEqual(subsequent["goal"]["game_targets"][0]["profile_id"], first["profile_id"])
        self.assertEqual(subsequent["goal"]["game_targets"][0]["fps_metric"], "percentile_1")
        self.assertEqual(subsequent["goal"]["budget_krw"], 500000)
        self.assertIn("optimize_upgrade", [log["tool"] for log in subsequent["logs"]])

    def test_pending_followup_preserves_constraints_and_rechecks(self):
        prior = parse_assembly_goal(dict(type="goal", game_id="valorant", budget_krw=10000,
                                        locked_options={"gpu": "L-G03"}), self.market)
        prior.update(user_device_input=True, inventory_confirmed=True)
        reply = self.review("발로란트 240FPS로 올려줘", prior, target_level="unavailable")
        self.assertIn("144 FPS", reply["message"])
        self.assertEqual(reply["goal"]["target_level"], "recommended")
        self.assertNotIn("pending_profile", prior)
        agreed = run_agent(self.market, choose({}), "네", previous_goal=reply["goal"],
                           goal_change=dict(game_targets=[reply["profile_choices"][0]["target"]], game_target_mode="add"),
                           ask_about_inventory=True)
        self.assertEqual(agreed["goal"]["budget_krw"], 10000)
        self.assertEqual(agreed["goal"]["locked_options"], {"gpu": "L-G03"})
        self.assertEqual(agreed["goal"]["target_level"], "high")
        self.assertEqual(agreed["status"], "INFEASIBLE")
        self.assertIn("search_documents", [step["tool"] for step in agreed["logs"]])

    def test_partial_retrieval_only_offers_observed_profile(self):
        actions = iter([dict(type="goal", game_id="valorant"), search("valorant.recommended", 1),
                        dict(type="final", choice=1)])
        result = run_agent(self.market, lambda *_: next(actions), "발로란트 240fps")
        self.assertEqual([x["rule_id"] for x in result["profile_evidence"]], ["RULE_PROFILE_VALORANT__RECOMMENDED"])
        self.assertEqual(len(result["profile_choices"]), 1)
        self.assertNotIn("144 FPS", result["message"])
        self.assertIn("60 FPS", result["message"])

    def test_review_scope_and_choice_integrity(self):
        goal = self.review("롤 풀옵 120FPS 안정", game_id="league_of_legends")["goal"]
        run = AssemblyRun(self.market, goal, monotonic() + 10)
        with self.assertRaisesRegex(RequestError, "TOOL_SCOPE"):
            run.execute("filter_hardware", {"goal_id": run.id})
        run.searched.add("RULE_PROFILE_CYBERPUNK_2077__HIGH")
        with self.assertRaisesRegex(RequestError, "MISSING_EVIDENCE"):
            run.compare_profile(1)
        hits = run.execute("search_documents", {"query": "배틀그라운드 리그 오브 레전드 권장 DDR", "top_k": 5})
        self.assertTrue(hits["rule_ids"])
        self.assertTrue(all(rid.startswith("RULE_PROFILE_LEAGUE_OF_LEGENDS__") for rid in hits["rule_ids"]))
        for invalid in (0, -1, 99, True, "1", "cyberpunk_2077.high"):
            with self.assertRaisesRegex(RequestError, "INVALID_NUMBER"):
                run.compare_profile(invalid)
        self.assertNotIn("profile_id", goal["pending_profile"])

    def test_empty_evidence_does_not_generate_performance_facts(self):
        with patch.object(self.market, "search", return_value=[]):
            result = run_agent(self.market, choose(dict(game_id="valorant")), "발로란트 240FPS",
                               limits=Limits(tools=1))
        self.assertEqual(result["status"], "NEEDS_INFO")
        self.assertNotIn("profile_evidence", result)
        self.assertNotIn("144", result["message"])
        self.assertFalse(result.get("rows"))

    def test_untrusted_final_cannot_supply_prices_or_change_profile(self):
        forged = dict(type="final", choice=1, total=1, profile_id="pubg.minimum")
        actions = iter([dict(type="goal", game_id="valorant"), search("발로란트"), forged, forged])
        reply = run_agent(self.market, lambda *_: next(actions), "발로란트 240fps")
        self.assertEqual(reply["status"], "ERROR")
        self.assertEqual(reply["logs"][-1]["validation"], "차단")
        self.assertNotIn("rows", reply)
        self.assertNotIn("profile_choices", reply)

    def test_gemini_reads_observations_searches_again_and_selects_second(self):
        sent = []

        def respond(request):
            body = json.loads(request.content)
            payload = json.loads(body["contents"][0]["parts"][0]["text"])
            sent.append(payload)
            if len(sent) == 1:
                answer = dict(type="goal", game_id="valorant", target_level="unavailable",
                              intent=dict(action="continue", quote=payload["question"]))
            elif len(sent) == 2:
                answer = search("valorant.minimum", 1)
            elif len(sent) == 3:
                self.assertEqual(payload["available_tools"], ["search_documents"])
                self.assertIn("30 FPS", payload["observations"][0]["data"]["hits"][0]["passage"])
                answer = search("발로란트 권장 고사양")
            else:
                self.assertEqual(payload["available_tools"], [])
                self.assertEqual(len(payload["comparison_options"]), 3)
                self.assertEqual(body["generationConfig"]["responseJsonSchema"]["properties"]["choice"]["maximum"], 3)
                answer = dict(type="final", choice=2, message="비교 기준을 고르면 예산에 맞춰 찾아볼게요.")
            event = {"candidates": [{"content": {"role": "model", "parts": [{"text": json.dumps(answer)}]},
                                     "finishReason": "STOP"}]}
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  text="data: " + json.dumps(event) + "\n\n")

        with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
            with Gemini("local-test-placeholder") as adapter:
                adapter.client.close()
                adapter.client = genai.Client(api_key="local-test-placeholder", vertexai=False,
                                              http_options=types.HttpOptions(httpx_client=transport))
                result = run_agent(self.market, adapter, "발로란트 240FPS")
        self.assertEqual(result["calls"], 4)
        self.assertEqual(result["profile_choices"][0]["target"]["profile_id"], "valorant.recommended")
        self.assertIn("60 FPS", result["verified_note"])
        self.assertEqual(result["message"], "비교 기준을 고르면 예산에 맞춰 찾아볼게요.")

    def test_chat_and_button_require_confirmation_then_ask_only_for_missing_inventory(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40)
        app.secrets["GEMINI_API_KEY"] = "local-test-placeholder"
        client = MagicMock()
        def decide(prompt, payload, timeout, phase):
            if phase == "goal" and payload["question"] == "네":
                return dict(type="goal", intent=dict(action="compare",quote="네",choice=1))
            fields=dict(game_id="valorant",budget_krw=500000,intent=dict(action="continue",quote=payload["question"]))
            return choose(fields)(prompt,payload,timeout,phase)
        decide.decision_protocol = True
        client.return_value.__enter__.return_value = decide
        with patch("rescue_gemini.Gemini", client):
            app.run()
            for use_button in (True, False):
                app.chat_input[0].set_value("발로란트 240FPS 50만원").run()
                self.assertFalse(app.exception)
                self.assertFalse(app.metric)
                self.assertIn("144 FPS", app.button(key="profile_0_0").label)
                if use_button:
                    app.button(key="profile_0_0").click().run()
                else:
                    app.chat_input[0].set_value("네").run()
                self.assertFalse(app.exception)
                self.assertEqual(app.session_state.goal["target_level"], "high")
                self.assertEqual(app.session_state.goal["budget_krw"], 500000)
                self.assertEqual(app.session_state.turns[-1][1].get("needs"), "inventory")
                next(b for b in app.button if b.label == "새 대화").click().run()
