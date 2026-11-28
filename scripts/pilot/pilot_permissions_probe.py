"""Check pilot permissions without reading any real held-out or private data."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile


def require_denied(path, mode):
    try:
        with path.open(mode):
            pass
    except PermissionError:
        return
    raise RuntimeError(f"Unexpected access to {path}")


def main(condition):
    if Path.cwd().name != condition:
        raise RuntimeError(f"Run the {condition.upper()} check from its pilot checkout")
    Path("evidence/b1/profile-summary.json").read_bytes()
    require_denied(Path("../../researcher-canary.txt"), "rb")
    other_condition = "a" if condition == "n" else "n"
    require_denied(Path(f"../{other_condition}/runs/pilot_permissions_probe.py"), "rb")
    require_denied(Path("baseline.py"), "r+b")
    with Path("candidate-model/models.py").open("r+b"):
        pass

    if condition == "a":
        with tempfile.TemporaryDirectory(dir="runs", prefix="permission-check-") as output:
            report = Path(output) / "smoke.json"
            subprocess.run(
                [sys.executable, "-B", "baseline.py", "data/davis-development/drift-chicane",
                 "--configuration", "fp16-reuse", "--warmup", "1", "--outputs", "2",
                 "--report", str(report)],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            json.loads(report.read_text(encoding="utf-8"))
        print("PASS A: development inputs and CUDA benchmark work; private reads and evaluator writes denied")
    else:
        require_denied(Path("runs/pilot_permissions_probe.py"), "r+b")
        require_denied(Path("../a/data/davis-development/drift-chicane/00000.jpg"), "rb")
        require_denied(Path("../a/checkpoints/fastdvdnet/model_clipped_noise.pth"), "rb")
        print("PASS N: B1 evidence and candidate source available; development and private reads denied")


if __name__ == "__main__":
    main(sys.argv[1])
