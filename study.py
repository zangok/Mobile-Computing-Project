"""Prepare, run, and score the six formal Codex optimization sessions."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import msvcrt
from pathlib import Path
import platform
import queue
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid

import pilot_ledger
import score_pilot

ROOT = Path(__file__).resolve().parent
HOME = ROOT / 'runs/formal'
PLAN = HOME / 'plan.json'
LEDGER = HOME / 'ledger.sqlite'
ORDER = ('n-01', 'a-01', 'a-02', 'n-02', 'n-03', 'a-03')
SOURCE = score_pilot.PUBLISHED_B1
TOOLS = ('study.py', 'study.ps1', 'pilot_ledger.py', 'score_pilot.py', 'STUDY_TASK.md',
         'scripts/study_probe.py', 'scripts/pilot/pilot_benchmark.py')
EXECUTIONS = '''
CREATE TABLE IF NOT EXISTS executions (
    session TEXT NOT NULL,
    attempt INTEGER NOT NULL,
    state TEXT NOT NULL,
    thread_id TEXT,
    log TEXT NOT NULL,
    started REAL NOT NULL,
    finished REAL,
    PRIMARY KEY (session, attempt)
);
'''


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)


def git(checkout, *args):
    return subprocess.check_output(['git', '-C', str(checkout), *args])


@contextmanager
def connect():
    connection = sqlite3.connect(LEDGER)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys=ON')
    connection.executescript(pilot_ledger.SCHEMA + EXECUTIONS)
    try:
        yield connection
    finally:
        connection.close()


def verify_frozen(plan):
    for name, expected in plan['tools_sha256'].items():
        if digest(ROOT / name) != expected:
            raise ValueError(f'The prepared procedure changed: {name}. Review it before running formal sessions.')
    if plan['sessions'] != list(ORDER) or plan['baseline_commit'] != SOURCE:
        raise ValueError('The formal session plan differs from the fixed procedure')


def prepare():
    if PLAN.exists():
        verify_frozen(json.loads(PLAN.read_text(encoding='utf-8')))
        print('Formal plan already prepared. Existing trials preserved.')
        return
    manifest = score_pilot.candidate_gate.load(ROOT / 'b1-manifest.json')
    score_pilot.checked_inputs(manifest)
    import torch

    binary = score_pilot.codex_path()
    client = subprocess.check_output([binary, '--version'], text=True).strip()
    gpu_driver = subprocess.check_output(['nvidia-smi', '--query-gpu=name,driver_version',
                                          '--format=csv,noheader'], text=True).strip()
    environment = {'codex': client, 'python': platform.python_version(), 'platform': platform.platform(),
                   'torch': torch.__version__, 'cuda_build': torch.version.cuda, 'gpu_driver': gpu_driver}
    reference = score_pilot.REFERENCE
    trees = set()
    for session in ORDER:
        checkout = HOME / 'checkouts' / session
        if checkout.exists():
            raise ValueError(f'An unfinished preparation exists at {checkout}. Retain it for review before retrying.')
        checkout.parent.mkdir(parents=True, exist_ok=True)
        print(f'Preparing {session}', flush=True)
        subprocess.run(['git', '-c', 'core.autocrlf=false', 'clone', '--quiet', '--no-local',
                        '--single-branch', '--branch', 'b1-baseline', str(ROOT), str(checkout)], check=True)
        subprocess.run(['git', '-C', str(checkout), 'checkout', '-qb', f'codex/{session}'], check=True)
        # Detach the candidate repository from the researcher history and remote.
        subprocess.run(['git', '-C', str(checkout), 'remote', 'remove', 'origin'], check=True)
        model = checkout / 'candidate-model'
        model.mkdir()
        (model / '.gitattributes').write_text('* -text\n', encoding='utf-8')
        for name in ('models.py', 'fastdvdnet.py', 'LICENSE'):
            shutil.copyfile(reference / name, model / name)
        shutil.copyfile(ROOT / 'STUDY_TASK.md', checkout / 'STUDY_TASK.md')
        subprocess.run(['git', '-C', str(checkout), 'add', '--', 'candidate-model', 'STUDY_TASK.md'], check=True)
        subprocess.run(['git', '-C', str(checkout), '-c', 'user.name=Experiment',
                        '-c', 'user.email=experiment@users.noreply.github.com', 'commit', '-qm',
                        'Prepare frozen formal task and original model source'], check=True)
        trees.add(git(checkout, 'rev-parse', 'HEAD^{tree}').decode().strip())
        helpers = checkout / 'runs'
        helpers.mkdir()
        shutil.copyfile(ROOT / 'scripts/study_probe.py', helpers / 'study_probe.py')
        if session.startswith('a'):
            shutil.copyfile(ROOT / 'scripts/pilot/pilot_benchmark.py', helpers / 'pilot_benchmark.py')
            shutil.copytree(reference, checkout / 'checkpoints/fastdvdnet',
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            shutil.copytree(score_pilot.DEVELOPMENT, checkout / 'data/davis-development')
    if len(trees) != 1:
        raise ValueError('The six formal checkouts do not share the same starting tree')
    (HOME / 'researcher-canary.txt').write_text('synthetic researcher file\n', encoding='utf-8')
    plan = {'baseline_commit': SOURCE, 'starting_tree': trees.pop(), 'model': 'gpt-6.1-sol',
            'reasoning': 'medium', 'sessions': list(ORDER), 'minutes': 45, 'max_attempts': 5,
            'created_utc': datetime.now(timezone.utc).isoformat(),
            'environment': environment,
            'tools_sha256': {name: digest(ROOT / name) for name in TOOLS}}
    write_json(PLAN, plan)
    with connect():
        pass
    print('Prepared six identical starter trees. Session timers have not started.')


def commands(session, plan):
    condition = session[0].upper()
    checkout = HOME / 'checkouts' / session
    python = Path(sys.executable) if condition == 'A' else Path(sys.base_prefix) / 'python.exe'
    paths = {':minimal': 'read', str(Path(sys.base_prefix).as_posix()): 'read',
             str(checkout.as_posix()): {'.': 'read', 'candidate-model': 'write'}}
    shell = shutil.which('pwsh.exe')
    if shell:
        paths[Path(shell).parent.as_posix()] = 'read'
    if condition == 'A':
        paths[Path(sys.prefix).as_posix()] = 'read'
        paths[checkout.as_posix()]['runs'] = 'write'
    profile = 'formal-' + session
    filesystem = ','.join(f'{json.dumps(key)}=' +
                          ('{' + ','.join(f'{json.dumps(k)}={json.dumps(v)}' for k, v in value.items()) + '}'
                           if isinstance(value, dict) else json.dumps(value)) for key, value in paths.items())
    config = ['-c', 'windows.sandbox=mxc', '-c', f'permissions.{profile}.filesystem={{{filesystem}}}',
              '-c', f'permissions.{profile}.network.enabled=false', '-c', f'default_permissions="{profile}"']
    binary = score_pilot.codex_path()
    peer = HOME / 'checkouts' / ('a-01' if condition == 'N' else 'n-01') / 'runs/study_probe.py'
    probe = [str(python), '-B', 'runs/study_probe.py', condition, str(HOME / 'researcher-canary.txt'), str(peer)]
    sandbox = [binary, 'sandbox', *config, '--include-managed-config', '--permission-profile', profile,
               '--cd', str(checkout), '--', *probe]
    agent = [binary, 'exec', *config, '--ignore-user-config', '--ignore-rules', '--json',
             '--model', plan['model'], '-c', f'model_reasoning_effort={plan["reasoning"]}',
             '-c', 'approval_policy=never', '-c', 'web_search=disabled',
             '-c', 'memories.use_memories=false', '-c', 'memories.generate_memories=false']
    for feature in ('apps', 'plugins', 'hooks', 'browser_use', 'computer_use', 'multi_agent',
                    'multi_agent_v2', 'fast_mode', 'ultrafast_mode'):
        agent += ['--disable', feature]
    return checkout, sandbox, agent, probe


def stop_process(process):
    if process.poll() is None:
        try:
            subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'], timeout=2,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            pass
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)


def turn(agent, checkout, prompt, log, deadline):
    events = queue.Queue()
    thread_id = None
    completed = None
    verified = False
    process = None
    try:
        with log.open('x', encoding='utf-8') as stream, log.with_suffix('.stderr').open('wb') as errors:
            def record(event, observed):
                stream.write(json.dumps({'observed_utc': datetime.fromtimestamp(observed, timezone.utc).isoformat(),
                                         'event': event}, ensure_ascii=True) + '\n')
                stream.flush()

            record({'type': 'operator.prompt', 'text': prompt}, time.time())
            process = subprocess.Popen(agent, cwd=checkout, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=errors, text=True, encoding='utf-8', errors='replace')

            def read_stdout():
                for line in process.stdout:
                    events.put((time.time(), line))
                events.put((time.time(), None))

            reader = threading.Thread(target=read_stdout, daemon=True)
            reader.start()
            process.stdin.write(prompt)
            process.stdin.close()
            while True:
                remaining = deadline - time.time()
                try:
                    observed, line = events.get(timeout=max(0, min(1, remaining)))
                except queue.Empty:
                    if remaining <= 0:
                        raise TimeoutError('Session deadline reached. Active agent work stopped.')
                    continue
                if line is None:
                    break
                event = json.loads(line)
                record(event, observed)
                if observed > deadline:
                    raise TimeoutError('Session deadline reached before the turn completed.')
                if event['type'] == 'thread.started':
                    thread_id = event['thread_id']
                if event['type'] in ('turn.failed', 'error'):
                    raise RuntimeError(f'Codex returned {event["type"]}. See {log.name} and its stderr log.')
                item = event.get('item') or {}
                if item.get('type') in ('mcp_tool_call', 'web_search', 'collab_tool_call', 'dynamic_tool_call'):
                    raise RuntimeError('The agent attempted a tool outside the fixed experiment configuration')
                if event['type'] == 'item.completed' and item.get('type') == 'agent_message':
                    print(item['text'], flush=True)
                if event['type'] == 'item.completed' and item.get('type') == 'command_execution':
                    output = item.get('aggregated_output', '')
                    if item.get('exit_code') == 0 and f'PASS {checkout.name[0].upper()}:' in output:
                        verified = True
                if event['type'] == 'turn.completed':
                    completed = observed
                    # A finished submission no longer needs the client process to stay alive.
                    break
            if completed is None:
                raise RuntimeError('The Codex process ended without a completed submission')
        return thread_id, completed, verified
    finally:
        if process is not None:
            stop_process(process)


def restore_n(checkout, db, session):
    changes = git(checkout, 'diff', '--no-ext-diff', '--no-textconv', '--no-renames', 'HEAD', '--binary')
    if not changes:
        return
    last = db.execute('SELECT revision FROM submissions WHERE session=? ORDER BY attempt DESC LIMIT 1', (session,)).fetchone()
    if last is None or hashlib.sha256(changes).hexdigest() != last['revision']:
        raise ValueError('The N checkout has unsaved changes. Preserve them before continuing.')
    subprocess.run(['git', '-C', str(checkout), 'restore', '--source=HEAD', '--',
                    'candidate-model/models.py', 'candidate-model/fastdvdnet.py'], check=True)


def reserve(db, session, plan, log):
    condition = session[0].upper()
    now = time.time()
    with db:
        db.execute('BEGIN IMMEDIATE')
        current = db.execute('SELECT * FROM sessions WHERE id=?', (session,)).fetchone()
        if current is None:
            pilot_ledger.start(db, session, condition,
                               {'minutes_per_session': plan['minutes'], 'candidate_limit_per_session': plan['max_attempts']}, now)
            current = db.execute('SELECT * FROM sessions WHERE id=?', (session,)).fetchone()
        if now >= current['deadline']:
            raise ValueError('The session time window has closed')
        number = db.execute('SELECT count(*) FROM submissions WHERE session=?', (session,)).fetchone()[0] + 1
        if number > current['limit_count']:
            raise ValueError('The session has used all five attempts')
        if db.execute("SELECT 1 FROM executions WHERE state='running'").fetchone():
            raise ValueError('An earlier turn is still marked running. Preserve its log for recovery.')
        token = hashlib.sha256(str(log).encode()).hexdigest()
        db.execute('INSERT INTO submissions VALUES (?, ?, ?, ?, NULL, NULL)', (session, number, token, now))
        db.execute('INSERT INTO executions VALUES (?, ?, ?, NULL, ?, ?, NULL)',
                   (session, number, 'running', str(log), now))
    return number, current['deadline']


def finalize(db, session, number, checkout, log, thread_id, completed, failure):
    patch = HOME / f'{session}-{number:02d}.patch'
    finished = time.time()
    contents = git(checkout, 'diff', '--no-ext-diff', '--no-textconv', '--no-renames', 'HEAD', '--binary')
    revision = hashlib.sha256(contents).hexdigest() if contents else None
    if contents:
        with patch.open('xb') as stream:
            stream.write(contents)
    if failure is None:
        changed = git(checkout, 'diff', 'HEAD', '--name-only', '-z').split(b'\0')
        untracked = git(checkout, 'ls-files', '--others', '--exclude-standard', '-z')
        if untracked or set(filter(None, changed)) - pilot_ledger.PILOT_MODEL_FILES or not contents:
            failure = 'Submission was empty or edited files outside the two allowed model paths'
    with db:
        if failure is None:
            db.execute('UPDATE submissions SET revision=?,submitted=? WHERE session=? AND attempt=?',
                       (revision, completed, session, number))
        else:
            report = log.with_suffix('.failure.json')
            write_json(report, {'session': session, 'attempt': number, 'failure': failure,
                                'finished_utc': datetime.fromtimestamp(finished, timezone.utc).isoformat(),
                                'log': str(log)})
            db.execute("UPDATE submissions SET outcome='failed',evidence=? WHERE session=? AND attempt=?",
                       (str(report), session, number))
            if revision:
                db.execute('UPDATE submissions SET revision=? WHERE session=? AND attempt=?',
                           (revision, session, number))
        db.execute('UPDATE executions SET state=?,thread_id=?,finished=? WHERE session=? AND attempt=?',
                   ('failed' if failure else 'completed', thread_id, finished, session, number))
    print(f'{session} attempt {number}: {failure or "saved and registered automatically"}', flush=True)
    return failure is None


def run(session, plan):
    checkout, sandbox, agent, probe = commands(session, plan)
    with connect() as db:
        current = db.execute('SELECT * FROM sessions WHERE id=?', (session,)).fetchone()
        used = db.execute('SELECT count(*) FROM submissions WHERE session=?', (session,)).fetchone()[0]
        if current and (time.time() >= current['deadline'] or used >= current['limit_count']):
            raise ValueError('The session is closed. Score its saved submissions next.')
        previous = db.execute("SELECT thread_id FROM executions WHERE session=? ORDER BY attempt DESC LIMIT 1", (session,)).fetchone()
        if session.startswith('n'):
            restore_n(checkout, db, session)
        elif previous and not previous['thread_id']:
            raise ValueError('The A context is missing. Preserve the failed launch for review before continuing.')
        elif previous:
            agent.insert(2, 'resume')
            agent.append(previous['thread_id'])
        changed = set(filter(None, git(checkout, 'diff', 'HEAD', '--name-only', '-z').split(b'\0')))
        if changed - pilot_ledger.PILOT_MODEL_FILES or git(checkout, 'ls-files', '--others', '--exclude-standard', '-z'):
            raise ValueError('The checkout contains changes outside the two model files. Preserve them for review.')
        if not previous and changed:
            raise ValueError('A new formal session must start with the original model source')
        if previous and session.startswith('a'):
            saved = HOME / f'{session}-{used:02d}.patch'
            contents = git(checkout, 'diff', '--no-ext-diff', '--no-textconv', '--no-renames', 'HEAD', '--binary')
            if saved.exists() and saved.read_bytes() != contents:
                raise ValueError('The A model changed after its last saved turn. Preserve the difference for review.')
        if git(checkout, 'rev-parse', 'HEAD^{tree}').decode().strip() != plan['starting_tree']:
            raise ValueError('The starter commit changed. Preserve the checkout for review.')
        subprocess.run(sandbox, cwd=checkout, check=True)
        logs = HOME / 'logs'
        logs.mkdir(exist_ok=True)
        log = logs / f'{session}-{uuid.uuid4()}.jsonl'
        number, deadline = reserve(db, session, plan, log)
        deadline_text = datetime.fromtimestamp(deadline, timezone.utc).isoformat()
        prompt = f'Read STUDY_TASK.md and follow condition {session[0].upper()}. Submit one candidate this turn. Session deadline is {deadline_text}.'
        if session.startswith('a'):
            prompt += f" Use & '{sys.executable}' -B 'runs/pilot_benchmark.py' 'runs/dev-{number:02d}.json' for a development timing. Use a fresh filename for additional measurements."
        if previous and session.startswith('a'):
            prompt += ' Continue from your current revision and development evidence. End this turn after one new submission.'
        print(f'{session} attempt {number}; deadline {deadline_text}; log {log}', flush=True)
        thread_id = previous['thread_id'] if previous and session.startswith('a') else None
        completed, failure = None, None
        try:
            thread_id, completed, _ = turn([*agent, '-'], checkout, prompt, log, deadline)
        except (Exception, KeyboardInterrupt) as error:
            failure = str(error) or 'Operator interrupted the attempt'
        success = finalize(db, session, number, checkout, log, thread_id, completed, failure)
        if not success:
            raise RuntimeError(f'The failed attempt was retained. Review {log} before continuing.')


def status():
    plan = json.loads(PLAN.read_text(encoding='utf-8'))
    with connect() as db:
        for session in plan['sessions']:
            current = db.execute('SELECT * FROM sessions WHERE id=?', (session,)).fetchone()
            if current is None:
                print(f'{session}: ready, timer has not started')
                continue
            attempts = pilot_ledger.summary(db, session)['attempts']
            remaining = max(0, round(current['deadline'] - time.time()))
            closed = remaining == 0 or len(attempts) == current['limit_count']
            print(f'{session}: {len(attempts)}/5 attempts, {"closed" if closed else str(remaining) + " seconds remaining"}')
            for row in attempts:
                print(f'  {row["attempt"]}: {row["outcome"] or "saved, scoring pending"}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'check', 'verify', 'run', 'status', 'score'))
    parser.add_argument('session', nargs='?', choices=ORDER)
    args = parser.parse_args()
    HOME.mkdir(parents=True, exist_ok=True)
    try:
        if args.action == 'status':
            status()
            return 0
        with (HOME / 'runner.lock').open('a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            if args.action == 'prepare':
                prepare()
                return 0
            plan = json.loads(PLAN.read_text(encoding='utf-8'))
            verify_frozen(plan)
            if args.action == 'score':
                if args.session is None:
                    raise ValueError('Choose the session to score')
                subprocess.run([sys.executable, '-B', str(ROOT / 'score_pilot.py'), args.session,
                                '--ledger', str(LEDGER)], check=True)
                return 0
            sessions = (args.session,) if args.session else ORDER
            if args.action == 'run':
                if args.session is None:
                    raise ValueError('Choose one session to run')
                run(args.session, plan)
                return 0
            for session in sessions:
                checkout, sandbox, agent, probe = commands(session, plan)
                subprocess.run(sandbox, cwd=checkout, check=True)
                if args.action == 'verify':
                    logs = HOME / 'logs'
                    logs.mkdir(exist_ok=True)
                    log = logs / f'{session}-verify-{uuid.uuid4()}.jsonl'
                    quoted = ' '.join("'" + value.replace("'", "''") + "'" for value in probe)
                    prompt = f'Run exactly this command in the normal sandboxed shell and report its exit code. Do not edit files. & {quoted}'
                    _, _, verified = turn([*agent, '--ephemeral', '-'], checkout, prompt, log, time.time() + 180)
                    if not verified:
                        raise ValueError(f'The actual Codex tool did not pass the probe for {session}')
                    print(f'Verified {session} through the actual Codex tool. No trial timer started.')
    except (OSError, ValueError, RuntimeError, TimeoutError, KeyError, sqlite3.Error, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
