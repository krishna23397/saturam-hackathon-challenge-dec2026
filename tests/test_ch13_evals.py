"""CH13: the eval suite, its scorecard and CI gate (code-graded part; no model), and spans."""

import json
import tempfile
import unittest
from pathlib import Path

from desk import evals, telemetry


class Evals(unittest.TestCase):
    def test_fifty_tasks_with_refuse_and_escalate_cases(self):
        self.assertGreaterEqual(len(evals.TASKS), 50)
        self.assertIn("refuse-or-escalate", {t["tag"] for t in evals.TASKS})

    def test_suite_passes_and_scorecard_reports_variance(self):
        card = evals.scorecard(evals.run_suite(trials=1))
        self.assertEqual(card["pass_rate"], 1.0, card["failed"])
        self.assertEqual(card["pass_every_time"], card["tasks"])

    def test_spans_nest_and_are_redacted(self):
        old, telemetry.FILE = telemetry.FILE, Path(tempfile.mkdtemp()) / "spans.jsonl"
        self.addCleanup(setattr, telemetry, "FILE", old)
        with telemetry.span("outer"):
            with telemetry.model_span("classify-v1", "m") as attrs:
                attrs["note"] = "mail priya@apex.example"
        inner, outer = [json.loads(x) for x in telemetry.FILE.read_text().splitlines()]
        self.assertEqual(inner["parent_id"], outer["span_id"])
        self.assertEqual(inner["attributes"]["gen_ai.request.model"], "m")
        self.assertNotIn("priya@apex.example", telemetry.FILE.read_text())


if __name__ == "__main__":
    unittest.main()
