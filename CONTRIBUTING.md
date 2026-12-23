# Contributing

This is a proposed alpha for experimental use. Apache License 2.0 is the selected license; see [LICENSE](LICENSE). Independent professional review has not yet been performed and is required before a stable release. Contributors should provide only material they have the right to share and identify any third-party source or notice.

For a bug report, provide Python version, command, exit code, expected and actual result, and the smallest fictional JSON reproduction. Remove personal, client and proprietary text. Do not send secrets. Test changes with a Python 3.12+ executable:

```sh
python3.12 -m unittest discover -s tests -v
python3.12 -m llm_eval_toolkit --help
```

Use `py -3.12` on Windows if available. Add a focused regression check for changed behavior. Preserve the V0.1 input contracts, deterministic evaluation, separate split results, critical-failure handling and the distinction between technical validation, recorded reviews and human acceptance. The [Quickstart](README.md#quickstart) exercises the guided path; [focused evidence-entry check](OWNER_ACCEPTANCE.md) covers focused evidence-entry recovery.
