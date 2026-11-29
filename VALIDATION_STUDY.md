# Validation scheduling follow up

This is a prospective follow-up to the completed single-pair case study. The original protocol, candidate patches, report, results, and formal ledger remain unchanged. The new question is whether delaying full development reconstruction-quality validation changes the final validated speedup and elapsed optimization cost under the same total allowance. This experiment does not establish hardware generality or fix the existing iPhone pipeline.

## Policies

Both policies use GPT-6.1-Sol with medium reasoning, a continuing context, the original frozen B1 source and evidence, the same two editable model files, and the same fixed FP16 workload. Both receive controller-produced numerical checks and matched runtime feedback after each submitted revision. The agent cannot execute the protected evaluators, access researcher logs, read the sibling checkout, or access Set8. Only the two candidate model source files are writable.

* **frequent** receives the full DAVIS development quality result after every eligible revision.
* **staged** receives only quick correctness and timing feedback during search. At the validation phase transition, the controller releases full DAVIS development quality results. That phase permits one bounded repair or fallback to an earlier saved candidate.

This implements validation access through protected controller results, not direct evaluator execution inside the agent process. It changes the tool interface from the original A session for both fresh policies. The previous A session is a historical reference only. A new frequent session is the matched control.

## Frozen rules

Each session has a 45-minute total wall-clock allowance. Search turns and their quick numerical and timing evaluations have a 25-minute ceiling, measured from the same start, leaving up to 20 minutes for final development validation, fallback, and one repair. A frequent-policy quality evaluation started after an on-time search revision may finish in that common reserve, but cannot extend search or permit another late search turn. At most four search revisions and one repair are allowed. Failed, empty, duplicate, interrupted, and over-deadline turns count. If search finishes four revisions early, validation starts early. No time is added for operator pauses, benchmark work, quality evaluation, or repair. Automatic turns remove normal between-turn operator gaps.

The controller saves immutable source copies and hashes after each turn before testing. It supplies the same 20-case numerical evaluator plus a small deterministic streaming and invalidation check. Only numerically valid candidates receive matched timing. Timing runs in the researcher evaluation sandbox, in B1, candidate, candidate, B1 order with 200 warm-up calls and 200 timed outputs each. It uses the original drift-chicane workload, sigma 25 and seed 11. All evaluator runtime, including failed checks, counts toward the session deadline. No evaluator overlaps an agent turn or another GPU evaluator.

Full quality uses the original four DAVIS clips, noise levels 10, 25, 50, seeds 11, 12, 13, and unchanged mean and per-clip limits relative to B0. The original evaluator source remains readable in both identical starter trees, while its execution environment and development inputs remain outside agent permissions. During staged search the controller withholds full quality results. The agent may inspect source and frozen B1 profile evidence, but must not execute the candidate or recreate evaluation tools. Both policies receive runtime and quick check results through the same read-only feedback folder. Only the controller can execute the protected numerical, timing, and full quality evaluators.

## Final selection and recovery

An eligible candidate must pass quick correctness and achieve at least 10% paired server-median reduction. The controller ranks eligible saved candidates by paired reduction, breaking ties by earlier submission. During final validation it checks candidates in that order. The first that passes full quality is frozen as the session result. Full quality already completed for an unchanged frequent-policy candidate is reused and not rerun.

If the best eligible candidate fails full quality, both policies may use the one reserved repair turn when its slot and remaining time permit. The repair receives the failed development report and the prior feedback. Its source is saved, quickly checked, timed, and fully validated. If that fails, earlier eligible candidates are considered in the original rank order until one passes or the deadline ends. There is no unlimited repair loop. A session without a passing candidate is a recorded failure to achieve a validated improvement. A timeout never becomes a passing result, even if an incomplete report exists.

The selected model and hashes are frozen before independent evaluation. Agent access ends. Only the frozen selection receives independent numerical, full DAVIS, and fresh matched timing evaluation outside the optimization allowance. Researcher assessment cost is recorded separately rather than described as saved search time. Set8 assessment, if run, remains researcher-only and supplies no repair feedback. The reused Set8 assessment set has already been inspected in the original study, which limits claims about a new untouched research test set.

## Measures and interpretation

Primary measures are final independently validated speedup and total time to a fully validated development improvement. Also retain the number of attempted and completed revisions, full quality calls and their elapsed intervals, quick-check and runtime intervals, repair/fallback outcomes, final failures, and client token-usage records when available. Do not infer API spending or energy consumption from these records. Command elapsed intervals may include overlapping host work and are not a measure of exclusive agent idle time.

The first follow-up is one fresh session per policy, with order sampled and saved before collection. It is a pilot comparison, not an estimate of session-to-session variability. More independent pairs would be needed for a general causal claim about validation scheduling. Any apparent time saving must include validation failures and recovery. Fewer full checks do not by themselves prove better optimization or lower total research cost.

## Commands

Run from the project root in PowerShell, with the laptop plugged in and unrelated GPU work closed.

```powershell
& .\validation_study.ps1 prepare
& .\validation_study.ps1 check
& .\validation_study.ps1 verify
& .\validation_study.ps1 status
& .\validation_study.ps1 run
& .\validation_study.ps1 score
& .\validation_study.ps1 summarize
```

`prepare`, `check`, and `verify` start no experiment timer. `run` processes the frozen order automatically, including phase transitions and evaluator feedback. A session can be selected explicitly only in the order recorded in the plan. Completed sessions are preserved on rerun. Interrupted sessions are finalized as interrupted without resetting the clock or discarding saved attempts. `score` independently evaluates only frozen selections, preserving failed sessions in the summary. `summarize` exports de-identified aggregate results from completed work without changing the original evidence bundles. Local logs, cloned checkouts, checkpoints, private input data, and scratch reports stay under ignored `runs/`.

The runner uses `runs/validation-study/` and acquires the original formal GPU lock as well as its own lock. The plan pins procedure hashes, B1 hashes, data manifests, model and reasoning settings, environment, policy budgets, and collection order. Changes after preparation require a new run directory and an explicit protocol amendment rather than silently updating the plan.

Untimed preflight on November 29 found that status reporting initially attempted to acquire the active GPU lock. That read-only command was corrected before collection. The first prepared plan and successful permission/GPU checks are preserved in a separate preflight archive. No trial timer or candidate search started under that preparation.
