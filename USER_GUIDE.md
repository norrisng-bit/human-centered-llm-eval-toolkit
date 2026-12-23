# User Guide

Run all commands from the toolkit directory with a verified Python 3.12+ executable. The examples use `python3.12`; on Windows use `py -3.12` or another installed supported version. The [Quickstart](README.md#quickstart) uses fictional pre-reviewed JSON.

## Guided start

For one-run evaluation, use the [one-command Quickstart](README.md#quickstart). `guided` calls the existing review, validate, evaluate, decide and report commands in order. It writes to a new directory and stops if a review is incomplete or a decision is cancelled. `compare` remains a separate command for two runs. All six independent commands remain available.

## 1. Prepare

Write a rubric with explicit required criteria, a dataset with calibration and holdout cases, and one output run per candidate. Give each run every case. Keep holdout history outside the tool; the split label and hash cannot prove independence. See [Data Format](DATA_FORMAT.md) and the small [professional exercise](examples/professional-rubric.json).

## 2. Review

From an interactive terminal, create a new reviews file:

```sh
python3.12 -m llm_eval_toolkit review --rubric examples/rubric.json --dataset examples/dataset.json --outputs examples/baseline.json --out reports/my-reviews.json
```

The CLI shows case and output once per case, then each criterion with case, criterion and overall review progress. Enter your reviewer label, verdict (`pass`, `fail` or `needs_review`), reason and an exact output excerpt. A failed review asks whether it is critical. `skip` leaves that criterion unresolved; `quit` saves completed records. Ctrl-C or EOF aborts without writing a file. Invalid entries exit with an error and do not overwrite an existing file. To continue later, pass `--reviews reports/my-reviews.json --out reports/my-reviews-next.json`. The original remains intact. For a comparison, pass both output files after `--outputs`; the combined reviews file then covers both runs. This command requires a terminal; automation can continue to supply JSON directly.

The CLI creates SHA-256 bindings and validates the complete file before saving. A blank excerpt prompt may offer the previous excerpt from the same case; the reviewer must confirm reuse. An excerpt must occur exactly in the output. If you enter an excerpt that is not present, the CLI explains the mismatch and asks again at the evidence field; recorded reviews in that session remain in place. Empty reviewer labels, reasons and decision fields also prompt again. `quit` saves completed records; Ctrl-C/EOF aborts without writing a new file. Empty evidence remains visible as missing and prevents approval. A reason and verdict must come from the reviewer.

## 3. Validate and evaluate

```sh
python3.12 -m llm_eval_toolkit validate --rubric examples/rubric.json --dataset examples/dataset.json --outputs examples/baseline.json --reviews reports/my-reviews.json
python3.12 -m llm_eval_toolkit evaluate --rubric examples/rubric.json --dataset examples/dataset.json --outputs examples/baseline.json --reviews reports/my-reviews.json --out reports/my-evaluation.json
```

`compare` takes `--baseline`, `--candidate`, the shared rubric/dataset and a combined reviews file. Existing input JSON remains supported. Generated files are protected; `evaluate`, `compare` and `report` accept `--force` for intentional replacement. `review` and `decide` never overwrite their output paths.

## 4. Decide and report

Read the evaluation or comparison, including both splits, missing reviews/evidence, failures and optional criteria. Then run:

```sh
python3.12 -m llm_eval_toolkit decide --evaluation reports/my-evaluation.json --out reports/my-decision.json
python3.12 -m llm_eval_toolkit report --evaluation reports/my-evaluation.json --decision reports/my-decision.json --json reports/my-final.json --markdown reports/my-final.md
```

`decide` is interactive and records a decision-maker label, reason and timezone-aware timestamp. Approval requires at least one candidate case in each split, every candidate criterion resolved with evidence, no critical failure and no failed required criterion. Rejection can be recorded despite failures and does not change quality results. The decision covers the candidate run across both splits. A missing decision file leaves `human_decision: pending`; omit `--decision` for the old report workflow. The report command recalculates the evaluation from source files and checks that the independent decision refers to the exact evaluation bytes and manifest. A source change requires a new evaluation and decision.

A recorded label is not authenticated identity or a signature. A matching excerpt is not proof that the review is correct. Exit code `0` means processing succeeded; invalid input or I/O failure returns `2`.
