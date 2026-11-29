"""A small numerical screen for adjacent windows and cache invalidation.

This supplements the frozen 20-case validator. It is not a full quality gate.
"""
import argparse
import json
from pathlib import Path
import torch

from baseline import load_configuration, set_backend
from validate_model import agreement


def run(reference_path, candidate_path):
    device = torch.device('cuda')
    reference, ref_call, dtype, _, execution = load_configuration(reference_path, device, 'fp16-reuse')
    candidate, cand_call, _, _, _ = load_configuration(candidate_path, device, 'fp16-reuse')
    set_backend('fp16-reuse')
    generator = torch.Generator().manual_seed(71)
    frames = torch.rand((10, 3, 180, 320), generator=generator).to(device=device, dtype=dtype)
    sigma = torch.full((1, 1, 180, 320), 25 / 255, device=device, dtype=dtype)
    rows = []

    def check(label, packed, noise):
        saved = packed.clone()
        saved_noise = noise.clone()
        expected = ref_call(reference, packed, noise)
        actual = cand_call(candidate, packed, noise)
        result = agreement(expected, actual, tuple(expected.shape), .001, .01)
        result['inputs_unchanged'] = bool(torch.equal(saved, packed) and torch.equal(saved_noise, noise))
        result['passed'] &= result['inputs_unchanged']
        rows.append({'case': label, **result})

    with execution():
        # Own one staging buffer and overwrite it, as in the server path.
        packed = torch.empty((1, 15, 180, 320), device=device, dtype=dtype,
                             memory_format=torch.channels_last)
        for start in (0, 1, 2, 4, 5):
            packed.copy_(frames[start:start + 5].reshape(1, 15, 180, 320))
            check(f'window-{start}', packed, sigma)
        changed = packed.clone()
        changed[:, 0, 0, 0] = 1 - changed[:, 0, 0, 0]
        check('same-buffer-content-change', changed, sigma)
        check('noise-change', changed, sigma * 1.1)
        # Identical edits on both models must invalidate a cached dependency.
        for model in (reference, candidate):
            with torch.no_grad():
                next(model.temp1.parameters()).add_(.001)
        check('first-stage-weight-change', changed, sigma * 1.1)
    return {'passed': all(row['passed'] for row in rows), 'cases': rows,
            'scope': 'quick synthetic numerical screen, not full reconstruction quality'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', type=Path, required=True)
    parser.add_argument('--candidate', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.reference, args.candidate)
    args.report.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
