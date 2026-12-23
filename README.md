# Human-Centered LLM Evaluation Toolkit

**Proposed alpha: `v0.1.0-alpha.1`.** This standard-library Python CLI helps AI builders, small teams and domain reviewers inspect recorded LLM outputs against a rubric, compare runs and record a separate human acceptance decision. It makes no model or network calls and does not judge factual quality for you.

## Prerequisites

Python 3.12 or newer. From this directory, run `python3.12 --version` on macOS/Linux or `py -3.12 --version` on Windows. If your installed executable has another name, use that name in each command. The Python launcher on Windows accepts `py -3.13` when 3.13 is installed. The commands below use `python3.12`; replace it with your verified executable. No package installation is required.

## Quickstart

All examples are fictional. In a clean local copy, start the complete guided workflow with one command. It will ask you to review four criteria and make a decision; choose a new output directory each time.

```sh
python3.12 -m llm_eval_toolkit guided --rubric examples/professional-rubric.json --dataset examples/professional-dataset.json --outputs examples/professional-outputs.json --out-dir reports/my-session
```

On Windows PowerShell, replace `python3.12` with `py -3.12`. After completing the prompts, read `reports/my-session/final.md` (`cat` on macOS/Linux or `Get-Content` on PowerShell). The directory contains reviews, evaluation, decision and final JSON/Markdown. Guided stops after an incomplete review or cancelled decision and keeps any completed records. A mistyped evidence excerpt can be corrected at the same prompt without restarting. It will not reuse an existing output directory.

For a noninteractive check of the existing JSON workflow:

```sh
python3.12 -m llm_eval_toolkit validate --rubric examples/rubric.json --dataset examples/dataset.json --outputs examples/candidate.json --reviews examples/reviews-candidate.json
```

`TECHNICAL PASS` means the files satisfy the contract, not that the answers are good. The separate `review`, `validate`, `evaluate`, `compare`, `decide` and `report` commands remain available for direct JSON import and automation. See [User Guide](USER_GUIDE.md) for exact arguments and [focused evidence-entry check](OWNER_ACCEPTANCE.md) for a short UX check. Python runtime behavior was verified on macOS 3.12 and 3.13; Linux and Windows remain compatibility by design only.

## Complete workflow

Prepare rubric, dataset and output runs as JSON. Use `review` in a terminal to create review records without hand-writing hashes, or import reviews JSON directly. Then run `validate`, `evaluate` or `compare`, inspect each split and use `decide` to record an `approved` or `rejected` decision. Finally run `report --decision` to verify the decision and its source files. See [User Guide](USER_GUIDE.md) for exact commands and the [focused evidence-entry check](OWNER_ACCEPTANCE.md).

The tool checks excerpt membership and file bindings. It cannot establish reviewer identity, expert correctness or real holdout independence. Approval of a record does not imply all optional criteria passed. Apache License 2.0 is the selected license; see [LICENSE](LICENSE). This alpha is for experimentation. Independent professional review has not yet been performed and is required before a stable release. The tool does not verify reviewer identity or establish real-world professional validity. See [Methodology](METHODOLOGY.md), [Data Format](DATA_FORMAT.md), [Contributing](CONTRIBUTING.md) and [Changelog](CHANGELOG.md).
