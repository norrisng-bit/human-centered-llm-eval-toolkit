# Focused evidence-entry check

This optional smoke check uses fictional data. It checks whether a mistyped evidence excerpt can be corrected without restarting a review; it does not establish professional validity.

From the toolkit root, choose a new output filename and run:

```sh
python3.12 -m llm_eval_toolkit review --rubric examples/professional-rubric.json --dataset examples/professional-dataset.json --outputs examples/professional-outputs.json --out reports/evidence-recovery-check.json
```

Use a verified Python 3.12+ executable (`py -3.12` on Windows if installed). For criterion 1/2, enter `pass`, a reason and `Keep your receipt` as evidence. For criterion 2/2, enter `pass`, a reason and deliberately type `pass` at the evidence prompt. The CLI should explain the mismatch and ask again. Enter `Keep your receipt` or confirm reuse of the displayed previous excerpt. At the next case, enter `quit`. The new file should contain two reviews. Existing output files are never overwritten by `review`; choose another filename if this one exists.
