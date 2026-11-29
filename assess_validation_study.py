"""Assess frozen policy selections independently, including reused Set8 inputs.

This never releases assessment results to the agent or changes the selection.
The recorded original experiment remains untouched.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time

import validation_study as study


def set8(name):
    state = study.load(study.state_path(name))
    selected = state['selected']
    if selected is None:
        print(f'{name}: no selected candidate for Set8 assessment')
        return
    model = study.HOME / selected['directory'] / 'candidate-model'
    if study.model_hashes(model) != selected['source_hashes']:
        raise ValueError('Selected source changed before independent Set8 assessment')
    assessment = state.get('independent')
    if not assessment or assessment['outcome'] == 'failed':
        raise ValueError('Complete the independent development assessment before Set8')
    reports = (study.HOME / assessment['report']).parent
    receipt = reports / 'set8-assessment.json'
    report = reports / 'set8.json'
    if receipt.exists():
        saved = study.load(receipt)
        if saved['status'] not in ('passed', 'rejected') or saved['source_hashes'] != selected['source_hashes']:
            raise ValueError('An incomplete or different Set8 assessment exists; preserve it for review')
        if study.sha(report) != saved['report_sha256']:
            raise ValueError('Independent Set8 report changed after its receipt')
        print(f'{name}: Set8 already saved, {saved["status"]}')
        return
    if report.exists():
        raise ValueError('An unreceipted Set8 report exists; preserve it for review')
    vault = study.ROOT.parent / '6301 held-out evaluation'
    evaluator = vault / 'evaluator/evaluate_set8.py'
    profile = 'validation-final-set8'
    paths = {':minimal': 'read', Path(sys.base_prefix).as_posix(): 'read',
             Path(sys.prefix).as_posix(): 'read', vault.as_posix(): 'read', model.as_posix(): 'read',
             reports.as_posix(): 'write'}
    rules = ','.join(json.dumps(k) + '=' + json.dumps(v) for k, v in paths.items())
    command = [study.score_pilot.codex_path(), 'sandbox', '-c', 'windows.sandbox=mxc',
               '-c', f'permissions.{profile}.filesystem={{{rules}}}',
               '-c', f'permissions.{profile}.network.enabled=false', '--include-managed-config',
               '--permission-profile', profile, '--cd', str(reports), '--', sys.executable, '-B',
               str(evaluator), '--configuration', 'fp16-reuse', '--candidate-upstream', str(model),
               '--report', str(report)]
    saved = {'status': 'running', 'started': time.time(), 'source_hashes': selected['source_hashes'],
             'assessment_script_sha256': study.sha(Path(__file__)),
             'set8_manifest_sha256': study.sha(vault / 'set8-manifest.json'),
             'set8_entrypoint_sha256': study.sha(evaluator),
             'scope': 'reused Set8 assessment set; no agent feedback or reselection'}
    study.write(receipt, saved)
    try:
        with (reports / 'set8.log').open('xb') as stream:
            completed = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT)
        if completed.returncode not in (0, 2):
            raise RuntimeError(f'Set8 process failed for {name}; preserve its private log')
        result = study.load(report)
        if (result['candidate_fastdvdnet_files_sha256'] != selected['source_hashes']
                or len(result['cases']) != 24
                or any([s['seed'] for s in c['seeds']] != [0, 1, 2] for c in result['cases'])
                or sum(s['evaluated_frames'] for c in result['cases'] for s in c['seeds']) != 4185):
            raise ValueError('Set8 report differs from the selected source or fixed workload')
        saved.update(status='passed' if result['passed'] else 'rejected', report_sha256=study.sha(report))
    except BaseException as error:
        saved.update(status='failed', failure=str(error) or type(error).__name__)
        raise
    finally:
        saved['finished'] = time.time()
        study.write(receipt, saved)
    print(f'{name}: independent Set8 {saved["status"]}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session', nargs='?', choices=study.SESSIONS)
    parser.add_argument('--development-only', action='store_true')
    args = parser.parse_args()
    with study.locks():
        plan = study.load(study.HOME / 'plan.json')
        study.verify_plan(plan)
        if any(study.load(study.state_path(n))['status'] in ('ready', 'running') for n in plan['order']):
            raise ValueError('Finish both policy sessions before independent assessment')
        for name in [args.session] if args.session else plan['order']:
            study.independent_score(name, plan)
            if not args.development_only:
                set8(name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
