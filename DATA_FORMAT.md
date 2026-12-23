# JSON Data Format V0.1

All input files are UTF-8 JSON objects with `"format_version": "0.1"` and a maximum size of 2,000,000 bytes each. Unknown fields, duplicate JSON keys and nonstandard numbers such as `NaN` are rejected. IDs are nonempty ASCII letters or numbers followed by letters, numbers, `.`, `_` or `-`. Text fields must be nonempty unless noted. The complete valid fixtures are in [examples/](examples/): [rubric](examples/rubric.json), [dataset](examples/dataset.json), [baseline](examples/baseline.json), [candidate](examples/candidate.json), [baseline reviews](examples/reviews-baseline.json), [candidate reviews](examples/reviews-candidate.json) and [combined reviews](examples/reviews.json).

## Rubric

| Field | Required value |
| --- | --- |
| `format_version` | String `"0.1"` |
| `rubric_id` | ID |
| `criteria` | Nonempty array of objects with unique `id` and nonempty `description` |
| `acceptance.required_criteria` | Nonempty array of unique criterion IDs from `criteria` |

Only failed required criteria and critical failures fail a case. Other criteria are still reviewed and reported. There is no built-in rubric, scoring weight or numeric threshold. For example, the valid [rubric fixture](examples/rubric.json) names `grounding` and `clarity` as required.

## Dataset

| Field | Required value |
| --- | --- |
| `format_version` | String `"0.1"` |
| `dataset_id` | ID |
| `cases` | Nonempty array of objects with unique `id`, nonempty `input` and `split` equal to `"calibration"` or `"holdout"` |

The same case ID cannot appear twice. Identical inputs across splits are rejected after whitespace normalization and case folding; semantic similarity is not checked. There is no minimum number of cases per split.

## Outputs

| Field | Required value |
| --- | --- |
| `format_version` | String `"0.1"` |
| `run_id`, `candidate_id` | IDs; two compared runs need different `run_id` values |
| `outputs` | Array with exactly one object per dataset case; each object has `case_id` and nonempty `output_text` |

V0.1 stores output text directly in JSON. It does not support file references. The example [candidate](examples/candidate.json) covers both case IDs in the dataset.

## Human reviews

| Field | Required value |
| --- | --- |
| `format_version` | String `"0.1"` |
| `rubric_sha256`, `dataset_sha256` | Lowercase SHA-256 hex strings of the exact file bytes; values must match the files supplied to the command |
| `reviews` | Array of review objects; may be empty, but missing reviews produce `NEEDS_REVIEW` |

Each review object has exactly these fields:

| Field | Required value |
| --- | --- |
| `run_id`, `case_id`, `criterion_id` | IDs pointing to a supplied run, dataset case and rubric criterion; each triple may occur once |
| `reviewer` | Nonempty text label; not authenticated |
| `reviewed_at` | ISO timestamp with timezone, such as `"2026-12-23T00:00:00Z"` |
| `verdict` | `"pass"`, `"fail"` or `"needs_review"` |
| `critical` | JSON boolean; `true` requires `verdict: "fail"` |
| `reason` | Nonempty text explaining the judgment |
| `evidence` | Text excerpt appearing exactly in the bound output, or `""` if missing |
| `output_sha256` | Lowercase SHA-256 hex string of the exact `output_text` encoded as UTF-8 |

The CLI compares hash values to computed digests; it does not verify who created them. A passing review with `"evidence": ""` becomes `needs_review`. A failed review stays failed and shows missing evidence. A reviews file for `evaluate` may only refer to that run; one for `compare` may refer to both. See [User Guide](USER_GUIDE.md#4-record-human-reviews) for a hash-generating snippet.

## Generated files and exit codes

`evaluate` and `compare` write JSON with `format_version`, `kind`, rubric/dataset IDs, source-relative paths, a hash manifest, `technical_status: "PASS"`, `human_decision: "pending"`, `holdout_independence: "NOT_VERIFIED"` and run results. Comparison also includes `changes` and a baseline result. Each case has its split, overall status and criterion records with status, reason, evidence, reviewer, time and critical flag. `report` rechecks the source files and writes the same result JSON plus a Markdown rendering. Moving an evaluation artifact without its relative source files will make report generation fail.

The CLI exits `0` when a command completes, even if a case is `FAIL`. It exits `2` on invalid input or I/O failure. Output paths must differ from inputs and each other. Existing output files require explicit `--force`. Use `python -m llm_eval_toolkit <command> --help` for options.

## Proposed `v0.1.0-alpha.1` extensions

Input rubric, dataset, output and reviews JSON remain format `0.1` with the same fields and validation. `review` generates the existing reviews format and may carry records from an earlier reviews file into a new file. It never edits the earlier file.

`decide` writes an independent JSON object with `format_version: "0.1"`, `kind: "acceptance_decision"`, `decision` (`approved` or `rejected`), nonempty `decision_maker` and `reason`, timezone-aware `decided_at`, `evaluation_sha256` of exact evaluation bytes, `manifest` matching the evaluation and `scope: {"run":"candidate","splits":["calibration","holdout"]}`. This is a new artifact type, not a reinterpretation of old input JSON. Neither the label nor SHA-256 authenticates identity.

Without `--decision`, `report` retains the previous output and `human_decision: "pending"`. With a valid decision, report JSON sets `human_decision` to the recorded value and adds `decision_record` with decision, label, reason, timestamp and scope; Markdown shows the same decision and details. Report recalculates quality from original sources before applying the decision. An approved decision is rejected if any candidate split is empty, any required criterion fails, any critical failure occurs, any criterion remains unresolved or any criterion lacks evidence. Optional failures remain visible. The raw evaluation artifact is unchanged.

`guided` adds no JSON fields. Its output directory contains the same review, evaluation, independent decision and final report formats as the individual commands. The Markdown section order is executive summary, quality findings, human decision, detailed results and evidence binding appendix.
