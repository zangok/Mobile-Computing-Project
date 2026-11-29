"""Publish de-identified completed follow-up evidence, without private event logs."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import validation_study as study


def clean(value):
    if isinstance(value, dict):
        return {key: Path(item.replace('\\', '/')).name if key == 'clip' and isinstance(item, str) else clean(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [clean(item) for item in value]
    return value


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Stable UTF-8/LF bytes keep public report digests valid after Git checkout.
    path.write_bytes((json.dumps(clean(value), indent=2, allow_nan=False) + '\n').encode('utf-8'))


def token_usage(attempt):
    totals = {}
    if not attempt.get('agent_log'):
        return totals
    for line in (study.HOME / attempt['agent_log']).read_text(encoding='utf-8').splitlines():
        event = json.loads(line).get('event', {})
        if event.get('type') == 'turn.completed':
            for key, value in event.get('usage', {}).items():
                if key.endswith('_tokens') and isinstance(value, int):
                    totals[key] = totals.get(key, 0) + value
    return totals


def checked_patch(patch, expected_hash):
    if hashlib.sha256(patch).hexdigest() != expected_hash:
        raise ValueError('Candidate patch differs from its saved digest')
    if re.search(rb'(?i)[a-z]:[\\/]+Users[\\/]', patch) or b'PRIVATE KEY' in patch:
        raise ValueError('Candidate patch contains a private-path or credential pattern')
    return patch


def export(destination):
    plan = study.load(study.HOME / 'plan.json')
    study.verify_plan(plan)
    states = [study.load(study.state_path(name)) for name in plan['order']]
    if any(state['status'] in ('ready', 'running') for state in states):
        raise ValueError('Finish or record interrupted sessions before publishing results')
    if any(state['selected'] and 'independent' not in state for state in states):
        raise ValueError('Complete selected-candidate independent assessment before publishing results')
    if destination.exists():
        raise ValueError('Choose a new evidence directory; never overwrite a published result')
    destination.mkdir(parents=True)
    summary = {'scope': 'One fresh frequent session and one fresh staged session',
               'procedure_commit': plan['procedure_checkout_commit'],
               'original_results_commit': plan['original_results_commit'],
               'baseline_commit': plan['baseline_commit'], 'baseline_hashes': plan['baseline_hashes'],
               'order': plan['order'], 'rules': plan['rules'], 'environment': plan['environment'],
               'procedure_sha256': plan['procedure_sha256'], 'sessions': [],
               'limitations': ['One session per policy does not establish session-to-session consistency.',
                              'Protocol and analysis were chosen after inspecting the original study.',
                              'Independent assessment time is additional to the optimization allowance.',
                              'Existing Set8 results belong to the original study; this archive does not imply a new Set8 test.']}
    for state in states:
        row = {'session': state['session'], 'policy': state['policy'], 'status': state['status'],
               'attempts': [], 'repair_used': state['repair_used'], 'selected': None,
               'elapsed_seconds': state['finished'] - state['started'] if state['started'] else None}
        for attempt in state['attempts']:
            a = {'number': attempt['number'], 'phase': attempt['phase'],
                 'submitted_seconds': attempt.get('submitted', attempt.get('finished', state['finished'])) - state['started'],
                 'completed_submission': attempt.get('submitted') is not None,
                 'failed_submission_or_evaluation': bool(attempt.get('failure')) or any(
                     e.get('failure') for e in attempt.get('evaluations', [])),
                 'source_hashes': attempt.get('source_hashes'), 'patch_sha256': attempt.get('patch_sha256'),
                 'quick_passed': attempt.get('quick', {}).get('passed'), 'timing': attempt.get('timing'),
                 'reported_token_usage': token_usage(attempt),
                 'quality': {key: value for key, value in attempt.get('quality', {}).items()
                             if key not in ('report', 'completed')},
                 'evaluations': [{'label': e['label'], 'elapsed_seconds': e['finished'] - e['started'],
                                  'failed_or_interrupted': e['failure'] is not None}
                                 for e in attempt.get('evaluations', [])]}
            row['attempts'].append(a)
            if 'directory' not in attempt:
                continue
            source = study.HOME / attempt['directory']
            patch = checked_patch((source / 'candidate.patch').read_bytes(), attempt['patch_sha256'])
            # Preserve patch bytes. Private paths in a candidate must be reviewed
            # rather than silently redacted into a different submission.
            (destination / f'{state["session"]}-{attempt["number"]:02d}.patch').write_bytes(patch)
            output = destination / state['session'] / f'attempt-{attempt["number"]:02d}'
            for report in (source / 'reports').glob('*.json'):
                save(output / report.name, study.load(report))
        quality = [e for a in row['attempts'] for e in a['evaluations'] if e['label'].startswith('davis-quality')]
        row['full_quality_calls'] = len(quality)
        row['completed_submissions'] = sum(a['completed_submission'] for a in row['attempts'])
        row['completed_quick_screens'] = sum(a['quick_passed'] is not None for a in row['attempts'])
        row['completed_paired_timings'] = sum(a['timing'] is not None for a in row['attempts'])
        row['quality_passes'] = sum(a.get('quality', {}).get('passed') is True for a in row['attempts'])
        row['failed_or_interrupted_attempts'] = sum(a['failed_submission_or_evaluation'] for a in row['attempts'])
        row['reported_token_usage'] = {}
        for attempt in row['attempts']:
            for key, value in attempt['reported_token_usage'].items():
                row['reported_token_usage'][key] = row['reported_token_usage'].get(key, 0) + value
        row['full_quality_elapsed_seconds'] = sum(e['elapsed_seconds'] for e in quality)
        row['time_to_first_validated_seconds'] = min(
            (a['quality']['completed'] - state['started'] for a in state['attempts'] if study.verified_quality(a)), default=None)
        row['independent_assessment_elapsed_seconds'] = sum(
            a['finished'] - a['started'] for a in state.get('independent_attempts', []))
        if state['selected']:
            row['selected'] = {key: value for key, value in state['selected'].items()
                               if key not in ('directory', 'fully_validated_at')}
            row['independent'] = {key: value for key, value in state['independent'].items()
                                  if key not in ('report', 'started', 'finished')}
            report = study.HOME / state['independent']['report']
            for source in report.parent.glob('*.json'):
                value = study.load(source)
                if source.name == 'set8-assessment.json':
                    # Failed raw assessment messages remain private.
                    value = {k: v for k, v in value.items() if k != 'failure'}
                    row['set8_assessment_elapsed_seconds'] = value['finished'] - value['started']
                    row['set8_outcome'] = value['status']
                save(destination / state['session'] / 'independent' / source.name, value)
            public_receipt = destination / state['session'] / 'independent/set8-assessment.json'
            if public_receipt.exists():
                value = study.load(public_receipt)
                value['original_report_sha256'] = value.pop('report_sha256', None)
                public_report = public_receipt.with_name('set8.json')
                value['public_report_sha256'] = study.sha(public_report) if public_report.exists() else None
                value['redaction'] = 'Machine-specific clip paths replaced by sequence names.'
                save(public_receipt, value)
        summary['sessions'].append(row)
    save(destination / 'summary.json', summary)
    save(destination / 'manifest.json', {'files_sha256': {
        path.relative_to(destination).as_posix(): study.sha(path)
        for path in sorted(destination.rglob('*')) if path.is_file()}})
    print(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=study.ROOT / 'evidence/validation-policy')
    args = parser.parse_args()
    export(args.output.resolve())


if __name__ == '__main__':
    main()
