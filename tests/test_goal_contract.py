"""Contract regression tests. No API key, network or paid calls required."""
import unittest
from rescue_goal_contract import normalize_assembly_decision as normalize, ASSEMBLY_PROPERTIES, schema_error_details


class GoalContractTests(unittest.TestCase):
    def test_question_is_presentation_not_goal(self):
        raw = {'type':'goal', 'game_id':'valorant', 'question':'예산은 얼마인가요?',
               'followup':{'need':'budget','message':'예산을 알려주세요.'}}
        result = normalize(raw)
        self.assertNotIn('question', result)
        self.assertEqual(result['game_id'], 'valorant')
        self.assertEqual(result['followup'],raw['followup'])
        self.assertIn('question',raw)

    def test_optional_nulls_do_not_erase_previous_goal(self):
        prior = {'game_id':'valorant','budget_krw':300000,'owned_inventory':{'gpu':'GPU02'}}
        raw = {'type':'goal','game_id':None,'budget_krw':None,'target_level':'', 'top_n':None,
               'owned_inventory':None,'purchase_conditions':{}, 'ownership_quotes':None}
        self.assertEqual(normalize(raw,prior), {'type':'goal'})

    def test_budget_normalized_without_guessing(self):
        for value in ('30만원','30 만 원','300,000원','300000',300000.0):
            self.assertEqual(normalize({'type':'goal','budget_krw':value})['budget_krw'],300000)
        for value in ('30~40만원','bad',True):
            self.assertEqual(normalize({'type':'goal','budget_krw':value})['budget_krw'],value)
        self.assertEqual(normalize({'type':'goal','unlimited_budget':'true','budget_krw':None}),
                         {'type':'goal','unlimited_budget':True,'budget_krw':None})

    def test_enum_aliases_are_not_new_facts(self):
        self.assertEqual(normalize({'type':'goal','game_id':'VALORANT','target_level':'풀옵'}),
                         {'type':'goal','game_id':'valorant','target_level':'high'})
        self.assertEqual(normalize({'type':'goal','game_id':'lostark'})['game_id'],'lostark')

    def test_variant_isolated(self):
        self.assertEqual(normalize({'type':'clarify','question':'어느 부품인가요?','game_id':'valorant'}),
                         {'type':'clarify','question':'어느 부품인가요?'})
        self.assertEqual(normalize({'type':'unsupported','game_id':'valorant','question':'?'}),{'type':'unsupported'})

    def test_evidence_and_explicit_removal_preserved(self):
        prior={'locked_options':{'gpu':'L-G03'},'owned_inventory':{'gpu':'GPU02'}}
        raw={'type':'goal','locked_options':{'gpu':None,'ram':None},'owned_inventory':{'gpu':None},
             'change_quotes':{'locked_options':'GPU 고정을 풀어줘','question':'junk'},
             'ownership_quotes':{'gpu':'GPU02를 팔았어'}}
        out=normalize(raw,prior)
        self.assertEqual(out['locked_options'],{'gpu':None})
        self.assertEqual(out['owned_inventory'],{'gpu':None})
        self.assertEqual(out['change_quotes'],{'locked_options':'GPU 고정을 풀어줘'})
        self.assertEqual(out['ownership_quotes'],raw['ownership_quotes'])

    def test_noop_partial_condition_does_not_trigger_change(self):
        prior={'purchase_conditions':{'gpu':['used'],'ram':['new']}}
        raw={'type':'goal','purchase_conditions':{'gpu':'used'},'change_quotes':{'purchase_conditions':'중고'}}
        self.assertEqual(normalize(raw,prior),{'type':'goal'})

    def test_unknown_substantive_fields_not_silently_accepted(self):
        raw={'type':'goal','owned_inventory':{'unknown_part':'CPU02'},'made_up_field':True}
        self.assertEqual(normalize(raw),raw)
        self.assertNotIn('unknown_part', ASSEMBLY_PROPERTIES['owned_inventory']['properties'])
        self.assertIn('cpu', ASSEMBLY_PROPERTIES['owned_inventory']['properties'])
        self.assertFalse(ASSEMBLY_PROPERTIES['owned_inventory']['additionalProperties'])

    def test_invalid_quote_not_invented(self):
        out=normalize({'type':'goal','budget_krw':400000,'change_quotes':{'budget_krw':None}})
        self.assertNotIn('change_quotes',out)
        self.assertEqual(out['budget_krw'],400000)

    def test_schema_diagnostics_no_raw_values_or_unknown_keys(self):
        details=schema_error_details({'type':'goal','question':'my-private-text','private-key-value':'secret'}, {'type'})
        self.assertEqual(details,{'missing_fields':[],'unexpected_known_fields':['question'],'unexpected_other_count':1})
        self.assertNotIn('private',str(details))


class RealHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from rescue_build import AssemblyMarket
            from rescue_agent import run_agent
        except ModuleNotFoundError as exc:
            raise unittest.SkipTest('Requires full project: '+str(exc))
        cls.market=AssemblyMarket(legacy_bundles=True)
        cls.run_agent=staticmethod(run_agent)

    def test_goal_with_question_and_nulls_no_retry(self):
        class Model:
            supports_dialogue=True
            def __call__(self, prompt,payload,timeout,phase):
                if phase!='goal':
                    raise AssertionError('Unexpected model call')
                return {'type':'goal','game_id':'valorant','budget_krw':None,'owned_inventory':{},
                        'question':'예산은 얼마인가요?',
                        'followup':{'need':'budget','message':'발로란트용이군요. 예산은 얼마인가요?'}}
        result=self.run_agent(self.market,Model(),'발로란트 컴퓨터 맞춰줘',ask_about_inventory=True)
        self.assertEqual(result['status'],'NEEDS_INFO')
        self.assertEqual(result['needs'],'budget')
        self.assertEqual(result['calls'],1)
        self.assertEqual(result['goal']['game_id'],'valorant')

    def test_unknown_field_repaired_with_code(self):
        class Model:
            supports_dialogue=True
            def __call__(self,prompt,payload,timeout,phase):
                if payload.get('goal_repair'):
                    assert payload['goal_repair']['code']=='INVALID_SCHEMA'
                    assert payload['goal_repair']['schema_details']['unexpected_other_count']==1
                    return {'type':'goal','game_id':'valorant', 'followup':{'need':'budget','message':'예산은 얼마인가요?'}}
                return {'type':'goal','game_id':'valorant','made_up_field':True}
        result=self.run_agent(self.market,Model(),'발로란트 컴퓨터 맞춰줘',ask_about_inventory=True)
        self.assertEqual(result['status'],'NEEDS_INFO')
        self.assertEqual(result['calls'],2)
        self.assertEqual(result['goal_validation_errors'][0]['code'],'INVALID_SCHEMA')

    def test_repeated_invalid_value_shows_code(self):
        class Model:
            supports_dialogue=True
            def __call__(self,*args):
                return {'type':'goal','game_id':'valorant','budget_krw':'bad'}
        result=self.run_agent(self.market,Model(),'발로란트 컴퓨터 맞춰줘')
        self.assertEqual(result['status'],'ERROR')
        self.assertIn('INVALID_NUMBER',result['message'])
        self.assertEqual(result['calls'],2)


if __name__=='__main__':
    unittest.main()
