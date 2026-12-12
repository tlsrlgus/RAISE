"""Exercise public UI events using a deterministic adapter and real assembly tools."""
import unittest
from unittest.mock import patch

from rescue_activity import Activity, timeline
from rescue_agent import run_agent
from rescue_build import AssemblyMarket
from test_decisions import Scripted, game, price


class ActivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def test_live_steps_match_executed_tools_in_either_order(self):
        q, reply, _ = game("발로 1만원 가진 거 없어", "impossible", inventory="none", budget_krw=10000)
        for order, first in (("docs", "search_documents"), ("data", "filter_hardware")):
            with self.subTest(order=order):
                frames = []
                activity = Activity(frames.append)
                result = run_agent(self.market, Scripted(reply, order), q, on_activity=activity)
                self.assertEqual(result["status"], "INFEASIBLE")
                steps = [item["tool"] for item in activity.steps if item["tool"]]
                self.assertEqual(steps[0], first)
                self.assertEqual(steps, [log["tool"] for log in result["logs"]])
                self.assertIn("optimize_upgrade", steps)
                self.assertIn("발로란트", activity.steps[0]["detail"])
                self.assertIn("10,000원", activity.steps[0]["detail"])
                self.assertTrue(any("자료 검색" in frame for frame in frames))
                self.assertTrue(any("조건에 맞는 구성이 없어요" in frame for frame in frames))
                self.assertNotIn("active", timeline(activity.steps))
                self.assertGreater(len(set(frames)), len(steps))

    def test_price_does_not_show_unrelated_categories_or_queries(self):
        q, reply, _ = price("그래픽카드 1만원까지", "gpu", budget_krw=10000)
        frames = []
        activity = Activity(frames.append)
        result = run_agent(self.market, Scripted(reply), q, on_activity=activity)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual([s["tool"] for s in activity.steps if s["tool"]],
                         ["filter_hardware", "draw_comparison"])
        self.assertNotIn("케이스", timeline(activity.steps))
        self.assertNotIn("자료 검색", timeline(activity.steps))
        self.assertIn("그래픽카드", timeline(activity.steps))

    def test_exception_recovery_and_transport_are_public_summaries(self):
        frames = []
        activity = Activity(frames.append)
        activity.transport(1, "goal", "receiving")
        self.assertIn("응답 수신 중", frames[-1])
        activity("retry", delay=1.5)
        self.assertIn("연결 재시도", frames[-1])
        q, reply, _ = price("메모리 가격", "ram")
        original = self.market.options
        with patch.object(self.market, "options", side_effect=[OSError("private-example"), original({
                "owned_inventory": {}, "locked_options": {}, "purchase_conditions": {}})]):
            result = run_agent(self.market, Scripted(reply), q, on_activity=activity)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertIn("보류", timeline(activity.steps))
        self.assertNotIn("private-example", "".join(frames))
        self.assertNotIn("시나리오 검증", "".join(frames))

    def test_no_invented_tool_and_escaped_markup(self):
        frames = []
        activity = Activity(frames.append)
        activity("rejected", tool="not_a_tool", code="TOOL_NOT_ALLOWED")
        self.assertNotIn("not_a_tool", frames[-1])
        self.assertIn("실행하지 않았어요", frames[-1])
        activity.add("조건", "<script>untrusted</script>")
        self.assertNotIn("<script>", timeline(activity.steps))
        self.assertIn("&lt;script&gt;", timeline(activity.steps))


    def test_harness_distinguishes_blocked_failed_retry_and_terminal(self):
        frames = []
        activity = Activity(frames.append)
        activity("rejected", tool="not_a_tool", code="TOOL_NOT_ALLOWED")
        activity("rejected", tool="filter_hardware", code="TOOL_FAILED")
        activity("retry", delay=1.0)
        activity.finish("ERROR")
        self.assertEqual([s["state"] for s in activity.steps], ["blocked", "failed", "retry", "failed"])
        for label in ("하네스", "검증 차단", "실행 실패", "재시도", "실행 중단"):
            self.assertIn(label, frames[-1])
        self.assertNotIn("not_a_tool", frames[-1])
        self.assertNotIn("work-step active", frames[-1])
