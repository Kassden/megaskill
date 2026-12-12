#!/usr/bin/env python3
"""Track bounded, task/parent-owned children; native tools alone close threads."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sys
import tempfile


ROLES = {
    "thinker": "Explore assumptions, alternatives and disconfirming evidence.",
    "planner": "Define scoped work, dependencies and acceptance criteria.",
    "executor": "Implement within the assigned edit set.",
    "tester": "Exercise behavior and adversarial cases; report evidence.",
    "verifier": "Independently check acceptance criteria and outcome readback.",
    "orchestrator": "Coordinate dependencies and handoff; never spawn descendants.",
}
DEFAULT_MAX_OPEN = 3


def _text(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip() or any(
        ord(c) < 32 for c in value
    ):
        raise ValueError(f"{field} must be a nonempty, trimmed string without control characters")
    return value


def _limit(value) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("max_open must be a positive integer")
    return value


def _edits(value, root: Path) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("edit_set must be a list of literal paths")
    paths = []
    workspace = root.resolve().parent
    for raw in value:
        _text(raw, "edit path")
        if any(c in raw for c in "*?[]"):
            raise ValueError("edit paths must be literal, not globs")
        path = Path(raw)
        path = (workspace / path).resolve() if not path.is_absolute() else path.resolve()
        if not path.is_relative_to(workspace) or path.is_relative_to(root.resolve()):
            raise ValueError("edit paths must stay within workspace and outside registry root")
        paths.append(str(path))
    return sorted(set(paths))


def _receipt(value, agent_id: str) -> dict:
    # Bind the unmodified native result to the exact call, not a claimed closed flag.
    if not isinstance(value, dict) or value.get("tool") not in ("close_agent", "multi_agent_v1__close_agent", "multi_agent_v1.close_agent", "multi_agent_v1close_agent"):
        raise ValueError("receipt must identify native close_agent")
    if value.get("arguments") not in ({"id": agent_id}, {"target": agent_id}, {"agent_path": agent_id}):
        raise ValueError("receipt arguments must identify this exact child")
    result = value.get("result")
    if not isinstance(result, dict) or set(result) not in ({"status"}, {"previous_status"}):
        raise ValueError("receipt result must contain native status or previous_status")
    status = result.get("previous_status", result.get("status"))
    if isinstance(status, str) and status in {"pending_init", "running", "shutdown", "interrupted"}:
        return value
    if isinstance(status, dict) and len(status) == 1:
        key = next(iter(status))
        if (key == "completed" and (status[key] is None or isinstance(status[key], str))
                or key == "errored" and isinstance(status[key], str)):
            return value
    raise ValueError("unsupported or unsuccessful native close result")


def _read(root: Path) -> dict:
    path = root / "agents.json"
    if not path.exists():
        return {"version": 1, "agents": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported agent registry")
    if not isinstance(data.get("agents"), list):
        raise ValueError("registry agents must be a list")
    ids = set()
    for row in data["agents"]:
        if not isinstance(row, dict):
            raise ValueError("invalid agent record")
        for field in ("agent_id", "task_id", "parent_session_id", "objective", "verification"):
            _text(row.get(field), field)
        if row["agent_id"] in ids or row["agent_id"] == row["parent_session_id"]:
            raise ValueError("duplicate or self-owned child")
        ids.add(row["agent_id"])
        if (not isinstance(row.get("role"), str) or row["role"] not in ROLES
                or row.get("status") not in ("assigned", "completed", "closed")):
            raise ValueError("invalid agent role or status")
        _limit(row.get("max_open"))
        if row.get("edit_set") != _edits(row.get("edit_set"), root):
            raise ValueError("registry edit paths must be canonical")
        if row["status"] == "closed":
            _receipt(row.get("close_receipt"), row["agent_id"])
        elif "close_receipt" in row:
            raise ValueError("open child has a close receipt")
    for row in data["agents"]:
        if 'handoff_history' in row or 'native_parent_session_id' in row:
            native_parent = _text(row.get('native_parent_session_id'), 'native_parent_session_id')
            history = row.get('handoff_history')
            if not isinstance(history, list) or not history:
                raise ValueError('handoff requires nonempty ownership history')
            previous = native_parent
            for entry in history:
                if not isinstance(entry, dict) or set(entry) != {'from', 'to', 'authority', 'reason', 'timestamp'}:
                    raise ValueError('invalid handoff history')
                for field in ('from', 'to', 'authority', 'reason', 'timestamp'):
                    _text(entry.get(field), 'handoff ' + field)
                if entry['from'] != previous or entry['from'] == entry['to'] or entry['to'] in ids:
                    raise ValueError('invalid logical ownership handoff chain')
                when = datetime.fromisoformat(entry['timestamp'])
                if when.tzinfo is None: raise ValueError('handoff timestamp requires timezone')
                previous = entry['to']
            if previous != row['parent_session_id'] or native_parent in ids:
                raise ValueError('handoff ownership/native parent mismatch')
    if any(row["parent_session_id"] in ids for row in data["agents"]):
        raise ValueError("registry contains recursive ownership")
    return data


@contextmanager
def _transaction(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    # Lock a stable inode; agents.json itself is replaced atomically.
    with (root / ".agents.lock").open("a", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        data = _read(root)
        before = json.dumps(data, sort_keys=True)
        yield data
        after = json.dumps(data, sort_keys=True)
        if before == after:
            return
        fd, name = tempfile.mkstemp(prefix=".agents-", suffix=".tmp", dir=root)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(after + "\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, root / "agents.json")
        finally:
            if os.path.exists(name):
                os.unlink(name)


def _owner(task_id: str, parent_session_id: str):
    _text(task_id, "task_id")
    _text(parent_session_id, "parent_session_id")


def _owned(data: dict, task_id: str, parent_session_id: str) -> list:
    return [row for row in data["agents"] if row["task_id"] == task_id
            and row["parent_session_id"] == parent_session_id]


def _spawn_check(data: dict, task_id: str, parent_session_id: str) -> dict:
    if any(row["agent_id"] == parent_session_id for row in data["agents"]):
        return {"allowed": False, "reason": "recursive spawning by a registered child is forbidden"}
    owned = _owned(data, task_id, parent_session_id)
    limit = owned[0]["max_open"] if owned else DEFAULT_MAX_OPEN
    if any(row["max_open"] != limit for row in owned):
        raise ValueError("inconsistent owner quota in registry")
    count = sum(row["status"] != "closed" for row in owned)
    return {"allowed": count < limit, "open_count": count, "max_open": limit,
            "reason": "owned child slot available" if count < limit else
            "open owned child quota exceeded; completed children still count"}


def check_spawn(root: Path, task_id: str, parent_session_id: str) -> dict:
    """Read-only PreToolUse decision; actual spawned IDs arrive in PostToolUse."""
    _owner(task_id, parent_session_id)
    return _spawn_check(_read(root), task_id, parent_session_id)


def assign(root: Path, task_id: str, parent_session_id: str, agent_id: str,
           role: str, objective: str, edit_set: list[str], verification: str,
           max_open: int = DEFAULT_MAX_OPEN) -> dict:
    """Register a native child ID; never invoke a spawn tool."""
    _owner(task_id, parent_session_id)
    _text(agent_id, "agent_id")
    _text(objective, "objective")
    _text(verification, "verification")
    if not isinstance(role, str) or role not in ROLES:
        raise ValueError("unknown responsibility")
    _limit(max_open)
    edits = _edits(edit_set, root)
    with _transaction(root) as data:
        if agent_id == parent_session_id or any(
            row["agent_id"] == parent_session_id or row["parent_session_id"] == agent_id
            or row.get("native_parent_session_id") == agent_id
            for row in data["agents"]
        ):
            raise ValueError("recursive spawning/self-ownership is forbidden")
        existing = next((row for row in data["agents"] if row["agent_id"] == agent_id), None)
        refining = (existing is not None and existing["task_id"] == task_id
                    and existing["parent_session_id"] == parent_session_id
                    and existing.get("scope_confirmed") is False and existing["status"] != "closed")
        if existing is not None and not refining:
            raise ValueError("child ID is already registered; ownership cannot be reassigned")
        owned = _owned(data, task_id, parent_session_id)
        if any(row["max_open"] != max_open for row in owned):
            raise ValueError("max_open is fixed for this task and parent")
        if not refining and sum(row["status"] != "closed" for row in owned) >= max_open:
            raise ValueError("open owned child quota exceeded; completed children still count")
        for row in data["agents"]:
            if row["status"] == "closed" or row is existing:
                continue
            for left in map(Path, edits):
                for right in map(Path, row["edit_set"]):
                    if left == right or left.is_relative_to(right) or right.is_relative_to(left):
                        raise ValueError(f"edit set overlaps open child {row['agent_id']}")
        if refining:
            row = existing
            row.update(role=role, objective=objective, edit_set=edits,
                       verification=verification, scope_confirmed=True)
        else:
            row = dict(agent_id=agent_id, task_id=task_id, parent_session_id=parent_session_id,
                       role=role, objective=objective, edit_set=edits, verification=verification,
                       max_open=max_open, status="assigned")
            data["agents"].append(row)
    return row


def list_agents(root: Path, task_id: str, parent_session_id: str) -> list:
    _owner(task_id, parent_session_id)
    return _owned(_read(root), task_id, parent_session_id)


def open_agents(root: Path, task_id: str) -> list:
    """Return unclosed records for this exact task across its parents, read-only."""
    _text(task_id, "task_id")
    return [row for row in _read(root)["agents"]
            if row["task_id"] == task_id and row["status"] != "closed"]


def completion_hygiene(root: Path, task: dict) -> dict:
    """Resolve lifecycle assurance without changing ownership or inventing receipts.

    Completion and native closure are separate facts. Foreign records require
    their recorded owner's handoff even when a completed result is available.
    """
    if not isinstance(task, dict):
        raise ValueError("task contract must be an object")
    task_id = _text(task.get("task_id"), "task_id")
    version = task.get("schema_version", 1)
    if type(version) is not int or version not in (1, 2):
        raise ValueError("unsupported task schema_version")
    unavailable = False
    if version == 2:
        policy = task.get("runtime_policy")
        if (not isinstance(policy, dict) or set(policy) != {
                "native_closure", "close_tool_available", "native_continuation"}
                or policy["native_closure"] not in ("required", "unavailable")
                or type(policy["close_tool_available"]) is not bool
                or policy["native_continuation"] not in ("hook", "goal", "manual")
                or (policy["native_closure"] == "unavailable"
                    and policy["close_tool_available"])):
            raise ValueError("invalid task runtime_policy")
        unavailable = policy["native_closure"] == "unavailable"
    parent = task.get("session_id")
    if parent is not None:
        _text(parent, "session_id")
    records = open_agents(root, task_id)
    owned = [row for row in records if row["parent_session_id"] == parent]
    foreign = [row for row in records if row["parent_session_id"] != parent]
    blocking, limitations = [], []
    for row in owned:
        identity = f'{row["agent_id"]} (owner {row["parent_session_id"]})'
        if unavailable and row["status"] == "completed":
            limitations.append(f"Native closure unverified for {identity}: completed result retained; close tool unavailable.")
        else:
            blocking.append(row["agent_id"])
            action = ("collect its result before completion; native closure remains unverified"
                      if unavailable else "collect its result and obtain an actual native close receipt")
            limitations.append(f"Child {identity} requires recovery: {action}.")
    for row in foreign:
        blocking.append(row["agent_id"])
        limitations.append(
            f'Foreign child {row["agent_id"]} belongs to {row["parent_session_id"]}; '
            f'current owner {parent or "unbound"} must obtain explicit handoff from that owner '
            'and reconcile its result and native closure. Ownership was not transferred.')
    return {"blocking": blocking, "owned_open": owned, "foreign_open": foreign,
            "limitations": limitations}



def handoff(root: Path, task_id: str, from_parent_session_id: str,
            to_parent_session_id: str, agent_id: str, authority: str, reason: str) -> dict:
    """Explicitly transfer logical responsibility for a collected child result.

    This records caller-supplied authority, not native delegation or authentication.
    Native parent lineage and native receipts remain unchanged.
    """
    _owner(task_id, from_parent_session_id)
    _text(to_parent_session_id, 'to_parent_session_id')
    _text(agent_id, 'agent_id')
    _text(authority, 'authority'); _text(reason, 'reason')
    if from_parent_session_id == to_parent_session_id:
        raise ValueError('handoff requires a different logical parent')
    with _transaction(root) as data:
        row = next((row for row in _owned(data, task_id, from_parent_session_id)
                    if row['agent_id'] == agent_id), None)
        if row is None:
            raise ValueError('handoff child must match exact task and current parent')
        if row['status'] != 'completed':
            raise ValueError('handoff requires a completed, unclosed child result')
        if any(other['agent_id'] == to_parent_session_id for other in data['agents']):
            raise ValueError('self/recursive handoff target is forbidden')
        target = _spawn_check(data, task_id, to_parent_session_id)
        if not target['allowed']:
            raise ValueError(target['reason'])
        # All failure-prone checks precede mutation; transaction preserves bytes on error.
        previous_native_parent = row.get('native_parent_session_id', from_parent_session_id)
        entry = {'from': from_parent_session_id, 'to': to_parent_session_id,
                 'authority': authority, 'reason': reason, 'timestamp': datetime.now(timezone.utc).isoformat()}
        row.update(parent_session_id=to_parent_session_id,
                   native_parent_session_id=previous_native_parent, max_open=target['max_open'],
                   handoff_history=[*row.get('handoff_history', []), entry])
    return row


def _change(root: Path, task_id: str, parent_session_id: str, agent_id: str,
            receipt: dict | None = None) -> dict:
    _owner(task_id, parent_session_id)
    _text(agent_id, "agent_id")
    if receipt is not None:
        _receipt(receipt, agent_id)
    with _transaction(root) as data:
        row = next((row for row in _owned(data, task_id, parent_session_id)
                    if row["agent_id"] == agent_id), None)
        if row is None:
            raise ValueError("child is not owned by this exact task and parent")
        if row["status"] == "closed":
            if receipt is not None and row["close_receipt"] == receipt:
                return row
            raise ValueError("closed child cannot be completed or have its receipt replaced")
        row["status"] = "closed" if receipt is not None else "completed"
        if receipt is not None:
            row["close_receipt"] = receipt
    return row


def complete(root: Path, task_id: str, parent_session_id: str, agent_id: str) -> dict:
    return _change(root, task_id, parent_session_id, agent_id)


def close(root: Path, task_id: str, parent_session_id: str, agent_id: str, receipt: dict) -> dict:
    _receipt(receipt, agent_id)
    return _change(root, task_id, parent_session_id, agent_id, receipt)


def cleanup(root: Path, task_id: str, parent_session_id: str) -> dict:
    """Diagnose exact logical ownership under the task's actual closure policy.

    This is read-only. Requested parents other than the task's current executor
    receive explicitly scoped diagnostics, never an implicit ownership transfer.
    """
    _owner(task_id, parent_session_id)
    from mega_store import safe_id
    contract_path = root / 'tasks' / (safe_id(task_id) + '.json')
    present = contract_path.exists() or contract_path.is_symlink()
    if present:
        from mega_completion import load_contract
        # A stale plan cannot prevent recovery; malformed present contracts must
        # never fall back to the legacy close-required policy.
        task = load_contract(root, task_id, check_plan=False)
        task_session = task.get('session_id')
        if task_session is not None:
            _text(task_session, 'session_id')
    else:
        task = {'schema_version': 1, 'task_id': task_id}
        task_session = None
    hygiene = completion_hygiene(root, dict(task, session_id=parent_session_id))
    unavailable = (task['schema_version'] == 2
                   and task['runtime_policy']['native_closure'] == 'unavailable')
    ids = [row['agent_id'] for row in hygiene['owned_open']]
    return {'task_id': task_id, 'parent_session_id': parent_session_id,
            'owned_ids': ids,
            'policy_mode': 'unavailable' if unavailable else 'required',
            'policy_source': 'task-contract' if present else 'legacy-no-contract',
            'task_session_id': task_session,
            'requested_parent_is_task_owner': parent_session_id == task_session if present else None,
            'hygiene': hygiene,
            'required_native_close_calls': [] if unavailable else [
                {'tool': 'close_agent', 'arguments': {'target': agent_id}} for agent_id in ids
            ]}


def _observe_tool(payload: dict, root: Path, task_id: str, parent: str) -> dict:
    raw_tool = payload.get("tool_name")
    tool = raw_tool
    tool = tool.rsplit('__', 1)[-1].rsplit('.', 1)[-1] if isinstance(tool, str) else tool
    if tool in ('multi_agent_v1spawn_agent', 'multi_agent_v1close_agent'):
        tool = tool.removeprefix('multi_agent_v1')
    if tool not in ("spawn_agent", "close_agent"):
        return {"observed": False, "reason": "unrelated tool"}
    inputs, response = payload.get("tool_input"), payload.get("tool_response")
    # Current native Codex emits tool_response as JSON text for these tools;
    # fixtures and other hosts may already provide the decoded object.
    if isinstance(response, str):
        response = json.loads(response)
    if not isinstance(inputs, dict) or not isinstance(response, dict):
        raise ValueError("native tool_input and tool_response must be JSON objects")
    if tool.endswith("close_agent"):
        targets = [inputs[key] for key in ('target', 'id', 'agent_path') if key in inputs]
        if len(targets) != 1:
            raise ValueError("ambiguous or missing close target/id arguments")
        agent_id = _text(targets[0], "close target")
        owned = next((row for row in _read(root)['agents'] if row['task_id'] == task_id
                      and row['agent_id'] == agent_id and parent in
                      (row['parent_session_id'], row.get('native_parent_session_id'))), None)
        if owned is None:
            return {"observed": False, "reason": "child not owned"}
        proof = {"tool": raw_tool, "arguments": inputs, "result": response}
        row = close(root, task_id, owned["parent_session_id"], agent_id, proof)
        return {"observed": True, "agent": row}
    identities = [response[key] for key in ("agent_id", "agent_path", "task_name") if key in response]
    if not identities:
        return {"observed": False, "reason": "spawn response has no child ID"}
    if any(key in response for key in ("error", "isError")):
        raise ValueError("spawn response contains error fields")
    if any(identity != identities[0] for identity in identities):
        raise ValueError('ambiguous spawned agent identity')
    agent_id = _text(identities[0], "spawned agent_id")
    with _transaction(root) as data:
        existing = next((row for row in data["agents"] if row["agent_id"] == agent_id), None)
        if existing is not None:
            if existing["task_id"] != task_id or existing.get("native_parent_session_id", existing["parent_session_id"]) != parent:
                return {"observed": False, "reason": "child not owned"}
            # A delayed spawn result must not erase assignment, completion, or closure.
            return {"observed": True, "agent": existing}
        if agent_id == parent or any(agent_id in (row["parent_session_id"], row.get("native_parent_session_id")) for row in data["agents"]):
            raise ValueError("recursive spawning/self-ownership is forbidden")
        check = _spawn_check(data, task_id, parent)
        if "open_count" not in check:
            raise ValueError(check["reason"])
        raw_role = inputs.get("role", inputs.get("agent_type", "default"))
        if isinstance(raw_role, str) and raw_role.startswith("megaskill-"):
            raw_role = raw_role.removeprefix("megaskill-")
        role = raw_role if isinstance(raw_role, str) and raw_role in ROLES else (
            "thinker" if raw_role == "explorer" else "executor")
        message = inputs.get("message", inputs.get("prompt", ""))
        objective = " ".join(message.split())[:240].strip() if isinstance(message, str) else ""
        _text(objective or "Confirm scope from native spawn instructions", "spawn objective")
        row = dict(agent_id=agent_id, task_id=task_id, parent_session_id=parent,
                   role=role, objective=objective or "Confirm scope from native spawn instructions",
                   edit_set=[], verification="Parent must confirm verification criteria",
                   max_open=check["max_open"], status="assigned", scope_confirmed=False,
                   spawn_receipt={"tool": raw_tool, "arguments": inputs, "result": response})
        # PostToolUse cannot undo a native spawn. Keep raced/excess children visible for cleanup.
        if not check["allowed"]:
            row["policy_violation"] = check["reason"]
        data["agents"].append(row)
    return {"observed": True, "agent": row, "role_metadata": {
        "role": role, "description": ROLES[role], "scope_confirmed": False}}


def observe(payload: dict, root: Path, task_id: str) -> dict:
    """Observe lifecycle or actual native tool results, preserving exact ownership."""
    _text(task_id, "task_id")
    if not isinstance(payload, dict):
        raise ValueError("hook payload must be an object")
    event = payload.get("hook_event_name")
    if event not in ("SubagentStart", "SubagentStop", "PostToolUse"):
        raise ValueError("unsupported subagent hook event")
    parent = _text(payload.get("session_id"), "session_id")
    if "task_id" in payload and payload["task_id"] != task_id:
        return {"observed": False, "reason": "task mismatch"}
    if event == "PostToolUse":
        return _observe_tool(payload, root, task_id, parent)
    agent_id = _text(payload.get("agent_id"), "agent_id")
    def native_match(row):
        return (row['task_id'] == task_id and row['agent_id'] == agent_id
                and row.get('native_parent_session_id', row['parent_session_id']) == parent)
    if not any(native_match(row) for row in _read(root)['agents']):
        return {"observed": False, "reason": "child not owned"}
    with _transaction(root) as data:
        row = next(row for row in data['agents'] if native_match(row))
        if row["status"] == "closed":
            return {"observed": False, "reason": "child already closed"}
        row["status"] = "assigned" if event == "SubagentStart" else "completed"
        row["last_observation"] = {"event": event,
                                   "timestamp": datetime.now(timezone.utc).isoformat()}
    return {"observed": True, "agent": row}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("roles", help="on-demand responsibilities; no mandatory roster")
    for name in ("assign", "list", "complete", "close", "cleanup", "handoff"):
        command = sub.add_parser(name)
        command.add_argument("--root", type=Path, default=Path.cwd() / ".mega",
                             help="registry directory (workspace/.mega)")
        command.add_argument("--task-id", required=True)
        if name == 'handoff':
            command.add_argument('--from-parent-session-id', required=True)
            command.add_argument('--to-parent-session-id', required=True)
            command.add_argument('--authority', required=True); command.add_argument('--reason', required=True)
        else:
            command.add_argument("--parent-session-id", required=True)
        if name in {"assign", "complete", "close", "handoff"}:
            command.add_argument("--agent-id", required=True)
        if name == "assign":
            command.add_argument("--role", choices=ROLES, required=True)
            command.add_argument("--objective", required=True)
            command.add_argument("--edit", action="append", default=[], dest="edit_set")
            command.add_argument("--verification", required=True)
            command.add_argument("--max-open", type=int, default=DEFAULT_MAX_OPEN)
        if name == "close":
            command.add_argument("--receipt", required=True, type=Path,
                                 help="JSON call/result receipt file; '-' reads stdin")
    args = vars(parser.parse_args(argv))
    name = args.pop("command")
    try:
        if name == "roles":
            result = ROLES
        else:
            if name == "close":
                path = args["receipt"]
                args["receipt"] = json.loads(sys.stdin.read() if str(path) == "-"
                                             else path.read_text(encoding="utf-8"))
            result = {"assign": assign, "list": list_agents, "complete": complete,
                      "close": close, "cleanup": cleanup, "handoff": handoff}[name](**args)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
