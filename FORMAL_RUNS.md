# Formal experiment commands

Run commands from the project root in Windows PowerShell or PowerShell 7, with the laptop plugged in and unrelated GPU work closed. The runner uses the existing native CUDA environment. The six sessions start from the same original B1 model files and fixed task packet, using GPT-6.1 Sol with Medium reasoning.

## Prepare and verify without starting a timer

```powershell
& .\study.ps1 prepare
& .\study.ps1 check
& .\study.ps1 verify n-01
& .\study.ps1 verify a-01
& .\study.ps1 status
```

`prepare` creates six independent local checkouts under `runs/formal/checkouts/`, a frozen plan, and a separate formal ledger. It copies only the B1 history into each checkout and removes the remote. The model source, task packet, and starter Git tree are identical. A receives the pinned development frames, checkpoint, and runner. Researcher results, pilot patches, and held-out inputs stay outside these checkouts. `check` probes filesystem permissions and runs a short B1 CUDA check for each A environment. `verify` checks the actual model tool path in an untimed disposable context. Run the first N and A verification again after a client update if the previous verification used a different version.

## Collect proposals

Use the predetermined order `n-01`, `a-01`, `a-02`, `n-02`, `n-03`, `a-03`. Begin with the first session. Each invocation runs one proposal turn.

```powershell
& .\study.ps1 run n-01
& .\study.ps1 status
```

Repeat `run n-01` until the session has five attempts or its 45-minute window closes. The first invocation starts its timer after the direct environment check. Subsequent turns share that deadline. The runner saves each patch and event log immediately, registers it in the formal ledger, and restores the original source before the next N proposal. The proposal contexts are fresh. Save and reset commands are automatic.

For A, use the same command throughout that session. Each invocation resumes its saved context with the current candidate and development reports. The timer includes the time between invocations. Run the next turn promptly after reviewing the submission message. Independent full scoring follows collection, and A can use the approved development evaluator during collection.

```powershell
& .\study.ps1 run a-01
& .\study.ps1 status
```

Failed, interrupted, empty, and repeated proposals consume attempts. A slot is reserved before the model starts. A successful patch is timestamped when the runner observes `turn.completed`. The runner stops work at the deadline and retains unfinished work and a failure log. An unexpected crash that leaves a turn marked running requires review of its existing log before recovery. Every invocation serializes through a researcher lock to keep GPU evaluation and optimization from overlapping.

## Score completed sessions

Once collection for a session has closed, score it independently. Completed results are skipped on rerun. The scorer verifies model and input hashes, runs numerical correctness and DAVIS quality, and collects fresh B1/candidate timing pairs. Each timing run uses 200 warm-up calls and 200 outputs. The timing order reverses in the second pair.

```powershell
& .\study.ps1 score n-01
& .\study.ps1 score a-01
& .\study.ps1 status
```

Substitute the other session IDs as their collection completes. Full scoring and candidate selection precede held-out Set8 and paired iPhone testing. Those final evaluations use the selected formal candidates.

## Formal choices recorded before collection

The allowed edit scope remains the two original model files used in the pilot, and it applies equally to N and A. The fixed scope defines the implementation search space for the paper. Exact temporal reuse is eligible when all numerical and quality checks pass on the supported inputs. The matched timings are the development speed criterion. Final mobile replay measures whether that gain survives camera transport and display.

The order above alternates which condition runs first across pairs as far as three pairs permit. Every session starts from B1 independently. The pilot findings and recovered pilot submissions remain outside formal results. Formal sessions use `runs/formal/ledger.sqlite`, while pilots retain `runs/pilot-ledger.sqlite`.

The files listed in the generated plan are frozen by SHA-256 before collection. A procedure change requires review of the plan and any already collected trials. The base model identifier is fixed, and local client and runtime metadata are recorded with the preparation. Service-side model revisions may change behind the same model identifier.
