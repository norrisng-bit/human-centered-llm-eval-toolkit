"""Command line interface for local evaluation."""

import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from .core import InputError, VERSION, compare, evaluate_run, load_inputs, output_digest, read_json, render_markdown, require, text


def write_text(path, content):
    target = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_json(path, value):
    write_text(path, json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def write_json_new(path, value):
    with open(path, "x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, sort_keys=True)
        handle.write("\n")


def protect_outputs(outputs, inputs, force=False):
    resolved = [Path(path).resolve() for path in outputs]
    require(len(resolved) == len(set(resolved)), "output paths must be different")
    require(not set(resolved).intersection(Path(path).resolve() for path in inputs),
            "output path would overwrite an input")
    require(force or not any(Path(path).exists() for path in outputs),
            "output already exists; choose a new path or use --force")


def source_paths(destination, rubric, dataset, reviews, outputs):
    base = Path(destination).resolve().parent
    paths = {"rubric": rubric, "dataset": dataset, "reviews": reviews}
    paths.update(outputs)
    return {name: os.path.relpath(Path(path).resolve(), base) for name, path in paths.items()}


def evaluation(rubric, dataset, outputs, reviews, manifest, source_files):
    if len(outputs) == 2:
        result = compare(rubric, dataset, outputs[0], outputs[1], reviews, manifest)
    else:
        result = {"format_version": VERSION, "kind": "evaluation", "rubric_id": rubric["rubric_id"],
                  "dataset_id": dataset["dataset_id"], "manifest": manifest, "technical_status": "PASS",
                  "human_decision": "pending", "holdout_independence": "NOT_VERIFIED",
                  "candidate": evaluate_run(rubric, dataset, outputs[0], reviews)}
    result["source_paths"] = source_files
    return result


def verify_evaluation(path, result):
    sources = result.get("source_paths")
    require(isinstance(sources, dict), "evaluation is missing source paths")
    names = {"rubric", "dataset", "reviews", "baseline", "candidate"} if result["kind"] == "comparison" else {"rubric", "dataset", "reviews", "candidate"}
    require(set(sources) == names and all(isinstance(value, str) for value in sources.values()),
            "evaluation source paths are invalid")
    base = Path(path).resolve().parent
    paths = {name: base / relative for name, relative in sources.items()}
    output_paths = [paths["baseline"], paths["candidate"]] if result["kind"] == "comparison" else [paths["candidate"]]
    rubric, dataset, outputs, reviews, manifest = load_inputs(paths["rubric"], paths["dataset"], output_paths, paths["reviews"])
    expected = evaluation(rubric, dataset, outputs, reviews, manifest, sources)
    require(result == expected, "evaluation artifact differs from current sources; rerun evaluate or compare")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prompt_nonempty(prompt, label):
    while True:
        value = input(prompt).strip()
        try:
            return text(value, label)
        except InputError as error:
            print("Invalid input: " + str(error) + ". Please try again.")


def review_session(args):
    require(sys.stdin.isatty(), "review requires an interactive terminal; use JSON import for automation")
    inputs = [args.rubric, args.dataset, *args.outputs]
    if args.reviews:
        inputs.append(args.reviews)
    protect_outputs([args.out], inputs)
    rubric, rubric_hash = read_json(args.rubric)
    dataset, dataset_hash = read_json(args.dataset)
    # Reuse the full validator with an empty review file when starting a session.
    if args.reviews:
        reviews_path = args.reviews
    else:
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as handle:
            reviews_path = handle.name
            json.dump({"format_version": VERSION, "rubric_sha256": rubric_hash,
                       "dataset_sha256": dataset_hash, "reviews": []}, handle)
    try:
        rubric, dataset, outputs, reviews, _ = load_inputs(args.rubric, args.dataset, args.outputs, reviews_path)
    finally:
        if not args.reviews:
            Path(reviews_path).unlink(missing_ok=True)
    original_digest = digest(args.reviews) if args.reviews else None
    records = list(reviews["reviews"])
    seen = {(r["run_id"], r["case_id"], r["criterion_id"]) for r in records}
    reviewer = prompt_nonempty("Reviewer label: ", "reviewer")
    total = len(outputs) * len(dataset["cases"]) * len(rubric["criteria"])
    completed = len(seen)
    slot = 0
    case_total = len(outputs) * len(dataset["cases"])
    stopped = False
    for run_index, (run, _, items) in enumerate(outputs):
        for case_index, case in enumerate(dataset["cases"]):
            actual = items[case["id"]]["output_text"]
            pending = [criterion for criterion in rubric["criteria"]
                       if (run["run_id"], case["id"], criterion["id"]) not in seen]
            if pending:
                print("\nCase " + str(run_index * len(dataset["cases"]) + case_index + 1) + "/" + str(case_total)
                      + " | Run: " + run["run_id"] + " | " + case["split"] + "/" + case["id"])
                print("Input: " + case["input"] + "\nOutput: " + actual)
            previous_evidence = ""
            for criterion_index, criterion in enumerate(rubric["criteria"]):
                slot += 1
                key = (run["run_id"], case["id"], criterion["id"])
                if key in seen:
                    continue
                print("Criterion " + str(criterion_index + 1) + "/" + str(len(rubric["criteria"]))
                      + " | Review " + str(slot) + "/" + str(total)
                      + " | Recorded " + str(completed) + "/" + str(total))
                print(criterion["id"] + ": " + criterion["description"])
                while True:
                    choice = input("Verdict [pass/fail/needs_review/skip/quit]: ").strip().lower()
                    if choice in ("pass", "fail", "needs_review", "skip", "quit"):
                        break
                    print("Enter pass, fail, needs_review, skip or quit.")
                if choice == "quit":
                    stopped = True
                    break
                if choice == "skip":
                    continue
                reason = prompt_nonempty("Reason: ", "review.reason")
                while True:
                    evidence = input("Exact evidence excerpt (blank if missing or to consider reuse): ").strip()
                    if not evidence and previous_evidence:
                        print("Previous excerpt: " + repr(previous_evidence))
                        while True:
                            reuse = input("Reuse previous excerpt for this criterion? [y/n]: ").strip().lower()
                            if reuse in ("y", "n"):
                                break
                            print("Enter y or n.")
                        if reuse == "y":
                            evidence = previous_evidence
                        else:
                            evidence = input("New exact excerpt (blank if missing): ").strip()
                    if not evidence or evidence in actual:
                        break
                    print("Excerpt not found in this output. Copy an exact passage or leave it blank if evidence is missing; please try again.")
                critical = False
                if choice == "fail":
                    while True:
                        answer = input("Critical failure? [y/n]: ").strip().lower()
                        if answer in ("y", "n"):
                            critical = answer == "y"
                            break
                        print("Enter y or n.")
                records.append({"run_id": key[0], "case_id": key[1], "criterion_id": key[2],
                                "reviewer": reviewer, "reviewed_at": datetime.now(timezone.utc).isoformat(),
                                "verdict": choice, "critical": critical, "reason": reason,
                                "evidence": evidence, "output_sha256": output_digest(actual)})
                previous_evidence = evidence
                completed += 1
            if stopped:
                break
        if stopped:
            break
    print("Recorded " + str(completed) + "/" + str(total) + " reviews")
    result = {"format_version": VERSION, "rubric_sha256": reviews["rubric_sha256"],
              "dataset_sha256": reviews["dataset_sha256"], "reviews": records}
    require(not args.reviews or digest(args.reviews) == original_digest, "source reviews changed during session")
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as handle:
        temporary = handle.name
        json.dump(result, handle)
    try:
        load_inputs(args.rubric, args.dataset, args.outputs, temporary)
    finally:
        Path(temporary).unlink(missing_ok=True)
    protect_outputs([args.out], inputs)
    write_json_new(args.out, result)
    print("Reviews written: " + args.out + " (" + str(len(records)) + " records)")


def guided_session(args):
    require(sys.stdin.isatty(), "guided requires an interactive terminal")
    destination = Path(args.out_dir)
    require(not destination.exists(), "guided output directory already exists")
    destination.mkdir(parents=True)
    shared = ["--rubric", args.rubric, "--dataset", args.dataset, "--outputs", args.outputs]
    reviews = str(destination / "reviews.json")
    evaluation_path = str(destination / "evaluation.json")
    decision = str(destination / "decision.json")
    commands = [
        ["review", *shared, "--out", reviews],
        ["validate", *shared, "--reviews", reviews],
        ["evaluate", *shared, "--reviews", reviews, "--out", evaluation_path],
    ]
    for command in commands:
        print("\n=== " + command[0].title() + " ===")
        status = main(command)
        if status:
            return status
        if command[0] == "review":
            reviewed, _ = read_json(reviews)
            rubric, _ = read_json(args.rubric)
            dataset, _ = read_json(args.dataset)
            expected = len(rubric["criteria"]) * len(dataset["cases"])
            if len(reviewed["reviews"]) < expected:
                print("Review incomplete; saved records remain in " + reviews + ". Complete them with review --reviews and a new --out path before continuing.")
                return 0
    print("\n=== Decide ===")
    status = main(["decide", "--evaluation", evaluation_path, "--out", decision])
    if status or not Path(decision).exists():
        return status
    print("\n=== Report ===")
    return main(["report", "--evaluation", evaluation_path, "--decision", decision,
                 "--json", str(destination / "final.json"), "--markdown", str(destination / "final.md")])


def approval_issues(result):
    issues = []
    run = result["candidate"]
    required_splits = ("calibration", "holdout")
    for split in required_splits:
        if not any(case["split"] == split for case in run["cases"]):
            issues.append("candidate " + split + " split is empty")
    for case in run["cases"]:
        if case["status"] != "MEETS_REQUIRED_CRITERIA":
            issues.append(case["case_id"] + " status is " + case["status"])
        for criterion in case["criteria"]:
            if criterion["critical"] or criterion["status"] == "needs_review" or not criterion["evidence"]:
                issues.append(case["case_id"] + "/" + criterion["criterion_id"] + " has critical, unresolved or missing evidence")
    return issues


def decision_record(evaluation_path, result, decision, maker, reason):
    return {"format_version": VERSION, "kind": "acceptance_decision",
            "decision": decision, "decision_maker": maker, "reason": reason,
            "decided_at": datetime.now(timezone.utc).isoformat(),
            "evaluation_sha256": digest(evaluation_path), "manifest": result["manifest"],
            "scope": {"run": "candidate", "splits": ["calibration", "holdout"]}}


def verify_decision(path, evaluation_path, result):
    record, _ = read_json(path)
    require(set(record) == {"format_version", "kind", "decision", "decision_maker", "reason", "decided_at",
                            "evaluation_sha256", "manifest", "scope"}, "invalid decision fields")
    require(record["kind"] == "acceptance_decision" and record["decision"] in ("approved", "rejected"), "invalid decision")
    text(record["decision_maker"], "decision_maker")
    text(record["reason"], "decision.reason")
    try:
        timestamp = datetime.fromisoformat(text(record["decided_at"], "decided_at").replace("Z", "+00:00"))
    except ValueError as error:
        raise InputError("invalid decision timestamp") from error
    require(timestamp.tzinfo is not None, "decision timestamp requires timezone")
    require(record["evaluation_sha256"] == digest(evaluation_path) and record["manifest"] == result["manifest"],
            "decision is stale for this evaluation or its sources")
    require(record["scope"] == {"run": "candidate", "splits": ["calibration", "holdout"]}, "invalid decision scope")
    require(record["decision"] != "approved" or not approval_issues(result),
            "approval blocked: " + "; ".join(approval_issues(result)))
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m llm_eval_toolkit", description="Offline, human-reviewed LLM output evaluation")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "evaluate", "compare"):
        command = sub.add_parser(name)
        command.add_argument("--rubric", required=True)
        command.add_argument("--dataset", required=True)
        command.add_argument("--reviews", required=True)
        if name == "compare":
            command.add_argument("--baseline", required=True)
            command.add_argument("--candidate", required=True)
        else:
            command.add_argument("--outputs", required=True)
        if name != "validate":
            command.add_argument("--out", required=True)
            command.add_argument("--force", action="store_true", help="replace an existing output file")
    guided = sub.add_parser("guided")
    guided.add_argument("--rubric", required=True)
    guided.add_argument("--dataset", required=True)
    guided.add_argument("--outputs", required=True)
    guided.add_argument("--out-dir", required=True)
    review = sub.add_parser("review")
    review.add_argument("--rubric", required=True)
    review.add_argument("--dataset", required=True)
    review.add_argument("--outputs", nargs="+", required=True)
    review.add_argument("--reviews", help="existing reviews to carry forward")
    review.add_argument("--out", required=True)
    decide = sub.add_parser("decide")
    decide.add_argument("--evaluation", required=True)
    decide.add_argument("--out", required=True)
    report = sub.add_parser("report")
    report.add_argument("--evaluation", required=True)
    report.add_argument("--decision")
    report.add_argument("--json", required=True)
    report.add_argument("--markdown", required=True)
    report.add_argument("--force", action="store_true", help="replace existing report files")
    args = parser.parse_args(argv)
    try:
        if args.command == "guided":
            return guided_session(args)
        if args.command == "review":
            review_session(args)
            return 0
        if args.command == "decide":
            require(sys.stdin.isatty(), "decide requires an interactive terminal")
            protect_outputs([args.out], [args.evaluation])
            result, _ = read_json(args.evaluation)
            require(result.get("kind") in ("comparison", "evaluation"), "invalid evaluation kind")
            verify_evaluation(args.evaluation, result)
            print(render_markdown(result))
            issues = approval_issues(result)
            if issues:
                print("Approval blockers: " + "; ".join(issues))
            while True:
                choice = input("Decision [approved/rejected/cancel]: ").strip().lower()
                if choice in ("approved", "rejected", "cancel"):
                    break
                print("Enter approved, rejected or cancel.")
            if choice == "cancel":
                print("Decision cancelled; no file written")
                return 0
            require(choice != "approved" or not issues, "approval blocked: " + "; ".join(issues))
            maker = prompt_nonempty("Decision-maker label: ", "decision_maker")
            reason = prompt_nonempty("Reason: ", "decision.reason")
            record = decision_record(args.evaluation, result, choice, maker, reason)
            protect_outputs([args.out], [args.evaluation])
            write_json_new(args.out, record)
            print("Decision written: " + args.out)
            return 0
        if args.command == "report":
            protect_outputs([args.json, args.markdown], [args.evaluation, *([args.decision] if args.decision else [])], args.force)
            result, _ = read_json(args.evaluation)
            require(result.get("kind") in ("comparison", "evaluation"), "invalid evaluation kind")
            verify_evaluation(args.evaluation, result)
            if args.decision:
                record = verify_decision(args.decision, args.evaluation, result)
                result = dict(result, human_decision=record["decision"],
                              decision_record={key: record[key] for key in ("decision", "decision_maker", "reason", "decided_at", "scope")})
            markdown = render_markdown(result)
            write_json(args.json, result)
            write_text(args.markdown, markdown)
            print("Report written: " + args.json + ", " + args.markdown)
            return 0
        paths = [args.baseline, args.candidate] if args.command == "compare" else [args.outputs]
        if args.command != "validate":
            protect_outputs([args.out], [args.rubric, args.dataset, args.reviews, *paths], args.force)
        rubric, dataset, outputs, reviews, manifest = load_inputs(args.rubric, args.dataset, paths, args.reviews)
        if args.command == "validate":
            print("TECHNICAL PASS: contracts, references and review bindings are valid; quality not assessed")
            return 0
        source_files = source_paths(args.out, args.rubric, args.dataset, args.reviews,
                                    {"baseline": args.baseline, "candidate": args.candidate} if args.command == "compare"
                                    else {"candidate": args.outputs})
        result = evaluation(rubric, dataset, outputs, reviews, manifest, source_files)
        write_json(args.out, result)
        print("Evaluation written: " + args.out + "; human decision remains pending")
        return 0
    except (EOFError, KeyboardInterrupt):
        print("ERROR: session cancelled; no output written", file=sys.stderr)
        return 2
    except (InputError, OSError, KeyError, TypeError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
