import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from llm_eval_toolkit.__main__ import main, verify_decision
from llm_eval_toolkit.core import InputError

ROOT = Path(__file__).resolve().parents[1]

class ReleaseCandidateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for source in (ROOT / "examples").glob("*.json"):
            shutil.copy2(source, self.root / source.name)

    def path(self, name):
        return str(self.root / name)

    def cli(self, *args, answers=None):
        if answers is None:
            return main(list(args))
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", side_effect=answers):
            return main(list(args))

    def evaluate(self, reviews="reviews-baseline.json", outputs="baseline.json"):
        self.assertEqual(self.cli("evaluate", "--rubric", self.path("rubric.json"),
                                  "--dataset", self.path("dataset.json"), "--outputs", self.path(outputs),
                                  "--reviews", self.path(reviews), "--out", self.path("evaluation.json")), 0)

    def test_review_builds_bound_json_and_preserves_existing(self):
        output = self.path("fresh-reviews.json")
        self.assertEqual(self.cli("review", "--rubric", self.path("rubric.json"),
                                  "--dataset", self.path("dataset.json"), "--outputs", self.path("baseline.json"),
                                  "--out", output, answers=["Tester", "pass", "Checked", "Check the soil", "quit"]), 0)
        records = json.loads(Path(output).read_text())["reviews"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["evidence"], "Check the soil")
        self.assertEqual(self.cli("validate", "--rubric", self.path("rubric.json"),
                                  "--dataset", self.path("dataset.json"), "--outputs", self.path("baseline.json"),
                                  "--reviews", output), 0)
        before = Path(output).read_bytes()
        self.assertEqual(self.cli("review", "--rubric", self.path("rubric.json"),
                                  "--dataset", self.path("dataset.json"), "--outputs", self.path("baseline.json"),
                                  "--out", output), 2)
        self.assertEqual(Path(output).read_bytes(), before)

    def test_approved_rejected_and_stale(self):
        self.evaluate()
        decision = self.path("decision.json")
        self.assertEqual(self.cli("decide", "--evaluation", self.path("evaluation.json"), "--out", decision,
                                  answers=["approved", "Owner", "Reviewed both splits"]), 0)
        report = self.path("report.json")
        markdown = self.path("report.md")
        self.assertEqual(self.cli("report", "--evaluation", self.path("evaluation.json"), "--decision", decision,
                                  "--json", report, "--markdown", markdown), 0)
        self.assertEqual(json.loads(Path(report).read_text())["human_decision"], "approved")
        self.assertIn("Decision: approved", Path(markdown).read_text())
        changed = json.loads(Path(self.path("baseline.json")).read_text())
        changed["outputs"][0]["output_text"] = "Changed"
        Path(self.path("baseline.json")).write_text(json.dumps(changed))
        self.assertEqual(self.cli("report", "--evaluation", self.path("evaluation.json"), "--decision", decision,
                                  "--json", self.path("new-report.json"), "--markdown", self.path("new-report.md")), 2)

    def test_failure_cannot_be_approved_even_with_tampered_record(self):
        self.evaluate("reviews-candidate.json", "candidate.json")
        decision = self.path("rejected.json")
        self.assertEqual(self.cli("decide", "--evaluation", self.path("evaluation.json"), "--out", decision,
                                  answers=["approved"]), 2)
        self.assertFalse(Path(decision).exists())
        self.assertEqual(self.cli("decide", "--evaluation", self.path("evaluation.json"), "--out", decision,
                                  answers=["rejected", "Owner", "Critical failure"]), 0)
        record = json.loads(Path(decision).read_text())
        record["decision"] = "approved"
        Path(decision).write_text(json.dumps(record))
        self.assertEqual(self.cli("report", "--evaluation", self.path("evaluation.json"), "--decision", decision,
                                  "--json", self.path("report.json"), "--markdown", self.path("report.md")), 2)

    def test_empty_holdout_blocks_approval(self):
        dataset = json.loads(Path(self.path("dataset.json")).read_text())
        dataset["cases"][1]["split"] = "calibration"
        Path(self.path("dataset.json")).write_text(json.dumps(dataset))
        import hashlib
        reviews = json.loads(Path(self.path("reviews-baseline.json")).read_text())
        reviews["dataset_sha256"] = hashlib.sha256(Path(self.path("dataset.json")).read_bytes()).hexdigest()
        Path(self.path("reviews-baseline.json")).write_text(json.dumps(reviews))
        self.evaluate()
        self.assertEqual(self.cli("decide", "--evaluation", self.path("evaluation.json"),
                                  "--out", self.path("decision.json"), answers=["approved"]), 2)

if __name__ == "__main__":
    unittest.main()

class ComparisonReviewTests(unittest.TestCase):
    def test_generated_reviews_feed_comparison(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for source in (ROOT / "examples").glob("*.json"):
                shutil.copy2(source, root / source.name)
            rubric, dataset = str(root / "rubric.json"), str(root / "dataset.json")
            baseline, candidate = str(root / "baseline.json"), str(root / "candidate.json")
            existing = str(root / "reviews-baseline.json")
            generated = str(root / "combined.json")
            with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", side_effect=["Tester", "skip", "quit"]):
                self.assertEqual(main(["review", "--rubric", rubric, "--dataset", dataset,
                                       "--outputs", baseline, candidate, "--reviews", existing, "--out", generated]), 0)
            self.assertEqual(len(json.loads(Path(generated).read_text())["reviews"]), 4)
            comparison = str(root / "comparison.json")
            self.assertEqual(main(["compare", "--rubric", rubric, "--dataset", dataset, "--baseline", baseline,
                                   "--candidate", candidate, "--reviews", generated, "--out", comparison]), 0)
            result = json.loads(Path(comparison).read_text())
            self.assertEqual(result["candidate"]["cases"][0]["status"], "NEEDS_REVIEW")
            self.assertEqual(result["baseline"]["cases"][0]["status"], "MEETS_REQUIRED_CRITERIA")

class ApprovalRulesTests(unittest.TestCase):
    def test_required_failure_unresolved_and_optional_failure(self):
        from llm_eval_toolkit.__main__ import approval_issues
        from llm_eval_toolkit.core import load_inputs, evaluate_run
        rubric, dataset, outputs, reviews, _ = load_inputs(ROOT / 'examples/rubric.json',
            ROOT / 'examples/dataset.json', [ROOT / 'examples/baseline.json'], ROOT / 'examples/reviews-baseline.json')
        run = evaluate_run(rubric, dataset, outputs[0], reviews)
        result = {'candidate': run}
        self.assertEqual(approval_issues(result), [])
        criterion = run['cases'][0]['criteria'][0]
        criterion['status'] = 'fail'
        run['cases'][0]['status'] = 'FAIL'
        self.assertTrue(approval_issues(result))
        criterion['status'] = 'needs_review'
        run['cases'][0]['status'] = 'NEEDS_REVIEW'
        self.assertTrue(approval_issues(result))
        criterion['status'] = 'pass'
        criterion['evidence'] = ''
        run['cases'][0]['status'] = 'MEETS_REQUIRED_CRITERIA'
        self.assertTrue(approval_issues(result))
        criterion['evidence'] = 'Check the soil before watering.'
        rubric['acceptance']['required_criteria'] = ['grounding']
        optional = run['cases'][0]['criteria'][1]
        optional['status'] = 'fail'
        self.assertEqual(approval_issues(result), [])

    def test_review_cancel_leaves_no_file(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = str(Path(folder) / 'review.json')
            with patch('sys.stdin.isatty', return_value=True), patch('builtins.input', side_effect=KeyboardInterrupt):
                self.assertEqual(main(['review', '--rubric', str(ROOT / 'examples/rubric.json'),
                    '--dataset', str(ROOT / 'examples/dataset.json'), '--outputs', str(ROOT / 'examples/baseline.json'),
                    '--out', destination]), 2)
            self.assertFalse(Path(destination).exists())
