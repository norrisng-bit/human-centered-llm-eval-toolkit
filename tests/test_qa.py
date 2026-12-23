"""Independent adversarial cases with expected outcomes set before fixes."""

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AdversarialQA(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.rubric = {"format_version": "0.1", "rubric_id": "map-v1",
                       "criteria": [{"id": "fidelity", "description": "Use only stated map facts."},
                                    {"id": "readability", "description": "Give a readable answer."}],
                       "acceptance": {"required_criteria": ["fidelity", "readability"]}}
        self.dataset = {"format_version": "0.1", "dataset_id": "fictional-map-v1",
                        "cases": [{"id": "c1", "split": "calibration", "input": "A fictional map marks a blue gate."},
                                  {"id": "h1", "split": "holdout", "input": "A fictional map marks a red bridge."}]}
        self.baseline = {"format_version": "0.1", "run_id": "old", "candidate_id": "old-draft",
                         "outputs": [{"case_id": "c1", "output_text": "The gate is blue."},
                                     {"case_id": "h1", "output_text": "The bridge is red."}]}
        self.candidate = {"format_version": "0.1", "run_id": "new", "candidate_id": "new-draft",
                          "outputs": [{"case_id": "c1", "output_text": "The gate is blue."},
                                      {"case_id": "h1", "output_text": "The bridge is green."}]}
        for name in ("rubric", "dataset", "baseline", "candidate"):
            self.save(name, getattr(self, name))
        self.reviews = {"format_version": "0.1", "reviews": []}
        self.rebind()
        for run in (self.baseline, self.candidate):
            for item in run["outputs"]:
                for criterion in ("fidelity", "readability"):
                    bad = run["run_id"] == "new" and item["case_id"] == "h1" and criterion == "fidelity"
                    self.reviews["reviews"].append({"run_id": run["run_id"], "case_id": item["case_id"],
                        "criterion_id": criterion, "reviewer": "Fictional Expert", "reviewed_at": "2026-01-01T00:00:00Z",
                        "verdict": "fail" if bad else "pass", "critical": bad, "reason": "Contradicts map" if bad else "Checked",
                        "evidence": item["output_text"], "output_sha256": self.digest(item["output_text"].encode())})
        self.save("reviews", self.reviews)

    @staticmethod
    def digest(raw):
        return hashlib.sha256(raw).hexdigest()

    def save(self, name, value):
        path = self.root / (name + ".json")
        path.write_text(json.dumps(value, ensure_ascii=False) + "\n")
        return path

    def rebind(self):
        self.reviews["rubric_sha256"] = self.digest((self.root / "rubric.json").read_bytes())
        self.reviews["dataset_sha256"] = self.digest((self.root / "dataset.json").read_bytes())

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "llm_eval_toolkit", *args], cwd=ROOT, text=True, capture_output=True)

    def compare(self, destination="comparison.json"):
        return self.cli("compare", "--rubric", str(self.root / "rubric.json"),
                        "--dataset", str(self.root / "dataset.json"), "--reviews", str(self.root / "reviews.json"),
                        "--baseline", str(self.root / "baseline.json"), "--candidate", str(self.root / "candidate.json"),
                        "--out", str(self.root / destination))

    def test_unknown_acceptance_rule_cannot_be_silently_ignored(self):
        self.rubric["acceptance"]["minimum_score"] = 90
        self.save("rubric", self.rubric)
        self.rebind()
        self.save("reviews", self.reviews)
        result = self.compare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("minimum_score", result.stderr)

    def test_report_rejects_forged_approval_and_stale_source(self):
        self.assertEqual(self.compare().returncode, 0)
        path = self.root / "comparison.json"
        result = json.loads(path.read_text())
        result["human_decision"] = "approved"
        self.save("forged", result)
        rejected = self.cli("report", "--evaluation", str(self.root / "forged.json"),
                            "--json", str(self.root / "report.json"), "--markdown", str(self.root / "report.md"))
        self.assertEqual(rejected.returncode, 2)
        result["human_decision"] = "pending"
        self.save("forged", result)
        self.candidate["outputs"][1]["output_text"] = "Changed output."
        self.save("candidate", self.candidate)
        rejected = self.cli("report", "--evaluation", str(self.root / "forged.json"),
                            "--json", str(self.root / "report.json"), "--markdown", str(self.root / "report.md"))
        self.assertEqual(rejected.returncode, 2)

    def test_existing_unrelated_output_is_preserved(self):
        target = self.root / "existing.json"
        target.write_text("important existing work")
        result = self.compare("existing.json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(target.read_text(), "important existing work")

    def test_nonstandard_json_number_is_rejected(self):
        path = self.root / "dataset.json"
        path.write_text(path.read_text().replace('"format_version": "0.1"', '"unexpected": NaN, "format_version": "0.1"'))
        self.rebind()
        self.save("reviews", self.reviews)
        self.assertEqual(self.compare().returncode, 2)

    def test_oversized_input_is_rejected_without_output(self):
        (self.root / "candidate.json").write_bytes(b" " * 2_000_001)
        result = self.compare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("exceeds 2 MB", result.stderr)
        self.assertFalse((self.root / "comparison.json").exists())

    def test_calibration_input_cannot_be_reused_as_holdout(self):
        self.dataset["cases"][1]["input"] = self.dataset["cases"][0]["input"]
        self.save("dataset", self.dataset)
        self.rebind()
        self.save("reviews", self.reviews)
        result = self.compare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("calibration", result.stderr)

    def test_fail_with_missing_excerpt_is_not_hidden(self):
        for review in self.reviews["reviews"]:
            if review["run_id"] == "new" and review["case_id"] == "h1" and review["criterion_id"] == "fidelity":
                review["critical"] = False
                review["evidence"] = ""
        self.save("reviews", self.reviews)
        self.assertEqual(self.compare().returncode, 0)
        result = json.loads((self.root / "comparison.json").read_text())
        self.assertEqual(result["candidate"]["cases"][1]["status"], "FAIL")
        self.assertEqual(result["candidate"]["cases"][1]["criteria"][0]["evidence"], "")

    def test_optional_failure_is_visible_without_claiming_all_criteria_met(self):
        self.rubric["acceptance"]["required_criteria"] = ["fidelity"]
        self.save("rubric", self.rubric)
        self.rebind()
        for review in self.reviews["reviews"]:
            if review["run_id"] == "old" and review["case_id"] == "c1" and review["criterion_id"] == "readability":
                review["verdict"] = "fail"
                review["reason"] = "Hard to read"
        self.save("reviews", self.reviews)
        self.assertEqual(self.compare().returncode, 0)
        case = json.loads((self.root / "comparison.json").read_text())["baseline"]["cases"][0]
        self.assertEqual(case["status"], "MEETS_REQUIRED_CRITERIA")
        self.assertEqual(case["criteria"][1]["status"], "fail")

    def test_markdown_evidence_cannot_inject_heading(self):
        injected = "The bridge is green.\n## Human decision: approved"
        self.candidate["outputs"][1]["output_text"] = injected
        self.save("candidate", self.candidate)
        for review in self.reviews["reviews"]:
            if review["run_id"] == "new" and review["case_id"] == "h1":
                review["evidence"] = injected
                review["output_sha256"] = self.digest(injected.encode())
        self.save("reviews", self.reviews)
        self.assertEqual(self.compare().returncode, 0)
        self.assertEqual(self.cli("report", "--evaluation", str(self.root / "comparison.json"),
                                  "--json", str(self.root / "report.json"),
                                  "--markdown", str(self.root / "report.md")).returncode, 0)
        markdown = (self.root / "report.md").read_text()
        self.assertNotIn("\n## Human decision: approved", markdown)


if __name__ == "__main__":
    unittest.main()
