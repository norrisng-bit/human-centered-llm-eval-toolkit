"""V0.1 JSON contracts and deterministic evaluation. No model calls."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

VERSION = "0.1"
MAX_BYTES = 2_000_000


class InputError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InputError(message)


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate JSON key: " + key)
        result[key] = value
    return result


def reject_constant(value):
    raise InputError("Nonstandard JSON number: " + value)


def keys(value, allowed, label):
    unknown = set(value) - set(allowed)
    require(not unknown, label + " has unsupported field: " + ", ".join(sorted(unknown)))


def read_json(path):
    path = Path(path)
    try:
        require(path.stat().st_size <= MAX_BYTES, str(path) + ": exceeds 2 MB")
        raw = path.read_bytes()
        require(len(raw) <= MAX_BYTES, str(path) + ": exceeds 2 MB")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=object_pairs, parse_constant=reject_constant)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise InputError(str(path) + ": " + str(error)) from error
    require(isinstance(value, dict), str(path) + ": root must be an object")
    require(value.get("format_version") == VERSION, str(path) + ": unsupported format_version")
    return value, hashlib.sha256(raw).hexdigest()


def text(value, label):
    require(isinstance(value, str) and bool(value.strip()), label + " must be nonempty text")
    try:
        value.encode("utf-8")
    except UnicodeError as error:
        raise InputError(label + " contains invalid Unicode") from error
    return value


def identifier(value, label):
    text(value, label)
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value) is not None,
            label + " must use letters, numbers, dot, underscore or hyphen")
    return value


def array(value, label):
    require(isinstance(value, list), label + " must be an array")
    return value


def unique(items, key, label):
    ids = [identifier(item.get(key), label + "." + key) for item in items]
    require(len(ids) == len(set(ids)), label + " has duplicate " + key)
    return set(ids)


def output_digest(output_text):
    return hashlib.sha256(output_text.encode("utf-8")).hexdigest()


def load_inputs(rubric_path, dataset_path, output_paths, reviews_path):
    rubric, rubric_hash = read_json(rubric_path)
    dataset, dataset_hash = read_json(dataset_path)
    reviews, reviews_hash = read_json(reviews_path)
    outputs_with_hash = [read_json(path) for path in output_paths]

    keys(rubric, ("format_version", "rubric_id", "criteria", "acceptance"), "rubric")
    identifier(rubric.get("rubric_id"), "rubric_id")
    criteria = array(rubric.get("criteria"), "criteria")
    require(bool(criteria), "criteria must not be empty")
    require(all(isinstance(c, dict) for c in criteria), "criteria entries must be objects")
    criterion_ids = unique(criteria, "id", "criteria")
    for criterion in criteria:
        keys(criterion, ("id", "description"), "criterion")
        text(criterion.get("description"), "criterion.description")
    acceptance = rubric.get("acceptance")
    require(isinstance(acceptance, dict), "acceptance must be an object")
    keys(acceptance, ("required_criteria",), "acceptance")
    required = array(acceptance.get("required_criteria"), "required_criteria")
    require(bool(required) and len(required) == len(set(required)), "required_criteria must be nonempty and unique")
    require(all(isinstance(x, str) and x in criterion_ids for x in required), "required_criteria references an unknown criterion")

    keys(dataset, ("format_version", "dataset_id", "cases"), "dataset")
    identifier(dataset.get("dataset_id"), "dataset_id")
    cases = array(dataset.get("cases"), "cases")
    require(bool(cases) and all(isinstance(c, dict) for c in cases), "cases must contain objects")
    case_ids = unique(cases, "id", "cases")
    for case in cases:
        keys(case, ("id", "split", "input"), "case")
        require(case.get("split") in ("calibration", "holdout"), "case split must be calibration or holdout")
        text(case.get("input"), "case.input")
    calibration = {" ".join(c["input"].split()).casefold() for c in cases if c["split"] == "calibration"}
    holdout = {" ".join(c["input"].split()).casefold() for c in cases if c["split"] == "holdout"}
    require(not calibration.intersection(holdout), "calibration input is reused as holdout")

    keys(reviews, ("format_version", "rubric_sha256", "dataset_sha256", "reviews"), "reviews")
    require(reviews.get("rubric_sha256") == rubric_hash and reviews.get("dataset_sha256") == dataset_hash,
            "stale reviews: rubric or dataset SHA-256 changed")

    output_sets = []
    run_ids = set()
    for data, digest in outputs_with_hash:
        keys(data, ("format_version", "run_id", "candidate_id", "outputs"), "output run")
        run_id = identifier(data.get("run_id"), "run_id")
        require(run_id not in run_ids, "duplicate run_id")
        run_ids.add(run_id)
        identifier(data.get("candidate_id"), "candidate_id")
        items = array(data.get("outputs"), "outputs")
        require(all(isinstance(item, dict) for item in items), "outputs entries must be objects")
        ids = unique(items, "case_id", "outputs")
        require(ids == case_ids, "outputs must cover exactly the dataset case IDs")
        for item in items:
            keys(item, ("case_id", "output_text"), "output")
            text(item.get("output_text"), "output_text")
        output_sets.append((data, digest, {item["case_id"]: item for item in items}))

    records = array(reviews.get("reviews"), "reviews")
    require(all(isinstance(r, dict) for r in records), "reviews entries must be objects")
    outputs_by_run = {data["run_id"]: items for data, _, items in output_sets}
    seen = set()
    for record in records:
        keys(record, ("run_id", "case_id", "criterion_id", "reviewer", "reviewed_at", "verdict",
                      "critical", "reason", "evidence", "output_sha256"), "review")
        run_id = identifier(record.get("run_id"), "review.run_id")
        case_id = identifier(record.get("case_id"), "review.case_id")
        criterion_id = identifier(record.get("criterion_id"), "review.criterion_id")
        key = (run_id, case_id, criterion_id)
        require(key not in seen, "duplicate review for " + "/".join(key))
        seen.add(key)
        require(run_id in outputs_by_run and case_id in case_ids and criterion_id in criterion_ids,
                "review references unknown run, case or criterion")
        require(record.get("verdict") in ("pass", "fail", "needs_review"), "invalid review verdict")
        require(type(record.get("critical")) is bool, "review.critical must be boolean")
        require(not record["critical"] or record["verdict"] == "fail", "critical review must fail")
        text(record.get("reviewer"), "review.reviewer")
        try:
            reviewed_at = datetime.fromisoformat(text(record.get("reviewed_at"), "review.reviewed_at").replace("Z", "+00:00"))
        except ValueError as error:
            raise InputError("review.reviewed_at must be an ISO timestamp") from error
        require(reviewed_at.tzinfo is not None, "review.reviewed_at must include a timezone")
        text(record.get("reason"), "review.reason")
        actual = outputs_by_run[run_id][case_id]["output_text"]
        require(record.get("output_sha256") == output_digest(actual),
                "stale review output_sha256 for " + run_id + "/" + case_id)
        evidence = record.get("evidence")
        require(isinstance(evidence, str), "review.evidence must be text; empty means missing")
        if evidence:
            text(evidence, "review.evidence")
        require(not evidence or evidence in actual, "review evidence is not in the bound output")

    manifest = {"rubric_sha256": rubric_hash, "dataset_sha256": dataset_hash,
                "reviews_sha256": reviews_hash,
                "outputs": {data["run_id"]: {"json_sha256": digest,
                            "cases": {case_id: output_digest(item["output_text"]) for case_id, item in items.items()}}
                            for data, digest, items in output_sets}}
    return rubric, dataset, output_sets, reviews, manifest


def evaluate_run(rubric, dataset, output_set, reviews):
    data, _, items = output_set
    lookup = {(r["run_id"], r["case_id"], r["criterion_id"]): r for r in reviews["reviews"]}
    required = set(rubric["acceptance"]["required_criteria"])
    results = []
    for case in dataset["cases"]:
        criterion_results = []
        for criterion in rubric["criteria"]:
            record = lookup.get((data["run_id"], case["id"], criterion["id"]))
            status = "needs_review" if record is None or (not record["evidence"] and record["verdict"] != "fail") else record["verdict"]
            criterion_results.append({"criterion_id": criterion["id"], "status": status,
                                      "critical": bool(record and record["critical"]),
                                      "reviewer": record["reviewer"] if record else None,
                                      "reviewed_at": record["reviewed_at"] if record else None,
                                      "reason": record["reason"] if record else "Review missing",
                                      "evidence": record["evidence"] if record else ""})
        if any(r["critical"] or (r["criterion_id"] in required and r["status"] == "fail") for r in criterion_results):
            status = "FAIL"
        elif any(r["status"] == "needs_review" for r in criterion_results):
            status = "NEEDS_REVIEW"
        else:
            status = "MEETS_REQUIRED_CRITERIA"
        results.append({"case_id": case["id"], "split": case["split"], "status": status,
                        "criteria": criterion_results})
    return {"run_id": data["run_id"], "candidate_id": data["candidate_id"], "cases": results}


def compare(rubric, dataset, baseline, candidate, reviews, manifest):
    require(baseline[0]["run_id"] != candidate[0]["run_id"], "baseline and candidate must be different runs")
    left = evaluate_run(rubric, dataset, baseline, reviews)
    right = evaluate_run(rubric, dataset, candidate, reviews)
    changes = []
    for old, new in zip(left["cases"], right["cases"]):
        old_criteria = {c["criterion_id"]: c for c in old["criteria"]}
        for current in new["criteria"]:
            previous = old_criteria[current["criterion_id"]]
            if previous["status"] != current["status"] or previous["critical"] != current["critical"]:
                changes.append({"case_id": new["case_id"], "split": new["split"],
                                "criterion_id": current["criterion_id"],
                                "before": previous["status"], "after": current["status"],
                                "new_critical": current["critical"] and not previous["critical"]})
    return {"format_version": VERSION, "kind": "comparison", "rubric_id": rubric["rubric_id"],
            "dataset_id": dataset["dataset_id"], "manifest": manifest,
            "technical_status": "PASS", "human_decision": "pending",
            "holdout_independence": "NOT_VERIFIED", "baseline": left, "candidate": right,
            "changes": changes}


def render_markdown(result):
    require(result.get("kind") in ("comparison", "evaluation") and result.get("format_version") == VERSION,
            "unsupported report JSON")
    def inline(value):
        return json.dumps(value, ensure_ascii=False) if value else "MISSING"

    lines = ["# Evaluation & Acceptance Report", "", "## Executive summary", "",
             "Technical: " + result["technical_status"],
             "Holdout independence: " + result["holdout_independence"],
             "Rubric: " + result["rubric_id"], "Dataset: " + result["dataset_id"], ""]
    for label in ("baseline", "candidate"):
        if label not in result:
            continue
        run = result[label]
        for split in ("calibration", "holdout"):
            cases = [case for case in run["cases"] if case["split"] == split]
            counts = {status: sum(case["status"] == status for case in cases)
                      for status in ("MEETS_REQUIRED_CRITERIA", "NEEDS_REVIEW", "FAIL")}
            lines.append("- " + label.title() + " " + split + ": " + str(len(cases)) + (" case; " if len(cases) == 1 else " cases; ")
                         + ", ".join(status + " " + str(count) for status, count in counts.items()))
    lines += ["", "## Quality findings", ""]
    findings = []
    for label in ("baseline", "candidate"):
        if label not in result:
            continue
        for case in result[label]["cases"]:
            for criterion in case["criteria"]:
                if criterion["status"] != "pass" or criterion["critical"] or not criterion["evidence"]:
                    findings.append("- " + label + "/" + case["split"] + "/" + case["case_id"] + "/"
                                    + criterion["criterion_id"] + ": " + criterion["status"]
                                    + (" [CRITICAL]" if criterion["critical"] else "")
                                    + (" [MISSING EVIDENCE]" if not criterion["evidence"] else ""))
    lines += findings or ["- No failed, unresolved or missing-evidence reviews recorded"]
    lines += ["", "## Human decision", "", "Decision: " + result["human_decision"]]
    if "decision_record" in result:
        decision = result["decision_record"]
        lines += ["Decision-maker: " + inline(decision["decision_maker"]),
                  "Decision time: " + inline(decision["decided_at"]),
                  "Decision reason: " + inline(decision["reason"]),
                  "Decision scope: candidate calibration and holdout"]
    lines += ["", "## Detailed results", ""]
    for label in ("baseline", "candidate"):
        if label not in result:
            continue
        run = result[label]
        lines += ["### " + label.title() + ": " + run["run_id"], ""]
        for split in ("calibration", "holdout"):
            cases = [c for c in run["cases"] if c["split"] == split]
            lines += ["#### " + split.title() + " (" + str(len(cases)) + ")", ""]
            for case in cases:
                lines.append("- " + case["case_id"] + ": " + case["status"])
                for criterion in case["criteria"]:
                    lines.append("  - " + criterion["criterion_id"] + ": " + criterion["status"] +
                                 (" [CRITICAL]" if criterion["critical"] else "") +
                                 " | reviewer: " + inline(criterion["reviewer"]) +
                                 " | at: " + inline(criterion["reviewed_at"]) +
                                 " | " + inline(criterion["reason"]) + " | evidence: " + inline(criterion["evidence"]))
            lines.append("")
    if result["kind"] == "comparison":
        lines += ["### Changes", ""]
        for change in result["changes"]:
            lines.append("- " + change["split"] + "/" + change["case_id"] + "/" + change["criterion_id"] +
                         ": " + change["before"] + " → " + change["after"] +
                         (" [NEW CRITICAL]" if change["new_critical"] else ""))
        if not result["changes"]:
            lines.append("- No criterion status changes")
        lines.append("")
    lines += ["## Evidence binding appendix", "", "```json",
              json.dumps(result["manifest"], indent=2, sort_keys=True), "```", ""]
    return "\n".join(lines) + "\n"
