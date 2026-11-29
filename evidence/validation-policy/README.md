# Validation policy evidence

This follow-up contains one fresh frequent-validation session and one fresh staged-validation session. Both selected candidates passed independent numerical, DAVIS quality, matched latency, and Set8 quality checks. The [report](../../VALIDATION_RESULTS.md) explains the outcomes and limits; the [summary](summary.json) retains the unrounded measurements, policy rules, environment, procedure hashes, token counts, and source identities.

Frequent submitted four revisions and completed three quick screens and paired timing evaluations. Revision 4 hit the search cutoff during numerical evaluation and was excluded. Staged submitted and evaluated four revisions. Frequent selected revision 3; staged selected revision 4. Neither used repair or fallback.

Each session directory contains per-attempt reports and an independent assessment directory. The eight patch files preserve the submitted bytes and their original SHA-256 digests. Every patch was applied to B1 in an isolated scratch directory and reconstructed both recorded source hashes. Apply patches to a tree containing the original two source files under candidate-model; the checkpoint is not included.

The [manifest](manifest.json) lists SHA-256 digests for the 72 patch and JSON files emitted by the exporter. It excludes this README and the manifest itself. Public JSON uses UTF-8 with LF newlines. Clip paths are reduced to sequence names without changing measurements or source hashes. Each Set8 receipt keeps the raw private report digest separately from the public redacted report digest.

Set8 is the assessment set already used in the original study. It was unavailable to the fresh agents, supplied no feedback, and was evaluated only after source selection froze. This archive does not represent a newly untouched test set or replicated optimization sessions. The original [formal evidence](../formal/README.md) remains separate.

Raw CLI logs, private machine paths, video/frame data, checkpoints, and local credentials are excluded. The archive passed checks for machine-user paths, email addresses, LAN addresses, and common credential patterns. Local logs and complete controller state remain under the ignored runs directory.
