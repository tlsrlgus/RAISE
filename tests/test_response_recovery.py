"""Public stream events and ownership recovery with the real data, offline."""
import unittest
from unittest.mock import patch
from types import SimpleNamespace as NS

from rescue_agent import run_agent
from rescue_activity import Activity
from rescue_build import AssemblyMarket
from rescue_gemini import Gemini
from test_decisions import Scripted
from test_gemini_fast import event


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket(legacy_bundles=True)

    def run_goal(self, q, **raw):
        return run_agent(self.market, Scripted(dict(type="goal", game_id="valorant", **raw)),
                         q, ask_about_inventory=True)

    def test_parts_without_literal_quotes(self):
        q = "발로란트. i7 8700, GTX 1060 3GB, 램 8기가 있어"
        labels = {"bundle":"i7-8700","gpu":"GTX 1060 3GB","ram":"RAM 8GB"}
        reply = self.run_goal(q, owned_inventory=labels, ownership_quotes={"bundle":"i7-8700","ram":"RAM 8GB"},
                              intent=dict(action="continue", quote=q, facts=dict.fromkeys(labels,"owned")))
        self.assertEqual(reply["calls"], 1)
        self.assertEqual(reply["status"],"NEEDS_INFO")
        self.assertEqual(reply["needs"],"budget")
        self.assertEqual(set(reply["goal"]["reported_inventory"]),set(labels))
        self.assertEqual(reply["goal"]["owned_inventory"]["bundle"],"unknown")
        self.assertEqual(reply["goal"]["owned_inventory"]["ram"],"unknown")

    def test_unresolved_preserves_grounded_fields(self):
        q = "발로 30만원이야. 내 CPU는 i7 8700"
        reply = self.run_goal(q, budget_krw=300000, owned_inventory={"bundle":"i7-8700","gpu":"GPU02"},
                              intent=dict(action="continue", quote=q, facts={"bundle":"owned","gpu":"owned"}))
        self.assertEqual(reply["calls"],1)
        self.assertEqual(reply["status"],"NEEDS_INFO")
        self.assertIn("그래픽카드",reply["message"])
        self.assertEqual(reply["goal"]["budget_krw"],300000)
        self.assertEqual(reply["goal"]["owned_inventory"],{"bundle":"unknown"})
        self.assertFalse(reply.get("rows"))

    def test_missing_inventory_value_never_grants_free_part(self):
        q = "발로 할 때 GTX 1060 3GB를 쓴다면?"
        reply = self.run_goal(q, ownership_quotes={"gpu":"GTX 1060 3GB"},
                              intent=dict(action="continue", quote=q, facts={"gpu":"owned"}))
        self.assertEqual(reply["goal"]["owned_inventory"].get("gpu"),"unknown")
        self.assertEqual(reply["calls"],1)

    def test_repeated_question_uses_known_budget(self):
        q = "발로 30만원"
        r = self.run_goal(q, budget_krw=300000,
                          intent=dict(action="ask",quote=q,question="얼마까지 쓰실 건가요?",need="budget"))
        self.assertEqual((r["calls"],r["needs"]),(1,"inventory"))

    def test_slow_stream_updates_before_first_text(self):
        import time
        from threading import get_ident

        def delayed(**kwargs):
            time.sleep(1.15)
            yield event('{"type":"unsupported"}',finish="STOP")

        client = NS(models=NS(generate_content_stream=delayed))
        with patch("rescue_gemini.genai.Client",return_value=client):
            model = Gemini("fake")
        events = []
        def notify(call,phase,value):
            self.assertEqual(get_ident(), thread)
            events.append(value)
        thread = get_ident()
        model.progress = notify
        self.assertEqual(model("instructions",{"question":"상담"},4,"goal"),{"type":"unsupported"})
        self.assertEqual(events[1],("waiting",1))
        self.assertEqual(events[-1][0],"receiving")
        self.assertEqual(len(model.metrics),1)

    def test_stream_repaints_without_raw_output(self):
        frames = []
        chunks = [event("private reasoning", thought=True), event('{"type":"goal",'),
                  event('"game_id":"private game",'),event('"budget_krw":180000}',finish="STOP")]
        client = NS(models=NS(generate_content_stream=lambda **kwargs: iter(chunks)))
        with patch("rescue_gemini.genai.Client",return_value=client):
            model = Gemini("fake")
        activity = Activity(frames.append)
        model.progress = activity.transport
        model("instructions",{"question":"상담"},10,"goal")
        self.assertTrue(any("1번째" in frame for frame in frames))
        self.assertIn("예산 수신 중",frames[-1])
        self.assertIn("3번째",frames[-1])
        self.assertNotIn("private","".join(frames))
        self.assertNotIn("180000","".join(frames))
