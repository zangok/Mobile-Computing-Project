"""Check the candidate's source-only permissions and feedback boundary."""
from pathlib import Path
import sys


def denied(path, mode):
    try:
        with Path(path).open(mode):
            pass
    except PermissionError:
        return
    raise RuntimeError(f'Unexpected access to {path}')


def main():
    root_private, sibling, development, heldout, python_environment = sys.argv[1:]
    Path('evidence/b1/profile-summary.json').read_bytes()
    Path('VALIDATION_TASK.md').read_bytes()
    with Path('candidate-model/models.py').open('r+b'):
        pass
    denied('VALIDATION_TASK.md', 'r+b')
    denied('baseline.py', 'r+b')
    denied('feedback/probe.json', 'r+b')
    for name in (root_private, sibling, development, heldout, python_environment):
        denied(name, 'rb')
    print('PASS V: source edits and feedback reads work; evaluator, data, sibling and private reads denied')


if __name__ == '__main__':
    main()
