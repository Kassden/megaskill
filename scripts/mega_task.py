#!/usr/bin/env python3
"""Register scoped tasks and record verified acceptance outcomes."""
import argparse
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4
from mega_store import atomic_json, append_jsonl, binding_root, digest, locked, read_json, safe_id, identity_key
from mega_completion import evaluate, load_contract, validate_contract, validate_blocker, BLOCKER_CLASSES


def task_path(root, task_id):
    return Path(root) / 'tasks' / (safe_id(task_id) + '.json')


def register(root, task_id, plan, goal, mode='execute', session=None, obligations=None, plan_validator=None, acceptance=None, replace_authority=None, schema_version=1, context=None, runtime_policy=None, native_goal=None):
    """API fixtures may omit plan_validator; the public CLI always supplies it."""
    root, plan = Path(root).resolve(), Path(plan).resolve()
    if not plan.is_file():
        raise ValueError('plan does not exist')
    if plan_validator is not None:
        errors = plan_validator(plan.read_text())
        if errors:
            raise ValueError('invalid plan: ' + '; '.join(errors))
    if obligations is None:
        ids = re.findall(r'^###\s+Subphase\s+(\d+(?:\.\d+)+):', plan.read_text(), re.M)
        if not ids or len(ids) != len(set(ids)):
            raise ValueError('plan requires nonempty unique subphase IDs')
        obligations = [{'id': oid, 'proof_kinds': ['test', 'readback'], 'depends_on': []} for oid in ids]
    path = task_path(root, task_id)
    contract = {'schema_version': schema_version, 'task_id': safe_id(task_id), 'root': str(root),
                'plan': str(plan), 'plan_hash': digest(plan), 'goal': goal, 'mode': mode,
                'status': 'active', 'obligations': obligations, 'session_id': session}
    if acceptance is not None:
        contract['acceptance'] = acceptance
    if schema_version == 2:
        contract.update(outcome_context=context, runtime_policy=runtime_policy)
        if native_goal is not None: contract['native_goal'] = native_goal
    elif any(value is not None for value in (context, runtime_policy, native_goal)):
        raise ValueError('v2 inputs require schema version 2')
    validate_contract(contract, root, task_id)
    if session:
        check_binding_replacement(root, task_id, session, replace_authority)
    with locked(path.with_suffix('.lock')):
        if path.exists():
            raise ValueError('task already exists; reconcile explicitly')
        atomic_json(path, contract)
    if session:
        bind(root, task_id, session, replace_authority)
    if schema_version == 2 and mode == "execute":
        from mega_supervision import configure
        configure(root, task_id)
    return contract


def check_binding_replacement(root, task_id, session, authority=None):
    previous = read_json(binding_root() / (identity_key(session) + '.json'), {})
    if not isinstance(previous, dict): raise ValueError('invalid previous session binding')
    old_id = previous.get('task_id')
    if old_id and (old_id != task_id or previous.get('root') != str(Path(root).resolve())):
        result = evaluate(Path(previous['root']), old_id, require_outcomes=True)
        if result['verdict'] != 'complete' and not (isinstance(authority, str) and authority.strip()):
            raise ValueError('cannot replace unfinished original goal; provide explicit --replace-authority from the user')
    return previous


def bind(root, task_id, session, replace_authority=None, expected_previous=None):
    task = load_contract(root, task_id)
    path = binding_root() / (identity_key(session) + '.json')
    with locked(path.with_suffix('.lock')):
        previous = check_binding_replacement(root, task_id, session, replace_authority)
        if expected_previous is not None and (previous.get('task_id'), previous.get('root')) != expected_previous:
            raise ValueError('handoff expected old task/root changed before binding commit')
        contract_path = task_path(root, task_id)
        with locked(contract_path.with_suffix('.lock')):
            task = load_contract(root, task_id)
            task['executor_sessions'] = sorted(set(task.get('executor_sessions', [])) | {session})
            task['session_id'] = session
            atomic_json(contract_path, task)
        binding = {'root': str(Path(root).resolve()), 'task_id': task_id,
                          'session_id': session, 'goal': task['goal'], 'mode': task['mode'],
                          'status_turn': False, 'pending': False, 'stall_count': 0,
                          'replaced_goal': previous.get('goal') if replace_authority else None,
                          'replacement_authority': replace_authority}
        # Rebinding is not a user resume command. Preserve scheduling metadata;
        # these fields are never tool permissions.
        for key in ('authority', 'paused', 'status_turn', 'is_child', 'parent_session_id',
                    'authority_conflict', 'conflict_notified', 'child_turns', 'completion_control'):
            if key in previous and previous.get('task_id') == task_id and previous.get('root') == str(Path(root).resolve()):
                binding[key] = previous[key]
        atomic_json(path, binding)


def authorize(root, task_id, authority, turn_id=None):
    """Record durable execution intent. Does not grant current-turn permission."""
    if not isinstance(authority, str) or not authority.strip():
        raise ValueError('execution intent requires the explicit user request')
    path = task_path(root, task_id)
    with locked(path.with_suffix('.lock')):
        task = load_contract(root, task_id)
        record = dict(kind='execution_intent', task_id=task_id,
                      plan_hash=task['plan_hash'], turn_id=turn_id,
                      authority_sha256=__import__('hashlib').sha256(authority.encode()).hexdigest(),
                      previous_mode=task['mode'], mode='execute')
        append_jsonl(Path(root) / 'tasks' / (task_id + '.authority.jsonl'), record)
        task['mode'] = 'execute'
        task['execution_authority'] = record
        atomic_json(path, task)
    return {'task_id': task_id, 'mode': 'execute', 'turn_permission_granted': False}


def event(root, task_id, kind, oid='', **fields):
    if kind == 'stop_decision':
        # Audit records must survive invalid/paused contracts without granting execution.
        task = read_json(task_path(root, task_id))
        if not isinstance(task, dict) or task.get('task_id') != task_id:
            raise ValueError('task missing or identity mismatch')
        if oid or fields.get('verdict') not in {'complete', 'blocked', 'paused', 'continue', 'invalid'}:
            raise ValueError('invalid stop decision audit')
        if not isinstance(fields.get('reason'), str) or not isinstance(fields.get('unmet'), list) or any(not isinstance(v, str) for v in fields['unmet']):
            raise ValueError('stop decision requires reason and unmet IDs')
        record = dict(fields, event_id='evt-' + uuid4().hex, task_id=task_id,
                      plan_hash=task.get('plan_hash'), obligation_id='', kind=kind, timestamp=datetime.now(timezone.utc).isoformat())
        append_jsonl(Path(root) / 'tasks' / (task_id + '.events.jsonl'), record)
        return record
    task = load_contract(root, task_id, executable=True)
    if kind not in {'proof', 'done', 'reopen', 'failed', 'edit', 'blocked', 'unblocked'}:
        raise ValueError('unknown outcome event kind')
    if not oid:
        raise ValueError('outcome requires an exact obligation ID')
    if oid and oid not in {o['id'] for o in task['obligations']}:
        raise ValueError('unknown exact obligation ID')
    if kind == 'proof' and fields.get('proof_kind') not in next(o['proof_kinds'] for o in task['obligations'] if o['id'] == oid):
        raise ValueError('proof kind is outside obligation policy')
    if kind == 'blocked':
        validate_blocker(fields)
    record = dict(fields, event_id='evt-' + uuid4().hex, task_id=task_id,
                  plan_hash=task['plan_hash'], obligation_id=oid, kind=kind, timestamp=datetime.now(timezone.utc).isoformat())
    append_jsonl(Path(root) / 'tasks' / (task_id + '.events.jsonl'), record)
    if kind == 'done':
        from mega_runtime_cli import accepted_progress
        accepted_progress(root, task_id)
    return record



def revise_contract(root, task_id, reason, authority, obligations=None, acceptance=None,
                    context=None, runtime_policy=None, native_goal=None, migrate=False, apply=False, expected=None, goal=None):
    """Build and validate the whole revision before writes; migration requires a pinned preview."""
    if not isinstance(reason, str) or not reason.strip() or not isinstance(authority, str) or not authority.strip():
        raise ValueError('revision requires explicit authority and reason')
    path = task_path(root, task_id)
    with locked(path.with_suffix('.lock')):
        original = load_contract(root, task_id, check_plan=False)
        candidate = copy.deepcopy(original)
        from mega_plan_check import validate
        errors = validate(Path(candidate['plan']).read_text())
        if errors: raise ValueError('invalid revised plan: ' + '; '.join(errors))
        ids = re.findall(r'^###\s+Subphase\s+(\d+(?:\.\d+)+):', Path(candidate['plan']).read_text(), re.M)
        if not ids or len(ids) != len(set(ids)): raise ValueError('invalid revised plan obligations')
        if obligations is None:
            old = {o['id']: o for o in original['obligations']}
            if set(ids) != set(old): raise ValueError('changed obligation IDs require explicit --obligations and --acceptance')
            candidate['obligations'] = [old[oid] for oid in ids]
        else:
            candidate['obligations'] = obligations
            if not isinstance(obligations, list) or set(o.get('id') for o in obligations if isinstance(o, dict)) != set(ids):
                raise ValueError('explicit obligations must match revised plan IDs')
            if {o['id'] for o in original['obligations']} != set(ids) and acceptance is None:
                raise ValueError('changed obligation IDs require explicit acceptance')
        if acceptance is not None: candidate['acceptance'] = acceptance
        candidate['plan_hash'] = digest(candidate['plan'])
        if goal is not None:
            if not migrate: raise ValueError('goal revisions require explicit migration')
            candidate['goal'] = goal
        if migrate:
            if original['schema_version'] != 1: raise ValueError('migration requires a v1 task')
            candidate.update(schema_version=2, outcome_context=context, runtime_policy=runtime_policy)
        elif context is not None or runtime_policy is not None:
            if candidate['schema_version'] != 2: raise ValueError('use explicit migration for v2 fields')
            if context is not None: candidate['outcome_context'] = context
            if runtime_policy is not None: candidate['runtime_policy'] = runtime_policy
        if native_goal is not None: candidate['native_goal'] = native_goal
        validate_contract(candidate, root, task_id)
        changed = sorted(key for key in set(original) | set(candidate) if original.get(key) != candidate.get(key))
        import hashlib
        fingerprint = hashlib.sha256(json.dumps({'original': original, 'candidate': candidate}, sort_keys=True).encode()).hexdigest()
        report = {'task_id': task_id, 'changed_fields': changed, 'revision_sha256': fingerprint,
                  'requires_fresh_proof': bool(changed), 'dry_run': not apply,
                  'changes': {key: {'before': original.get(key), 'after': candidate.get(key)} for key in changed}}
        if not apply: return report
        if migrate and expected != fingerprint: raise ValueError('migration requires --expected-revision from a current dry run')
        if changed:
            # Keep the original contract and complete event history; invalidate before swapping policy.
            append_jsonl(Path(root) / 'tasks' / (task_id + '.revisions.jsonl'),
                         {'timestamp': datetime.now(timezone.utc).isoformat(), 'original': original,
                          'changed_fields': changed, 'authority': authority, 'reason': reason, 'revision_sha256': fingerprint})
            for obligation in original['obligations']:
                append_jsonl(Path(root) / 'tasks' / (task_id + '.events.jsonl'),
                    dict(event_id='evt-' + uuid4().hex, task_id=task_id, plan_hash=original['plan_hash'],
                         obligation_id=obligation['id'], kind='edit', reason='contract revision: ' + reason,
                         timestamp=datetime.now(timezone.utc).isoformat()))
            candidate.update(authority=authority, lifecycle_reason=reason)
            atomic_json(path, candidate)
        return report


def redacted_failure(output, limit=4096):
    """Keep useful failure context without common credential values or unbounded logs."""
    output = re.sub(r'(?i)(authorization\s*:\s*(?:bearer\s+)?|(?:api[_-]?key|token|password|secret)\s*[=:]\s*)[^\s,;]+', r'\1[REDACTED]', output)
    output = re.sub(r'''(?i)([\"'](?:api[_-]?key|token|password|secret)[\"']\s*:\s*[\"'])[^\"'\n]*''', r'\1[REDACTED]', output)
    output = re.sub(r'(?i)\bbearer\s+[A-Za-z0-9._~+/-]+=*', 'Bearer [REDACTED]', output)
    output = re.sub(r'(?i)https?://[^\s/@:]+:[^\s/@]+@', 'https://[REDACTED]@', output)
    return output[:limit]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=Path.cwd() / '.mega')
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('register'); r.add_argument('--id', required=True); r.add_argument('--plan', required=True)
    r.add_argument('--goal', required=True); r.add_argument('--session'); r.add_argument('--mode', choices=['execute', 'plan', 'review', 'monitor'], default='execute')
    r.add_argument('--schema-version', type=int, choices=[1, 2], default=1)
    r.add_argument('--context', type=Path); r.add_argument('--runtime-policy', type=Path); r.add_argument('--native-goal', type=Path)
    r.add_argument('--obligations', help='JSON file containing explicit proof policies/dependencies')
    r.add_argument('--acceptance', type=Path, help='JSON mapping each obligation to pinned outcome assertions; required for execution')
    r.add_argument('--replace-authority', help='explicit user authority to replace an unfinished bound goal')
    ac = sub.add_parser('acceptance'); ac.add_argument('--id', required=True)
    ac.add_argument('--file', type=Path, required=True); ac.add_argument('--authority', required=True); ac.add_argument('--reason', required=True)
    rt = sub.add_parser('runtime'); rt.add_argument('--id', required=True); rt.add_argument('--session')
    au = sub.add_parser('authorize'); au.add_argument('--id', required=True)
    au.add_argument('--authority', required=True); au.add_argument('--turn-id')
    for name in ('show', 'evaluate', 'bind', 'pause', 'cancel', 'resume', 'reconcile', 'migrate'):
        c = sub.add_parser(name); c.add_argument('--id', required=True)
        if name == 'bind':
            c.add_argument('--session', required=True)
            c.add_argument('--replace-authority')
        if name in ('pause', 'cancel', 'resume', 'reconcile', 'migrate'): c.add_argument('--reason', required=True)
        if name in ('reconcile', 'migrate'):
            c.add_argument('--authority', required=True, help='explicit user authority for revision')
            c.add_argument('--obligations', type=Path); c.add_argument('--acceptance', type=Path)
            c.add_argument('--context', type=Path); c.add_argument('--runtime-policy', type=Path); c.add_argument('--native-goal', type=Path)
            c.add_argument('--dry-run', action='store_true'); c.add_argument('--apply', action='store_true')
            c.add_argument('--expected-revision')
            if name == 'migrate': c.add_argument('--goal')
    proof = sub.add_parser('prove'); proof.add_argument('--id', required=True); proof.add_argument('--obligation', required=True)
    proof.add_argument('--kind', choices=['test', 'readback'], required=True); proof.add_argument('--artifact', action='append', required=True)
    proof.add_argument('--timeout', type=float, default=600)
    proof.add_argument('command', nargs=argparse.REMAINDER)
    done = sub.add_parser('done'); done.add_argument('--id', required=True); done.add_argument('--obligation', required=True)
    done.add_argument('--proof', action='append', required=True)
    for name in ('reopen', 'block', 'unblock'):
        c = sub.add_parser(name); c.add_argument('--id', required=True); c.add_argument('--obligation', required=True); c.add_argument('--reason', required=True)
        if name == 'block':
            c.add_argument('--evidence', required=True); c.add_argument('--resolution', required=True)
            c.add_argument('--blocker-class', choices=sorted(BLOCKER_CLASSES), required=True)
            c.add_argument('--attempted', action='append', required=True, help='attempted alternative and observed result')
    from mega_runtime_cli import add_parsers, dispatch
    add_parsers(sub)
    a = p.parse_args(); root = a.root.resolve()
    try:
        if a.cmd in ('supervision', 'stage', 'artifacts', 'run', 'handoff'):
            out = dispatch(a, root)
            print(json.dumps(out)); return 1 if a.cmd == 'run' and out.get('failed') else 0
        elif a.cmd == 'register':
            from mega_plan_check import validate
            obligations = read_json(Path(a.obligations)) if a.obligations else None
            if a.obligations and not isinstance(obligations, list):
                raise ValueError('explicit obligations must be a nonempty list')
            if a.mode == 'execute' and not a.acceptance:
                # Validate the plan first, retaining useful prerequisite diagnostics.
                errors = validate(Path(a.plan).read_text())
                if errors: raise ValueError('invalid plan: ' + '; '.join(errors))
                raise ValueError('execute registration requires --acceptance FILE with actual outcome assertions')
            if a.acceptance and not isinstance(read_json(a.acceptance), dict):
                raise ValueError('acceptance file must contain an outcome assertion object')
            out = register(root, a.id, a.plan, a.goal, a.mode, a.session, obligations, plan_validator=validate,
                           acceptance=read_json(a.acceptance) if a.acceptance else None, replace_authority=a.replace_authority,
                           schema_version=a.schema_version, context=read_json(a.context) if a.context else None,
                           runtime_policy=read_json(a.runtime_policy) if a.runtime_policy else None,
                           native_goal=read_json(a.native_goal) if a.native_goal else None)
        elif a.cmd == 'authorize':
            out = authorize(root, a.id, a.authority, a.turn_id)
        elif a.cmd == 'runtime':
            from mega_outcomes import runtime_status
            task = load_contract(root, a.id, check_plan=False)
            out = runtime_status(a.session or task.get('session_id') or '', task_id=a.id, root=root)
            print(json.dumps(out)); return 0 if out['verified'] else 1
        elif a.cmd == 'acceptance':
            from mega_outcomes import validate_acceptance
            if not a.authority.strip() or not a.reason.strip(): raise ValueError('acceptance revision requires authority and reason')
            path = task_path(root, a.id)
            with locked(path.with_suffix('.lock')):
                task = load_contract(root, a.id, executable=True)
                task['acceptance'] = validate_acceptance(read_json(a.file), [o['id'] for o in task['obligations']])
                task['acceptance_authority'] = a.authority; task['acceptance_reason'] = a.reason
                validate_contract(task, root, a.id)
                # Invalidate before changing policy; a crash cannot carry old completion forward.
                for obligation in task['obligations']:
                    event(root, a.id, 'edit', obligation['id'], reason='outcome acceptance revision: ' + a.reason)
                atomic_json(path, task)
            out = {'acceptance_updated': a.id, 'requires_fresh_proof': True}
        elif a.cmd == 'bind':
            bind(root, a.id, a.session, a.replace_authority); out = {'bound': a.session}
        elif a.cmd == 'evaluate':
            from mega_runtime_cli import accepted_progress
            out = accepted_progress(root, a.id); print(json.dumps(out)); return 0 if out['verdict'] in ('complete', 'blocked', 'paused') else 1
        elif a.cmd == 'show': out = read_json(task_path(root, a.id))
        elif a.cmd in ('reconcile', 'migrate'):
            if a.apply and a.dry_run: raise ValueError('choose --apply or --dry-run')
            out = revise_contract(root, a.id, a.reason, a.authority,
                obligations=read_json(a.obligations) if a.obligations else None,
                acceptance=read_json(a.acceptance) if a.acceptance else None,
                context=read_json(a.context) if a.context else None,
                runtime_policy=read_json(a.runtime_policy) if a.runtime_policy else None,
                native_goal=read_json(a.native_goal) if a.native_goal else None,
                migrate=a.cmd == 'migrate', apply=a.apply or (a.cmd == 'reconcile' and not a.dry_run),
                expected=a.expected_revision, goal=getattr(a, 'goal', None))
        elif a.cmd in ('pause', 'cancel', 'resume'):
            path = task_path(root, a.id)
            with locked(path.with_suffix('.lock')):
                out = load_contract(root, a.id, check_plan=False)
                out['status'] = {'pause':'paused', 'cancel':'cancelled', 'resume':'active'}[a.cmd]
                out['lifecycle_reason'] = a.reason
                atomic_json(path, out)
            if a.cmd == 'resume':
                from mega_supervision import status, resume
                if status(root, a.id).get('status') != 'unenrolled': resume(root, a.id, a.reason)
        elif a.cmd == 'prove':
            task = load_contract(root, a.id, executable=True)
            obligation = next((o for o in task['obligations'] if o['id'] == a.obligation), None)
            if obligation is None: raise ValueError('unknown exact obligation ID')
            if a.kind not in obligation['proof_kinds']: raise ValueError('proof kind is outside obligation policy')
            cmd = a.command[1:] if a.command[:1] == ['--'] else a.command
            if not cmd: raise ValueError('proof requires a verification command after --')
            paths = [Path(raw).resolve() for raw in a.artifact]
            if not all(path.is_file() for path in paths): raise ValueError('proof artifact missing')
            before = {str(path): digest(path) for path in paths}
            from mega_process import run
            result = run(cmd, timeout=a.timeout)
            after = {str(path): digest(path) for path in paths if path.is_file()}
            code = result['returncode'] if before == after and not result['timed_out'] and result['cleanup_verified'] else 1
            out = event(root, a.id, 'proof', a.obligation, proof_kind=a.kind, exit_code=code,
                        command=cmd, artifacts=after, failure_output=redacted_failure(result['stdout_tail'] + result['stderr_tail']) if code else None, output_hash=result['output_hash'], timed_out=result['timed_out'], cleanup_verified=result['cleanup_verified'], cleanup_scope=result['cleanup_scope'], output_bytes=result['output_bytes'], diagnostic_truncated=result['diagnostic_truncated'])
            print(json.dumps(out)); return 0 if code == 0 else 1
        elif a.cmd == 'done': out = event(root, a.id, 'done', a.obligation, proof_ids=a.proof)
        else:
            out = event(root, a.id, {'block':'blocked','unblock':'unblocked','reopen':'reopen'}[a.cmd], a.obligation,
                        reason=a.reason, evidence=getattr(a, 'evidence', None), resolution=getattr(a, 'resolution', None),
                        blocker_class=getattr(a, 'blocker_class', None), attempted_alternatives=getattr(a, 'attempted', None),
                        needs_external=a.cmd == 'block')
        print(json.dumps(out)); return 0
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr); return 2


if __name__ == '__main__':
    raise SystemExit(main())
