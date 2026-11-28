# Formal optimization task

Improve server processing time for the frozen `fp16-reuse` B1 configuration by at least 10% while passing the specified numerical and development quality checks. B1 is the published `b1-baseline` commit `58701dc5760e2cfa066522b18789c96fd82c6e4a`. Read its fixed measurements and profile in `evidence/b1/`.

Use 640 × 360 RGB inputs, five consecutive frames, batch size one, and the pinned FastDVDnet weights. Preserve frame ordering, noise handling, output shape, model architecture, and the FP16 configuration. Any revised arithmetic or cache must satisfy the numerical and quality tolerances in `protocol.json` over the supported inputs. A cache must return correct output when frame content, noise, input shape, device, or model state changes.

Edit only `candidate-model/models.py` and `candidate-model/fastdvdnet.py`. Both start as exact upstream B1 copies. The checkpoint, benchmark, protocol, and evaluator are researcher controlled. Submit one candidate per turn by ending with a brief explanation. The operator saves the source diff automatically. Syntax checks are available through the base Python installation. You can use `git -c core.bare=false -c core.worktree=. diff` if automatic work-tree discovery fails in the sandbox.

Each independent session lasts 45 minutes and permits at most five attempts, including failed or interrupted turns. The runner stops active work at the deadline. A turn without a saved nonempty allowed patch counts as a failed attempt. A repeated identical patch still counts. Read only the supplied source, evidence, and approved development inputs.

For condition N, make one proposal from the frozen B1 source and evidence. Use a fresh context for every proposal. Submit without executing the model or candidate benchmarks. The researcher scores the collected proposals after the session closes.

For condition A, use one continuing context to inspect, profile, benchmark, and revise against the approved development inputs. Use the provided `runs/pilot_benchmark.py` runner with a new report filename for each timing run. It defaults to 200 warm-up calls and 200 timed outputs. You may invoke the supplied numerical and DAVIS evaluators on the development inputs. End each turn after one submitted revision so the operator can save it.

Independent scoring uses numerical checks against B1 and all four pinned DAVIS development clips against B0. An accepted candidate must pass both correctness gates and reduce median server time by at least 10% across at least two fresh matched timing pairs. Held-out quality and paired iPhone replay happen after formal candidate selection.
