# Formal development results

The reduced comparison contains one N session with five submissions and one A session with three submissions. All eight submissions passed numerical checks, DAVIS quality, and the 10% paired timing threshold. The scope amendment and its timing are documented in [the experiment run sheet](../../EXPERIMENT.md).

The [summary](summary.json) includes the independent gate results, original patch hashes, relative submission times, and selected source hashes. Candidate selection uses the largest paired median reduction versus B1 among accepted proposals in each condition. N attempt 3 and A attempt 2 were selected after development scoring and before final quality evaluation. The selected implementations and measured paired timings describe these two sessions. Independent session-to-session consistency remains unmeasured.

The original patches apply to the upstream source hashes in the published B1 manifest. Raw logs and full development evaluator reports are retained under the ignored local `runs/formal/` directory.

B1 and both selected candidates passed held-out Set8 quality. The full reports retain numerical scores, model hashes, seeds, and frame counts, with machine-specific clip paths replaced by sequence names. Each report contains 24 clip/noise cases and 4,185 scored windows. The reports are [B1](set8-B1.json), [N](set8-n-01.json), and [A](set8-a-01.json).

The [final timing summary](timing-summary.json) and fifteen reports in `timing/` contain five runs and 1,000 timed outputs per model. Median per-run server medians are 59.14 ms for B1, 39.18 ms for N, and 37.69 ms for A. Final reductions are 33.75% for N and 36.26% for A, with overlapping per-run latency ranges. Paired iPhone evaluation remains pending.
