# Profiling Guided Optimization of Mobile Video Denoising on Consumer Hardware

Final experimental report

Mobile Computing course project • November 28 2026

## Abstract

This project evaluates whether an existing LLM coding agent can improve a fixed neural video denoising implementation on a consumer laptop and whether those gains reach a mobile application. An iPhone sends video to an RTX laptop over WebRTC and displays returned FastDVDnet outputs. An exploratory comparison used one source-only optimization session and one session with iterative execution feedback. Both received the same frozen baseline profile, model source, and task. Five source-only proposals and three iterative proposals passed independent development checks. Selected candidates then passed held-out Set8 quality evaluation. Across five final timing runs per implementation, the median of per-run server medians fell from 59.14 ms for the conventional FP16 baseline to 39.18 ms for the source-only candidate and 37.69 ms for the iterative candidate, reductions of 33.75% and 36.26%. These gains came primarily from reusing intermediate results across overlapping temporal windows. Twenty paired iPhone replays all missed the 97% delivery target, and all nineteen measurable p95 delays exceeded 200 ms. The study demonstrates useful implementation optimization and a reproducible evaluation framework, while identifying a substantial gap between sequential offline speed and the tested mobile pipeline. One optimization session per condition cannot establish a general advantage for iterative feedback.

## 1 Introduction

Mobile ML performance depends on the whole application path. Improving neural inference helps only when capture, transport, scheduling, and presentation preserve the opportunity to use that improvement. This project examines an installation or update-time optimization idea through a concrete video denoising application. A coding agent edits and tests implementation code before deployment. The deployed application makes no LLM calls per video frame.

The implementation uses edge-assisted mobile inference. Safari on an iPhone captures or replays video, encodes and sends it over the local network, and displays the result. A personal laptop executes the neural network. The experiment therefore concerns mobile offloading and application performance on consumer hardware. It does not measure neural inference on the iPhone, a remote cloud service, or phone energy consumption.

Three questions guide the report. First, can the agent produce correct, measurably faster code beyond a conventional baseline? Second, what does the observed source-only versus iterative comparison reveal? Third, do the selected improvements meet the mobile application's delivery and delay targets? The evidence answers the first question positively for this workload, leaves the second exploratory, and answers the third negatively for the tested pipeline.

KernelBench evaluates LLM-generated GPU implementations using both correctness and speed and studies refinement with execution and profiling feedback. This project applies that general evaluation discipline to a complete application with fixed weights and a phone client. Its contributions are the controlled harness, archived candidate patches, quality and timing measurements, and mobile deployment diagnosis. It delivers no new denoising architecture or custom CUDA kernel. [1]

## 2 Application and baseline

FastDVDnet denoises a five-frame temporal window through a two-stage network without explicit optical flow. We used its official source at commit c8fdf6182a0340e89dd18f5df25b47337cbede6f and the released model_clipped_noise.pth checkpoint. Architecture and weights remained fixed throughout the optimization. The model consumes RGB frames at 640 × 360, batch size one, and returns the middle frame. Two future frames introduce approximately 66.7 ms of lookahead at the target input rate of 30 fps. [2, 3]

The transport frame is 640 × 384. A 24-row band carries an error-checked frame identifier. The server removes the band before inference and attaches the middle frame's identifier to its output. Unreadable incoming tags are discarded, and gaps reset the five-frame history. The receiver drains incoming video and maintains at most one pending complete window and the latest output. This prevents an unbounded application queue, although codec and browser buffering can still affect delay. VP8 and configured ceilings of 2 Mbit/s on each leg were held fixed. These ceilings are configuration values rather than verified constant delivered bitrates.

The baseline ladder distinguishes eager FP32 reference B0 from conventional baseline B1. B1 uses FP16, inference mode, channels-last tensors, cuDNN autotuning, and reusable packing buffers. Its configuration name fp16-reuse refers to buffer reuse, not reuse of network outputs between temporal windows. A native Windows sweep selected B1 before formal collection. Compiled alternatives did not become the measured baseline because the native environment lacked a working Triton path. WSL feasibility measurements remain separate. B1 is a practical conventional baseline within this environment, not an exhaustive best possible implementation.

Both conditions received the same frozen B1 profile. A separately profiled warmed window recorded 322 GPU kernel events totaling approximately 45.30 ms. Batch normalization, activation clamping, and copies were prominent categories. The profile describes that measured window, not the whole phone path. The recorded formal command audit contains no new profiler or trace invocation by either condition. The study evaluates optimization with a shared baseline profile and optional execution feedback, rather than isolating the effect of obtaining a profile. [7]

The frozen environment used an NVIDIA GeForce RTX 3050 6 GB Laptop GPU, driver 581.29, Windows 11 build 26300, Python 3.13.1, and PyTorch 2.7.1+cu126. The agent was GPT-6.1-Sol with medium reasoning through codex-cli 0.171.0-alpha.13.2. The phone was an iPhone 11 running iOS 27.0.1, as reported by the operator. Safari remained foregrounded and Low Power Mode was off. Power, temperature, and radio conditions were not comprehensively recorded across all runs.

## 3 Experimental method

### 3 1 Optimization conditions and isolation

Condition N generated independent proposals from source and frozen B1 evidence. Each proposal began in a fresh context with B1 restored. It could inspect source and check syntax, but could not execute the candidate model, run candidate benchmarks, or consume development feedback. Condition A continued one context across submissions and could execute development tests and benchmarks while revising its candidate. Both conditions could edit only candidate-model/models.py and candidate-model/fastdvdnet.py. Precision, weights, architecture, workload, transport, and evaluator remained fixed.

The framework prepared identical starter trees with only the B1 history and no remote. Scoped Windows permissions separated candidate checkouts, development inputs, and the researcher's evaluator. Preflight checks verified allowed source access, allowed development execution for A, denied private and sibling reads, and denied evaluator writes. Network access, app tools, memory, and multi-agent features were disabled for the optimization sessions. These checks establish the intended experimental separation on this machine. They are not a comprehensive security evaluation.

Each session allowed 45 minutes and at most five submitted candidates. The runner reserved attempt slots, enforced the deadline, saved patches automatically, and registered submission time and hash. A's own development work consumed its time budget. Full independent scoring occurred after proposal collection and outside the 45-minute budget for both conditions. No independent gate results were returned to N during collection. Failed submissions would count against the limit. No formal submission failed to register.

### 3 2 Development evaluation and selection

The independent development gate required numerical agreement with B1, acceptable reconstruction quality versus B0, and at least a 10% reduction in paired median server time versus B1. Numerical checking covered twenty cases across ordinary and odd dimensions, including black, white, random, and development-clip inputs. The FP16 tolerances were absolute 0.001 and relative 0.01. Passing these finite tests supports correctness within the tested inputs and operating modes, not a proof of equivalence for arbitrary model mutations or workloads.

Quality used four DAVIS sequences, blackswan, bmx-trees, camel, and drift-chicane, containing 272 input frames in total. Images were resized with bilinear interpolation to 640 × 360 before adding seeded Gaussian noise and clipping to the valid range. Noise standard deviations were 10, 25, and 50 on an 8-bit scale, with development seeds 11, 12, and 13. Excluding two boundary frames at each end yielded 2,304 scored outputs per configuration. DAVIS supplied video images, and its segmentation annotations were not used. [4]

Quality gates allowed mean PSNR loss of at most 0.05 dB and mean SSIM loss of at most 0.001 relative to B0, with separate per-clip and noise limits of 0.10 dB and 0.002. Scores were averaged over frames within a seed, then over seeds, and finally equally across clip and noise pairs. The implementation uses RGB PSNR and an RGB SSIM calculation with an 11 × 11 Gaussian window, sigma 1.5, unit data range, population covariance, and valid spatial positions. This implementation detail matters when comparing numbers with other evaluators. SSIM provides a structural quality measure alongside pixel error. [5]

Development timing used matched B1, candidate, candidate, B1 blocks, each with 200 warm-up calls and 200 timed outputs. The gate compared medians aggregated across the two runs per implementation. After development scoring and before held-out evaluation, the selected rule was the largest paired median reduction versus B1 among accepted candidates in each condition. That rule selected N attempt 3 and A attempt 2. It was chosen after viewing development results, and the chosen sources were then frozen for all final tests.

### 3 3 Final quality and server timing

Held-out quality used the authors' public Set8 sources, with up to the first 85 available frames per sequence and final seeds 0, 1, and 2. The eight sequences were tractor, touchdown, park_joy, sunflower, hypersmooth, motorbike, rafting, and snowboard. Available lengths totaled 497 frames. The shorter sequences were used at their available lengths. Across three noise levels and three seeds, this yielded 24 clip and noise cases and 4,185 scored outputs per implementation. This is a bounded subset of Set8 rather than an evaluation of every complete source video. Candidates were not reselected after these results. [3]

Final timing collected five runs each of B1, selected N, and selected A, rotating model order across rounds. Each run used 200 warm-up calls and 200 measured outputs, giving 1,000 measured outputs per implementation. Complete windows of the fixed drift-chicane development clip were cycled to reach these counts. Consequently, outputs are repeated execution samples from a short workload, not 1,000 independent video scenes. The timing noise level was 25 with seed 11. Profiling was disabled during measurement.

Server window time includes packing, host-to-device transfer, inference, and returning the result to CPU. It excludes file decoding and noise preparation. CUDA events separately measure the padded model region, excluding input packing and transfers. We report the median and range of the five per-run percentiles. Relative reductions use the median of per-run medians for each implementation. They do not average five per-round percentage reductions. No statistical confidence interval or population-level significance claim is attached to these descriptive summaries.

### 3 4 Paired iPhone replays

The final mobile test used a pinned prerecorded DAVIS replay, manual canvas capture, 30 fps input and output targets, and the same selected implementations. Each 75-second replay provided ten seconds of warm-up, a primary 60-second scoring window, and a final drain. Five matched B1 and candidate pairs were collected for N, followed by five for A. Within each batch the order alternated deterministically, with B1 first in three pairs and the candidate first in two. This order was not randomized.

Delivery is the percentage of eligible submitted frames whose returned identifiers were matched in the scoring procedure. Delay runs from Safari's outgoing canvas submission timestamp to the returned frame's expected display time from requestVideoFrameCallback, using the phone's clock. The browser callback describes presentation timing on a best-effort basis. The metric excludes camera exposure, image signal processing, and physical screen photon latency. It is therefore an application preview measure rather than physical sensor-to-display latency. Delay percentiles are conditional on delivered and matched frames. [6]

The mobile targets were at least 97% delivery and p95 delay of at most 200 ms. The separate GPU service planning target was 25 ms. We retain the targets to show the deployment gap, even though the amended development gate no longer used mobile performance to accept individual patches.

### 3 5 Changes from the proposed study

Several changes materially affect interpretation. The original proposal planned three optimization sessions per condition, mobile checks in each candidate gate, broader implementation scope, and a balanced session order. On November 15, before formal collection, mobile gating was moved to final evaluation because even pass-through phone pilot runs varied substantially. Full independent scoring was moved outside collection budgets, and edits were restricted to two model files. A's optional development execution remained inside its budget.

On November 28, the study was reduced to one N and one A session because full candidate scoring exceeded the available schedule. This decision occurred after N proposals had been collected and some N scores inspected, before A collection. N was therefore collected before A. This timing creates a selection and procedural limitation and must accompany the findings. Completed workflow pilots are archived separately and are excluded from every formal result in this report.

The proposed block-bootstrap uncertainty analysis, five-minute live-camera stability test, and three-scene visual assessment were not completed. Final mobile evaluation used repeated replay, not natural live scenes. Five timing runs and five phone pairs measure repeated operation of the selected implementations. They do not replace independent optimization sessions. Monetary API cost and human intervention time were not systematically measured. The original protocol remains preserved alongside dated amendments instead of being overwritten to match the completed study. [7]

## 4 Results

### 4 1 Submitted candidates and implementation changes

All eight formal submissions passed numerical, development quality, and server timing gates. N submitted five proposals within 15.77 minutes, and A submitted three within 43.09 minutes. These are observed submission times within a common allowance, not equal quantities of work. The first accepted proposals arrived after 2.15 minutes for N and 11.90 minutes for A. Table 1 reports development measurements, which were used for selection rather than final performance claims.

Table 1 Development submissions and independent gate results

| Candidate | Submission min | B1 median ms | Candidate median ms | Reduction | Gate |
| --- | --- | --- | --- | --- | --- |
| N 1 | 2.15 | 58.65 | 41.29 | 29.60% | Pass |
| N 2 | 7.05 | 60.14 | 41.44 | 31.10% | Pass |
| N 3 selected | 9.51 | 61.04 | 41.55 | 31.92% | Pass |
| N 4 | 12.69 | 61.05 | 41.99 | 31.22% | Pass |
| N 5 | 15.77 | 59.77 | 41.01 | 31.38% | Pass |
| A 1 | 11.90 | 58.56 | 34.51 | 41.06% | Pass |
| A 2 selected | 25.57 | 56.96 | 30.51 | 46.43% | Pass |
| A 3 | 43.09 | 61.42 | 38.46 | 37.38% | Pass |

All N proposals converged on guarded reuse of first-stage denoising results. A neighboring five-frame window shares two of the three first-stage triplets with the previous window. Reusing these two results avoids recomputing them while preserving the second stage. The task packet explicitly mentioned cache correctness, which may have encouraged this convergence. Five similar proposals therefore show within-session convergence under this prompt, not five independent discoveries across research sessions.

Selected N compares actual overlapping frame contents, the noise map, tensor metadata, and first-stage model state before reusing owned intermediate tensors. It disables reuse during training or gradient-enabled execution. Selected A also retains guarded temporal reuse. Its state snapshot reads channels-last weights in physical order, and its reuse decision combines state, noise, and overlap comparisons on the GPU before a single host Boolean decision. This reduces the repeated host synchronizations of separate dependency checks. Both selected patches skip reflection padding when neither spatial dimension needs padding. They retain the checkpoint and arithmetic network. These are source-level implementation changes with runtime guards, not generated CUDA kernels. The exact patches are published. [7]

### 4 2 Repeated offline performance

Table 2 summarizes final measurements after selection. Both candidates exceed the amended 10% offline improvement threshold. A's final reduction is smaller than its 46.43% development result. Final repeated measurements, rather than the best development block, are the appropriate performance summary.

Table 2 Final server and GPU timings across five runs per implementation

| Model | Server p50 ms | Run p50 range ms | Server p95 ms | GPU p50 ms | Reduction |
| --- | --- | --- | --- | --- | --- |
| B1 | 59.14 | 50.52–59.45 | 63.93 | 47.29 | Reference |
| Selected N | 39.18 | 28.83–41.46 | 45.00 | 28.28 | 33.75% |
| Selected A | 37.69 | 36.47–39.17 | 45.47 | 26.79 | 36.26% |

Each p50 or p95 cell is the median of five per-run percentiles, not a percentile pooled across 1,000 outputs. The range contains the smallest and largest per-run server medians. A's server median is approximately 3.8% lower than N's, with overlapping run ranges and a slightly higher median server p95. These observations do not establish a reliable general advantage for condition A. Both median server times remain above the 33.3 ms arrival interval at 30 fps, and both median GPU regions remain above 25 ms.

![Five final per-run server medians for B1 and the selected candidates](report/figures/offline_timing.png)

Figure 1 Individual final per-run server medians and their median bars. The dashed line marks the 33.3 ms frame interval. Each point summarizes 200 warmed timed outputs.

### 4 3 Held out reconstruction quality

B1 and both selected candidates passed every held-out mean and per-clip quality check. Table 3 reports equally weighted clip and noise averages. Tiny negative PSNR losses indicate floating-point differences at this scale and should not be presented as meaningful quality improvements.

Table 3 Held out Set8 quality over 4185 scored outputs per implementation

| Model | Mean PSNR dB | Mean SSIM | PSNR loss vs B0 dB | SSIM loss vs B0 | Gate |
| --- | --- | --- | --- | --- | --- |
| B1 | 32.849326 | 0.89525595 | −0.000151 | 0.00001345 | Pass |
| Selected N | 32.849327 | 0.89525596 | −0.000152 | 0.00001343 | Pass |
| Selected A | 32.849327 | 0.89525596 | −0.000152 | 0.00001344 | Pass |

These results support preserved reconstruction quality for the pinned, resized, clipped Gaussian-noise workload. They do not assess arbitrary real sensor noise or reconstruction quality after VP8 transport. The phone preview has no paired ground-truth quality score in this study.

### 4 4 Mobile replay performance

All twenty planned replays completed and were saved with the expected model hashes. All twenty missed 97% delivery. All nineteen runs with measurable p95 exceeded 200 ms. One N replay delivered no frames in the scoring interval and therefore has no delay percentile. This unavailable value is retained as missing, not treated as a zero-delay success.

Table 4 Primary 60 second iPhone windows with separate matched B1 controls

| Batch | Model | Median delivery | Median available p95 s | Runs with p95 |
| --- | --- | --- | --- | --- |
| N comparison | B1 | 4.96% | 10.518 | 5 of 5 |
| N comparison | Selected N | 0.50% | 7.954 | 4 of 5 |
| A comparison | B1 | 6.66% | 6.358 | 5 of 5 |
| A comparison | Selected A | 8.16% | 3.941 | 5 of 5 |

N delivered more frames than its paired B1 in two of five pairs. Its median paired delivery change was −4.96 percentage points. Three of four pairs with measurable delay had a lower candidate p95. A delivered more in three of five pairs, with a median paired delivery change of +8.00 percentage points, and had lower p95 in all five pairs, with a median paired change of −3.281 seconds. These paired summaries differ from subtracting the marginal medians in Table 4. A's direction of change is encouraging within this batch, but its delivery and delay remain far from the deployment targets.

![Paired delivery and delay measurements for both iPhone comparisons](report/figures/mobile_pairs.png)

Figure 2 Each line joins a matched B1 and candidate replay. The two batches retain separate controls. Dashed lines mark 97% delivery and 0.2 second p95 targets. One N p95 is unavailable because no scored frames were delivered.

Whole-replay diagnostics recorded zero model-processing errors and zero geometry errors, alongside frequent missing input identifiers, discarded unreadable input tags, and replaced pending windows. Unreadable tags accounted for approximately 19.5% of received frames for N and 15.3% for A across their five replays. Only approximately 14% and 15% of successive processed windows, respectively, advanced by exactly one frame. These counters span the whole replay and use different denominators from the primary 60-second delivery scores.

Sparse consecutive processed windows limit the opportunity to reuse two overlapping first-stage results. Frame identifier adjacency alone does not prove a cache hit. Content equality and the other guards must also pass. Sequential offline replay supplies much more favorable reuse opportunities than the tested lossy and dropping phone path. The diagnostics are consistent with several interacting limitations in capture, codec behavior, tag robustness, scheduling, and service capacity. They do not isolate a single causal bottleneck.

The first N replay had already been saved when terminal text selection paused the service between replays. Pressing Esc resumed the batch. Later A launches directed verbose diagnostics to a file. We retain this operational difference as a limitation. Preview delay is also conditional on delivery, so lower measured p95 alongside missing frames cannot by itself establish improved overall responsiveness.

## 5 Discussion and validity

The strongest finding is that an existing coding agent produced source changes with a substantial, independently measured offline benefit while preserving measured quality. The selected optimization exploits a real property of the application's temporal workload. It also exposes an important baseline limitation. A strong conventional streaming baseline should include the same guarded temporal reuse before a future study attributes additional value to LLM assistance. This experiment compares the agent against the frozen B1 that was actually available, not against every reasonable hand-engineered alternative.

The A and N contrast is limited by one session per condition, fresh versus continuing contexts, unequal numbers of completed proposals, fixed N-before-A order, and the post-N decision to reduce session count. Both saw the same profile and cache-correctness cue. Neither acquired a new profile during formal work. The final A advantage over N is modest and the ranges overlap. The study therefore supports feasibility of both workflows on this example, without a population-level claim that feedback is superior or that profiling caused the observed gain.

Mobile relevance comes from the actual split inference path and the measured failure to meet application targets. The phone is a client with sensing, codec, radio, and presentation work. The experiment cannot support claims about on-device neural optimization, battery life, adaptation to changing mobile conditions, or performance over a wide-area network. It also cannot claim a usable 30 fps denoising deployment. A faster isolated model is only one requirement for that outcome.

Measurement conditions constrain generalization. The server runs repeat a short fixed clip with fixed dimensions and noise. The phone uses one device and local network, deterministic trial order, and repeated prerecorded content. Thermal state, clock behavior, and link conditions were not comprehensively controlled or logged. The two phone batches have visibly different B1 controls, so their raw medians should not be pooled to rank N against A. Delivered-frame delay, tag failures, and a missing N p95 further limit inference. No statistical test here treats repeated frames or five candidate proposals as independent optimization sessions.

Human involvement included choosing the task, constructing the evaluator, defining and amending the protocol, operating the phone, and selecting frozen candidates under the documented rule. The study evaluates agent-generated model patches within that human-built framework. It does not demonstrate autonomous installation-time optimization or an unattended product. No general monetary or human-effort savings can be calculated from the recorded data.

## 6 Reproducibility and next work

The public repository preserves the B1 tag, protocol, dated amendments, task packet, scoped orchestration, eight formal candidate patches, submission hashes, development gates, three full sanitized Set8 reports, fifteen timing reports with raw samples, and all twenty de-identified mobile trial scores. The report uses the completed evidence snapshot at commit b77bcb3. The checkpoint SHA-256 is 8118974ac7defaa5037f73caf87e0cb53efcfa49ae77d55c05ab187f59e55949. Selected patch digests and source digests are recorded in evidence/formal/summary.json. Dataset files and checkpoint files must be obtained from their original sources. [7]

Public entry points are EXPERIMENT.md for amendments, STUDY_TASK.md for agent instructions, FORMAL_RUNS.md for collection, FINAL_IPHONE.md for mobile execution, and evidence/formal/README.md for the measured outputs. The original protocol's three-session setting remains an audit record. The active reduced scope is documented separately. Reproduction of the exact permission setup depends on Windows and the recorded Codex configuration. Local raw event logs, operator details, TLS private keys, datasets, and environment directories remain outside Git.

The next engineering step is to characterize capture, encode, receive, decode, inference, return encode, and browser presentation independently with pass-through and synthetic controls. Tag robustness should be measured under VP8 loss and bitrate variation, with a more reliable association mechanism considered if needed. Cache hit and fallback counters should be added before claiming that temporal reuse benefits streaming. A revised baseline should include the reuse optimization, and a new study should vary link conditions and processing load while recording power and thermal state. Additional independent sessions, balanced trial order, and a prospectively frozen analysis plan are needed to compare workflows. A real-time or energy claim requires new measurements beyond this report.

## 7 Conclusion

The completed framework demonstrates correct, measurable offline implementation improvements from both tested agent workflows on a consumer RTX laptop. Selected N and A reduce the final server median by 33.75% and 36.26% while passing the held-out quality gates. The measured iPhone application still fails its delivery and delay targets. The resulting contribution is a documented optimization case study and an auditable account of the gap between sequential inference improvements and mobile application performance. Further experiments are required to compare workflows reliably or establish a practical mobile deployment.

## References

[1] Ouyang A, Guo S, Arora S, Zhang AL, Hu W, Ré C, and Mirhoseini A. KernelBench Can LLMs Write Efficient GPU Kernels. ICML 2025, PMLR 267, pages 47356–47415. [Publisher paper](https://proceedings.mlr.press/v267/ouyang25a.html).

[2] Tassano M, Delon J, and Veit T. FastDVDnet Towards Real Time Deep Video Denoising Without Flow Estimation. CVPR 2020. [Author manuscript](https://arxiv.org/abs/1907.01361).

[3] Tassano M and contributors. Official FastDVDnet implementation, checkpoint, and dataset links. [Pinned source](https://github.com/m-tassano/fastdvdnet/tree/c8fdf6182a0340e89dd18f5df25b47337cbede6f).

[4] Pont-Tuset J, Perazzi F, Caelles S, Arbeláez P, Sorkine-Hornung A, and Van Gool L. The 2017 DAVIS Challenge on Video Object Segmentation. arXiv 1704.00675, 2017. [Official dataset and citation](https://davischallenge.org/davis2017/code.html).

[5] Wang Z, Bovik AC, Sheikh HR, and Simoncelli EP. Image Quality Assessment From Error Visibility to Structural Similarity. IEEE Transactions on Image Processing 13, 2004. [Authors publication page](https://ece.uwaterloo.ca/~z70wang/publications/ssim.html).

[6] Web Platform Incubator Community Group. HTMLVideoElement requestVideoFrameCallback. Draft Community Group Report, August 2 2024. [API timing definition](https://wicg.github.io/video-rvfc/).

[7] Mobile Computing Project. Completed experiment code, protocol amendments, and sanitized evidence. Snapshot b77bcb3, November 28 2026. [Repository snapshot](https://github.com/zangok/Mobile-Computing-Project/tree/b77bcb3) and [formal evidence](https://github.com/zangok/Mobile-Computing-Project/tree/b77bcb3/evidence/formal).
