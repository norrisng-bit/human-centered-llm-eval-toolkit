import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from llm_eval_toolkit.core import InputError, compare, evaluate_run, load_inputs, render_markdown

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


class ToolkitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ("rubric", "dataset", "baseline", "candidate", "reviews", "reviews-candidate"):
            (self.root / (name + ".json")).write_bytes((EXAMPLES / (name + ".json")).read_bytes())

    def path(self, name):
        return self.root / (name + ".json")

    def change(self, name, edit):
        path = self.path(name)
        value = json.loads(path.read_text())
        edit(value)
        path.write_text(json.dumps(value))

    def load(self):
        return load_inputs(self.path("rubric"), self.path("dataset"),
                           [self.path("baseline"), self.path("candidate")], self.path("reviews"))

    def test_end_to_end_and_split_reporting(self):
        rubric, dataset, outputs, reviews, manifest = self.load()
        result = compare(rubric, dataset, outputs[0], outputs[1], reviews, manifest)
        self.assertEqual(result["technical_status"], "PASS")
        self.assertEqual(result["human_decision"], "pending")
        self.assertEqual(result["holdout_independence"], "NOT_VERIFIED")
        self.assertEqual([c["status"] for c in result["baseline"]["cases"]], ["MEETS_REQUIRED_CRITERIA"] * 2)
        self.assertEqual([c["status"] for c in result["candidate"]["cases"]], ["NEEDS_REVIEW", "FAIL"])
        self.assertTrue(any(c["new_critical"] for c in result["changes"]))
        markdown = render_markdown(result)
        self.assertIn("#### Calibration (1)", markdown)
        self.assertIn("#### Holdout (1)", markdown)
        self.assertIn("hold-01: FAIL", markdown)
        self.assertIn("Decision: pending", markdown)

    def test_bad_json_version_and_ids(self):
        self.path("rubric").write_text("{")
        with self.assertRaises(InputError):
            self.load()
        self.path("rubric").write_bytes((EXAMPLES / "rubric.json").read_bytes())
        self.change("rubric", lambda r: r.update(format_version="9"))
        with self.assertRaisesRegex(InputError, "unsupported format_version"):
            self.load()
        self.path("rubric").write_bytes((EXAMPLES / "rubric.json").read_bytes())
        self.change("dataset", lambda d: d["cases"].append(dict(d["cases"][0])))
        with self.assertRaisesRegex(InputError, "duplicate id"):
            self.load()

    def test_wrong_references_and_stale_review(self):
        self.change("reviews", lambda r: r["reviews"][0].update(criterion_id="unknown"))
        with self.assertRaisesRegex(InputError, "unknown run, case or criterion"):
            self.load()
        self.path("reviews").write_bytes((EXAMPLES / "reviews.json").read_bytes())
        self.change("candidate", lambda c: c["outputs"][1].update(output_text="Changed output."))
        with self.assertRaisesRegex(InputError, "stale review"):
            self.load()

    def test_rubric_and_dataset_changes_invalidate_reviews(self):
        self.change("rubric", lambda r: r["criteria"][0].update(description="A different standard."))
        with self.assertRaisesRegex(InputError, "stale reviews"):
            self.load()
        self.path("rubric").write_bytes((EXAMPLES / "rubric.json").read_bytes())
        self.change("dataset", lambda d: d["cases"][1].update(input="A changed scenario."))
        with self.assertRaisesRegex(InputError, "stale reviews"):
            self.load()

    def test_missing_evidence_and_critical_override(self):
        rubric, dataset, outputs, reviews, manifest = self.load()
        result = compare(rubric, dataset, outputs[0], outputs[1], reviews, manifest)
        self.assertEqual(result["candidate"]["cases"][0]["status"], "NEEDS_REVIEW")
        self.assertEqual(result["candidate"]["cases"][1]["status"], "FAIL")
        self.assertTrue(result["candidate"]["cases"][1]["criteria"][0]["critical"])
        rubric["acceptance"]["required_criteria"] = ["clarity"]
        self.assertEqual(evaluate_run(rubric, dataset, outputs[1], reviews)["cases"][1]["status"], "FAIL")
        reviews["reviews"] = [r for r in reviews["reviews"] if not
                              (r["run_id"] == "candidate-1" and r["case_id"] == "cal-01" and r["criterion_id"] == "grounding")]
        self.assertEqual(evaluate_run(rubric, dataset, outputs[1], reviews)["cases"][0]["status"], "NEEDS_REVIEW")

    def test_incompatible_case_scope(self):
        self.change("candidate", lambda c: c["outputs"].pop())
        with self.assertRaisesRegex(InputError, "cover exactly"):
            self.load()

    def test_cli_workflow_and_errors(self):
        common = ["--rubric", str(self.path("rubric")), "--dataset", str(self.path("dataset"))]
        candidate_reviews = ["--reviews", str(self.path("reviews-candidate"))]
        paired_reviews = ["--reviews", str(self.path("reviews"))]
        def run(*args):
            return subprocess.run([sys.executable, "-m", "llm_eval_toolkit", *args], cwd=ROOT,
                                  text=True, capture_output=True)
        self.assertEqual(run("validate", *common, *candidate_reviews, "--outputs", str(self.path("candidate"))).returncode, 0)
        evaluated = self.root / "evaluated.json"
        self.assertEqual(run("evaluate", *common, *candidate_reviews, "--outputs", str(self.path("candidate")), "--out", str(evaluated)).returncode, 0)
        self.assertEqual(json.loads(evaluated.read_text())["candidate"]["cases"][1]["status"], "FAIL")
        comparison = self.root / "comparison.json"
        self.assertEqual(run("compare", *common, *paired_reviews, "--baseline", str(self.path("baseline")),
                             "--candidate", str(self.path("candidate")), "--out", str(comparison)).returncode, 0)
        report_json, report_md = self.root / "report.json", self.root / "report.md"
        self.assertEqual(run("report", "--evaluation", str(comparison), "--json", str(report_json),
                             "--markdown", str(report_md)).returncode, 0)
        self.assertEqual(json.loads(report_json.read_text()), json.loads(comparison.read_text()))
        self.assertIn("holdout/hold-01/grounding", report_md.read_text())
        self.assertEqual(run("validate", *common, *candidate_reviews, "--outputs", "missing.json").returncode, 2)
        self.assertEqual(run("report", "--evaluation", str(comparison), "--json", str(comparison),
                             "--markdown", str(report_md)).returncode, 2)
        self.assertEqual(json.loads(comparison.read_text())["kind"], "comparison")
        self.assertEqual(run("--help").returncode, 0)


if __name__ == "__main__":
    unittest.main()
