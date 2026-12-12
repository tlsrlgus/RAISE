"""Offline dialogue and model-produced goal repair tests (no live API)."""
import unittest
from rescue_dialogue import accepted_proposal, context_for, response_text, checked_ui


class DialogueTests(unittest.TestCase):
    def test_proposal_must_match_validated_need(self):
        proposal = {'need':'budget', 'message':'예산은 얼마까지 생각하세요?'}
        self.assertIsNone(accepted_proposal(proposal, 'inventory'))
        self.assertEqual(accepted_proposal(proposal, 'budget'), proposal['message'])

    def test_unsafe_or_invalid_proposal(self):
        for text in ('https://example.com', '비밀키 sk-test-secret', '{"bad":true}', ' '):
            self.assertIsNone(response_text({'type':'dialogue','message':text}, 'budget'))

    def test_model_ui_is_optional_and_bound_to_current_need(self):
        proposal = {"kind": "budget", "need": "budget", "amounts": [170000, 830000]}
        self.assertEqual(checked_ui(proposal, "budget")["amounts"], [170000, 830000])
        self.assertIsNone(checked_ui(proposal, "inventory"))
        self.assertIsNone(checked_ui(proposal, "budget", {"budget_krw": 300000}))
        self.assertIsNone(checked_ui(dict(proposal, amounts=[True]), "budget"))
        self.assertIsNone(checked_ui(dict(proposal, amounts=[-1]), "budget"))
        self.assertIsNone(checked_ui(dict(proposal, allow_unlimited="true"), "budget"))
        self.assertFalse(checked_ui(proposal, "budget")["allow_unlimited"])
        self.assertEqual(checked_ui({"kind":"budget", "need":"budget"}, "budget")["amounts"], [])
        self.assertIsNone(checked_ui(dict(proposal, patch={"mode":"optimize"}), "budget"))
        self.assertEqual(response_text({"type":"dialogue", "message":"예산이 얼마인가요?", "ui":proposal}), "예산이 얼마인가요?")

    def test_generic_choices_cannot_authorize_privileged_actions(self):
        proposal = {"kind":"choices", "need":"inventory", "choices":["보유 부품 없이 맞출래요", "부품을 확인하고 알려드릴게요"]}
        self.assertEqual(checked_ui(proposal, "inventory"), proposal)
        self.assertIsNone(checked_ui(dict(proposal, choices=["네","아니요"]), "inventory"))
        self.assertIsNone(checked_ui(dict(proposal, need="confirm_parts"), "confirm_parts"))
        self.assertIsNone(checked_ui(dict(proposal, choices=["https://example.com", "다른 답변"]), "inventory"))
        self.assertEqual(checked_ui({"kind":"game_catalog", "need":"game"}, "game"), {"kind":"game_catalog", "need":"game"})

    def test_context_does_not_forget_known_parts(self):
        goal = {'mode':'optimize','game_id':'valorant','budget_krw':300000,
                'owned_inventory':{'gpu':'GPU02'},'reported_inventory':{'gpu':'GTX 1060'}}
        data = context_for('CPU도 바꿔야 해?', [{'user':'GTX 1060 보유'}], goal, 'NEEDS_INFO', {}, 'remaining_inventory')
        self.assertEqual(data['known_parts']['gpu'], 'GTX 1060')
        self.assertNotIn('gpu', data['missing_parts'])
        self.assertEqual(data['goal']['budget_krw'], 300000)
        self.assertEqual(data['recent_turns'][0]['user'], 'GTX 1060 보유')

    def test_result_keeps_verified_facts(self):
        data = context_for('견적 알려줘', [], {}, 'NEEDS_INFO',
                           {'rows':[{'total':223000,'status':'UNKNOWN','checks':{'GPU':'UNKNOWN'}}]})
        self.assertEqual(data['result']['best']['total'],223000)
        self.assertEqual(data['result']['best']['checks']['GPU'],'UNKNOWN')


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from rescue_build import AssemblyMarket
            from rescue_agent import run_agent
        except ModuleNotFoundError as exc:
            raise unittest.SkipTest('Requires the complete RAISE project: '+str(exc))
        cls.market = AssemblyMarket()
        cls.run_agent = staticmethod(run_agent)

    def test_bad_model_json_is_repaired_not_blamed_on_user(self):
        seen = []
        class Model:
            supports_dialogue = True
            def __call__(self, prompt, payload, timeout, phase):
                seen.append((phase,payload))
                if phase == 'dialogue':
                    return {'type':'dialogue','message':'예산은 얼마까지 생각하고 계세요?'}
                if payload.get('goal_repair'):
                    return {'type':'goal','game_id':'valorant',
                            'followup':{'need':'budget','message':'발로란트용이군요. 예산은 얼마인가요?'}}
                return {'type':'goal','game_id':'valorant','budget_krw':'bad'}
        result = self.run_agent(self.market, Model(), '발로란트용 컴퓨터 맞춰줘')
        self.assertEqual(result['status'],'NEEDS_INFO')
        self.assertEqual(result['needs'],'budget')
        self.assertEqual(result['calls'],2)
        self.assertEqual(seen[1][1]['goal_repair']['code'],'INVALID_NUMBER')
        self.assertIn('예산',result['message'])
        self.assertEqual(result['goal']['game_id'],'valorant')

    def test_ui_proposal_is_not_an_extra_model_call_or_a_goal_patch(self):
        class Model:
            supports_dialogue = True
            decision_protocol = True
            adaptive_dialogue = True

            def __call__(self, prompt, payload, timeout, phase):
                if phase == "goal":
                    return {"type":"goal", "game_id":"valorant",
                            "intent":{"action":"continue", "quote":"발로란트용 컴퓨터 맞춰줘", "inventory":"none"},
                            "ui":{"kind":"budget", "need":"budget", "amounts":[170000, 830000]}}
                if phase == "dialogue":
                    return {"type":"dialogue", "message":"예산은 얼마까지 생각하고 계세요?"}
                raise AssertionError("No tools before a budget is provided")
        result = self.run_agent(self.market, Model(), "발로란트용 컴퓨터 맞춰줘")
        self.assertEqual(result["needs"], "budget")
        self.assertEqual(result["ui"]["amounts"], [170000, 830000])
        self.assertIsNone(result["goal"]["budget_krw"])
        self.assertNotIn("ui", result["goal"])
        self.assertLessEqual(result["calls"], 2)

    def test_repair_is_bounded(self):
        class Model:
            supports_dialogue=True
            def __call__(self,*args):
                return {'type':'goal','game_id':'valorant','budget_krw':'bad'}
        result=self.run_agent(self.market, Model(),'발로란트 컴퓨터 맞춰줘')
        self.assertEqual(result['status'],'ERROR')
        self.assertEqual(result['calls'],2)
        self.assertIn('Gemini',result['message'])

    def test_question_generated_in_same_goal_call(self):
        class Model:
            supports_dialogue=True
            def __call__(self,prompt,payload,timeout,phase):
                if phase != 'goal':
                    raise AssertionError('unnecessary extra call')
                return {'type':'goal','game_id':'valorant','budget_krw':300000,
                        'followup':{'need':'inventory','message':'30만원 예산이군요. 이미 가지고 있는 부품이 있나요?'}}
        result=self.run_agent(self.market, Model(),'발로란트 30만원',ask_about_inventory=True)
        self.assertEqual(result['status'],'NEEDS_INFO')
        self.assertEqual(result['calls'],1)
        self.assertIn('30만원',result['message'])


if __name__=='__main__':
    unittest.main()
