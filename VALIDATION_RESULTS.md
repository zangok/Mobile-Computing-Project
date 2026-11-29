# Validation scheduling pilot results

In this fresh pair of optimization sessions, deferring full reconstruction-quality checks reduced collection time from 25.01 to 19.82 minutes and allowed four completed timing evaluations instead of three. Frequent validation delivered its first validated improvement earlier. Both selected candidates passed independent numerical, DAVIS quality, latency, and Set8 quality checks. Their independently measured server-median latency reductions versus matched B1 were 24.69% for frequent validation and 43.96% for staged validation. These two trajectories demonstrate feasibility under the tested conditions; one session per policy cannot establish that the scheduling policy caused the performance difference.

## Experimental setup

The procedure was frozen and committed before collection on November 29, 2026. One fresh GPT-6.1-Sol session with medium reasoning was run for each policy, starting from the same B1 source, checkpoint, task, evidence, and permissions. The sampled and recorded order was frequent followed by staged. The laptop used an RTX 3050 6GB GPU, Windows, Python 3.13.1, and PyTorch 2.7.1 with CUDA 12.6.

Both agents could edit only the two model files. They received controller-produced quick correctness and matched runtime feedback, and could not execute models or access protected inputs, evaluator runtimes, sibling checkouts, or researcher results. This shared controller interface differs from the original A session; historical A is not the control for this comparison.

Each policy had a 45-minute total allowance, including a 25-minute search ceiling, at most four search submissions, and one reserved repair. Quick evaluation combined the original 20 numerical cases with eight deterministic streaming and invalidation cases. Timing used B1, candidate, candidate, B1 order, with 200 warm-up calls and 200 timed outputs per process at 640 by 360, external batch one, FP16, and five input frames.

Frequent validation ran full DAVIS quality after each numerically valid candidate achieving at least 10% paired median latency reduction. Staged validation withheld full quality feedback during search, then checked the eligible revision with the largest paired reduction. A passing candidate was frozen before independent assessment. The full procedure and recovery rules are in [VALIDATION_STUDY.md](VALIDATION_STUDY.md).

## Collection outcomes

| Measure | Frequent | Staged |
| --- | ---: | ---: |
| Submitted search revisions | 4 | 4 |
| Completed quick screens and paired timing evaluations | 3 | 4 |
| Full development quality checks | 2 | 1 |
| Time in full quality processes | 14.35 min | 6.91 min |
| Time to first validated improvement | 14.23 min | 19.82 min |
| Total collection time | 25.01 min | 19.82 min |
| Selected revision | 3 | 4 |
| Repair or fallback needed | No | No |
| Failed or interrupted evaluations | 1 | 0 |

The staged session used 7.44 fewer minutes in full quality processes, a 51.8% reduction. Its total collection time was 5.19 minutes shorter, a 20.8% reduction. Frequent validation produced a validated improvement 5.58 minutes earlier. These are different outcomes: finishing a search sooner and obtaining the first trusted candidate sooner need not favor the same policy.

Both policies submitted four source revisions. Frequent revision 4 reached the search cutoff during its numerical check and was excluded from selection. Staged completed all four quick screens and timing evaluations. Neither policy required repair, so this pair provides no observed example of recovery after deferred quality failure.

## Candidate trajectories

| Policy | Revision | Change from earlier source | Search latency reduction | Full quality during collection |
| --- | ---: | --- | ---: | --- |
| Frequent | 1 | Batched the three first-stage calls internally | -0.68% | Ineligible |
| Frequent | 2 | Guarded reuse of overlapping first-stage results | 30.24% | Pass |
| Frequent | 3 | Reduced comparison synchronization and skipped zero-width padding | 32.28% | Pass and selected |
| Frequent | 4 | Added reuse for windows advancing by two frames | Unmeasured | Numerical evaluation timed out |
| Staged | 1 | Guarded temporal reuse with owned input and model-state snapshots | 35.80% | Withheld |
| Staged | 2 | Skipped zero-width padding | 34.24% | Withheld |
| Staged | 3 | Restored padding and copied only four overlapping input frames | 38.86% | Withheld |
| Staged | 4 | Combined parameter and buffer comparisons using exact byte snapshots | 41.83% | Pass and selected |

Both selected implementations reuse intermediate results across adjacent windows. Their gains depend on temporal overlap and include the overhead of checking cached dependencies. They preserve the fixed architecture and checkpoint. The staged agent reverted its padding change after a timing regression; this observation alone cannot establish that the padding change caused the regression.

## Independent assessment

| Selected candidate | Search B1 / candidate median | Independent B1 / candidate median | Independent latency reduction |
| --- | ---: | ---: | ---: |
| Frequent revision 3 | 61.11 / 41.38 ms | 56.06 / 42.22 ms | 24.69% |
| Staged revision 4 | 59.65 / 34.69 ms | 52.01 / 29.15 ms | 43.96% |

Independent assessment reran numerical validation, matched timing, and full DAVIS quality on the frozen selections, outside the optimization allowance. Both passed. DAVIS covered four clips, three noise levels, and three seeds, totaling 2,304 scored outputs per quality evaluation. Mean PSNR losses against B0 were approximately 0.00026 dB for both selections; mean SSIM losses were approximately 0.000039. Both met every frozen mean and per-clip/noise limit.

Timing remained variable even with a common controller path. Frequent's search reduction of 32.28% became 24.69% independently; staged's 41.83% became 43.96%. No cause for those changes was isolated. The two independent candidate runs per selection provide repeated measurements within this assessment, not independent optimization sessions.

Both frozen selections also passed the separate Set8 quality assessment: eight sequences, three noise levels, three seeds, and 4,185 scored outputs each. Mean PSNR losses were -0.000151 dB for frequent and -0.000152 dB for staged; mean SSIM losses were 0.00001345 and 0.00001343. All mean and per-clip/noise limits passed. This is the same Set8 assessment set already inspected in the original study. It remained unavailable to these agents and supplied no repair feedback, but it is not a newly untouched research test set.

| Recorded elapsed cost | Frequent | Staged |
| --- | ---: | ---: |
| Collection | 25.01 min | 19.82 min |
| Independent numerical, timing, and DAVIS assessment | 9.00 min | 7.18 min |
| Independent Set8 assessment | 12.69 min | 10.70 min |
| Sum of collection and assessment intervals | 46.70 min | 37.69 min |

The combined recorded intervals were 9.01 minutes lower for staged. That difference includes assessment of two different implementations and cannot be assigned entirely to validation scheduling. Shared preparation, preflight, report writing, and operator work are outside these intervals; they are not a complete measure of research time.

## Resource use and interpretation

The CLI reported 1,237,043 input tokens and 21,268 output tokens for frequent, versus 1,824,537 input tokens and 26,362 output tokens for staged. Input counts include reported cached input; reasoning output is a subset of output. Staged used more tokens despite lower collection time. These records do not establish monetary cost or energy savings.

The supported result is that one staged search completed an additional candidate timing evaluation and finished sooner while retaining a candidate that passed independent development and Set8 quality assessment. Full validation stayed mandatory before selection. The policy deferred an expensive check; it did not replace quality with runtime.

The study remains one fresh session per policy with different proposals from the first revision onward. Session stochasticity, code differences, the four-revision cap, fixed workload, run order, and timing variability limit attribution. No deferred-quality failure occurred, so the cost and reliability of the repair mechanism remain unmeasured. Replicated pairs and candidates that fail cheap checks or final quality would be needed to assess expected savings and failure rates.

This follow-up concerns validation scheduling for server-side video inference. It does not add on-phone inference, new hardware comparisons, energy measurements, or iPhone pipeline improvements. The original results, report, and mobile limitations remain unchanged.

## Evidence and reproduction

The frozen procedure commit is [0ecea2d](https://github.com/zangok/Mobile-Computing-Project/commit/0ecea2d3d238dcc3ee505c6c3be4636248f81bf9); original results remain at [6695c5e](https://github.com/zangok/Mobile-Computing-Project/commit/6695c5e0906aa388965a88375547d284d8413ef7). The [evidence archive](evidence/validation-policy/README.md) contains sanitized candidate patches, numerical and timing reports, quality reports, procedure hashes, resource counts, and report digests. The [machine-readable summary](evidence/validation-policy/summary.json) supplies the values used in these tables. Raw agent logs, private machine paths, checkpoints, and input media remain local.

After collection finishes, the independent assessment and archive commands are:

~~~powershell
& .\.venv\Scripts\python.exe -B .\assess_validation_study.py
& .\.venv\Scripts\python.exe -B .\archive_validation_results.py
~~~

Assessment preserves completed results and does not return feedback to the agents or change selection. Archiving refuses to overwrite an existing evidence directory. The collection runner has 23 passing unit tests; five additional archive tests cover private-path rejection, patch integrity, numerical-value preservation, and stable public JSON bytes.
