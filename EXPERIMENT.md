# Pre-experiment run sheet

Run the initial experiment on the native Windows CUDA environment used by the iPhone service. Keep the WSL measurements as feasibility results. Close unrelated GPU workloads and record the power mode, driver, package versions, iPhone and iOS versions, negotiated codec, and network conditions for each comparison.

## Baseline and reproducible replay

1. Use the offline sweep and its evidence to record B1 in `b1-manifest.json`. Keep the source hashes, checkpoint, model execution settings, and development inputs together.
2. Run B1 with 640 × 360 model input, 30 fps capture and output, the fixed five-frame history, and VP8 if the phone negotiates it. Verify the 2 Mbit/s ceiling on both legs and record measured rates. Keep the 15 fps mode labeled as a fallback.
3. In Safari, use **Start replay** with the pinned development MP4. The browser finishes downloading the file before opening the media connection. Leave the page open until it saves diagnostics automatically. Score a 30-second window after the 10-second warm-up for development, and a 60-second window after the same warm-up for final paired trials. Use the same video digest and scored interval on every comparison.
4. Use **Start paired replays** on the batch-enabled preview before candidate trials to characterize timing variation. Each set includes one B1 and one pass-through replay. Successive sets reverse the order. Keep Safari in the foreground until **Batch complete**. The server saves each run immediately and exports the 30- and 60-second measurements under its event log's `batches/` directory. The project can proceed with a measured shortfall against the 97% delivery and 200 ms p95 targets if the instrumentation works. Report the shortfall.

## Protocol amendment on November 15 2026

Use repeated offline server timings and correctness checks to accept or reject development candidates. Move the iPhone preview comparison to the final paired evaluation of selected candidates against B1. This change applies to both the one-shot and iterative Codex conditions and was recorded before formal trials.

The original development gate allowed a candidate to lose at most one percentage point of frame delivery or increase p95 preview delay by at most 5%. In the three matched 60-second pass-through pilot runs, delivery ranged from 20.4% to 62.6% and p95 delay ranged from 345 to 8,077 ms. That variation occurred with denoising bypassed and makes the original gate unreliable for individual submissions. [Paired pilot results](evidence/b1/iphone-pilot.json)

Keep the 640 × 360 workload at 30 fps, the pinned B1, the numerical and quality thresholds, and the one-shot versus iterative comparison. Report final iPhone delivery and p95 against B1 and the original deployment targets of 97% delivery and 200 ms p95. Keep any fallback measurements labeled separately.

## Evaluator and acceptance

- Use the numerical checker against B1 and the four DAVIS development clips against B0 for quality. Retain failures and the tested configuration.
- Accept a development candidate when it passes the numerical and quality checks and reduces median server processing time by at least 10% against B1 across repeated paired measurements. Keep the raw reports alongside the acceptance result.
- Use `candidate_gate.py` with the paired offline timing reports and both correctness reports. Keep final paired Safari trials as a separate evaluation of the selected candidates.
- Keep the staged Set8 bundle outside each candidate checkout. Use its verification command before final scoring. Candidate session tools must be tested for access isolation before using any held-out results. Keep the final evaluation runs and reports out of both conditions' working context.

## Codex condition pilots

- Use the [common pilot packet and researcher preflight](CODEX_PILOTS.md) for instructions, allowed pilot edits, and accounting.
- Use the `b1-baseline` Git tag as the starting point for every independent session. For example, create branches `codex/n-pilot` and `codex/a-pilot` from that tag. Keep each iterative submission as a distinct commit on its session branch. Start each one-shot proposal from the same tag and retain its patch and commit ID for evaluation.
- Prepare one fixed task packet with the frozen B1 source, configuration, baseline profile, allowed edit surface, objectives, and development validation commands. Start both conditions from that packet and give each session a fresh candidate copy.
- **N** collects separate one-shot proposals before giving the agent candidate feedback. Evaluate the collected proposals in the researcher context.
- **A** allows profiling, testing, and revision against development inputs during the session. The independent evaluator scores each versioned submission.
- Pilot both conditions before starting the three sessions per condition prescribed in the protocol. Check the five-candidate and 45-minute limits, including failed submissions, review command and decision logs, and confirm B1 can be restored. Keep pilot attempts out of the final comparison.

## Formal collection after the completed workflow pilots

Use the [formal commands](FORMAL_RUNS.md) and the fixed [task packet](STUDY_TASK.md). Retain the same two model edit paths for both conditions. Use six clean checkouts and a separate formal ledger. The runner starts each session's 45-minute timer, reserves each attempt, stops active work at cutoff, and saves successful submissions automatically. N starts each proposal with the original source in a fresh context. A resumes one continuing context with its latest candidate. Full independent scoring follows each session's collection, with development evaluation available to A during collection.

The completed pilots are archived in [the pilot evidence bundle](evidence/pilots/README.md). Their aggregate scores and original patches are versioned. Raw operator logs and datasets stay in the local ignored directories. The formal plan fixes the model and reasoning setting, the identical starter tree, input hashes, and procedure hashes before collection.

## Session-count amendment on November 28 2026

Reduce the formal comparison from three independent sessions per condition to one session per condition, N-01 and A-01, because full independent candidate scoring takes longer than the available experiment schedule allows. The decision occurred after N-01 proposals were collected and some N-01 gate results were inspected, before A-01 collection. Preserve all N-01 submissions and finish scoring them. Use the same 45-minute budget, five-attempt maximum, fixed B1, edit scope, model settings, correctness limits, quality gate, and matched timing procedure for A-01.

The paper should describe an exploratory single-pair case study. Five proposals within a session and repeated timing measurements describe those sessions and implementations. They provide no estimate of variation across independent optimization sessions. Report the fixed N-before-A order, the runtime reason for reducing the count, and the timing of the decision. Keep the completed workflow pilots identified separately. The original protocol and generated preparation plan retain the intended three-session count as an audit record. The active scope and execution commands are recorded in [the formal run guide](FORMAL_RUNS.md).

### Methods wording for the report

The initial design specified three independent 45-minute optimization sessions per condition, with at most five candidate submissions per session. Owing to the runtime of full candidate scoring, we reduced the comparison to one session per condition. This change was made after collecting N-01 and inspecting some of its candidate scores, before collecting A-01. We retained the same workload, B1 reference, edit scope, model and reasoning settings, session budgets, correctness and quality thresholds, and paired timing procedure. We report the resulting comparison as an exploratory single-pair case study. Repeated timings assess runtime variation for the tested implementations, while variation across independent optimization sessions remains unmeasured.

## Completed formal development scoring and final selection

N-01 produced five accepted submissions, and A-01 produced three accepted submissions. All eight passed numerical and DAVIS quality checks. All N proposals converged on guarded reuse of overlapping first-stage denoising results. The common task packet mentioned cache correctness, which may have encouraged convergence.

After development scoring and before held-out evaluation, select the accepted candidate with the largest paired median server-time reduction versus B1 in each condition. This rule selects N-01 attempt 3, with 61.03 ms B1 and 41.55 ms candidate medians, a 31.92% reduction, and A-01 attempt 2, with 56.96 ms B1 and 30.51 ms candidate medians, a 46.43% reduction. A-01 attempt 3 was slower than attempt 2. Selection is based on the measured paired reduction, and the selected N candidate differs from the candidate with the smallest absolute median across separate timing blocks.

Freeze the selected sources and digests in `runs/final-selection/selection.json`. Run `final_quality.ps1` to evaluate B1 and both selected candidates on the pinned Set8 clips with final seeds 0, 1, and 2 and at most 85 frames per clip. Keep the selected candidates fixed when inspecting held-out results. Final repeated timing and paired iPhone replay follow the selection and quality evaluation.

## Held-out quality and final timing

B1 and the selected N and A candidates passed all Set8 quality checks. Each report contains 24 clip/noise cases and 4,185 scored windows over seeds 0, 1, and 2. Their average RGB PSNR is approximately 32.8493 dB and average SSIM is approximately 0.895256. Exact values and full cases are retained in the local `runs/final-selection/set8-*.json` reports.

Run `.\.venv\Scripts\python.exe -B final_timing.py` for the final server timing batch. It collects five rounds for each of B1, N, and A, with 200 warm-up calls and 200 timed outputs per run. Model order rotates between rounds. Existing completed reports are checked and reused on resume. The batch saves 1,000 timed outputs per model and summarizes the median and range of per-run median and p95 latency, with GPU latency reported separately. These timing repetitions characterize the selected implementations within the single-pair case study.

The completed final batch gives medians across the five per-run server medians of 59.14 ms for B1, 39.18 ms for N, and 37.69 ms for A. Corresponding reductions versus B1 are 33.75% and 36.26%. The per-run median ranges are 50.52–59.45 ms for B1, 28.83–41.46 ms for N, and 36.47–39.17 ms for A. Median per-run p95 values are 63.93, 45.00, and 45.47 ms. A's advantage over N is smaller in these repeated final measurements than in development scoring, and their per-run ranges overlap. Keep the final measurements as the performance evidence for the selected implementations.

Use the [final iPhone commands](FINAL_IPHONE.md) for five paired B1/N replays followed by five paired B1/A replays. The selected implementation and B1 run through the same service and transport path, with actual model hashes logged per trial. The previous B1/pass-through control remains available through the original server invocation. Final candidate collection enforces five pairs and uses the original 30 fps, VP8, fixed replay, and 60-second scored interval after 10 seconds of warm-up.

## Completed paired iPhone results

The phone was an iPhone 11 running iOS 27.0.1. The user reported that Safari remained foregrounded and Low Power Mode was off. Both five-pair batches completed, with ten replays per batch and the expected selected and B1 source hashes. The first N replay had already been saved when terminal text selection paused the service between replays. Pressing Esc resumed collection. The A launch used file-based verbose logging.

| Comparison | Model | Median frame delivery | Median available run p95 | Runs with measurable p95 |
| --- | --- | --- | --- | --- |
| B1/N | B1 | 4.96% | 10.518 s | 5/5 |
| B1/N | N | 0.50% | 7.954 s | 4/5 |
| B1/A | B1 | 6.66% | 6.358 s | 5/5 |
| B1/A | A | 8.16% | 3.941 s | 5/5 |

These are medians across the five replay scores per mode, each using the 60-second interval after warm-up. One N replay delivered zero scored frames, so its p95 is undefined and omitted from the available-run delay median. Low delivery and conditional latency must be interpreted together. All twenty replays missed the 97% delivery target, and every measurable p95 exceeded 200 ms.

Within matched pairs, N increased delivery in two of five pairs and had a median delivery change of -4.96 percentage points. A increased delivery in three of five pairs, with a median change of +8.00 percentage points. A's p95 was lower in all five matched pairs, with a median difference of -3.281 seconds, while absolute delay remained high and delivery remained low. The full per-trial scores and paired changes are in [the phone evidence](evidence/formal/iphone-summary.json).

All phone sessions recorded zero model-processing errors and zero geometry errors. Input-frame gaps and unreadable incoming tags were frequent. Only approximately 14% of successive processed N windows and 15% of successive processed A windows had consecutive frame IDs. This limits opportunities for the temporal reuse optimization. Frame-ID adjacency alone does not prove cache hits, and the diagnostics do not isolate a single causal transport bottleneck. The results support measured offline speed improvements with preserved held-out quality and show that the current mobile pipeline misses the deployment targets. The reduced session count, fixed order, transport variation, and delay measurements conditional on delivery limit broader workflow and mobile-performance claims.
