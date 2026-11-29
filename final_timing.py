"""Collect five matched timing rounds for B1 and the frozen final candidates."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import msvcrt
from pathlib import Path
import shutil
from statistics import median
import subprocess

import score_pilot

ROOT = Path(__file__).resolve().parent
FINAL = ROOT / 'runs/final-selection'


def write_json(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def verified_report(path, expected, protocol):
    report = score_pilot.candidate_gate.load(path)
    settings = protocol['timing']
    if (report['fastdvdnet_files_sha256'] != expected or report['configuration'] != 'fp16-reuse'
            or report['warmup_outputs'] != settings['model_warmup_calls']
            or report['timed_outputs'] != settings['candidate_timed_outputs']
            or not report['repeated_windows']):
        raise ValueError(f'Timing report differs from the fixed workload: {path}')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify final model staging with a B1-only smoke run')
    args = parser.parse_args()
    try:
        manifest = score_pilot.candidate_gate.load(ROOT / 'b1-manifest.json')
        protocol = score_pilot.candidate_gate.load(ROOT / 'protocol.json')
        selection = score_pilot.candidate_gate.load(FINAL / 'selection.json')
        clips = score_pilot.checked_inputs(manifest)
        models = {'B1': {'upstream': score_pilot.REFERENCE, 'hashes': manifest['fastdvdnet_files_sha256']}}
        models.update({row['session']: {'upstream': ROOT / row['upstream'], 'hashes': row['files_sha256']}
                       for row in selection['candidates']})
        for label, model in models.items():
            for filename, expected in model['hashes'].items():
                if hashlib.sha256((model['upstream'] / filename).read_bytes()).hexdigest() != expected:
                    raise ValueError(f'The frozen model changed: {label}/{filename}')
        binary = score_pilot.codex_path()
        labels = list(models)
        rounds = protocol['timing']['final_gpu_runs']
        index_path = FINAL / 'timing-index.json'
        state = (score_pilot.candidate_gate.load(index_path) if index_path.exists() else
                 {'model_hashes': {key: value['hashes'] for key, value in models.items()}, 'reports': {key: [] for key in labels}})
        if state['model_hashes'] != {key: value['hashes'] for key, value in models.items()}:
            raise ValueError('The selected models differ from the existing final timing batch')
        lock_path = ROOT / 'runs/formal/runner.lock'
        with lock_path.open('a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            for number in range(rounds):
                offset = number % len(labels)
                order = labels[offset:] + labels[:offset]
                for label in order:
                    if len(state['reports'][label]) > number:
                        verified_report(ROOT / state['reports'][label][number], models[label]['hashes'], protocol)
                        continue
                    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
                    run = FINAL / 'timing' / label / f'{number + 1:02d}-{stamp}'
                    reports = run / 'reports'
                    reports.mkdir(parents=True)
                    staged = score_pilot.stage(run)
                    for filename in score_pilot.MODEL_FILES:
                        shutil.copyfile(models[label]['upstream'] / filename, staged / filename)
                    command = score_pilot.sandbox(binary, run)
                    clip = next(path for path in clips if path.name == 'drift-chicane')
                    print(f'{label}, round {number + 1}/{rounds}', flush=True)
                    failure = score_pilot.timing(command, staged, clip, 'timing', reports,
                                                manifest, protocol, smoke=args.check)
                    if failure:
                        raise RuntimeError(f'Timing failed. See {failure}')
                    if args.check:
                        print('B1 smoke timing passed. Final measurements have not started.', flush=True)
                        return 0
                    path = reports / 'timing.json'
                    verified_report(path, models[label]['hashes'], protocol)
                    state['reports'][label].append(path.relative_to(ROOT).as_posix())
                    write_json(index_path, state)
        loaded = {label: [verified_report(ROOT / path, models[label]['hashes'], protocol)
                          for path in state['reports'][label]] for label in labels}
        # Enforce the same workload and hardware across all 15 completed reports.
        reference = loaded['B1']
        summary = {'scope': 'final repeated server timing', 'runs_per_model': rounds,
                   'outputs_per_model': rounds * protocol['timing']['candidate_timed_outputs'],
                   'aggregation': 'Median and range of the five per-run latency percentiles', 'models': {}}
        if summary['outputs_per_model'] < protocol['timing']['final_gpu_minimum_outputs']:
            raise ValueError('The final batch contains too few timed outputs')
        for label, reports in loaded.items():
            base, candidate = score_pilot.candidate_gate.timing_medians(reference, reports,
                protocol['timing']['candidate_timed_outputs'], protocol['timing']['model_warmup_calls'])
            entry = {'paired_median_reduction_fraction': 1 - candidate / base, 'server_window_ms': {}}
            for field in ('server_window_ms', 'gpu_region_ms'):
                entry[field] = {}
                for percentile in ('p50', 'p95'):
                    values = [row[field][percentile] for row in reports]
                    entry[field][percentile] = {'median': median(values), 'min': min(values), 'max': max(values)}
            summary['models'][label] = entry
            print(f'{label}: median of run medians {candidate:.2f} ms, paired reduction {100 * (1 - candidate / base):.1f}%', flush=True)
        write_json(FINAL / 'timing-summary.json', summary)
        print('Final timing batch complete. Saved 1,000 timed outputs per model.', flush=True)
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
