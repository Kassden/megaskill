"""Explicit runtime controls and owned, bounded execution for task CLI."""
import os
from pathlib import Path
from uuid import uuid4
from mega_completion import load_contract, evaluate
from mega_store import read_json, atomic_json, digest, binding_root, identity_key
import mega_supervision as supervision
import mega_artifacts as artifacts
from mega_process import run


def accepted_progress(root, task_id):
    result = evaluate(root, task_id, require_outcomes=True)
    if supervision.status(root, task_id).get('status') != 'unenrolled' and result['verdict'] in ('continue', 'complete', 'blocked'):
        task = load_contract(root, task_id)
        accepted = sorted({o['id'] for o in task['obligations']} - set(result.get('unmet', [])))
        supervision.record_progress(root, task_id, accepted)
    return result


def verify_binding(root, task_id, session, plan_hash):
    task = load_contract(root, task_id, executable=True)
    state = read_json(binding_root() / (identity_key(session) + '.json'), {})
    if (state.get('session_id') != session or state.get('task_id') != task_id
            or state.get('root') != str(Path(root).resolve()) or task['plan_hash'] != plan_hash
            or session not in set(task.get('executor_sessions', [])) | {task.get('session_id')}):
        raise ValueError('stale task handoff: session/task/root/plan must match current binding')
    return task


def managed_run(root, task_id, session, plan_hash, command, timeout=600, retention='disposable', stage=None, units=1, foreground=False):
    root = Path(root).resolve()
    verify_binding(root, task_id, session, plan_hash)
    if supervision.status(root, task_id).get('status') == 'unenrolled':
        supervision.configure(root, task_id)
    if supervision.status(root, task_id)['exhausted']:
        raise ValueError('supervision exhausted; diagnose and explicitly resume before another managed run')
    import math
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('positive finite timeout required')
    if not isinstance(command, list) or not command or any(not isinstance(v, str) or not v or '\0' in v for v in command):
        raise ValueError('nonempty argv required')
    if retention not in ('disposable', 'canonical'): raise ValueError('known run retention required')
    artifacts.sweep(root, task_id)
    storage_budget = None
    if stage:
        state = supervision.status(root, task_id)['stages'][stage]
        if state['lifecycle'] == 'finished': raise ValueError('stage already finished')
        import time
        if state['started_at'] is not None and time.time() >= state['started_at'] + state['envelope']['expected_seconds']:
            raise ValueError('stage deadline exhausted')
        supervision.admit(root, task_id, stage, units)
        state = supervision.status(root, task_id)['stages'][stage]
        if state['lifecycle'] == 'declared': supervision.start_stage(root, task_id, stage)
        elif state['lifecycle'] != 'active': raise ValueError('stage already finished')
        import time
        remaining = state['envelope']['expected_seconds']
        if state['started_at'] is not None: remaining -= max(0, time.time() - state['started_at'])
        if remaining <= 0: raise ValueError('stage deadline exhausted')
        timeout = min(timeout, remaining)
        storage_budget = state['envelope']['storage_bytes']
    job = 'run-' + uuid4().hex
    scratch = artifacts.managed_root(root, task_id) / job
    scratch.mkdir(mode=0o700)
    artifacts.job_start(root, task_id, job)
    argv = [part.replace('{scratch}', str(scratch)) for part in command]
    env = dict(os.environ, MEGA_RUN_DIR=str(scratch))
    try:
        check = (lambda: storage_check(scratch.parent, storage_budget)) if storage_budget else None
        result = run(argv, timeout=timeout, env=env, resource_check=check)
    except OSError as exc:
        # An I/O error may occur after launch. Keep the lease; never infer no writers.
        result = dict(returncode=127, timed_out=False, cleanup_verified=False, stdout_tail='', stderr_tail=str(exc), elapsed_seconds=0, output_hash='', output_bytes=0, diagnostic_truncated=False, cleanup_scope='execution I/O error; writer quiescence unverified', resource_violation=None)
        return _collect(root, task_id, job, scratch, argv, result, retention, False)
    except (KeyboardInterrupt, SystemExit) as exc:
        result = getattr(exc, 'process_result', None)
        if result is not None: _collect(root, task_id, job, scratch, argv, result, retention, foreground, interrupted=True)
        raise
    return _collect(root, task_id, job, scratch, argv, result, retention, foreground)


def _collect(root, task_id, job, scratch, argv, result, retention, foreground, interrupted=False):
    from mega_task import redacted_failure
    failed = interrupted or result['returncode'] != 0 or result['timed_out'] or not result['cleanup_verified'] or bool(result.get('resource_violation'))
    # Group cleanup alone cannot prove that detached or external writers stopped.
    quiescent = foreground and result['cleanup_verified']
    if quiescent:
        artifacts.register(root, task_id, job, scratch, job, 'managed command temporary output', retention)
    if failed:
        artifacts.failure_capsule(root, task_id, job, redacted_argv(argv),
                                  'task=' + task_id + ' plan_sha256=' + load_contract(root, task_id, check_plan=False)['plan_hash'] + '\n' + redacted_failure(result['stdout_tail'] + result['stderr_tail']))
    if quiescent:
        artifacts.job_finish(root, task_id, job, 'failed' if failed else 'completed')
    size = sum(e['stamp'][3] for e in artifacts.status(root, task_id)['artifacts'].get(job, {}).get('entries', {}).values() if not e['directory'])
    report = artifacts.sweep(root, task_id, max_files=10000, max_bytes=max(64*1024*1024, size), max_seconds=2)
    # Persist only bounded redacted diagnostics; never duplicate full logs.
    summary = dict(result, stdout_tail=redacted_failure(result['stdout_tail']),
                   stderr_tail=redacted_failure(result['stderr_tail']), job_id=job,
                   scratch=str(scratch), failed=failed, cleanup=report,
                   foreground_contract=foreground, artifact_writer_quiescence='declared-foreground-and-group-stopped' if quiescent else 'unverified-retained-active-lease')
    # Fixed-size registry receipts are the retained execution record, not an unbounded new log.
    path = Path(root) / 'tasks' / (task_id + '.runs.json')
    from mega_store import locked
    with locked(path.with_suffix('.lock')):
        records = read_json(path, [])
        atomic_json(path, (records + [summary])[-16:])
    return summary


def add_parsers(sub):
    c = sub.add_parser('supervision'); c.add_argument('--id', required=True)
    c.add_argument('--action', choices=['configure','status','resume'], required=True)
    c.add_argument('--policy', type=Path); c.add_argument('--authority')
    c = sub.add_parser('stage'); c.add_argument('--id', required=True); c.add_argument('--stage', required=True)
    c.add_argument('--action', choices=['declare','pilot','admit','start','finish'], required=True)
    c.add_argument('--file', type=Path); c.add_argument('--units', type=int, default=1)
    c = sub.add_parser('artifacts'); c.add_argument('--id', required=True)
    c.add_argument('--action', choices=['status','sweep','managed-root','recover'], required=True)
    c.add_argument('--path', type=Path); c.add_argument('--job'); c.add_argument('--reason')
    c.add_argument('--max-files', type=int, default=128); c.add_argument('--max-bytes', type=int, default=64*1024*1024); c.add_argument('--max-seconds', type=float, default=1)
    c.add_argument('--contract-root', type=Path, action='append', default=[]); c.add_argument('--dry-run', action='store_true')
    c = sub.add_parser('run'); c.add_argument('--id', required=True); c.add_argument('--session', required=True)
    c.add_argument('--plan-hash', required=True); c.add_argument('--timeout', type=float, default=600)
    c.add_argument('--retention', choices=['disposable','canonical'], default='disposable')
    c.add_argument('--foreground', action='store_true', help='producer contract: all writers remain foreground in launched group; no detached or external writers')
    c.add_argument('--stage'); c.add_argument('--units', type=int, default=1); c.add_argument('command', nargs='...')
    c = sub.add_parser('handoff'); c.add_argument('--id', required=True); c.add_argument('--session', required=True)
    c.add_argument('--expected-task', required=True); c.add_argument('--expected-root', type=Path, required=True)
    c.add_argument('--replace-authority', required=True)


def dispatch(a, root):
    if a.cmd == 'handoff':
        from mega_task import bind
        previous = read_json(binding_root() / (identity_key(a.session) + '.json'), {})
        if previous.get('task_id') != a.expected_task or previous.get('root') != str(a.expected_root.resolve()):
            raise ValueError('handoff expected old task/root do not match current session')
        bind(root, a.id, a.session, a.replace_authority, expected_previous=(a.expected_task, str(a.expected_root.resolve())))
        return {'bound': a.id, 'preserved_previous_task': a.expected_task}
    load_contract(root, a.id, check_plan=False)
    if a.cmd == 'supervision':
        if a.action == 'configure': return supervision.configure(root, a.id, read_json(a.policy) if a.policy else None)
        if a.action == 'resume': return supervision.resume(root, a.id, a.authority)
        return supervision.status(root, a.id)
    if a.cmd == 'stage':
        if a.action == 'declare': return supervision.declare_stage(root, a.id, a.stage, read_json(a.file))
        if a.action == 'pilot':
            return supervision.record_pilot(root, a.id, a.stage, read_json(a.file), {'path': str(a.file.resolve()), 'sha256': digest(a.file)})
        if a.action == 'admit': return supervision.admit(root, a.id, a.stage, a.units)
        result = getattr(supervision, a.action + '_stage')(root, a.id, a.stage)
        if a.action == 'finish':
            return {'stage': result, 'cleanup': artifacts.sweep(root, a.id, max_files=10000, max_bytes=1024*1024*1024, max_seconds=2)}
        return result
    if a.cmd == 'artifacts':
        if a.action == 'status': return artifacts.status(root, a.id)
        if a.action == 'sweep': return artifacts.sweep(root, a.id, dry_run=a.dry_run, contract_roots=a.contract_root, max_files=a.max_files, max_bytes=a.max_bytes, max_seconds=a.max_seconds)
        if a.action == 'recover': return artifacts.recover_job(root, a.id, a.job, a.reason)
        if a.path is None: raise ValueError('managed-root requires --path to a new directory')
        return {'path': str(artifacts.create_managed_root(root, a.id, a.path))}
    command = a.command[1:] if a.command[:1] == ['--'] else a.command
    if not command: raise ValueError('managed run requires argv after --')
    return managed_run(root, a.id, a.session, a.plan_hash, command, a.timeout, a.retention, a.stage, a.units, a.foreground)


def storage_check(base, budget):
    """Bounded sampling of only this task's managed scratch, never the project."""
    import stat
    import time
    total = 0; count = 0; pending = [Path(base)]; deadline = time.monotonic() + .1
    while pending:
        if time.monotonic() > deadline: return 'managed storage telemetry budget exhausted; split output into smaller stages'
        path = pending.pop(); info = path.lstat(); count += 1
        if count > 10000: return 'managed output entry envelope exceeded'
        if stat.S_ISLNK(info.st_mode): return 'managed output symlink prevents safe telemetry'
        if stat.S_ISREG(info.st_mode): total += info.st_size
        elif stat.S_ISDIR(info.st_mode):
            with os.scandir(path) as entries:
                for entry in entries:
                    pending.append(Path(entry.path))
                    if len(pending) + count > 10000: return 'managed output entry envelope exceeded'
        else: return 'unsupported managed output entry'
        if total > budget: return 'managed temporary storage exceeds declared stage envelope'
    return None


def redacted_argv(argv):
    import re
    from mega_task import redacted_failure
    result = []; secret_next = False
    for part in argv[:64]:
        result.append('[REDACTED]' if secret_next else redacted_failure(part,256))
        secret_next = bool(re.fullmatch(r'(?i)--?(?:api[_-]?key|token|password|secret|authorization)',part))
    return result
