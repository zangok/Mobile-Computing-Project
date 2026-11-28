# Workflow pilot evidence

These pilots tested the collection and scoring procedure before the formal comparison. All nine proposals passed numerical and DAVIS quality checks. N had zero accepted proposals across five submissions. A had four accepted proposals across four submissions. The best paired median reductions were 8.10% for N and 60.44% for A.

The [summary](summary.json) records the fixed model settings, relative submission times, patch digests, independent gate results, and recovery notes. Each patch applies to `candidate-model/models.py` and `candidate-model/fastdvdnet.py` initialized from the upstream hashes in the published B1 manifest. The recovered N attempt 2 uses a canonical LF diff and requires `git apply --ignore-space-change` against the original CRLF source.

Raw command transcripts, full evaluator reports, the study ledger, and recovery audits remain under the ignored local `runs/` directory. The Git snapshot contains the nine model patches and their aggregate scores. Final Set8 and iPhone evaluations remain pending.
