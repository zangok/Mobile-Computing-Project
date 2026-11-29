# Formal development results

The reduced comparison contains one N session with five submissions and one A session with three submissions. All eight submissions passed numerical checks, DAVIS quality, and the 10% paired timing threshold. The scope amendment and its timing are documented in [the experiment run sheet](../../EXPERIMENT.md).

The [summary](summary.json) includes the independent gate results, original patch hashes, relative submission times, and selected source hashes. Candidate selection uses the largest paired median reduction versus B1 among accepted proposals in each condition. N attempt 3 and A attempt 2 were selected after development scoring and before final quality evaluation. The selected implementations and measured paired timings describe these two sessions. Independent session-to-session consistency remains unmeasured.

The original patches apply to the upstream source hashes in the published B1 manifest. Raw logs and full development evaluator reports are retained under the ignored local `runs/formal/` directory.

B1 and both selected candidates passed held-out Set8 quality. The full reports retain numerical scores, model hashes, seeds, and frame counts, with machine-specific clip paths replaced by sequence names. Each report contains 24 clip/noise cases and 4,185 scored windows. The reports are [B1](set8-B1.json), [N](set8-n-01.json), and [A](set8-a-01.json).

The [final timing summary](timing-summary.json) and fifteen reports in `timing/` contain five runs and 1,000 timed outputs per model. Median per-run server medians are 59.14 ms for B1, 39.18 ms for N, and 37.69 ms for A. Final reductions are 33.75% for N and 36.26% for A, with overlapping per-run latency ranges.

The [paired iPhone evidence](iphone-summary.json) contains all twenty replay scores, matched changes, and de-identified pipeline diagnostics from an iPhone 11 on iOS 27.0.1. Both five-pair batches completed. Delivery was low and delays were high for B1 and the candidates. Every replay missed the 97% delivery target, and every measurable p95 exceeded 200 ms. One N replay delivered no scored frames and has no p95. Frequent input gaps, unreadable incoming tags, and a low fraction of consecutive processed windows limit conclusions about transferring temporal reuse speedups to the live mobile pipeline. Raw event logs and the local backup remain outside Git.
