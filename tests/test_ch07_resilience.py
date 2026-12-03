import json
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from desk import agent_loop as loop, agent_tools, tool_gateway
from desk.agent_budget import AgentBudget


class Call:
    type = 'function_call'
    def __init__(self, name, args, call_id):
        self.name, self.arguments, self.call_id = name, json.dumps(args), call_id
    def model_dump(self, **kwargs):
        return dict(type=self.type, name=self.name, arguments=self.arguments, call_id=self.call_id)


def response(*calls):
    return SimpleNamespace(status='completed', usage=SimpleNamespace(input_tokens=100, output_tokens=20), output=list(calls), output_text='' if calls else 'Done')


class TestResilience(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for target, value in [( 'desk.agent_tools.OUTBOX', self.root/'outbox'), ('desk.tool_gateway.AUDIT_FILE', self.root/'audit.jsonl'), ('desk.agent_loop.record_metrics', lambda m: None), ('desk.agent_loop.calculate_cost', lambda *a: None)]:
            p=patch(target,value); p.start(); self.addCleanup(p.stop)
        self.args=dict(to='Synthetic customer',subject='Test',body='Test draft')
    def run_fake(self, responses, budget=None):
        from unittest.mock import Mock
        create=Mock(side_effect=responses)
        client=SimpleNamespace(responses=SimpleNamespace(create=create))
        result=loop.run_agent('Synthetic test',budget=budget or AgentBudget(max_tokens=120000),client=client,model='fake',trace_root=self.root/'runs')
        return result,create
    def drafts(self):
        return list((self.root/'outbox').glob('*.json'))
    def test_duplicate_draft(self):
        r,_=self.run_fake([response(Call('draft_email',self.args,'a'),Call('draft_email',self.args,'b')),response()])
        self.assertEqual(r['stop_reason'],'MODEL_FINISHED')
        self.assertEqual(len(self.drafts()),1)
        self.assertTrue(r['completed'][1]['data']['duplicate'])
    def test_prewrite_failure(self):
        original=Path.open
        def fail(path,*a,**kw):
            if path.name=='trace.jsonl' and path.exists() and 'tool_request' in path.read_text():
                if a and a[0]=='a': raise OSError('simulated trace failure')
            return original(path,*a,**kw)
        # Avoid recursive read_text in the patched open method.
        def fail(path,*a,**kw):
            if path.name=='trace.jsonl' and a and a[0]=='a' and path.exists():
                with original(path,'r',encoding='utf-8') as f:
                    if 'tool_request' in f.read(): raise OSError('simulated trace failure')
            return original(path,*a,**kw)
        with patch.object(Path,'open',fail):
            r,_=self.run_fake([response(Call('draft_email',self.args,'a'))])
        self.assertEqual(len(self.drafts()),0)
        self.assertEqual(r['stop_reason'],'EXECUTION_ERROR')
    def test_postwrite_failure(self):
        blocked=self.root/'blocked'; blocked.mkdir()
        with patch.object(tool_gateway,'AUDIT_FILE',blocked):
            r,_=self.run_fake([response(Call('draft_email',self.args,'a'))])
        self.assertEqual(r['stop_reason'],'AUDIT_UNAVAILABLE')
        self.assertEqual(len(self.drafts()),1)
        self.assertIn('Reconcile the outbox',r['answer'])
    def test_duplicate_provider_ids(self):
        r,_=self.run_fake([response(Call('draft_email',self.args,'a'),Call('draft_email',self.args,'a'))])
        self.assertEqual(r['stop_reason'],'DUPLICATE_CALL_ID')
        self.assertEqual(len(self.drafts()),0)
    def test_partial_business_evidence(self):
        r,create=self.run_fake([response(Call('get_order',{'order_id':'MS-10001'},'a'))],AgentBudget(max_steps=1,max_tokens=120000))
        self.assertEqual(r['stop_reason'],'STEP_BUDGET')
        self.assertEqual(create.call_count,1)
        self.assertIn('MS-10001',r['answer'])
        self.assertIn('9 units of MS-VLV-0035',r['answer'])
        self.assertNotIn('443',r['answer'])
    def test_delay_boundary(self):
        db=self.root/'boundary.db'
        with sqlite3.connect(db) as conn:
            conn.execute('CREATE TABLE orders(id TEXT, customer TEXT, status TEXT, expected_date TEXT)')
            conn.executemany('INSERT INTO orders VALUES (?,?,?,?)',[(str(n),'Test','delayed',(date.today()-timedelta(days=n)).isoformat()) for n in (5,6,7)])
        with patch.object(agent_tools,'connect_readonly',lambda: sqlite3.connect(db)):
            # Match the production connection row factory.
            def connect():
                c=sqlite3.connect(db); c.row_factory=sqlite3.Row; return c
            with patch.object(agent_tools,'connect_readonly',connect):
                result=agent_tools.find_delayed_orders('Test',5)
        self.assertEqual([x['delay_days'] for x in result['orders']],[6,7])
    def test_repeat_default(self):
        b=AgentBudget()
        self.assertIsNone(b.before_tool('x','{}'))
        self.assertIsNone(b.before_tool('x','{}'))
        self.assertEqual(b.before_tool('x','{}'),'REPEATED_CALL')
        self.assertEqual(b.summary()['max_identical_calls'],2)
