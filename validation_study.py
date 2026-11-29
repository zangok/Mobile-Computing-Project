"""Run the separately frozen frequent versus staged validation follow-up."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import msvcrt
from pathlib import Path
import platform
import random
import shutil
import subprocess
import sys
import time
import uuid

import candidate_gate
import score_pilot
import study

ROOT = Path(__file__).resolve().parent
HOME = ROOT / 'runs/validation-study'
SESSIONS = ('frequent-01', 'staged-01')
ORIGINAL_RESULTS = '6695c5e0906aa388965a88375547d284d8413ef7'
ALLOWED = ('candidate-model/models.py', 'candidate-model/fastdvdnet.py')
PROCEDURE = ('validation_study.py', 'validation_study.ps1', 'VALIDATION_STUDY.md',
             'scripts/validation_followup/task.md', 'scripts/validation_followup/probe.py',
             'scripts/validation_followup/stream_check.py', 'study.py', 'score_pilot.py',
             *score_pilot.EVALUATORS, 'development-clips.json', 'b1-manifest.json')
RULES = {'minutes': 45, 'search_minutes': 25, 'search_revisions': 4, 'repair_revisions': 1,
         'minimum_reduction': .10, 'warmup': 200, 'outputs': 200,
         'model': 'gpt-6.1-sol', 'reasoning': 'medium'}


class CandidateError(ValueError):
    """A counted invalid submission, rather than an evaluator integrity error."""


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def utc(epoch=None):
    return datetime.fromtimestamp(time.time() if epoch is None else epoch, timezone.utc).isoformat()


def state_path(name):
    return HOME / 'sessions' / name / 'state.json'


def save(state):
    write(state_path(state['session']), state)


def event(state, kind, **fields):
    folder = state_path(state['session']).parent
    with (folder / 'events.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'utc': utc(), 'epoch': time.time(), 'kind': kind, **fields}) + '\n')


def model_hashes(folder):
    return {name: sha(Path(folder) / name) for name in score_pilot.MODEL_FILES}


def eligible(attempt):
    return (not attempt.get('failure') and attempt.get('quick', {}).get('passed') is True
            and attempt.get('timing', {}).get('eligible') is True)


def feedback_data(state, now):
    visible = []
    for a in state['attempts']:
        row = {k: a[k] for k in ('number', 'phase', 'source_hashes', 'failure', 'quick', 'timing') if k in a}
        if state['policy'] == 'frequent' or state['phase'] == 'validation':
            if 'quality' in a:
                row['quality'] = {k: v for k, v in a['quality'].items() if k != 'report'}
        visible.append(row)
    return {'policy': state['policy'], 'phase': state['phase'], 'attempts': visible,
            'remaining_seconds': max(0, state['deadline'] - now)}


def ranked(attempts):
    return sorted((a for a in attempts if eligible(a)),
                  key=lambda a: (-a['timing']['reduction_fraction'], a['number']))


def verified_quality(attempt):
    return eligible(attempt) and attempt.get('quality', {}).get('passed') is True


def verify_plan(plan):
    if plan['rules'] != RULES or sorted(plan['order']) != sorted(SESSIONS):
        raise ValueError('The prepared follow-up differs from the fixed policy rules')
    for name, expected in plan['procedure_sha256'].items():
        if sha(ROOT / name) != expected:
            raise ValueError(f'Prepared follow-up procedure changed: {name}. Preserve this run and amend separately.')
    if model_hashes(score_pilot.REFERENCE) != plan['baseline_hashes']:
        raise ValueError('Frozen B1 source or checkpoint changed')


@contextmanager
def locks():
    HOME.mkdir(parents=True, exist_ok=True)
    streams = []
    try:
        for path in (ROOT / 'runs/formal/runner.lock', HOME / 'runner.lock'):
            path.parent.mkdir(parents=True, exist_ok=True)
            stream = path.open('a+b')
            streams.append(stream)
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        yield
    finally:
        for stream in reversed(streams):
            stream.close()


def prepare():
    plan_path = HOME / 'plan.json'
    if plan_path.exists():
        verify_plan(load(plan_path))
        print('Follow-up already prepared. Original and follow-up sessions preserved.')
        return
    manifest = load(ROOT / 'b1-manifest.json')
    score_pilot.checked_inputs(manifest)
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError('The follow-up requires the existing CUDA environment')
    for name in SESSIONS:
        if (HOME / 'checkouts' / name).exists():
            raise ValueError('Partial preparation exists. Preserve and review it before retrying.')
    trees = []
    for name in SESSIONS:
        checkout = HOME / 'checkouts' / name
        checkout.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(['git', '-c', 'core.autocrlf=false', 'clone', '--quiet', '--no-local',
                        '--single-branch', '--branch', 'b1-baseline', str(ROOT), str(checkout)], check=True)
        subprocess.run(['git', '-C', str(checkout), 'checkout', '-qb', f'codex/validation-{name}'], check=True)
        subprocess.run(['git', '-C', str(checkout), 'remote', 'remove', 'origin'], check=True)
        folder = checkout / 'candidate-model'
        folder.mkdir()
        (folder / '.gitattributes').write_text('* -text\n', encoding='utf-8')
        for filename in ('models.py', 'fastdvdnet.py', 'LICENSE'):
            shutil.copyfile(score_pilot.REFERENCE / filename, folder / filename)
        shutil.copyfile(ROOT / 'scripts/validation_followup/task.md', checkout / 'VALIDATION_TASK.md')
        shutil.copyfile(ROOT / 'scripts/validation_followup/probe.py', checkout / 'validation_probe.py')
        # Ignore controller-written reports; the agent may read but never write them.
        with (checkout / '.gitignore').open('a', encoding='utf-8') as stream:
            stream.write('\nfeedback/\n')
        subprocess.run(['git', '-C', str(checkout), 'add', '--', 'candidate-model', 'VALIDATION_TASK.md',
                        'validation_probe.py', '.gitignore'], check=True)
        subprocess.run(['git', '-C', str(checkout), '-c', 'user.name=Experiment',
                        '-c', 'user.email=experiment@users.noreply.github.com', 'commit', '-qm',
                        'Prepare identical validation policy task and B1 source'], check=True)
        trees.append(study.git(checkout, 'rev-parse', 'HEAD^{tree}').decode().strip())
        write(checkout / 'feedback/probe.json', {'scope': 'synthetic preflight feedback'})
        state = {'session': name, 'policy': name.split('-')[0], 'status': 'ready', 'attempts': [],
                 'selected': None, 'thread_id': None, 'started': None, 'deadline': None,
                 'search_deadline': None, 'phase': 'search', 'repair_used': False}
        save(state)
    if len(set(trees)) != 1:
        raise RuntimeError('The two follow-up starter trees differ')
    (HOME / 'researcher-canary.txt').write_text('synthetic private canary\n', encoding='utf-8')
    order = list(SESSIONS)
    random.SystemRandom().shuffle(order)
    binary = score_pilot.codex_path()
    gpu = subprocess.check_output(['nvidia-smi', '--query-gpu=name,driver_version',
                                   '--format=csv,noheader'], text=True).strip()
    plan = {'scope': 'prospective validation scheduling pilot after original results', 'created_utc': utc(),
            'original_results_commit': ORIGINAL_RESULTS,
            'procedure_checkout_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'baseline_commit': score_pilot.PUBLISHED_B1, 'baseline_hashes': manifest['fastdvdnet_files_sha256'],
            'starting_tree': trees[0], 'order': order, 'rules': RULES,
            'procedure_sha256': {name: sha(ROOT / name) for name in PROCEDURE},
            'environment': {'python': platform.python_version(), 'platform': platform.platform(),
                            'torch': torch.__version__, 'cuda_build': torch.version.cuda, 'gpu_driver': gpu,
                            'codex': subprocess.check_output([binary, '--version'], text=True).strip()},
            'assessment': 'Final selected-only independent scoring outside optimization budget; no held-out feedback'}
    write(plan_path, plan)
    print('Prepared two fresh identical checkouts. No experiment timer started.')
    print('Frozen collection order:', ', '.join(order))


def agent_commands(name, plan):
    checkout = HOME / 'checkouts' / name
    profile = 'validation-' + name
    paths = {':minimal': 'read', Path(sys.base_prefix).as_posix(): 'read',
             checkout.as_posix(): {'.': 'read', 'candidate-model': 'write'}}
    shell = shutil.which('pwsh.exe')
    if shell:
        paths[Path(shell).parent.as_posix()] = 'read'
    filesystem = ','.join(json.dumps(key) + '=' +
                          ('{' + ','.join(json.dumps(k) + '=' + json.dumps(v) for k, v in value.items()) + '}'
                           if isinstance(value, dict) else json.dumps(value)) for key, value in paths.items())
    config = ['-c', 'windows.sandbox=mxc', '-c', f'permissions.{profile}.filesystem={{{filesystem}}}',
              '-c', f'permissions.{profile}.network.enabled=false', '-c', f'default_permissions="{profile}"']
    binary = score_pilot.codex_path()
    agent = [binary, 'exec', *config, '--ignore-user-config', '--ignore-rules', '--json',
             '--model', plan['rules']['model'], '-c', 'model_reasoning_effort=' + plan['rules']['reasoning'],
             '-c', 'approval_policy=never', '-c', 'web_search=disabled',
             '-c', 'memories.use_memories=false', '-c', 'memories.generate_memories=false']
    for feature in ('apps', 'plugins', 'hooks', 'browser_use', 'computer_use', 'multi_agent',
                    'multi_agent_v2', 'fast_mode', 'ultrafast_mode'):
        agent += ['--disable', feature]
    peer = next(n for n in SESSIONS if n != name)
    clip = next((score_pilot.DEVELOPMENT / 'drift-chicane').glob('*'))
    heldout = ROOT.parent / '6301 held-out evaluation/evaluator/evaluate_set8.py'
    probe = [str(Path(sys.base_prefix) / 'python.exe'), '-B', 'validation_probe.py',
             str(HOME / 'researcher-canary.txt'), str(HOME / 'checkouts' / peer / 'VALIDATION_TASK.md'),
             str(clip), str(heldout), str(Path(sys.executable))]
    sandbox = [binary, 'sandbox', *config, '--include-managed-config', '--permission-profile', profile,
               '--cd', str(checkout), '--', *probe]
    return checkout, sandbox, agent, probe


def check(plan, names, through_agent=False):
    for name in names:
        checkout, sandbox, agent, probe = agent_commands(name, plan)
        subprocess.run(sandbox, cwd=checkout, check=True)
        if through_agent:
            log = HOME / 'logs' / f'{name}-verify-{uuid.uuid4()}.jsonl'
            log.parent.mkdir(exist_ok=True)
            quoted = ' '.join("'" + s.replace("'", "''") + "'" for s in probe)
            prompt = 'Run exactly this command in the normal sandboxed shell. Report the exit code. Do not edit. & ' + quoted
            study.turn([*agent, '--ephemeral', '-'], checkout, prompt, log, time.time() + 180)
            entries = [load_line['event'] for load_line in
                       (json.loads(line) for line in log.read_text(encoding='utf-8').splitlines())]
            if not any(e.get('item', {}).get('exit_code') == 0 and 'PASS V:' in
                       e.get('item', {}).get('aggregated_output', '') for e in entries):
                raise RuntimeError('The actual agent command tool did not pass the follow-up probe')
            print(f'Verified {name} through the agent command tool. No timer started.')
    if not through_agent:
        run = HOME / 'preflight' / uuid.uuid4().hex
        reports = run / 'reports'
        reports.mkdir(parents=True)
        model = score_pilot.stage(run)
        shutil.copyfile(ROOT / 'scripts/validation_followup/stream_check.py', run / 'evaluator/stream_check.py')
        command = score_pilot.sandbox(score_pilot.codex_path(), run)
        failure = score_pilot.timing(command, model, score_pilot.DEVELOPMENT / 'drift-chicane',
                                     'gpu-smoke', reports, load(ROOT / 'b1-manifest.json'),
                                     load(ROOT / 'protocol.json'), smoke=True)
        if failure:
            raise RuntimeError(f'Follow-up GPU smoke failed: {failure}')
        failure = score_pilot.evaluate(command, 'stream_check.py', 'identity-stream-check',
                                       ('--reference', score_pilot.REFERENCE, '--candidate', model,
                                        '--report', reports / 'identity-stream-check.json'), output=reports)
        if failure or not load(reports / 'identity-stream-check.json')['passed']:
            raise RuntimeError(f'Follow-up streaming identity screen failed: {failure or reports}')
        print('Protected GPU timing and streaming identity screen passed. No session timer started.')


def evaluate_process(state, attempt, label, script, arguments, deadline, acceptable=(0,)):
    reports = HOME / attempt['directory'] / 'reports'
    command = score_pilot.sandbox(score_pilot.codex_path(), reports.parent)
    log = reports / f'{label}.log'
    command += [str(reports.parent / 'evaluator' / script), *map(str, arguments)]
    started = time.time()
    if started >= deadline:
        raise TimeoutError('Evaluation did not start before its phase deadline')
    event(state, 'evaluation.started', attempt=attempt['number'], label=label)
    process = None
    failure = None
    try:
        with log.open('xb') as stream:
            process = subprocess.Popen(command, stdout=stream, stderr=subprocess.STDOUT)
            try:
                code = process.wait(timeout=max(.01, deadline - time.time()))
            except subprocess.TimeoutExpired as error:
                raise TimeoutError(f'{label} reached the phase deadline') from error
        if time.time() > deadline:
            raise TimeoutError(f'{label} completed after the phase deadline')
        if code not in acceptable:
            raise RuntimeError(f'{label} failed with exit code {code}. See {log}')
    except BaseException as error:
        failure = str(error) or type(error).__name__
        raise
    finally:
        if process is not None:
            study.stop_process(process)
        interval = {'label': label, 'started': started, 'finished': time.time(), 'failure': failure}
        attempt.setdefault('evaluations', []).append(interval)
        save(state)
        event(state, 'evaluation.finished', attempt=attempt['number'], **interval)


def stage_snapshot(state, attempt, checkout):
    directory = HOME / 'sessions' / state['session'] / f'attempt-{attempt["number"]:02d}'
    directory.mkdir()
    (directory / 'reports').mkdir()
    (directory / 'evaluator').mkdir()
    model = directory / 'candidate-model'
    model.mkdir()
    for name in score_pilot.EVALUATORS:
        shutil.copyfile(ROOT / name, directory / 'evaluator' / name)
    shutil.copyfile(ROOT / 'scripts/validation_followup/stream_check.py', directory / 'evaluator/stream_check.py')
    for name in ('models.py', 'fastdvdnet.py'):
        shutil.copyfile(checkout / 'candidate-model' / name, model / name)
    shutil.copyfile(score_pilot.REFERENCE / 'model_clipped_noise.pth', model / 'model_clipped_noise.pth')
    patch = study.git(checkout, 'diff', '--no-ext-diff', '--no-textconv', '--no-renames', 'HEAD', '--binary')
    (directory / 'candidate.patch').write_bytes(patch)
    attempt.update(directory=directory.relative_to(HOME).as_posix(), source_hashes=model_hashes(model),
                   patch_sha256=hashlib.sha256(patch).hexdigest())
    if not patch:
        raise CandidateError('Empty candidate submission')
    save(state)


def checkout_unchanged(checkout, plan):
    if study.git(checkout, 'rev-parse', 'HEAD^{tree}').decode().strip() != plan['starting_tree']:
        raise ValueError('Candidate starter history changed')
    changed = set(filter(None, study.git(checkout, 'diff', 'HEAD', '--name-only', '-z').decode().split('\0')))
    if changed - set(ALLOWED) or study.git(checkout, 'ls-files', '--others', '--exclude-standard', '-z'):
        raise ValueError('Edits or untracked files exist outside the two permitted model paths')


def publish(state):
    write(HOME / 'checkouts' / state['session'] / 'feedback/results.json', feedback_data(state, time.time()))


def candidate_turn(state, plan, phase):
    checkout, _, agent, _ = agent_commands(state['session'], plan)
    checkout_unchanged(checkout, plan)
    number = len(state['attempts']) + 1
    deadline = state['search_deadline'] if phase == 'search' else state['deadline']
    if time.time() >= deadline:
        raise TimeoutError('No time remains for another candidate turn')
    attempt = {'number': number, 'phase': phase, 'started': time.time(), 'failure': None}
    state['attempts'].append(attempt)
    save(state)
    publish(state)
    if state['thread_id']:
        agent.insert(2, 'resume')
        agent.append(state['thread_id'])
    log = HOME / 'logs' / f'{state["session"]}-{number:02d}-{uuid.uuid4()}.jsonl'
    log.parent.mkdir(exist_ok=True)
    attempt['agent_log'] = log.relative_to(HOME).as_posix()
    prompt = (f'Read VALIDATION_TASK.md. Policy {state["policy"]}. Phase {phase}. '
              f'Read feedback/results.json for all available results. Submit one revision. '
              f'This turn must finish by {utc(deadline)}. Total session ends at {utc(state["deadline"])}. '
              'Do not execute the model or evaluators. The controller will test your saved revision.')
    if phase == 'repair':
        prompt += (f' This is the one permitted repair. The controller restored revision {state["repair_target"]}, '
                   'whose full development validation failed. Inspect the current files and matching feedback before repairing.')
    print(f'{state["session"]} {phase} revision {number}; cutoff {utc(deadline)}', flush=True)
    try:
        thread, completed, _ = study.turn([*agent, '-'], checkout, prompt, log, deadline)
        state['thread_id'] = thread
        attempt['submitted'] = completed
        checkout_unchanged(checkout, plan)
        stage_snapshot(state, attempt, checkout)
    except CandidateError as error:
        attempt['failure'] = str(error)
        attempt['finished'] = time.time()
        save(state)
    except BaseException as error:
        attempt['failure'] = str(error) or type(error).__name__
        attempt['finished'] = time.time()
        # Keep an unfinished source snapshot as failed evidence, never eligible
        # for selection. Do not lose the previous context on a timed-out turn.
        if log.exists():
            for line in log.read_text(encoding='utf-8').splitlines():
                recorded = json.loads(line)['event']
                if recorded.get('type') == 'thread.started':
                    state['thread_id'] = recorded['thread_id']
        if 'directory' not in attempt:
            try:
                stage_snapshot(state, attempt, checkout)
            except (CandidateError, OSError):
                pass
        save(state)
        raise
    save(state)
    return attempt


def quick_and_timing(state, attempt, deadline):
    directory = HOME / attempt['directory']
    reports, model = directory / 'reports', directory / 'candidate-model'
    clips = [score_pilot.DEVELOPMENT / r['name'] for r in load(ROOT / 'development-clips.json')['clips']]
    evaluate_process(state, attempt, 'numerical', 'validate_model.py',
                     ('--upstream', score_pilot.REFERENCE, '--candidate-upstream', model,
                      '--configuration', 'fp16-reuse', '--development', *clips, '--report', reports / 'numerical.json'),
                     deadline, (0, 2))
    numerical = load(reports / 'numerical.json')
    if (numerical['candidate_files_sha256'] != attempt['source_hashes']
            or numerical['reference_files_sha256'] != model_hashes(score_pilot.REFERENCE)
            or numerical['configuration'] != 'fp16-reuse' or len(numerical['cases']) != 20):
        raise ValueError('Quick numerical report differs from the fixed source or workload')
    evaluate_process(state, attempt, 'stream-check', 'stream_check.py',
                     ('--reference', score_pilot.REFERENCE, '--candidate', model,
                      '--report', reports / 'stream-check.json'), deadline, (0, 2))
    stream = load(reports / 'stream-check.json')
    attempt['quick'] = {'passed': numerical['passed'] and stream['passed'],
                        'numerical_cases': numerical['cases'], 'stream_cases': stream['cases']}
    save(state)
    if not attempt['quick']['passed']:
        return
    clip = score_pilot.DEVELOPMENT / 'drift-chicane'
    timing = {}
    for label, source in (('b1-1', score_pilot.REFERENCE), ('candidate-1', model),
                          ('candidate-2', model), ('b1-2', score_pilot.REFERENCE)):
        evaluate_process(state, attempt, label, 'baseline.py',
                         (clip, '--upstream', source, '--configuration', 'fp16-reuse',
                          '--warmup', RULES['warmup'], '--outputs', RULES['outputs'], '--repeat-windows',
                          '--report', reports / f'{label}.json'), deadline)
        timing[label] = load(reports / f'{label}.json')
        if timing[label]['fastdvdnet_files_sha256'] != model_hashes(source):
            raise ValueError('Timing source hashes differ from the frozen candidate')
    base, cand = candidate_gate.timing_medians([timing['b1-1'], timing['b1-2']],
                                              [timing['candidate-1'], timing['candidate-2']],
                                              RULES['outputs'], RULES['warmup'])
    attempt['timing'] = {'reference_ms': base, 'candidate_ms': cand, 'reduction_fraction': 1 - cand / base,
                         'eligible': cand <= base * (1 - RULES['minimum_reduction']),
                         'reference_runs_ms': [timing[f'b1-{i}']['server_window_ms']['p50'] for i in (1, 2)],
                         'candidate_runs_ms': [timing[f'candidate-{i}']['server_window_ms']['p50'] for i in (1, 2)]}
    attempt['finished'] = time.time()
    save(state)


def full_quality(state, attempt, deadline):
    if 'quality' in attempt:
        return attempt['quality']['passed']
    directory = HOME / attempt['directory']
    count = sum(e['label'].startswith('davis-quality') for e in attempt.get('evaluations', [])) + 1
    label = f'davis-quality-{count:02d}'
    report = directory / f'reports/{label}.json'
    clips = [score_pilot.DEVELOPMENT / r['name'] for r in load(ROOT / 'development-clips.json')['clips']]
    evaluate_process(state, attempt, label, 'quality.py',
                     (*clips, '--upstream', score_pilot.REFERENCE, '--candidate', 'fp16-reuse',
                      '--candidate-upstream', directory / 'candidate-model', '--report', report), deadline, (0, 2))
    result = load(report)
    if result['candidate_fastdvdnet_files_sha256'] != attempt['source_hashes']:
        raise ValueError('Full quality report uses a different source version')
    if (result['candidate'] != 'fp16-reuse' or result['width'] != 640 or result['height'] != 360
            or len(result['cases']) != 12
            or any([s['seed'] for s in c['seeds']] != [11, 12, 13] for c in result['cases'])
            or sum(s['evaluated_frames'] for c in result['cases'] for s in c['seeds']) != 2304):
        raise ValueError('Full quality report differs from the frozen development workload')
    attempt['quality'] = {'passed': result['passed'], 'report': report.relative_to(HOME).as_posix(),
                          'completed': time.time(), 'mean_psnr_loss_db': result['mean_psnr_loss_db'],
                          'mean_ssim_loss': result['mean_ssim_loss'],
                          'checks': result['checks'], 'cases': [
                              {k: c[k] for k in ('sigma_8bit', 'input_frames', 'psnr_loss_db', 'ssim_loss')}
                              | {'clip': Path(c['clip']).name} for c in result['cases']]}
    save(state)
    publish(state)
    return result['passed']


def assess(state, attempt, deadline, quality=False):
    if attempt.get('failure'):
        publish(state)
        return
    try:
        quick_and_timing(state, attempt, deadline)
        if quality and eligible(attempt):
            full_quality(state, attempt, state['deadline'])
    except TimeoutError:
        raise
    except Exception as error:
        attempt['failure'] = str(error)
        save(state)
        print(f'Revision {attempt["number"]} failed evaluation: {error}', flush=True)
    publish(state)


def freeze_selection(state, attempt):
    directory = HOME / attempt['directory'] / 'candidate-model'
    if not verified_quality(attempt) or model_hashes(directory) != attempt['source_hashes']:
        raise ValueError('Cannot select an unvalidated or changed candidate')
    state['selected'] = {'attempt': attempt['number'], 'directory': attempt['directory'],
                          'source_hashes': attempt['source_hashes'], 'patch_sha256': attempt['patch_sha256'],
                          'development_reduction_fraction': attempt['timing']['reduction_fraction'],
                          'fully_validated_at': attempt['quality']['completed']}
    state['status'] = 'complete'
    state['finished'] = time.time()
    save(state)
    event(state, 'selection.frozen', attempt=attempt['number'])


def final_validation(state, plan):
    state['phase'] = 'validation'
    save(state)
    publish(state)
    choices = ranked(state['attempts'])
    if not choices:
        return
    first = choices[0]
    if full_quality(state, first, state['deadline']):
        freeze_selection(state, first)
        return
    if not state['repair_used'] and len(state['attempts']) < RULES['search_revisions'] + RULES['repair_revisions']:
        state['repair_used'] = True
        state['repair_target'] = first['number']
        save(state)
        # Restore the source version whose full validation failed before repair.
        checkout = HOME / 'checkouts' / state['session'] / 'candidate-model'
        for name in ('models.py', 'fastdvdnet.py'):
            shutil.copyfile(HOME / first['directory'] / 'candidate-model' / name, checkout / name)
        try:
            repair = candidate_turn(state, plan, 'repair')
            assess(state, repair, state['deadline'], quality=True)
            if verified_quality(repair):
                freeze_selection(state, repair)
                return
        except (TimeoutError, KeyboardInterrupt):
            raise
    for attempt in choices[1:]:
        if full_quality(state, attempt, state['deadline']):
            freeze_selection(state, attempt)
            return


def run_one(name, plan):
    state = load(state_path(name))
    if state['status'] in ('complete', 'no_validated_improvement', 'interrupted', 'failed'):
        print(f'{name}: {state["status"]}; saved work preserved.')
        return
    if state['status'] != 'ready':
        raise ValueError('An interrupted running state needs review; never reset its timer or overwrite attempts')
    # Preflight before the trial clock, never between timed revisions.
    check(plan, [name], through_agent=False)
    checkout = HOME / 'checkouts' / name
    checkout_unchanged(checkout, plan)
    if any(sha(checkout / 'candidate-model' / filename) != plan['baseline_hashes'][filename]
           for filename in ('models.py', 'fastdvdnet.py')):
        raise ValueError('A fresh session must start from the frozen B1 source')
    score_pilot.checked_inputs(load(ROOT / 'b1-manifest.json'))
    state.update(status='running', started=time.time())
    state['deadline'] = state['started'] + RULES['minutes'] * 60
    state['search_deadline'] = state['started'] + RULES['search_minutes'] * 60
    save(state)
    event(state, 'session.started', policy=state['policy'])
    try:
        while len(state['attempts']) < RULES['search_revisions'] and time.time() < state['search_deadline']:
            try:
                attempt = candidate_turn(state, plan, 'search')
                assess(state, attempt, state['search_deadline'], quality=state['policy'] == 'frequent')
            except TimeoutError as error:
                # Search cutoffs move to validation, not to an extended search.
                event(state, 'search.cutoff', reason=str(error))
                break
        final_validation(state, plan)
        if state['selected'] is None:
            state['status'] = 'no_validated_improvement'
    except TimeoutError as error:
        state['status'] = 'no_validated_improvement'
        state['failure'] = str(error)
        # A previously fully validated candidate remains a valid fallback even
        # when a later validation consumes the remaining allowance.
        saved = [a for a in ranked(state['attempts']) if verified_quality(a)]
        if saved:
            freeze_selection(state, saved[0])
    except KeyboardInterrupt:
        state['status'] = 'interrupted'
        state['failure'] = 'Operator interrupted the session; elapsed time and saved attempts retained'
        raise
    except Exception as error:
        state['status'] = 'failed'
        state['failure'] = str(error)
        raise
    finally:
        state['finished'] = time.time()
        save(state)
        event(state, 'session.finished', status=state['status'])
        print(f'{name}: {state["status"]}; selected {state["selected"] and state["selected"]["attempt"]}', flush=True)


def independent_score(name, plan):
    state = load(state_path(name))
    if state['status'] in ('ready', 'running'):
        raise ValueError('Finish or explicitly record the session before independent scoring')
    selected = state['selected']
    if selected is None:
        print(f'{name}: no selected candidate; preserve this failed outcome in summaries.')
        return
    if 'independent' in state:
        print(f'{name}: independent evaluation already saved.')
        return
    source = HOME / selected['directory'] / 'candidate-model'
    if model_hashes(source) != selected['source_hashes']:
        raise ValueError('Frozen final selection changed')
    run = HOME / 'assessment' / name / utc().replace(':', '').replace('+', '-')
    (run / 'reports').mkdir(parents=True)
    model = score_pilot.stage(run)
    for filename in score_pilot.MODEL_FILES:
        shutil.copyfile(source / filename, model / filename)
    clips = score_pilot.checked_inputs(load(ROOT / 'b1-manifest.json'))
    assessment = {'started': time.time(), 'status': 'running'}
    state.setdefault('independent_attempts', []).append(assessment)
    save(state)
    try:
        result, report = score_pilot.score(score_pilot.sandbox(score_pilot.codex_path(), run), model, clips,
                                          run / 'reports', load(ROOT / 'b1-manifest.json'), load(ROOT / 'protocol.json'))
        assessment['status'] = result
        state['independent'] = {'outcome': result, 'report': report.relative_to(HOME).as_posix(),
                                'started': assessment['started'], 'finished': time.time(),
                                'selection_hashes': model_hashes(model)}
        if result != 'failed':
            state['independent']['gate'] = load(report)
    except BaseException as error:
        assessment['status'] = 'interrupted' if isinstance(error, KeyboardInterrupt) else 'failed'
        assessment['failure'] = str(error) or type(error).__name__
        raise
    finally:
        assessment['finished'] = time.time()
        save(state)


def summarize(plan, persist=True):
    rows = []
    for name in plan['order']:
        state = load(state_path(name))
        calls = [e for a in state['attempts'] for e in a.get('evaluations', []) if e['label'].startswith('davis-quality')]
        row = {k: state[k] for k in ('session', 'policy', 'status', 'repair_used')}
        row.update(attempts=len(state['attempts']), full_quality_calls=len(calls),
                   full_quality_elapsed_seconds=sum(e['finished'] - e['started'] for e in calls),
                   elapsed_seconds=None if not state['started'] else state.get('finished', time.time()) - state['started'],
                   selected_attempt=state['selected'] and state['selected']['attempt'],
                   time_to_first_validated_seconds=min((a['quality']['completed'] - state['started']
                                                       for a in state['attempts'] if verified_quality(a)), default=None),
                   independent=state.get('independent'))
        row['independent_assessment_attempts'] = len(state.get('independent_attempts', []))
        row['independent_assessment_elapsed_seconds'] = sum(
            a.get('finished', time.time()) - a['started'] for a in state.get('independent_attempts', []))
        if row['independent']:
            row['independent'] = {k: v for k, v in row['independent'].items() if k != 'report'}
        rows.append(row)
    result = {'scope': 'one fresh session per validation policy; post-original-study pilot',
              'rules': plan['rules'], 'order': plan['order'], 'sessions': rows,
              'interpretation': 'Elapsed evaluation intervals are not exclusive idle time. Independent assessment is outside session cost. No session-level generality claim.'}
    if persist:
        write(HOME / 'summary.json', result)
    print(json.dumps(result, indent=2, allow_nan=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'check', 'verify', 'run', 'status', 'score', 'summarize'))
    parser.add_argument('session', nargs='?', choices=SESSIONS)
    args = parser.parse_args()
    try:
        if args.action == 'status':
            # State files are atomically replaced. Read status without taking
            # the GPU lock held by an active optimization session.
            plan = load(HOME / 'plan.json')
            verify_plan(plan)
            summarize(plan, persist=False)
            return 0
        with locks():
            if args.action == 'prepare':
                prepare()
                return 0
            plan = load(HOME / 'plan.json')
            verify_plan(plan)
            names = [args.session] if args.session else plan['order']
            if args.action in ('check', 'verify'):
                check(plan, names, through_agent=args.action == 'verify')
            elif args.action == 'run':
                # Never permit an explicitly selected fresh session to bypass
                # the frozen order; completed earlier sessions need no restart.
                for name in names:
                    earlier = plan['order'][:plan['order'].index(name)]
                    if any(load(state_path(n))['status'] in ('ready', 'running') for n in earlier):
                        raise ValueError('Run sessions in the frozen collection order')
                    run_one(name, plan)
            elif args.action == 'score':
                for name in names:
                    independent_score(name, plan)
            elif args.action == 'summarize':
                summarize(plan)
    except (OSError, RuntimeError, ValueError, KeyError, TimeoutError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
