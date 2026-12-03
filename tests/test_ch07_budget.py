import unittest
from desk.agent_budget import AgentBudget

class TestBudget(unittest.TestCase):
    def test_steps(self):
        b=AgentBudget(max_steps=1)
        self.assertIsNone(b.before_model(100))
        self.assertEqual(b.before_model(100),'STEP_BUDGET')
    def test_tokens(self):
        self.assertEqual(AgentBudget(max_tokens=10).before_model(11),'TOKEN_BUDGET')
    def test_cost(self):
        b=AgentBudget(max_cost_usd=.01)
        self.assertEqual(b.before_model(10),'COST_UNKNOWN')
        self.assertEqual(b.before_model(10,.02),'COST_BUDGET')
    def test_repeat(self):
        b=AgentBudget(max_identical_calls=1)
        self.assertIsNone(b.before_tool('x','{"a":1,"b":2}'))
        self.assertEqual(b.before_tool('x','{"b":2,"a":1}'),'REPEATED_CALL')
    def test_time(self):
        b=AgentBudget(max_seconds=1)
        b.started-=2
        self.assertEqual(b.stop_reason(),'TIME_BUDGET')
    def test_unknown_usage(self):
        b=AgentBudget(); b.record_usage(None,None)
        self.assertEqual(b.stop_reason(),'USAGE_UNKNOWN')
    def test_tool_limit(self):
        b=AgentBudget(max_tool_calls=1)
        self.assertIsNone(b.before_tool('x','{}'))
        self.assertEqual(b.before_tool('y','{}'),'TOOL_BUDGET')
