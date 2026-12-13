"""Offline regressions for semantic intake recovery, not keyword classification."""
import unittest
from copy import deepcopy

from rescue_activity import Activity
from rescue_agent import RequestError, run_agent
from rescue_build import AssemblyMarket
from rescue_decisions import apply_intent


class Model:
    supports_dialogue = decision_protocol = True

    def __init__(self, decision):
        self.decision = decision

    def __call__(self, prompt, state, timeout, phase):
        if phase == 'goal':
            return deepcopy(self.decision)
        if phase == 'dialogue':
            return {'type': 'dialogue', 'message': '확인된 조건을 기준으로 안내합니다.'}
        if state['final_ready']:
            return {'type': 'final', 'reference': state['result_reference'], 'message': '비용을 비교했어요.'}
        for tool in state['available_tools']:
            if tool == 'filter_hardware' and any(o['ok'] and o['tool'] == tool for o in state['observations']):
                continue
            args = {'search_documents': {'query': ' '.join(state['missing_topics']), 'top_k': 5},
                    'filter_hardware': {'focus': 'all'}, 'optimize_upgrade': {},
                    'draw_comparison': {'top_n': min(state['goal']['top_n'], state['candidate_count'])},
                    'check_compatibility': {'target': 1}}
            return {'type': 'tool', 'tool': tool, 'arguments': args[tool], 'reason': '검증'}
        raise AssertionError(state['available_tools'])


class IntakeRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.market = AssemblyMarket()

    def run_turn(self, text, previous=None, *, intent=None, session=None, **fields):
        decision = {'type': 'goal', 'intent': {'action': 'continue', 'quote': text, **(intent or {})}, **fields}
        return run_agent(self.market, Model(decision), text, previous_goal=previous,
                         ask_about_inventory=True, session=session)

    def test_multi_turn_optional_unknown_can_be_purchased(self):
        first = self.run_turn('배틀그라운드용 컴퓨터를 사고 싶어요', game_id='pubg')
        self.assertEqual(first['needs'], 'budget')
        second = self.run_turn('200만원', first['goal'], budget_krw=2000000)
        self.assertEqual(second['needs'], 'inventory')
        text = '아수스의 gtx 1060 3gb를 가지고 있어'
        third = self.run_turn(text, second['goal'], owned_inventory={'gpu': 'ASUS GTX 1060 3GB DUAL'},
                              ownership_quotes={'gpu': text}, intent={'facts': {'gpu': 'owned'}})
        self.assertEqual(third['goal']['owned_inventory'], {'gpu': 'unknown'})
        self.assertEqual(third['goal']['reported_inventory']['gpu'].casefold(), 'gtx 1060 3gb')
        self.assertEqual(third['needs'], 'part_model')
        fourth = self.run_turn('다른 부품은 없습니다', third['goal'],
                               intent={'inventory': 'include_missing', 'action': 'ask', 'need': 'constraint',
                                       'question': '선호하는 브랜드가 있나요?'}, session={'need': 'part_model'})
        self.assertEqual(fourth['goal']['owned_inventory'], {'gpu': 'unknown'})
        self.assertEqual(fourth['goal']['budget_krw'], 2000000)
        self.assertEqual(fourth['goal']['game_id'], 'pubg')
        self.assertTrue(fourth.get('rows'), fourth.get('message'))
        self.assertEqual(fourth['rows'][0]['status'], 'PASS')
        self.assertNotIn('OWN-GPU', fourth['rows'][0]['plan'].values())
        self.assertTrue(fourth.get('verified_note'))
        self.assertIn('optimize_upgrade', [log['tool'] for log in fourth['logs']])
        self.assertFalse(fourth.get('goal_validation_errors'))
        required = self.run_turn('그래픽카드는 반드시 재사용해 주세요', fourth['goal'],
                                 intent={'reuse': {'gpu': 'required'}})
        self.assertEqual(required['needs'], 'part_model')
        self.assertFalse(required.get('rows'))

    def test_ungrounded_model_does_not_become_owned(self):
        q = '부품 이름은 아직 모르겠어요'
        prior = {'mode':'optimize','owned_inventory':{},'budget_krw':500000}
        raw = {'type':'goal','owned_inventory':{'gpu':'GPU02'},'ownership_quotes':{'gpu':q}}
        patch, state, response = apply_intent({'action':'continue','quote':q,'facts':{'gpu':'owned'}},
                raw, prior, q, self.market, {}, RequestError, '')
        self.assertFalse(patch.get('owned_inventory'))
        self.assertEqual(state['budget_krw'], 500000)
        self.assertEqual(response['unresolved'], ['gpu'])

    def test_unrelated_include_missing_does_not_grant_permission(self):
        q = '컴퓨터 견적을 알려주세요'
        patch, state, response = apply_intent({'action':'continue','quote':q,'inventory':'include_missing'},
                {'type':'goal'}, {}, q, self.market, {}, RequestError, '')
        self.assertFalse(state.get('inventory_confirmed'))
        self.assertFalse(state.get('allow_missing_purchases'))

    def test_stale_repeated_ownership_does_not_erase_prior(self):
        q = '성능을 우선해 주세요'
        prior = {'owned_inventory':{'gpu':'unknown'},'reported_inventory':{'gpu':'GTX 1060 3GB'}}
        patch,state,response = apply_intent({'action':'continue','quote':q,'facts':{'gpu':'owned'},'objective':'performance'},
                {'type':'goal','owned_inventory':{'gpu':'unknown'},'ownership_quotes':{'gpu':'이전 발언'}},
                prior,q,self.market,{},RequestError,'')
        self.assertIsNone(response)
        self.assertEqual(state['owned_inventory'],prior['owned_inventory'])
        self.assertEqual(state['reported_inventory'],prior['reported_inventory'])
        self.assertTrue(state['pending_performance'])

    def test_activity_specific_reason(self):
        activity=Activity(lambda _: None)
        activity('rejected', tool='goal', code='INVALID_INVENTORY')
        self.assertIn('추가 구매',activity.steps[-1]['detail'])


if __name__ == '__main__':
    unittest.main()
