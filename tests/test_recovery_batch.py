"""Independent approval rules; these tests do not require Streamlit or Gemini."""
import unittest
from copy import deepcopy
from rescue_recovery import APPROVE, DECLINE, UNDECIDED, combine_proposals, proposal_key


class RecoveryBatchTests(unittest.TestCase):
    def setUp(self):
        self.goal = dict(mode="optimize", budget_krw=50000,
                         locked_options={"cpu":"L1", "gpu":"L2"},
                         purchase_conditions={"psu":["new"], "ram":["used"]},
                         chip_brands={"cpu":"AMD", "gpu":"NVIDIA"},
                         excluded_platforms=["당근", "번개장터", "중고나라"],
                         owned_inventory={"gpu":"GPU01"})
        self.proposals = [
            ("budget", {"budget_krw":300000}),
            ("cpu", {"locked_options":{"cpu":None}}),
            ("gpu", {"locked_options":{"gpu":None}}),
            ("psu", {"purchase_conditions":{"psu":None}}),
            ("ram", {"purchase_conditions":{"ram":None}}),
            ("amd", {"_confirmed_ui":{"chip_brands":{"gpu":"NVIDIA"}}}),
            ("nvidia", {"_confirmed_ui":{"chip_brands":{"cpu":"AMD"}}}),
            ("platform1", {"_confirmed_ui":{"excluded_platforms":["번개장터", "중고나라"]}}),
            ("platform2", {"_confirmed_ui":{"excluded_platforms":["당근", "중고나라"]}}),
            ("minimum", {"mode":"optimize", "game_targets":[{"game_id":"pubg", "profile_id":"pubg.minimum"}], "game_target_mode":"add"}),
        ]

    def test_ten_approvals_merge_all_fields_without_mutating_source(self):
        original = deepcopy(self.goal)
        patch, labels, declined = combine_proposals(self.goal, self.proposals, [APPROVE]*10)
        self.assertEqual(len(labels), 10)
        self.assertEqual(declined, [])
        self.assertEqual(patch["locked_options"], {"cpu":None, "gpu":None})
        self.assertEqual(patch["purchase_conditions"], {"psu":None, "ram":None})
        self.assertEqual(patch["_confirmed_ui"], {"chip_brands":{}, "excluded_platforms":["중고나라"]})
        self.assertEqual(patch["budget_krw"], 300000)
        self.assertEqual(patch["game_targets"][0]["profile_id"], "pubg.minimum")
        self.assertNotIn("owned_inventory", patch)
        self.assertEqual(self.goal, original)

    def test_mixed_choices_keep_unapproved_conditions(self):
        decisions = [APPROVE, DECLINE, APPROVE, DECLINE, APPROVE, APPROVE, DECLINE, DECLINE, APPROVE, DECLINE]
        patch, labels, declined = combine_proposals(self.goal, self.proposals, decisions)
        self.assertEqual(len(labels), 5)
        self.assertEqual(len(declined), 5)
        self.assertEqual(patch["locked_options"], {"gpu":None})
        self.assertEqual(patch["purchase_conditions"], {"ram":None})
        self.assertEqual(patch["_confirmed_ui"], {"chip_brands":{"gpu":"NVIDIA"}, "excluded_platforms":["당근","중고나라"]})
        self.assertNotIn("game_targets", patch)

    def test_undecided_or_incomplete_batch_cannot_execute(self):
        for decisions in ([APPROVE]+[UNDECIDED]*9, [APPROVE], [APPROVE]*9+["bad"]):
            with self.subTest(decisions=decisions), self.assertRaises(ValueError):
                combine_proposals(self.goal, self.proposals, decisions)

    def test_all_declined_produces_no_patch(self):
        patch, labels, declined = combine_proposals(self.goal, self.proposals, [DECLINE]*10)
        self.assertEqual((patch, labels), ({}, []))
        self.assertEqual(len(declined), 10)

    def test_alternative_profiles_cannot_both_be_approved(self):
        other = ("high", {"mode":"optimize", "game_targets":[{"game_id":"pubg", "profile_id":"pubg.high"}], "game_target_mode":"add"})
        with self.assertRaises(ValueError):
            combine_proposals(self.goal, [self.proposals[-1],other], [APPROVE,APPROVE])

    def test_decline_keys_survive_other_approved_removals(self):
        brand = self.proposals[6][1]
        platform = self.proposals[8][1]
        new_goal = {**self.goal, "chip_brands":{"gpu":"NVIDIA"}, "excluded_platforms":["번개장터","중고나라"]}
        self.assertEqual(proposal_key(brand, self.goal), proposal_key({"_confirmed_ui":{"chip_brands":{}}},new_goal))
        self.assertEqual(proposal_key(platform, self.goal), proposal_key({"_confirmed_ui":{"excluded_platforms":["중고나라"]}},new_goal))
        self.assertEqual(proposal_key({"budget_krw":500},self.goal), proposal_key({"budget_krw":999},new_goal))

    def test_reapply_after_failure_is_deterministic(self):
        decisions = [APPROVE, DECLINE]*5
        self.assertEqual(combine_proposals(self.goal, self.proposals, decisions),
                         combine_proposals(self.goal, self.proposals, decisions))
