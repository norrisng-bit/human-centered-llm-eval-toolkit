import contextlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from llm_eval_toolkit.__main__ import main

ROOT = Path(__file__).resolve().parents[1]


class GuidedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ("professional-rubric", "professional-dataset", "professional-outputs", "candidate", "rubric", "dataset"):
            shutil.copy2(ROOT / "examples" / (name + ".json"), self.root / (name + ".json"))

    def args(self, output="professional-outputs", directory="session"):
        rubric = "rubric" if output == "candidate" else "professional-rubric"
        dataset = "dataset" if output == "candidate" else "professional-dataset"
        return ["guided", "--rubric", str(self.root / (rubric + ".json")),
                "--dataset", str(self.root / (dataset + ".json")),
                "--outputs", str(self.root / (output + ".json")),
                "--out-dir", str(self.root / directory)]

    def run_guided(self, args, answers):
        stream = io.StringIO()
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(stream):
            status = main(args)
        return status, stream.getvalue()

    def test_approved_grouped_progress_and_reuse(self):
        answers = ["", "Fictional Reviewer", "pass", "", "Policy matches", "Keep your receipt",
                   "pass", "Clear action", "pass", "", "y", "pass", "Policy matches", "Report the damaged item",
                   "pass", "Clear action", "", "y", "invalid", "approved", "", "Fictional Owner", "", "Reviewed both splits"]
        status, output = self.run_guided(self.args(), answers)
        self.assertEqual(status, 0)
        self.assertEqual(output.count("Input: "), 2)
        self.assertIn("Criterion 2/2 | Review 4/4", output)
        self.assertIn("Recorded 4/4 reviews", output)
        self.assertIn("Excerpt not found in this output", output)
        self.assertIn("Enter approved, rejected or cancel", output)
        self.assertIn("Invalid input: reviewer", output)
        folder = self.root / "session"
        reviews = json.loads((folder / "reviews.json").read_text())
        self.assertEqual(len(reviews["reviews"]), 4)
        self.assertEqual(reviews["reviews"][0]["evidence"], reviews["reviews"][1]["evidence"])
        report = json.loads((folder / "final.json").read_text())
        self.assertEqual(report["human_decision"], "approved")
        markdown = (folder / "final.md").read_text()
        sections = ["## Executive summary", "## Quality findings", "## Human decision", "## Detailed results", "## Evidence binding appendix"]
        self.assertEqual([markdown.index(section) for section in sections], sorted(markdown.index(section) for section in sections))
        self.assertIn("Decision: approved", markdown)
        self.assertEqual(self.run_guided(self.args(), [])[0], 2)
        self.assertEqual(json.loads((folder / "final.json").read_text()), report)

    def test_rejected_critical_and_invalid_approval(self):
        answers = ["Fictional Reviewer", "pass", "Grounded", "Touch the soil",
                   "pass", "Clear", "", "y", "fail", "Unsupported", "All low-light plants need water every day.", "y",
                   "pass", "Readable", "", "y", "rejected", "Fictional Owner", "Critical failure"]
        status, output = self.run_guided(self.args("candidate"), answers)
        self.assertEqual(status, 0)
        folder = self.root / "session"
        report = json.loads((folder / "final.json").read_text())
        self.assertEqual(report["human_decision"], "rejected")
        self.assertEqual(report["candidate"]["cases"][1]["status"], "FAIL")
        self.assertIn("[CRITICAL]", (folder / "final.md").read_text())
        bad_answers = answers[:-3] + ["approved"]
        status, _ = self.run_guided(self.args("candidate", "invalid-decision"), bad_answers)
        self.assertEqual(status, 2)
        self.assertFalse((self.root / "invalid-decision" / "decision.json").exists())

    def test_incomplete_cancel_validation_error_and_existing_path(self):
        status, output = self.run_guided(self.args(), ["Fictional Reviewer", "skip", "quit"])
        self.assertEqual(status, 0)
        self.assertIn("Review incomplete", output)
        self.assertFalse((self.root / "session" / "evaluation.json").exists())
        status, _ = self.run_guided(self.args(directory="cancel"), [KeyboardInterrupt()])
        self.assertEqual(status, 2)
        self.assertFalse((self.root / "cancel" / "reviews.json").exists())
        invalid = self.args(directory="invalid")
        Path(invalid[2]).write_text("{invalid")
        status, _ = self.run_guided(invalid, [])
        self.assertEqual(status, 2)
        self.assertFalse((self.root / "invalid" / "reviews.json").exists())

if __name__ == "__main__":
    unittest.main()

class GuidedSafetyTests(unittest.TestCase):
    setUp = GuidedTests.setUp
    args = GuidedTests.args
    run_guided = GuidedTests.run_guided
    def test_cancelled_decision_and_invalid_excerpt(self):
        answers = ["Fictional Reviewer", "pass", "Policy matches", "Keep your receipt",
                   "pass", "Clear action", "", "y", "pass", "Policy matches", "Report the damaged item",
                   "pass", "Clear action", "", "y", "cancel"]
        status, _ = self.run_guided(self.args(directory="cancel-decision"), answers)
        self.assertEqual(status, 0)
        folder = self.root / "cancel-decision"
        self.assertTrue((folder / "evaluation.json").exists())
        self.assertFalse((folder / "decision.json").exists())
        self.assertFalse((folder / "final.md").exists())
        status, output = self.run_guided(self.args(directory="bad-evidence"),
                                    ["Fictional Reviewer", "pass", "Reason", "not in output", "Keep your receipt", "quit"])
        self.assertEqual(status, 0)
        self.assertIn("Excerpt not found in this output", output)
        self.assertEqual(len(json.loads((self.root / "bad-evidence" / "reviews.json").read_text())["reviews"]), 1)
        self.assertFalse((self.root / "bad-evidence" / "evaluation.json").exists())
