#!/usr/bin/env python3
"""Completion retries with user-clearable pauses; never a tool permission gate."""
import argparse
from datetime import datetime, timezone
import json
import re
import time
from pathlib import Path
import sys

from mega_store import append_routine_jsonl, atomic_json, binding_root, digest, locked, read_json, safe_id, identity_key
from mega_outcomes import handler_revision, receipt_path
from mega_completion import evaluate


def state_for(payload):
    return binding_root() / (identity_key(payload.get('session_id', '')) + '.json')


def command_intent(prompt):
    """Recognize direct scheduling commands, never arbitrary mentions of review."""
    prompt = re.sub(r'^<hook_prompt\b[^>]*>(.*?)</hook_prompt>$', r'\1', prompt, flags=re.S).strip()
    if prompt.startswith('Megaskill continuation:'):
        return 'continuation'
    text = re.sub(r'```.*?```|(?m:^\s*>.*$)', '', prompt, flags=re.S)
    text = re.sub(r'"[^"\n]*"|(?<!\w)\'[^\'\n]*\'(?!\w)', '', text).strip().lower()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    lead = r'^(?:(?:please|hey|hi|hello|ok|okay|yes|now|can you|could you)\s*[, :]*\s*)*'
    lines = [re.sub('(' + lead + r')(?:\$megaskill|use megaskill)(?:\s+|$)', r'\1', line) for line in lines]
    text = ' '.join(line for line in lines if line)
    # Direct limits pause automatic completion only; they never deny editing tools.
    direct_limit = r'(?:do not|don.t|never)\s+(?:execute|implement|edit|fix|repair|continue)\b'
    review_request = r'(?:(?:continue|resume)\s+(?:the\s+)?)?(?:review(?:ing)?|audit(?:ing)?|inspect(?:ing)?)\b'
    for line in lines:
        if re.search(lead + r'(?:stop|cancel|pause)\b', line):
            return 'pause'
        if re.search(lead + direct_limit, line):
            return 'review'
        if re.search(lead + review_request, line) and re.search(r'\bonly\b|\bafter approval\b', line):
            return 'review'
        direct_request = re.search(lead + r'(?:continue|execute|resume|implement|review|audit|inspect)\b', line)
        if direct_request and re.search(r'(?:;|,\s*(?:but|and)?|\bbut)\s*(?:please\s+)?' + direct_limit, line):
            return 'review'
    mixed_execution = (re.search(lead + r'(?:check|review|audit|inspect)\b', text)
                       and re.search(r'\b(?:and|then)\s+(?:fix|repair|update|implement|execute)\b', text))
    if mixed_execution:
        return 'execute'
    if re.search(lead + r'(?:(?:continue|resume)\s+(?:the\s+)?)?(?:review(?:ing)?|audit(?:ing)?|inspect(?:ing)?)\b', text):
        return 'review'
    if re.search(lead + r'(?:stop|cancel|pause)\b', text):
        return 'pause'
    if re.search(lead + r'(?:continue|execute|resume|implement|go ahead|keep goin(?:g)?|solve it|finish it|unlock|remove\s+(?:(?:the|these|this|all)\s+)?restrictions?)\b', text):
        return 'execute'
    if re.search(lead + r'(?:what|why|how|show|tell|can you (?:check|tell)|write (?:a |the )?plan)\b', text):
        return 'checkpoint'
    return None


def user_control(payload, state, path):
    """Megaskill scheduling state is revocable by the user's next direct command."""
    action = command_intent(payload.get('prompt', ''))
    if action in (None, 'continuation') or state.get('is_child') or payload.get('synthetic') or payload.get('is_synthetic') or payload.get('source') in ('hook', 'agent', 'continuation'):
        return {}
    saved = state.get('completion_control')
    control = dict(saved) if isinstance(saved, dict) else {}
    native_permission = payload.get('permission_mode', control.get('native_permission'))
    if action == 'execute':
        for key in ('authority', 'authority_conflict', 'conflict_notified', 'fingerprint',
                    'stop_verified_revision', 'error_count'):
            state.pop(key, None)
        state.update(mode='execute', status_turn=False, paused=False, stall_count=0)
        control = dict(paused=False, checkpoint=False, origin_turn_id=payload.get('turn_id'),
                       unchanged_attempts=0, reason='explicit-user-resume', native_permission=native_permission)
    else:
        control.update(paused=action in ('pause', 'review'), checkpoint=action == 'checkpoint',
                       origin_turn_id=payload.get('turn_id'), reason='user-' + action)
    state['completion_control'] = control
    atomic_json(path, state)
    if action != 'execute':
        return {}
    task_id, root = state.get('task_id'), state.get('root')
    if task_id and root:
        from mega_task import task_path
        task_file = task_path(Path(root), task_id)
        with locked(task_file.with_suffix('.lock')):
            task = read_json(task_file)
            if isinstance(task, dict):
                # Resume changes intent/lifecycle only, never plan hashes, proof or acceptance.
                task.update(mode='execute', status='active', lifecycle_reason='explicit user resume')
                atomic_json(task_file, task)
    if task_id and root:
        from mega_supervision import status, resume
        if status(Path(root), task_id).get('schema_version') == 1:
            resume(Path(root), task_id, payload.get('prompt', ''))
    return {'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit', 'additionalContext':
            "Megaskill resume: the user explicitly requested execution. Megaskill's own earlier review/status "
            "scheduling hints and pauses are cleared for this session. Continue the current authorized goal; "
            "old Megaskill packets and binding flags are not permission boundaries. Other controlling "
            "instructions and native permissions still apply."}}


def completion_stop(payload, state, path):
    saved = state.get('completion_control')
    control = dict(saved) if isinstance(saved, dict) else {}
    native_permission = payload.get('permission_mode', control.get('native_permission'))
    if (state.get('is_child') or state.get('mode') != 'execute' or state.get('paused')
            or state.get('status_turn') or control.get('paused') or control.get('checkpoint')
            or native_permission not in (None, 'default', 'acceptEdits', 'dontAsk', 'bypassPermissions')
            or not state.get('task_id')):
        if state.get('root') and state.get('task_id'):
            routine_append(Path(state['root']) / 'hook-audit.jsonl', dict(event='Stop',
                session_id=state.get('session_id'), task_id=state['task_id'],
                timestamp=datetime.now(timezone.utc).isoformat(), verdict='paused',
                reason='automatic continuation suppressed by current scheduling or native permission', unmet=[]))
        return {}
    root = Path(state['root']); task_id = state['task_id']
    result = evaluate(root, task_id, require_outcomes=True)
    authoritative = dict(result)
    from mega_agents import completion_hygiene, list_agents
    from mega_completion import load_contract
    try:
        task = load_contract(root, task_id, check_plan=False)
        accepted = ({o['id'] for o in task['obligations']} - set(authoritative.get('unmet', []))
                    if authoritative.get('plan_hash') == task['plan_hash'] else set())
        from mega_supervision import status, record_progress
        if status(root, task_id).get('schema_version') == 1:
            record_progress(root, task_id, sorted(accepted))
        hygiene = completion_hygiene(root, task)
        if hygiene['blocking'] and result['verdict'] != 'paused':
            result = dict(verdict='continue', reason='collect results and close owned agents or resolve explicit handoff: ' +
                          ', '.join(row['agent_id'] for row in hygiene['owned_open'] if row['agent_id'] in hygiene['blocking']) +
                          ('; explicit handoff required from another owner' if hygiene['foreign_open'] else ''), unmet=['child-cleanup'])
    except (ValueError, KeyError, TypeError, OSError) as exc:
        task = {}
        result = dict(verdict='invalid', reason='completion hygiene unavailable: ' + str(exc), unmet=[])
    audit = dict(event='Stop', session_id=state['session_id'], task_id=task_id,
                 timestamp=datetime.now(timezone.utc).isoformat(), verdict=result['verdict'],
                 reason=result['reason'], unmet=result.get('unmet', []))
    routine_append(root / 'hook-audit.jsonl', audit)
    if result['verdict'] in ('complete', 'blocked', 'paused'):
        return {}
    if task.get('runtime_policy', {}).get('native_continuation', 'hook') in ('goal', 'manual'):
        return {'systemMessage': 'Megaskill task remains unfinished: ' + result['reason'] +
                '. Continuation is delegated to the configured native goal or manual executor.'}
    verified = set(accepted) if task else set()
    seen = set(control.get('seen_accepted', []))
    progress = bool(verified - seen)
    previous = control.get('unchanged_attempts', 0)
    previous = previous if type(previous) is int and previous >= 0 else 0
    attempts = 1 if progress or previous == 0 else previous + 1
    control.update(seen_accepted=sorted(seen | verified), unchanged_attempts=attempts,
                   exhausted=bool(control.get('exhausted')) or attempts > 3)
    state['completion_control'] = control
    atomic_json(path, state)
    routine_append(root / 'hook-audit.jsonl', dict(event='Stop', session_id=state['session_id'],
        task_id=task_id, timestamp=datetime.now(timezone.utc).isoformat(), verdict=result['verdict'],
        reason=result['reason'], attempts=attempts, diagnostic='retry-budget'))
    if control.get('exhausted'):
        return {'systemMessage': 'Megaskill task remains unfinished after unchanged retries and a diagnosis request. '
                'Automatic retries are paused; an explicit continue or execute restarts them. No edit restriction was imposed.'}
    reason = ('Megaskill continuation: ' + result['reason'] + '. Original goal: ' + task.get('goal', state['goal']) +
              '. Continue authorized work and verify actual outcomes. This retry grants no new permission.')
    if attempts == 3:
        reason += (' Repeated attempts show no new verified progress. Perform root-cause diagnosis, '
                   'inspect the controlling instructions and obtain independent review when useful; '
                   'change the approach instead of repeating the same failed attempt.')
    return {'decision':'block', 'reason':reason}


def _bound_plan_hash(state):
    if not state.get('root') or not state.get('task_id'): return None
    try:
        from mega_completion import load_contract
        return load_contract(Path(state['root']), state['task_id'], check_plan=False)['plan_hash']
    except (ValueError, KeyError, TypeError, OSError):
        return None


def _handle(payload):
    """Record observations; task metadata never becomes an instruction."""
    native_sid = payload.get('session_id', '')
    identity_key(native_sid)
    state = read_json(state_for(payload), {})
    state = state if isinstance(state, dict) else {}
    sid = native_sid
    name = payload.get('hook_event_name')
    if name not in ('SubagentStart', 'SubagentStop'):
        routes = state.get('child_turns', {})
        child_id = payload.get('agent_id') or (routes.get(payload.get('turn_id')) if isinstance(routes, dict) else None)
        if child_id:
            child = read_json(binding_root() / (identity_key(child_id) + '.json'), {})
            if (isinstance(child, dict) and child.get('parent_session_id') == native_sid
                    and child.get('task_id') == state.get('task_id') and child.get('root') == state.get('root')):
                sid, state = child_id, child
    routine_append(receipt_path(sid), dict(
        event=name, session_id=sid, native_session_id=native_sid,
        turn_id=payload.get('turn_id'), agent_id=payload.get('agent_id'),
        timestamp=datetime.now(timezone.utc).isoformat(),
        handler_revision=handler_revision(), task_id=state.get('task_id'),
        root=state.get('root'), plan_hash=_bound_plan_hash(state),
        binding_directory=str(binding_root().resolve()),
        policy='completion-retry-with-user-unlock'))
    active_payload = dict(payload, session_id=sid)
    active_path = binding_root() / (identity_key(sid) + '.json')
    if state and name == 'UserPromptSubmit':
        return user_control(active_payload, state, active_path)
    if state and name == 'Interrupt' and not state.get('is_child'):
        state['completion_control'] = dict(paused=True, reason='user-interruption')
        atomic_json(active_path, state)
        return {}
    if state and name == 'Stop':
        active_observation(payload, state, active_path)
        return completion_stop(active_payload, state, active_path)
    task_id = state.get('task_id')
    root = Path(state['root']) if isinstance(state.get('root'), str) else None
    if task_id and root and name in ('SubagentStart', 'SubagentStop', 'PostToolUse'):
        from mega_agents import observe
        observe(dict(payload, session_id=state.get('parent_session_id', native_sid)), root, task_id)
    if task_id and name == 'SubagentStart' and payload.get('agent_id'):
        child_id = payload['agent_id']
        identity_key(child_id)
        # Identity metadata only; no inferred authority or role ceiling.
        child = {k: state[k] for k in ('root', 'task_id', 'goal', 'mode') if k in state}
        child.update(session_id=child_id, parent_session_id=native_sid, is_child=True)
        atomic_json(binding_root() / (identity_key(child_id) + '.json'), child)
        if payload.get('turn_id'):
            state.setdefault('child_turns', {})[payload['turn_id']] = child_id
            atomic_json(state_for(payload), state)
    # Tool calls are never denied by this adapter.
    return active_observation(payload, state, active_path)



def active_observation(payload, state, path):
    """Bounded diagnostics, never a permission or competing continuation driver."""
    event = payload.get('hook_event_name')
    if event not in ('PreToolUse', 'PostToolUse', 'SubagentStart', 'SubagentStop', 'Stop'):
        return {}
    root, task_id = state.get('root'), state.get('task_id')
    if not root or not task_id: return {}
    root = Path(root)
    if not (root / 'tasks' / (safe_id(task_id) + '.supervision.json')).is_file(): return {}
    messages = []
    hints = payload.get('tool_input')
    hints = hints if isinstance(hints, dict) else {}
    hinted = payload.get('task_id') or hints.get('task_id')
    hinted_root = payload.get('root') or hints.get('megaskill_task_root') or (hints.get('root') if hinted else None)
    if (hinted and hinted != task_id) or (hinted_root and Path(str(hinted_root)).resolve() != root.resolve()):
        messages.append('Megaskill binding mismatch: native observer is bound to ' + task_id +
                        '; explicitly qualify the current assignment before heavy work. No binding was replaced.')
    else:
        try:
            from mega_completion import load_contract
            from mega_supervision import observe
            task = load_contract(root, task_id, check_plan=False)
            observed = observe(root, task, dict(payload, session_id=state.get('parent_session_id', state.get('session_id'))))
            messages.extend(observed.get('messages', []))
        except (ValueError, TypeError, KeyError, OSError) as exc:
            messages.append('Megaskill supervision unavailable: ' + str(exc)[:300])
    # A sweep scans only registered artifacts, with explicit metadata/time bounds.
    tick = time.time()
    if tick - state.get('last_artifact_sweep', 0) >= 30:
        state['last_artifact_sweep'] = tick
        atomic_json(path, state)
        registry = root / 'artifacts' / safe_id(task_id) / 'registry.json'
        if registry.is_file():
            try:
                from mega_artifacts import sweep
                report = sweep(root, task_id, max_files=32, max_bytes=8*1024*1024,
                               max_entries=32, max_seconds=0.25)
                if report.get('failed'): messages.append('Megaskill cleanup deferred: inspect retained deletion diagnostics.')
            except (ValueError, TypeError, KeyError, OSError) as exc:
                messages.append('Megaskill cleanup unavailable; protected files retained: ' + str(exc)[:200])
    if not messages: return {}
    text = '\n'.join(messages)[:1800]
    if event in ('PreToolUse', 'PostToolUse'):
        return {'hookSpecificOutput': {'hookEventName': event, 'additionalContext': text}}
    return {'systemMessage': text}



_routine_warnings = []


def routine_append(path, value):
    root = value.get('root')
    if root is None and Path(path).name == 'hook-audit.jsonl': root = Path(path).parent
    result = append_routine_jsonl(path, value, root=root)
    if not result['appended']:
        _routine_warnings.append('Megaskill routine observation log deferred: ' + result['reason'])


def handle(payload):
    _routine_warnings.clear()
    output = _handle(payload)
    if _routine_warnings:
        text = '\n'.join(dict.fromkeys(_routine_warnings))[:1000]
        name = payload.get('hook_event_name')
        if name in ('PreToolUse', 'PostToolUse', 'UserPromptSubmit'):
            specific = output.setdefault('hookSpecificOutput', {'hookEventName': name})
            specific['additionalContext'] = (specific.get('additionalContext', '') + '\n' + text).strip()[:2500]
        else:
            output['systemMessage'] = (output.get('systemMessage', '') + '\n' + text).strip()[:2500]
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--event')
    args = parser.parse_args()
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict):
            raise ValueError('hook input must be an object')
        if args.event:
            payload['hook_event_name'] = args.event
        with locked(state_for(payload).with_suffix('.lock')):
            output = handle(payload)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        # Optional observation must not turn corrupt/stale data into a work lock.
        print('Megaskill observation unavailable: ' + str(exc), file=sys.stderr)
        output = {}
    print(json.dumps(output))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
