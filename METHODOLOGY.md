# Evaluation Methodology

V0.1 organizes a human-led evaluation. It makes deterministic checks on records and applies the acceptance rules the user wrote. It does not decide whether an LLM answer is factually correct.

## Calibration and holdout

Calibration cases support development: reviewers can inspect failures, change a system and test again. Holdout cases are reserved for a later check of a fixed candidate. The CLI separates their results and rejects the same normalized input in both splits. A hash and a split label do not prove independent creation, prevent a reviewer from seeing a case or reveal whether it influenced tuning. Keep a dated provenance record. A case used to adjust a candidate is regression material, not an independent holdout for that candidate.

## Technical validation and evidence binding

Technical validation checks JSON version and shape, unique IDs, known references, complete output coverage, review states, excerpt membership and size limits. It checks SHA-256 of the exact rubric and dataset file bytes and the UTF-8 text of each reviewed output. The generated manifest records those hashes plus the output and reviews file hashes. `report` reads the original sources again and recalculates the result. This detects accidental reuse after a change; it does not authenticate the reviewer or validate the meaning of an excerpt. **Technical PASS is not a quality judgment.**

## Human review and critical failures

A reviewer decides whether each criterion passes, fails or needs more review, records a reason and points to an exact excerpt. Missing reviews and passing reviews without an excerpt become `needs_review`. A failed review remains visible even when its excerpt is missing. Any critical failure fails the case, regardless of other criterion results. A failed criterion listed in `required_criteria` also fails the case. Otherwise an unresolved review yields `NEEDS_REVIEW`; if required criteria are met, the case is `MEETS_REQUIRED_CRITERIA`. A failed optional criterion can coexist with that last status and remains listed in the report.

These rules do not create a score or threshold. A reviewer could still be wrong, and the CLI cannot detect that from a matching text excerpt.

## Comparison and regression

Baseline and candidate use the same rubric and dataset in one comparison. The report lists a change when a case's criterion status or critical flag changes. `new_critical` marks a critical flag that appears in the candidate. This is a record-level regression signal, not proof that model quality declined generally. Case ordering and split are taken from the shared dataset. Missing review evidence may itself create a change. Read changes alongside the detailed reviews rather than treating a count of changes as a score.

## Acceptance

The report has separate `technical_status`, per-case quality status and `human_decision`. The final field remains `pending` in V0.1. Human approval requires a person to judge the evidence, the representativeness of the cases, unresolved failures and the intended use. V0.1 does not issue that approval or claim a holdout is independent.

## Recorded acceptance in the alpha

`decide` records a person's decision separately from the evaluation. Its scope is the candidate run across both calibration and holdout; both splits must contain cases for approval. Approval is blocked by a critical failure, failed required criterion, unresolved review or missing evidence on any candidate criterion. Optional failures stay visible and may coexist with approval when supported by evidence. A rejection is a human disposition, not a change to quality status.

`report --decision` revalidates source files and the evaluation, then checks the decision's exact evaluation-file SHA-256 and source manifest. A changed source or evaluation needs a new decision. This detects staleness and prevents a changed decision from overriding approval rules. It cannot authenticate the decision-maker label, sign a record or establish professional correctness or holdout independence.

## Guided use and report reading

`guided` sequences the existing review, validate, evaluate, decide and report steps for one output run. It stops before a decision if review records are incomplete; neither a partial review nor technical validation becomes approval. The Markdown report puts summary and findings first while preserving every criterion record, comparison change and evidence manifest in later sections. Its ordering does not change evaluation rules.
