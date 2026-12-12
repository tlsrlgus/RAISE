"""Server-side selection is scoped and model UI cannot carry executable goal patches."""
import unittest
from rescue_gemini import schema_for
from rescue_dialogue import UI_SCHEMA
from app import model_ui_selection


class AdaptiveUITests(unittest.TestCase):
    def test_schema_supports_optional_ui(self):
        goal = schema_for({"task":"assembly"}, "goal")["anyOf"][0]
        self.assertEqual(goal["properties"]["ui"], UI_SCHEMA)
        self.assertNotIn("ui", goal["required"])
        self.assertIn("ui", schema_for({}, "dialogue")["properties"])

    def test_budget_only_changes_budget(self):
        goal = {"mode":"optimize", "game_id":"valorant", "budget_krw":None}
        reply = {"status":"NEEDS_INFO", "goal":goal, "needs":"budget",
                 "ui":{"kind":"budget", "need":"budget", "amounts":[710000]}}
        turns = [("발로", reply)]
        event = {"ui_event":"model_budget", "turn":0, "amount":456789}
        self.assertEqual(model_ui_selection(event, turns, goal)[1],
                         {"budget_krw":456789, "unlimited_budget":False})
        self.assertIsNone(model_ui_selection(dict(event, turn=-1), turns, goal))
        self.assertIsNone(model_ui_selection(dict(event, amount=True), turns, goal))
        self.assertIsNone(model_ui_selection(dict(event, mode="compatibility"), turns, goal))
        unlimited = {"ui_event":"model_budget", "turn":0, "unlimited":True}
        self.assertIsNone(model_ui_selection(unlimited, turns, goal))
        reply["ui"]["allow_unlimited"] = True
        self.assertEqual(model_ui_selection(unlimited, turns, goal)[1], {"budget_krw":None, "unlimited_budget":True})
        self.assertIsNone(model_ui_selection(event, turns, dict(goal, game_id="fortnite")))

    def test_choice_is_visible_chat_not_direct_goal_change(self):
        goal = {"mode":"optimize"}
        reply = {"status":"NEEDS_INFO", "goal":goal, "needs":"inventory",
                 "ui":{"kind":"choices", "need":"inventory", "choices":["부품 없이 맞춰줘", "부품 확인하고 알려줄게"]}}
        event = {"ui_event":"model_choice", "turn":0, "position":0}
        self.assertEqual(model_ui_selection(event, [("", reply)], goal), ("부품 없이 맞춰줘", None))
        self.assertIsNone(model_ui_selection(dict(event, position=2), [("",reply)], goal))
