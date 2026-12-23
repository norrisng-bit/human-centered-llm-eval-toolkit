# Proposed alpha file inventory and provenance

Proposed version: `v0.1.0-alpha.1`. This is the exact proposed public file set. Its presence does not authorize publication.

| Source and rights review | Exact included files |
| --- | --- |
| Locally authored toolkit code with assistant support for this toolkit; authorship and right to license require verification | `llm_eval_toolkit/__init__.py`, `llm_eval_toolkit/__main__.py`, `llm_eval_toolkit/core.py` |
| Locally authored fictional and adversarial tests; authorship and right to license require verification | `tests/test_toolkit.py`, `tests/test_qa.py`, `tests/test_oss06.py`, `tests/test_guided.py` |
| Fictional fixtures written for this toolkit, not imported from private project assets; factual/IP review pending | `examples/rubric.json`, `examples/dataset.json`, `examples/baseline.json`, `examples/candidate.json`, `examples/reviews.json`, `examples/reviews-baseline.json`, `examples/reviews-candidate.json`, `examples/professional-rubric.json`, `examples/professional-dataset.json`, `examples/professional-outputs.json` |
| Locally authored documentation with assistant support; authorship and right to license require verification | `README.md`, `USER_GUIDE.md`, `METHODOLOGY.md`, `DATA_FORMAT.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `OWNER_ACCEPTANCE.md`, `RELEASE-INVENTORY.md` |
| Official Apache License 2.0 text retrieved from https://www.apache.org/licenses/LICENSE-2.0.txt; applying it to all assets requires rights review | `LICENSE` |
| Locally authored metadata and housekeeping; review pending | `pyproject.toml`, `.gitignore`, `reports/.gitkeep` |

**Total: 29 files.** Excluded: all generated `reports/*` except `.gitkeep`, `__pycache__/`, `.pyc`, `.DS_Store`, backups, QA logs, internal release preparation files, the external SHA-256 manifest and private workspace material. The local candidate has no declared third-party runtime dependency. No external service or private source asset is intended for inclusion.

Before public alpha, the publisher must verify rights for every included asset and the license choice's application, inspect the actual distribution against this list and obtain explicit publication authorization. Independent professional review has not yet been performed; it is required before a stable release, not a prerequisite for an experimental alpha that discloses its limits. This inventory is a technical provenance record, not legal clearance or authenticated authorship.
