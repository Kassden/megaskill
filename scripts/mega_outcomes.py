"""Pinned, side-effect-free outcome assertions and per-session hook diagnostics."""
from datetime import datetime, timezone
from collections import deque
import hashlib
import json
from pathlib import Path
from mega_store import binding_root, digest, read_json, safe_id, identity_key


def validate_outcome_context(context, ids):
    required = {'request', 'deliverables', 'requirements', 'constraints', 'exclusions',
                'required_review_coverage'}
    if not isinstance(context, dict) or set(context) != required:
        raise ValueError('outcome context requires the exact request, deliverables, requirements, constraints, exclusions and review coverage')
    if not isinstance(context['request'], str) or not context['request'].strip():
        raise ValueError('original request must be nonempty')
    for key in ('deliverables', 'constraints', 'exclusions', 'required_review_coverage'):
        values = context[key]
        if not isinstance(values, list) or any(not isinstance(v, str) or not v.strip() for v in values) or len(values) != len(set(values)):
            raise ValueError('invalid outcome context ' + key)
    if not context['deliverables']:
        raise ValueError('requested deliverables cannot be empty')
    requirements = context['requirements']
    if not isinstance(requirements, list) or not requirements:
        raise ValueError('requirement-to-obligation mapping is required')
    seen, covered = set(), set()
    for row in requirements:
        if not isinstance(row, dict) or set(row) != {'id', 'description', 'obligations'}:
            raise ValueError('invalid original requirement mapping')
        if any(not isinstance(row[k], str) or not row[k].strip() for k in ('id', 'description')) or row['id'] in seen:
            raise ValueError('requirement IDs and descriptions must be nonempty and unique')
        seen.add(row['id'])
        refs = row['obligations']
        if not isinstance(refs, list) or not refs or any(not isinstance(v, str) or v not in ids for v in refs) or len(refs) != len(set(refs)):
            raise ValueError('requirement references unknown or duplicate obligations')
        covered.update(refs)
    if covered != set(ids):
        raise ValueError('original requirements must cover every obligation')
    return context


def _pinned_source(source):
    if not isinstance(source, dict) or not isinstance(source.get('path'), str) or not Path(source['path']).is_absolute():
        raise ValueError('observed source requires an absolute path')
    path = Path(source['path']).resolve()
    size = source.get('bytes', path.stat().st_size)
    if type(size) is not int or not 0 < size <= min(path.stat().st_size, 128_000_000):
        raise ValueError('invalid or oversized source snapshot')
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        remaining = size
        while remaining:
            block = stream.read(min(remaining, 65536))
            if not block:
                raise ValueError('source snapshot was truncated')
            hasher.update(block); remaining -= len(block)
    if hasher.hexdigest() != source.get('sha256'):
        raise ValueError('source snapshot changed')
    return path, size


def native_goal_errors(task):
    """Qualify a source-pinned native readback, not a live API or permission."""
    association = task.get('native_goal')
    if association is None:
        return [] if task.get('runtime_policy', {}).get('native_continuation') != 'goal' else ['native continuation requires a native Goal readback']
    try:
        if not isinstance(association, dict):
            raise ValueError('invalid native Goal association')
        path, size = _pinned_source(association['source'])
        with path.open('rb') as stream:
            record = json.loads(stream.read(size))
        goal = record.get('goal')
        if not isinstance(goal, dict):
            raise ValueError('source contains no native Goal result')
        if (goal.get('threadId') != association['thread_id'] or
                goal.get('objective') != association['objective'] or
                goal.get('status') != association['status']):
            raise ValueError('native Goal association does not match the recorded result')
        if association['thread_id'] != task.get('session_id') or association['objective'] != task['goal']:
            raise ValueError('native Goal is not the same thread and full task outcome')
        if association['status'] not in ('active', 'complete'):
            raise ValueError('native Goal is paused, blocked or budget-limited; follow host controls')
    except (ValueError, KeyError, TypeError, OSError, AttributeError, UnicodeError) as exc:
        return [str(exc)]
    return []


def _observed_review(task, report, executor_ids=()):
    if type(report.get('schema_version')) is not int or report['schema_version'] != 1:
        raise ValueError('unsupported observed review schema')
    source = report.get('source')
    if not isinstance(source, dict) or source.get('kind') != 'codex_session':
        raise ValueError('independent review requires an observed Codex session result')
    path, size = _pinned_source(source)
    logs = Path(__import__('os').environ.get('MEGA_SESSION_LOG_ROOT', str(Path.home() / '.codex/sessions'))).resolve()
    if not path.is_relative_to(logs):
        raise ValueError('review source is outside the configured native session-log root')
    target = source.get('line')
    if type(target) is not int or target < 1:
        raise ValueError('review source needs its exact result line')
    meta = result = None
    with path.open('rb') as stream:
        consumed = 0
        for number in range(1, target + 1):
            line = stream.readline(size - consumed)
            if not line:
                break
            consumed += len(line)
            record = json.loads(line)
            payload = record.get('payload', {})
            if record.get('type') == 'session_meta' and meta is None:
                meta = payload
            if number == target:
                if (record.get('type') != 'response_item' or payload.get('type') != 'message' or
                        payload.get('role') != 'assistant' or payload.get('phase') not in ('final', 'final_answer')):
                    raise ValueError('review locator is not a native final assistant result')
                text = '\n'.join(c.get('text', '') for c in payload.get('content', []) if isinstance(c, dict))
                if text.strip().startswith('```'):
                    text = '\n'.join(text.strip().splitlines()[1:-1])
                result = json.loads(text)
    if not isinstance(meta, dict) or not isinstance(result, dict):
        raise ValueError('missing native reviewer identity or final result')
    if type(result.get('schema_version')) is not int or result['schema_version'] != 1:
        raise ValueError('unsupported native review result schema')
    origin = meta.get('source')
    spawn = origin.get('subagent', {}).get('thread_spawn', {}) if isinstance(origin, dict) else {}
    parent = meta.get('parent_thread_id') or spawn.get('parent_thread_id')
    parents = set(task.get('executor_sessions', [])) | {task.get('session_id')}
    executors = parents | set(executor_ids)
    identities = {v for v in (meta.get('id'), meta.get('agent_path'), spawn.get('agent_path')) if isinstance(v, str) and v}
    if identities & executors:
        raise ValueError('native reviewer identity belongs to an executor')
    if parent not in parents or report['reviewer_session_id'] not in identities:
        raise ValueError('reviewer trace is not a child of this task executor')
    if result.get('reviewer_session_id') not in identities:
        raise ValueError('native review result does not identify its actual reviewer')
    if result.get('task_id') != task['task_id']:
        raise ValueError('native reviewer result belongs to another task')
    for key in ('verdict', 'rationale', 'coverage', 'request_sha256', 'requirements', 'inputs'):
        if result.get(key) != report.get(key):
            raise ValueError('review report differs from the actual native result: ' + key)
    return 'observed-session-review'


def review_assurance(task):
    """Policy assurance labels; passing certification separately checks the sources."""
    return sorted({
        'observed-session-source-required' if task.get('schema_version') == 2 or check.get('assurance') == 'observed'
        else 'caller-attested'
        for checks in task.get('acceptance', {}).values() for check in checks
        if check.get('kind') == 'review'
    })


def validate_acceptance(policy, ids):
    if not isinstance(policy, dict) or set(policy) != set(ids):
        raise ValueError('acceptance must cover every exact obligation ID')
    for checks in policy.values():
        if not isinstance(checks, list) or not checks:
            raise ValueError('each obligation requires nonempty outcome assertions')
        for check in checks:
            if not isinstance(check, dict) or check.get('kind') not in ('text', 'json', 'review'):
                raise ValueError('unknown outcome assertion kind')
            if not isinstance(check.get('description'), str) or not check['description'].strip():
                raise ValueError('outcome assertion requires the requested criterion')
            paths = [check.get('path')] + check.get('inputs', []) if isinstance(check.get('inputs', []), list) else []
            if not paths or any(not isinstance(p, str) or not Path(p).is_absolute() for p in paths):
                raise ValueError('outcome and input paths must be absolute')
            if check['kind'] in ('json', 'review') and not check.get('inputs'):
                raise ValueError('report assertions require their source inputs')
            if check['kind'] == 'text' and not isinstance(check.get('equals'), str):
                raise ValueError('text outcome requires exact expected text')
            if check['kind'] == 'json':
                pointer = check.get('pointer')
                if not isinstance(pointer, list) or not pointer or any(not isinstance(k, str) for k in pointer) or 'equals' not in check:
                    raise ValueError('JSON outcome requires a nonempty key path and expected value')
    return policy


def outcome_errors(task, oid, evidence):
    policy = task.get('acceptance')
    if not policy:
        return ['pin requested outcome assertions with mega_task acceptance before certification']
    validate_acceptance(policy, [o['id'] for o in task['obligations']])
    covered = {str(Path(p).resolve()) for receipt in evidence for p in receipt.get('artifacts', {})}
    errors = []
    context = task.get('outcome_context') if task.get('schema_version') == 2 else None
    if context:
        if context['required_review_coverage'] and not any(c.get('kind') == 'review' for cs in policy.values() for c in cs):
            errors.append('full requested outcome requires independent scope/quality review')
        errors.extend(native_goal_errors(task))
    for check in policy[oid]:
        label = check['description']
        try:
            paths = [check['path']] + check.get('inputs', [])
            if any(str(Path(p).resolve()) not in covered for p in paths):
                raise ValueError('proof must cover the outcome and all source inputs')
            path = Path(check['path'])
            if path.stat().st_size > 2_000_000:
                raise ValueError('outcome report exceeds 2 MB')
            if check['kind'] == 'text':
                if path.read_text() != check['equals']:
                    raise ValueError('actual text does not equal requested output')
                continue
            report = read_json(path)
            if check['kind'] == 'json':
                value = report
                for key in check['pointer']:
                    value = value[key]
                if type(value) is not type(check['equals']) or value != check['equals']:
                    raise ValueError(f'actual value {value!r} != required {check["equals"]!r}')
            else:
                reviewer = report.get('reviewer_session_id')
                executors = set(task.get('executor_sessions', [])) | {task.get('session_id')}
                from mega_agents import _read
                executors.update(a['agent_id'] for a in _read(Path(task['root']))['agents']
                                 if a.get('task_id') == task['task_id'] and
                                 (a.get('role') in ('executor', 'tester') or a.get('edit_set')))
                if report.get('verdict') != 'pass' or not isinstance(reviewer, str) or not reviewer.strip() or reviewer in executors:
                    raise ValueError('requires a passing review from someone other than the executor')
                if not isinstance(report.get('rationale'), str) or not report['rationale'].strip():
                    raise ValueError('review requires substantive rationale')
                if context or check.get('assurance') == 'observed':
                    _observed_review(task, report, executors)
                    required = set(context['required_review_coverage']) if context else set(check.get('coverage', []))
                    coverage = report.get('coverage')
                    if not isinstance(coverage, list) or any(not isinstance(v, str) for v in coverage) or not required.issubset(coverage):
                        raise ValueError('review does not cover the required full-goal dimensions')
                    if context:
                        expected = hashlib.sha256(context['request'].encode()).hexdigest()
                        if report.get('request_sha256') != expected:
                            raise ValueError('review did not inspect the original user request')
                        if set(report.get('requirements', [])) != {r['id'] for r in context['requirements']}:
                            raise ValueError('review omitted original outcome requirements')
            snapshots = report.get('inputs', {})
            if not isinstance(snapshots, dict): raise ValueError('report input snapshots must be an object')
            snapshots = {str(Path(p).resolve()): h for p,h in snapshots.items() if isinstance(p,str) and Path(p).is_absolute()}
            if any(snapshots.get(str(Path(p).resolve())) != digest(p) for p in check.get('inputs', [])):
                raise ValueError('report/review does not describe current source inputs')
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, UnicodeError) as exc:
            errors.append(label + ': ' + str(exc))
    return errors


def handler_revision():
    names = ('mega_hooks.py', 'mega_outcomes.py', 'mega_completion.py', 'mega_task.py',
             'mega_store.py', 'mega_agents.py', 'mega_decision.py', 'mega_plan_check.py',
             'mega_supervision.py', 'mega_artifacts.py', 'mega_process.py', 'mega_runtime_cli.py')
    snapshot = [(name, digest(Path(__file__).with_name(name))) for name in names if Path(__file__).with_name(name).is_file()]
    return hashlib.sha256(json.dumps(snapshot).encode()).hexdigest()


def receipt_path(session):
    return binding_root() / 'receipts' / (identity_key(session) + '.jsonl')


def runtime_status(session, max_age=900, task_id=None, root=None):
    """Missing invocation is unknown enforcement, never an empty successful audit."""
    path = receipt_path(session)
    binding = read_json(binding_root()/(identity_key(session)+'.json'), {})
    bound = isinstance(binding, dict) and binding.get('session_id') == session and bool(binding.get('task_id'))
    task_id = task_id or (binding.get('task_id') if bound else None)
    bound = bound and binding.get('task_id') == task_id
    if root is not None:
        bound = bound and Path(binding.get('root', '')).resolve() == Path(root).resolve()
    rows = []
    if path.exists():
        try:
            with path.open() as stream:
                rows = [json.loads(line) for line in deque(stream, maxlen=500) if line.strip()]
        except (OSError, ValueError):
            return {'verified': False, 'reason': 'malformed runtime receipts', 'session_id': session}
    now = datetime.now(timezone.utc)
    revision = handler_revision()
    task = read_json(Path(root) / 'tasks' / (safe_id(task_id) + '.json'), {}) if root is not None and task_id else {}
    strict = isinstance(task, dict) and task.get('schema_version') == 2
    valid = []
    for row in rows:
        try:
            age = (now - datetime.fromisoformat(row['timestamp'])).total_seconds()
            identity = row.get('session_id') == session and row.get('handler_revision') == revision
            if strict:
                identity = identity and row.get('task_id') == task_id and row.get('root') == str(Path(root).resolve()) and row.get('plan_hash') == task.get('plan_hash') and row.get('binding_directory') == str(binding_root().resolve())
            if identity and 0 <= age <= max_age:
                valid.append(row)
        except (TypeError, KeyError, ValueError, AttributeError):
            pass
    events = sorted({r.get('event') for r in valid if isinstance(r.get('event'), str)})
    scoped_events = {r.get('event') for r in valid if r.get('task_id') == task_id}
    invoked = bound and 'UserPromptSubmit' in events and any(e in scoped_events for e in ('PreToolUse', 'PostToolUse'))
    stop_observed = bound and 'Stop' in scoped_events
    verified = invoked and stop_observed
    tool_observed = bound and any(e in scoped_events for e in ('PreToolUse', 'PostToolUse'))
    return {'verified': verified, 'session_id': session, 'events': events,
            'task_id': task_id, 'binding_matches': bool(bound),
            'binding_qualified': bool(tool_observed),
            'native_goal_snapshot_errors': native_goal_errors(task) if strict else [],
            'prompt_and_tools_observed': bool(invoked), 'stop_observed': bool(stop_observed),
            'reason': 'current prompt, tool and Stop handlers observed in this session' if verified else
            'current prompt/tool hook invocation is unverified; inspect native /hooks and host support before claiming enforcement',
            'receipt_file': str(path), 'handler_revision': revision}
