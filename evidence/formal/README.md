# Formal development results

The reduced comparison contains one N session with five submissions and one A session with three submissions. All eight submissions passed numerical checks, DAVIS quality, and the 10% paired timing threshold. The scope amendment and its timing are documented in [the experiment run sheet](../../EXPERIMENT.md).

The [summary](summary.json) includes the independent gate results, original patch hashes, relative submission times, and selected source hashes. Candidate selection uses the largest paired median reduction versus B1 among accepted proposals in each condition. N attempt 3 and A attempt 2 were selected after development scoring and before final quality evaluation. The selected implementations and measured paired timings describe these two sessions. Independent session-to-session consistency remains unmeasured.

The original patches apply to the upstream source hashes in the published B1 manifest. Raw logs and full evaluator reports are retained under the ignored local `runs/formal/` directory. Set8, final repeated timing, and paired iPhone evaluation follow this snapshot.
