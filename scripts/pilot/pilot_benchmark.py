"""Time the A checkout's current candidate on the pinned development workload."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()

    runs = Path("runs").resolve()
    report = args.report.resolve()
    if not report.is_relative_to(runs) or report.exists() or report.suffix != ".json":
        parser.error("Choose a new .json report path under runs/")

    with tempfile.TemporaryDirectory(dir=runs, prefix="candidate-") as candidate:
        for filename in ("models.py", "fastdvdnet.py"):
            shutil.copyfile(Path("candidate-model") / filename, Path(candidate) / filename)
        checkpoint = "model_clipped_noise.pth"
        shutil.copyfile(Path("checkpoints/fastdvdnet") / checkpoint, Path(candidate) / checkpoint)

        warmup, outputs = (1, 2) if args.smoke else (200, 200)
        subprocess.run(
            [sys.executable, "-B", "baseline.py", "data/davis-development/drift-chicane",
             "--upstream", candidate, "--configuration", "fp16-reuse", "--warmup", str(warmup),
             "--outputs", str(outputs), "--repeat-windows", "--report", str(report)],
            check=True,
        )


if __name__ == "__main__":
    main()
