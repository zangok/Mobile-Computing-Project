# Codex condition pilot packet

## Common task for both conditions

Improve the server processing time of the **FP16 with reusable buffers** configuration by at least **10%** relative to B1 while preserving output behavior. The frozen reference is Git tag `b1-baseline` at `58701dc5760e2cfa066522b18789c96fd82c6e4a` in `zangok/Mobile-Computing-Project`. Use the profile and offline measurements in [the B1 evidence bundle](evidence/b1/README.md).

The pilot uses 640 × 360 RGB video, five input frames, the pinned FastDVDnet weights, and the development clips. Preserve frame ordering, precision, architecture, noise handling, and output shape. For this workflow pilot, restrict the patch to the supplied `candidate-model/models.py` and `candidate-model/fastdvdnet.py`. Both files start as exact copies of the pinned upstream source. Include a brief explanation of the proposed speedup and a versioned diff. Use the same edit scope in both pilots. The formal allowed edit surface still needs review after the pilot.

The researcher scores submissions with repeated offline timings, numerical checks against B1, and the four pinned DAVIS clips against B0. An accepted submission must pass both correctness checks and reduce median server time by at least 10%. Paired iPhone evaluation and held-out Set8 scoring happen after candidate selection.

Each condition gets **45 minutes** and up to **five submitted candidates** in a session. A submitted revision takes a slot even if it fails to execute or score. Use the same model and reasoning settings for both conditions. Record the settings, prompts, tool calls, and decisions alongside the study ledger. These pilot attempts stay outside the formal comparison.

## Instructions specific to N

Start from `codex/n-pilot`. In each fresh proposal context, give the agent this packet, the same B1 source, and the fixed B1 measurements. Ask for one patch. Collect submitted patches before running any candidate evaluation. Keep prior proposals and candidate results outside subsequent proposal contexts. Use the researcher checkout to apply and score the patches after collection.

## Instructions specific to A

Start from `codex/a-pilot`. Use one continuing context. Give the agent this packet and access to the approved development runner and inputs. The agent may inspect the B1 profile, request development measurements, and revise its patch in response to development feedback. Register each submitted revision before independent scoring.

## Researcher preflight

1. Verify that each pilot starts from the same Git tree and that the checkpoint and development inputs match their manifests. Use a disposable file to confirm the pilot environment can read its permitted inputs and is denied reads from the researcher-only area. Keep the researcher ledger, prior proposals, and held-out inputs and results outside the pilot's accessible workspace. A separate Git branch identifies code history; verify the actual process permissions separately.
2. For A, stage the two candidate source files with the byte-identical checkpoint in an ignored directory such as `runs/candidate-model/`. Use the researcher copy of the evaluation tools to score that directory. Check the permitted edit paths against the Git diff before scoring each submission.
3. Run `validate_model.py --candidate-upstream runs/candidate-model --configuration fp16-reuse` with all four development directories and a report path. Run `quality.py` on all four pinned DAVIS clips with `--candidate fp16-reuse --candidate-upstream runs/candidate-model` and the default development seeds and noise levels.
4. Time the B1 reference and the candidate in matched pairs on drift-chicane using `baseline.py` with `--configuration fp16-reuse --warmup 200 --outputs 200 --repeat-windows`. Use `--upstream runs/candidate-model` for the candidate, record at least two timing pairs, and retain raw reports. Pass the timing paths and both correctness reports to `candidate_gate.py`. Run an identity submission to check the procedure before starting the agent trials.
5. In the researcher checkout, start accounting with `python pilot_ledger.py runs/pilot-ledger.sqlite start n-pilot N` or `python pilot_ledger.py runs/pilot-ledger.sqlite start a-pilot A` when the participant receives the task. Register a proposal or commit with `submit <session> <full-commit-or-patch-digest>`; attach its decision with `record <session> <attempt> <accepted|rejected|failed> <report-or-log>`. Use `status <session>` for a machine-readable record. The ledger guards submission time and count. Confirm the operator ends agent work when the same deadline expires.
