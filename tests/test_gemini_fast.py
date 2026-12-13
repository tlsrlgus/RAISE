"""Offline contract tests for the Gemini-only latency changes."""
import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from rescue_context import compact_goal, compact_action, recent_history, private_text
from rescue_gemini import Gemini, schema_for, DEFAULT_MODEL
from rescue_agent import ProviderError


def event(text=None, finish=None, thought=False, usage=None):
    parts = [NS(text=text, thought=thought)] if text is not None else []
    return NS(candidates=[NS(content=NS(parts=parts), finish_reason=finish)], usage_metadata=usage)


def state():
    return dict(final_ready=False, available_tools=['search_documents', 'filter_hardware'],
                tool_schemas={'search_documents':{'query':'string','top_k':'int'},'filter_hardware':{'focus':['all']}},
                goal={'budget_krw':300000}, question='발로 30만원', observations=[])


class ContextTests(unittest.TestCase):
    def test_simple_goal_omits_catalog_but_keeps_history(self):
        p = dict(task='assembly', question='가진 부품 없이 발로란트 권장 사양 PC를 30만원으로 조립해줘',
                 part_catalog={'gpu':{'GPU02':'GTX 1060'}}, purchase_options={},
                 previous_goal={'game_id':'valorant'}, recent_turns=[{'user':'30만원'}])
        out = compact_goal(p)
        self.assertNotIn('part_catalog', out)
        self.assertEqual(out['previous_goal'], p['previous_goal'])
        self.assertEqual(out['recent_turns'], p['recent_turns'])
        self.assertIn('part_catalog', p)

    def test_goal_schema_stays_consistent(self):
        p=compact_goal(dict(task='assembly',question='발로 30만원',part_catalog={},purchase_options={},previous_goal=None,recent_turns=[]))
        fields=schema_for(p,'goal')['anyOf'][0]['properties']
        self.assertIn('budget_krw',fields)
        self.assertIn('owned_inventory',fields)
        self.assertIn('objective', fields['intent']['required'])
        p['previous_goal']={'game_id':'valorant'}
        self.assertEqual(fields,schema_for(p,'goal')['anyOf'][0]['properties'])

    def test_named_product_keeps_mapping(self):
        p = dict(task='assembly', question='GTX 1060 L-G01 고정', part_catalog={'gpu':{'GPU02':'GTX 1060'}},
                 purchase_options={'gpu':[{'name':'GTX 1060','id':'L-G01','product':'GPU02','price':50000,'condition':'used','platform':'중고나라'}]})
        out = compact_goal(p)
        self.assertIn('part_catalog', out)
        row = out['purchase_options']['gpu'][0]
        self.assertNotIn('name', row)
        self.assertEqual(row['product'], 'GPU02')
        self.assertEqual(row['price'], 50000)

    def test_history_sanitized_and_preserved(self):
        turns = [('발로 30만원', {'status':'NEEDS_INFO','message':'가진 부품이 있나요?'}),
                 ('내 이메일 test@example.com', {'status':'ERROR'}),
                 ('이걸로 해줘', {'status':'VERIFIED','rows':[{'plan':{'gpu':'L-G01'},'total':223000}]})]
        history = recent_history(turns, {'NEEDS_INFO':'확인','VERIFIED':'추천','ERROR':'오류'}, lambda x,*_:x)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]['assistant'], '가진 부품이 있나요?')
        self.assertEqual(history[-1]['best_options'], {'gpu':'L-G01'})
        self.assertIn('223000', history[-1]['assistant'])
        self.assertTrue(private_text('test@example.com'))

    def test_observation_preserves_evidence_errors_and_current_request(self):
        p=state();p['observations']=[{'ok':True,'tool':'search_documents','data':{'hits':[{'topic':'RAM','passage':'자료','evidence':[{'rule_id':'R1','value':8,'unit':'GB','source':'meta'}]}], 'missing_rule_ids':['R2']}},
                                   {'ok':False,'tool':'filter_hardware','error':'INVALID_FOCUS','data':None}]
        out=compact_action(p)
        self.assertEqual(out['question'], p['question'])
        self.assertEqual(out['observations'][0]['data']['hits'][0]['evidence'][0]['rule_id'], 'R1')
        self.assertEqual(out['observations'][0]['data']['missing_rule_ids'], ['R2'])
        self.assertEqual(out['observations'][1], p['observations'][1])

    def test_schema_allows_batch_only_for_multiple_tools(self):
        p=state();schema=schema_for(p,'action')
        self.assertIn('batch',schema['properties']['type']['enum'])
        self.assertEqual(schema['properties']['actions']['maxItems'],3)
        p['available_tools']=['search_documents'];schema=schema_for(p,'action')
        self.assertNotIn('batch',schema['properties']['type']['enum'])
        self.assertNotIn('focus',schema['properties']['arguments']['properties'])


class AdapterTests(unittest.TestCase):
    def setUp(self):
        clock = NS(now=10.0)

        def advance(seconds):
            clock.now += seconds

        self.advance = advance
        self.enterContext(patch('rescue_gemini.monotonic', side_effect=lambda: clock.now))
        self.wait = self.enterContext(patch('rescue_gemini.sleep', side_effect=advance))
        self.enterContext(patch('rescue_gemini._next_request_at', 0.0))

    def make_model(self, streams, **options):
        calls=[]
        def stream(**kwargs):
            calls.append(kwargs)
            return iter(streams.pop(0))
        fake=NS(models=NS(generate_content_stream=stream), close=lambda:None)
        with patch('rescue_gemini.genai.Client', return_value=fake):
            model=Gemini('test-key', **options)
        return model,calls

    def test_batch_and_stream_timing(self):
        answer={'type':'batch','actions':[{'type':'tool','tool':'search_documents','arguments':{'query':'RAM','top_k':5},'reason':'근거'}, {'type':'tool','tool':'filter_hardware','arguments':{'focus':'all'},'reason':'후보'}]}
        model,calls=self.make_model([[event('private',thought=True), event(json.dumps(answer),finish='STOP',usage=NS(prompt_token_count=200,candidates_token_count=80,thoughts_token_count=10))]])
        self.assertEqual(model('planner',state(),10,'action'),answer)
        self.assertEqual(calls[0]['model'],DEFAULT_MODEL)
        self.assertEqual(model.metrics[0]['thinking_level'],'high')
        self.assertIsNotNone(model.metrics[0]['first_text_seconds'])
        self.assertEqual(model.metrics[0]['reasoning'],10)
        self.assertNotIn('private',str(model.metrics))

    def test_bad_json_retry_uses_low(self):
        model,calls=self.make_model([[event('{',finish='STOP')],[event('{"type":"clarify","question":"예산?"}',finish='STOP')]], thinking_level='minimal')
        with self.assertRaises(ProviderError) as exc:
            model('goal',{'question':'발로'},10,'goal')
        self.assertTrue(exc.exception.retryable)
        answer=model('goal',{'question':'발로'},10,'goal')
        self.assertEqual(answer['type'],'clarify')
        self.assertEqual(model.metrics[-1]['thinking_level'],'low')
        self.assertEqual(calls[-1]['config'].max_output_tokens,4096)
        self.wait.assert_called_once_with(1.0)
        self.assertEqual(calls[-1]['config'].http_options.timeout, 9000)

    def test_pacing_persists_across_clients_and_counts_elapsed_time(self):
        reply = event('{"type":"dialogue","message":"확인했어요."}', finish='STOP')
        first, _ = self.make_model([[reply]])
        second, calls = self.make_model([[reply], [reply]])
        first('dialogue', {}, 5, 'dialogue')
        self.wait.assert_not_called()
        self.advance(0.25)
        second('dialogue', {}, 5, 'dialogue')
        self.wait.assert_called_once_with(0.75)
        self.assertEqual(calls[-1]['config'].http_options.timeout, 4250)
        self.advance(2)
        second('dialogue', {}, 5, 'dialogue')
        self.wait.assert_called_once_with(0.75)

    def test_pacing_respects_timeout_before_sending_request(self):
        reply = event('{"type":"dialogue","message":"확인했어요."}', finish='STOP')
        model, calls = self.make_model([[reply]])
        model('dialogue', {}, 5, 'dialogue')
        with self.assertRaises(ProviderError):
            model('dialogue', {}, 0.5, 'dialogue')
        self.assertEqual(len(calls), 1)
        self.wait.assert_not_called()

    def test_incomplete_not_success(self):
        model,_=self.make_model([[event('{"type":"final"}',finish='MAX_TOKENS')]])
        with self.assertRaises(ProviderError):
            model('goal',{'question':'발로'},10,'goal')


if __name__=='__main__':
    unittest.main()
