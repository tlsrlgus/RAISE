"""Focused regressions for assignment-level correctness, not live API claims."""
import unittest
from rescue_agent import budget_evidence, validate_observation, RequestError
from app import local_reply, resolve_short_chat, model_ui_selection
from rescue_build import SLOTS
from scripts.check_game_coverage import FINDINGS_BY_SLOT


class AssignmentRegressions(unittest.TestCase):
    def test_money_is_calculated_in_code(self):
        self.assertTrue(budget_evidence(15000, "1.5만원"))
        self.assertTrue(budget_evidence(600000, "10만원 더", prior=500000))
        self.assertTrue(budget_evidence(400000, "10만원 줄여", prior=500000))
        self.assertFalse(budget_evidence(100000, "10만원 더", prior=500000))
        self.assertFalse(budget_evidence(500000, "50"))
        self.assertFalse(budget_evidence(500000, "1.5만원"))

    def test_optional_ui_failure_keeps_neutral_budget_input(self):
        goal = {"mode":"optimize", "budget_krw":None}
        reply = {"status":"NEEDS_INFO", "needs":"budget", "goal":goal}
        result = model_ui_selection({"ui_event":"model_budget", "turn":0, "amount":310000}, [("",reply)], goal)
        self.assertEqual(result[1], {"budget_krw":310000, "unlimited_budget":False})

    def test_multiple_recovery_proposals_can_all_be_declined(self):
        goal = {"mode":"optimize", "locked_options":{"gpu":"L1", "ram":"L2"}}
        reply = {"status":"INFEASIBLE", "goal":goal, "complete":True}
        event, response = resolve_short_chat("아니요", [("", reply)], {"goal":goal})
        self.assertIsNone(event)
        self.assertEqual(response["goal"], goal)
        self.assertNotIn("condition_options", response)

    def test_local_reply_goal_does_not_raise_duplicate_keyword(self):
        self.assertEqual(local_reply("확인", goal={"mode":"optimize"})["goal"], {"mode":"optimize"})

    def test_coverage_supports_individual_slots(self):
        self.assertTrue(set(SLOTS) <= set(FINDINGS_BY_SLOT))

    def test_invalid_observation_is_rejected(self):
        with self.assertRaises(RequestError):
            validate_observation("draw_comparison", {"row_count":-1,"source_id":"test"})
        with self.assertRaises(RequestError):
            validate_observation("check_compatibility", {"validation_id":"a","build_id":"b","status":"PASS","checks":{"test":"MAYBE"}})
