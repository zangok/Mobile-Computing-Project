"""Score saved pilot patches with the frozen researcher-side evaluator."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

import candidate_gate
import pilot_ledger
from baseline import frame_paths
from prepare_davis import sequence_digest

ROOT = Path(__file__).resolve().parent
RUNS = ROOT / "runs"
REFERENCE = ROOT / "checkpoints/fastdvdnet"
DEVELOPMENT = ROOT / "data/davis-development"
EVALUATORS = ("baseline.py", "pipeline.py", "protocol.json", "quality.py", "validate_model.py", "candidate_gate.py")
MODEL_FILES = ("models.py", "fastdvdnet.py", "model_clipped_noise.pth")
PUBLISHED_B1 = "58701dc5760e2cfa066522b18789c96fd82c6e4a"


def codex_path():
    binary = shutil.which("codex.exe") or shutil.which("codex")
    if binary:
        return binary
    location = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-Command",
         "(Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1).InstallLocation"],
        text=True,
    ).strip()
    binary = Path(location) / "app/resources/codex.exe"
    if not location or not binary.is_file():
        raise ValueError("The Windows Codex CLI is required to run the scoring sandbox")
    return str(binary)


def checked_inputs(manifest):
    for name in (*EVALUATORS, "development-clips.json", "b1-manifest.json"):
        published = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{PUBLISHED_B1}:{name}"])
        if (ROOT / name).read_bytes() != published:
            raise ValueError(f"Evaluator input differs from the published B1 checkout: {name}")
    for name in MODEL_FILES:
        if hashlib.sha256((REFERENCE / name).read_bytes()).hexdigest() != manifest["fastdvdnet_files_sha256"][name]:
            raise ValueError(f"Frozen B1 model file differs from its manifest: {name}")
    clips = []
    for row in candidate_gate.load(ROOT / "development-clips.json")["clips"]:
        clip = DEVELOPMENT / row["name"]
        frames = frame_paths(clip)
        if len(frames) != row["frames"] or sequence_digest(frames) != row["ordered_frame_sha256"]:
            raise ValueError(f"Development sequence differs from its manifest: {clip.name}")
        clips.append(clip)
    return clips


def stage(run, patch=None, digest=None):
    evaluator = run / "evaluator"
    evaluator.mkdir()
    for name in EVALUATORS:
        shutil.copyfile(ROOT / name, evaluator / name)
    model = run / "candidate-model"
    model.mkdir()
    for name in MODEL_FILES:
        shutil.copyfile(REFERENCE / name, model / name)
    if patch is None:
        return model
    if hashlib.sha256(patch.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Patch checksum differs from the ledger: {patch.name}")
    git = ["git", "-C", str(ROOT), "apply"]
    stats = subprocess.check_output([*git, "--numstat", "-z", str(patch)]).split(b"\0")
    allowed = pilot_ledger.PILOT_MODEL_FILES
    paths = {entry.split(b"\t", 2)[-1] for entry in stats if entry}
    if not paths or paths - allowed:
        raise ValueError(f"Patch has edits outside the two model files: {patch.name}")
    args = [*git, f"--directory={run.relative_to(ROOT).as_posix()}", str(patch)]
    if subprocess.run([*args, "--check"], capture_output=True).returncode:
        # The recovered submission is a canonical LF diff against the original CRLF source.
        recovery = RUNS / "codex-pilot-preflight/logs/n-pilot-attempt-02-recovery.json"
        if not recovery.is_file() or candidate_gate.load(recovery)["recovered_sha256"] != digest:
            subprocess.run([*args, "--check"], check=True)
        args.append("--ignore-space-change")
    subprocess.run(args, check=True)
    return model


def sandbox(binary, run):
    def toml_path(path):
        return json.dumps(Path(path).as_posix())

    profile = "study-pilot-scorer"
    read_paths = (Path(sys.base_prefix), Path(sys.prefix), REFERENCE, DEVELOPMENT)
    rules = ["\":minimal\"='read'", *(f"{toml_path(path)}='read'" for path in dict.fromkeys(read_paths)),
             f"{toml_path(run)}={{'.'='read','reports'='write'}}"]
    return [binary, "sandbox", "-c", "windows.sandbox=mxc",
            "-c", f"permissions.{profile}.filesystem={{{','.join(rules)}}}",
            "-c", f"permissions.{profile}.network.enabled=false", "--include-managed-config",
            "--permission-profile", profile, "--cd", str(run), "--", sys.executable, "-B"]


def evaluate(command, script, label, arguments, *, output, acceptable=(0,)):
    log = output / f"{label}.log"
    print(f"  {label}", flush=True)
    with log.open("wb") as stream:
        result = subprocess.run([*command, str(output.parent / "evaluator" / script), *map(str, arguments)],
                                stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode not in acceptable:
        return log
    return None


def timing(command, reference, clip, label, reports, manifest, protocol, *, smoke=False):
    timing_settings = protocol["timing"]
    warmup = 1 if smoke else timing_settings["model_warmup_calls"]
    count = 2 if smoke else timing_settings["candidate_timed_outputs"]
    return evaluate(command, "baseline.py", label,
                    (clip, "--upstream", reference, "--configuration", manifest["configuration"],
                     "--warmup", warmup, "--outputs", count, "--repeat-windows",
                     "--report", reports / f"{label}.json"), output=reports)


def score(command, model, clips, reports, manifest, protocol):
    configuration = manifest["configuration"]
    numerical = reports / "numerical.json"
    failure = evaluate(command, "validate_model.py", "numerical",
                       ("--upstream", REFERENCE, "--candidate-upstream", model, "--configuration", configuration,
                        "--development", *clips, "--report", numerical), acceptable=(0, 2), output=reports)
    if failure:
        return "failed", failure
    clip = next(path for path in clips if path.name == "drift-chicane")
    for label, upstream in (("b1-1", REFERENCE), ("candidate-1", model),
                            ("candidate-2", model), ("b1-2", REFERENCE)):
        failure = timing(command, upstream, clip, label, reports, manifest, protocol)
        if failure and upstream == REFERENCE:
            raise RuntimeError(f"B1 timing failed. Check the evaluator log {failure}")
        if failure:
            return "failed", failure
    quality = reports / "quality.json"
    failure = evaluate(command, "quality.py", "davis-quality",
                       (*clips, "--upstream", REFERENCE, "--candidate-upstream", model,
                        "--candidate", configuration, "--report", quality), acceptable=(0, 2), output=reports)
    if failure:
        return "failed", failure
    result = candidate_gate.compare(
        [candidate_gate.load(reports / f"b1-{i}.json") for i in (1, 2)],
        [candidate_gate.load(reports / f"candidate-{i}.json") for i in (1, 2)],
        candidate_gate.load(numerical), candidate_gate.load(quality), protocol,
    )
    gate = reports / "gate.json"
    gate.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"  B1 {result['reference_server_ms']:.1f} ms, candidate {result['candidate_server_ms']:.1f} ms", flush=True)
    return ("accepted" if result["accepted"] else "rejected"), gate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session")
    parser.add_argument("--ledger", type=Path, default=RUNS / "pilot-ledger.sqlite")
    parser.add_argument("--attempt", type=int)
    parser.add_argument("--check", action="store_true", help="Verify the sandbox and stage one patch without scoring")
    args = parser.parse_args()
    try:
        manifest = candidate_gate.load(ROOT / "b1-manifest.json")
        protocol = candidate_gate.load(ROOT / "protocol.json")
        clips = checked_inputs(manifest)
        binary = codex_path()
        ledger_path = args.ledger.resolve()
        if not ledger_path.is_file():
            raise ValueError("Pilot ledger is missing")
        with sqlite3.connect(ledger_path) as db:
            db.row_factory = sqlite3.Row
            current = db.execute("SELECT * FROM sessions WHERE id=?", (args.session,)).fetchone()
            if current is None:
                raise ValueError(f"Unknown ledger session: {args.session}")
            attempts = pilot_ledger.summary(db, args.session)["attempts"]
            if current["condition"] == "N" and not args.check and time.time() < current["deadline"] and len(attempts) < current["limit_count"]:
                raise ValueError("Finish N proposal collection before scoring")
            pending = [row for row in attempts if row["outcome"] is None and args.attempt in (None, row["attempt"])]
            for row in pending[:1] if args.check else pending:
                number = row["attempt"]
                name = f"{args.session}-{number:02d}"
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                run = ledger_path.parent / "pilot-scores" / name / stamp
                reports = run / "reports"
                reports.mkdir(parents=True)
                model = stage(run, ledger_path.parent / f"{name}.patch", row["revision"])
                command = sandbox(binary, run)
                print(f"{name}  {reports}", flush=True)
                if args.check:
                    smoke = timing(command, REFERENCE, clips[-1], "b1-smoke", reports, manifest, protocol, smoke=True)
                    if smoke:
                        raise RuntimeError(f"B1 smoke check failed. See {smoke}")
                    print("Staging and B1 CUDA smoke check passed. Ledger unchanged.", flush=True)
                    return 0
                outcome, evidence = score(command, model, clips, reports, manifest, protocol)
                pilot_ledger.record(db, args.session, number, outcome, evidence)
                db.commit()
                print(f"  {outcome}  {evidence}", flush=True)
            if not pending:
                print("No pending submissions matched.", flush=True)
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
