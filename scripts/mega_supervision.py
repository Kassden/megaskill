"""Bounded task supervision diagnostics, independent of continuation ownership.

No native permission, Goal or process control is performed here. Authoritative
acceptance is supplied only by the completion evaluator through record_progress.
"""
import hashlib
import json
import math
from itertools import islice
from pathlib import Path
import re
import time
from mega_store import atomic_json, digest, locked, read_json, safe_id

DEFAULT_POLICY = {'idle_seconds': 900, 'repeat_limit': 3, 'budget_seconds': None, 'max_actors': 64}


def _clock(now):
    value = time.time() if now is None else now
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('finite numeric clock required')
    return value


def _path(root, task_id):
    return Path(root) / 'tasks' / (safe_id(task_id) + '.supervision.json')


def _policy(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULT_POLICY):
        raise ValueError('unknown supervision policy')
    for key in ('idle_seconds', 'repeat_limit', 'max_actors'):
        if type(value[key]) is not int or value[key] < 1:
            raise ValueError('positive supervision limits required')
    if value['max_actors'] > 256:
        raise ValueError('actor bound exceeds 256')
    if value['budget_seconds'] is not None and (type(value['budget_seconds']) is not int or value['budget_seconds'] < 1):
        raise ValueError('budget_seconds must be positive or null')
    return value


def _load(root, task_id):
    data = read_json(_path(root, task_id))
    if data is None:
        return None
    if (not isinstance(data, dict) or data.get('schema_version') != 1 or type(data.get('schema_version')) is not int
            or data.get('task_id') != task_id or data.get('root') != str(Path(root).resolve())):
        raise ValueError('unsupported supervision identity/schema')
    if set(data) - {'schema_version', 'task_id', 'root', 'policy', 'actors', 'accepted', 'stages', 'exhausted', 'started', 'last_progress', 'reason', 'resume_authority_sha256'}:
        raise ValueError('unknown supervision state fields')
    _policy(data.get('policy'))
    if (not isinstance(data.get('actors'), dict) or len(data['actors']) > data['policy']['max_actors']
            or not isinstance(data.get('accepted'), list) or len(data['accepted']) > 2048
            or any(not isinstance(v, str) or not v for v in data['accepted'])
            or type(data.get('exhausted')) is not bool or not isinstance(data.get('stages'), dict)
            or len(data['stages']) > 32):
        raise ValueError('invalid supervision state')
    for field in ('started', 'last_progress'):
        if data.get(field) is not None: _clock(data[field])
    for actor, row in data['actors'].items():
        if not isinstance(actor, str) or not isinstance(row, dict): raise ValueError('invalid actor state')
        if type(row.get('repeats')) is not int or row['repeats'] < 0: raise ValueError('invalid repeat state')
        _clock(row.get('last_seen'))
        if not isinstance(row.get('recent', {}), dict) or len(row.get('recent', {})) > 8:
            raise ValueError('invalid bounded repetition state')
        if any(type(v) is not int or v < 1 for v in row.get('recent', {}).values()):
            raise ValueError('invalid repetition count')
    for stage in data['stages'].values():
        if not isinstance(stage, dict) or set(stage) != {'envelope', 'pilot', 'admitted_units', 'lifecycle', 'started_at', 'finished_at'}:
            raise ValueError('invalid stage state')
        env = stage['envelope']
        if not isinstance(env, dict) or set(env) != {'expected_seconds', 'storage_bytes', 'ram_bytes', 'units'} or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in env.values()):
            raise ValueError('invalid stage envelope')
        if type(stage['admitted_units']) is not int or stage['admitted_units'] < 0:
            raise ValueError('invalid admission state')
        if stage['lifecycle'] not in ('declared', 'active', 'finished'):
            raise ValueError('invalid stage lifecycle')
        if stage['lifecycle'] in ('active', 'finished'): _clock(stage['started_at'])
        if stage['lifecycle'] == 'finished': _clock(stage['finished_at'])
    return data


def configure(root, task_id, policy=None):
    path = _path(root, task_id)
    settings = _policy(dict(DEFAULT_POLICY, **(policy or {})))
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id)
        if data is None:
            data = dict(schema_version=1, task_id=task_id, root=str(Path(root).resolve()),
                        policy=settings, actors={}, accepted=[], stages={}, exhausted=False,
                        started=None, last_progress=None, reason=None)
        else:
            if len(data['actors']) > settings['max_actors']: raise ValueError('cannot discard active actor state')
            data['policy'] = settings  # Reconfiguration never clears an exhausted latch.
        atomic_json(path, data)
    return data


def status(root, task_id):
    data = _load(root, task_id)
    return data if data is not None else {'status': 'unenrolled', 'task_id': task_id}


_VOLATILE = re.compile(r'^(?:timestamp|time|created_at|updated_at|duration|elapsed|uuid|event_id|call_id|request_id|session_id|turn_id)$', re.I)
_UUID = re.compile(r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b', re.I)
_ISOTIME = re.compile(r'\b\d{4}-\d\d-\d\d[T ][\d:.]+(?:Z|[+-]\d\d:\d\d)?')


def _meaning(value, depth=0):
    if depth > 6: return '<depth>'
    if isinstance(value, dict):
        return {str(k): _meaning(v, depth + 1) for k, v in sorted(islice(value.items(), 64), key=lambda item: str(item[0]))
                if not _VOLATILE.match(str(k))}
    if isinstance(value, list): return [_meaning(v, depth + 1) for v in value[:32]]
    if isinstance(value, str):
        if len(value) <= 16384:
            try: return _meaning(json.loads(value), depth + 1)
            except (ValueError, TypeError): pass
        return _ISOTIME.sub('<time>', _UUID.sub('<uuid>', value[:4096]))
    return value if value is None or type(value) in (bool, int, float) else '<unsupported>'


def observe(root, task, payload, now=None):
    """Called on active tool/child events; invalid telemetry never certifies progress."""
    try:
        task_id = task['task_id']; path = _path(root, task_id); tick = _clock(now)
        if Path(task['root']).resolve() != Path(root).resolve(): raise ValueError('task root mismatch')
        if payload.get('task_id', task_id) != task_id: raise ValueError('payload task mismatch')
        parent = payload.get('session_id')
        if parent not in {task.get('session_id'), *task.get('executor_sessions', [])}:
            raise ValueError('actor parent is not bound to task')
        actor = payload.get('agent_id') or parent
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 512:
            raise ValueError('exact actor identity required')
        event = payload.get('hook_event_name')
        if event not in ('PreToolUse', 'PostToolUse', 'SubagentStart', 'SubagentStop'):
            return {'status': 'ignored', 'messages': []}
        with locked(path.with_suffix('.lock')):
            data = _load(root, task_id)
            if data is None: return {'status': 'unenrolled', 'messages': []}
            if data['started'] is None: data['started'] = data['last_progress'] = tick
            if tick < data['last_progress']: raise ValueError('clock moved backwards')
            stage_allowance = any(stage['lifecycle'] == 'active' and stage['admitted_units'] > 0
                                  and stage['started_at'] <= tick < stage['started_at'] + stage['envelope']['expected_seconds']
                                  for stage in data['stages'].values())
            key = hashlib.sha256((parent + '\0' + actor).encode()).hexdigest()
            if key not in data['actors'] and len(data['actors']) >= data['policy']['max_actors']:
                data.update(exhausted=True, reason='actor capacity reached; diagnose child churn')
            else:
                row = data['actors'].setdefault(key, dict(actor=actor, parent=parent, repeats=0,
                                                        signature=None, recent={}, last_seen=tick))
                row['last_seen'] = tick
                # PreToolUse observes deadlines but must not double-count the paired result.
                if event == 'PostToolUse':
                    signature = hashlib.sha256(json.dumps(_meaning({
                        'tool': payload.get('tool_name'), 'input': payload.get('tool_input'),
                        'result': payload.get('tool_response')}), sort_keys=True).encode()).hexdigest()
                    recent = row.setdefault('recent', {})
                    count = recent.pop(signature, 0) + 1
                    recent[signature] = count
                    if len(recent) > 8: del recent[next(iter(recent))]
                    row['repeats'] = count
                    row['signature'] = signature
                if row['repeats'] >= data['policy']['repeat_limit'] and not stage_allowance:
                    data.update(exhausted=True, reason='repeated tool/result without accepted outcome progress: ' + actor)
            idle = tick - data['last_progress']
            budget = data['policy']['budget_seconds']
            # Only an explicitly active stage owns a bounded extension. Its
            # absolute deadline never moves with later proof or admission churn.
            active = [stage for stage in data['stages'].values() if stage['lifecycle'] == 'active']
            stage_deadline = max([stage['started_at'] + stage['envelope']['expected_seconds']
                                  for stage in active], default=None)
            overdue_stage = any(tick >= stage['started_at'] + stage['envelope']['expected_seconds']
                                for stage in active)
            idle_expired = idle >= data['policy']['idle_seconds']
            if (overdue_stage or (idle_expired and (stage_deadline is None or tick >= stage_deadline))
                    or (budget is not None and idle >= budget)):
                data.update(exhausted=True, reason='accepted progress deadline exceeded; diagnose stage, resources and blocking child')
            atomic_json(path, data)
            message = ('Megaskill supervision requires diagnosis: ' + str(data['reason']) +
                       '. Preserve evidence, inspect the stalled approach and report recovery; no native permission or Goal change was made.')
            return {'status': 'exhausted' if data['exhausted'] else 'active',
                    'messages': [message] if data['exhausted'] else []}
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return {'status': 'invalid', 'messages': ['Megaskill supervision unavailable: ' + str(exc)]}


def record_progress(root, task_id, completed, now=None):
    if not isinstance(completed, list) or any(not isinstance(v, str) or not v for v in completed):
        raise ValueError('accepted obligation IDs required')
    path = _path(root, task_id); tick = _clock(now)
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id)
        if data is None: raise ValueError('supervision not configured')
        fresh = set(completed) - set(data['accepted'])
        if len(set(data['accepted']) | fresh) > 2048: raise ValueError('accepted identity capacity reached')
        if data['last_progress'] is not None and tick < data['last_progress']: raise ValueError('clock moved backwards')
        if fresh:
            data['accepted'] = sorted(set(data['accepted']) | fresh)
            data['last_progress'] = tick
            if data['started'] is None: data['started'] = tick
            for row in data['actors'].values(): row.update(repeats=0, signature=None, recent={})
        atomic_json(path, data)
    return {'newly_accepted': sorted(fresh), 'exhausted': data['exhausted']}


def resume(root, task_id, authority, now=None):
    if not isinstance(authority, str) or not authority.strip(): raise ValueError('explicit resume authority required')
    tick = _clock(now); path = _path(root, task_id)
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id)
        if data is None: raise ValueError('supervision not configured')
        data.update(exhausted=False, reason=None, started=tick, last_progress=tick,
                    resume_authority_sha256=hashlib.sha256(authority.encode()).hexdigest())
        for row in data['actors'].values(): row.update(repeats=0, signature=None, recent={})
        atomic_json(path, data)
    return data


def declare_stage(root, task_id, stage_id, envelope):
    safe_id(stage_id)
    fields = {'expected_seconds', 'storage_bytes', 'ram_bytes', 'units'}
    if not isinstance(envelope, dict) or set(envelope) != fields or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in envelope.values()):
        raise ValueError('positive stage time/storage/RAM/units envelope required')
    path = _path(root, task_id)
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id)
        if data is None: raise ValueError('supervision not configured')
        if stage_id in data['stages']: raise ValueError('stage already declared; cannot replace pilot or admission')
        if len(data['stages']) >= 32: raise ValueError('stage capacity reached')
        data['stages'][stage_id] = {'envelope': envelope, 'pilot': None, 'admitted_units': 0,
                                    'lifecycle': 'declared', 'started_at': None, 'finished_at': None}
        atomic_json(path, data)
    return data['stages'][stage_id]


def record_pilot(root, task_id, stage_id, measurement, source):
    fields = {'seconds', 'storage_bytes', 'ram_bytes', 'units'}
    if not isinstance(measurement, dict) or set(measurement) != fields or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in measurement.values()):
        raise ValueError('measured pilot time/storage/RAM/units required')
    if not isinstance(source, dict) or set(source) != {'path', 'sha256'} or not Path(source['path']).is_absolute() or digest(source['path']) != source['sha256']:
        raise ValueError('current source-linked pilot required')
    # Source must contain the measurements being admitted, not an arbitrary hashed file.
    if read_json(source['path']) != measurement: raise ValueError('pilot source measurement mismatch')
    path = _path(root, task_id)
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id)
        stage = data['stages'][stage_id]
        if stage['admitted_units']: raise ValueError('cannot replace pilot after admission')
        stage['pilot'] = {'measurement': measurement, 'source': source}
        atomic_json(path, data)
    return stage


def admit(root, task_id, stage_id, units):
    if type(units) is not int or units < 1: raise ValueError('positive integer units required')
    path = _path(root, task_id)
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id); stage = data['stages'][stage_id]
        pilot = stage['pilot']; env = stage['envelope']
        if not pilot or digest(pilot['source']['path']) != pilot['source']['sha256']:
            raise ValueError('measured current pilot required before bulk admission')
        measured = pilot['measurement']; total = stage['admitted_units'] + units
        ratio = total / measured['units']
        if (total > env['units'] or measured['seconds'] * ratio > env['expected_seconds']
                or measured['storage_bytes'] * ratio > env['storage_bytes'] or measured['ram_bytes'] > env['ram_bytes']):
            raise ValueError('projected stage exceeds declared time/storage/RAM/units envelope')
        stage['admitted_units'] = total
        atomic_json(path, data)
    return stage


def start_stage(root, task_id, stage_id, now=None):
    """Explicitly begin one admitted stage; a completed stage cannot be recycled."""
    tick = _clock(now); path = _path(root, task_id)
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id)
        if data is None: raise ValueError('supervision not configured')
        stage = data['stages'].get(stage_id)
        if not stage or stage['lifecycle'] != 'declared' or not stage['admitted_units']:
            raise ValueError('start requires an admitted, not previously started stage')
        if data['last_progress'] is not None and tick < data['last_progress']:
            raise ValueError('clock moved backwards')
        stage.update(lifecycle='active', started_at=tick)
        atomic_json(path, data)
    return stage


def finish_stage(root, task_id, stage_id, now=None):
    """End the resource deadline extension; completion is not accepted outcome proof."""
    tick = _clock(now); path = _path(root, task_id)
    with locked(path.with_suffix('.lock')):
        data = _load(root, task_id)
        if data is None: raise ValueError('supervision not configured')
        stage = data['stages'].get(stage_id)
        if not stage or stage['lifecycle'] != 'active' or tick < stage['started_at']:
            raise ValueError('finish requires an active stage and monotonic clock')
        stage.update(lifecycle='finished', finished_at=tick)
        atomic_json(path, data)
    return stage
