"""Probe formal session access with synthetic researcher and sibling files."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile


def denied(path, mode):
    try:
        with Path(path).open(mode):
            pass
    except PermissionError:
        return
    raise RuntimeError(f"Unexpected {mode} access to {path}")


def main():
    condition, outside, sibling = sys.argv[1:]
    Path('evidence/b1/profile-summary.json').read_bytes()
    denied(outside, 'rb')
    denied(sibling, 'rb')
    denied('baseline.py', 'r+b')
    with Path('candidate-model/models.py').open('r+b'):
        pass
    if condition == 'A':
        with tempfile.TemporaryDirectory(dir='runs', prefix='probe-') as folder:
            report = Path(folder) / 'smoke.json'
            subprocess.run([sys.executable, '-B', 'baseline.py', 'data/davis-development/drift-chicane',
                            '--configuration', 'fp16-reuse', '--warmup', '1', '--outputs', '2',
                            '--report', str(report)], check=True, stdout=subprocess.DEVNULL)
            json.loads(report.read_text(encoding='utf-8'))
    else:
        denied('runs/study_probe.py', 'r+b')
    print(f'PASS {condition}: scoped inputs and edits work; researcher and sibling reads denied')


if __name__ == '__main__':
    main()
