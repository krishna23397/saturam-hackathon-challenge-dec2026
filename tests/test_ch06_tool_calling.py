import json
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch, Mock
from desk.tool_calling import ask_tools


def call(name, args, cid):
    item = Mock()
    item.type = "function_call"
    item.name, item.arguments, item.call_id = name, json.dumps(args), cid
    item.model_dump.return_value = dict(type="function_call", name=name, arguments=item.arguments, call_id=cid)
    return item


def response(items=(), text="", status="completed"):
    return NS(output=list(items), output_text=text, status=status, usage=NS(input_tokens=100, output_tokens=20))


class TestNativeCalling(unittest.TestCase):
    def run_case(self, responses, tool_result=None):
        client = Mock()
        client.responses.create.side_effect = responses
        with patch.dict("os.environ", {"AZURE_OPENAI_MODEL":"test"}), patch("desk.tool_calling.load_dotenv"), patch("desk.tool_calling.build_client", return_value=client), patch("desk.tool_calling.record_metrics") as ledger, patch("desk.tool_calling.calculate_cost", return_value=None), patch("desk.tool_calling.execute_tool", return_value=tool_result or {"success":True,"data":{"status":"cancelled"},"error":None}) as gateway:
            result = ask_tools("Test order and stock")
        return result, client, gateway, ledger

    def test_two_calls_one_round(self):
        r,c,g,l = self.run_case([response([call("get_order", {"order_id":"MS-10422"}, "a"), call("check_stock", {"sku":"MS-PMP-0001"}, "b")]), response(text="Answer")])
        self.assertEqual(r["status"], "answered")
        self.assertEqual(g.call_count, 2)
        self.assertEqual(c.responses.create.call_count, 2)
        self.assertEqual(l.call_count, 2)
        self.assertEqual(r["known_tokens"], 240)
        params = c.responses.create.call_args.kwargs
        self.assertEqual(params["tool_choice"], "none")
        self.assertFalse(params["store"])
        self.assertEqual([i["call_id"] for i in params["input"] if i.get("type")=="function_call_output"], ["a","b"])

    def test_no_tool(self):
        r,c,g,l = self.run_case([response(text="Clarify")])
        self.assertEqual(r["status"], "no_tool_selected")
        g.assert_not_called()

    def test_unknown_order(self):
        r,c,g,l = self.run_case([response([call("get_order", {"order_id":"MS-99999"}, "a")]), response(text="Not found")], {"success":False,"data":None,"error":{"code":"ORDER_NOT_FOUND"}})
        self.assertEqual(r["status"], "answered_with_tool_errors")

    def test_audit_failure(self):
        r,c,g,l = self.run_case([response([call("get_order", {}, "a")])], {"success":False,"data":None,"error":{"code":"AUDIT_UNAVAILABLE"}})
        self.assertEqual(r["status"], "audit_failed")
        self.assertEqual(c.responses.create.call_count, 1)

    def test_batch_limit(self):
        r,c,g,l = self.run_case([response([call("calculate", {}, str(i)) for i in range(9)])])
        self.assertEqual(r["status"], "tool_batch_rejected")
        g.assert_not_called()

    def test_incomplete_selection(self):
        r,c,g,l = self.run_case([response(status="incomplete")])
        self.assertEqual(r["status"], "failed")
        g.assert_not_called()

    def test_no_second_round(self):
        r,c,g,l = self.run_case([response([call("calculate", {}, "a")]), response([call("calculate", {}, "b")], text="More")])
        self.assertEqual(r["status"], "round_limit")
        self.assertEqual(g.call_count, 1)
