"""Owned scratch lifecycle. Nothing outside registered managed scratch is disposable."""
import contextlib
import json
import os
from pathlib import Path
import stat
import subprocess
import time
import uuid
from mega_store import atomic_json, locked, read_json, safe_id

CLASSES = {'disposable', 'canonical', 'failure', 'source', 'input', 'proof', 'rollback', 'dependency', 'database'}


def _base(root, task_id):
    root = Path(root).absolute()
    base = root / 'artifacts' / safe_id(task_id)
    for path in (root, root / 'artifacts', base):
        if path.is_symlink():
            raise ValueError('symlink registry root')
    return base


@contextlib.contextmanager
def _registry(root, task_id):
    base = _base(root, task_id)
    if (base / 'registry.lock').is_symlink():
        raise ValueError('symlink registry lock')
    with locked(base / 'registry.lock'):
        path = base / 'registry.json'
        if path.is_symlink():
            raise ValueError('symlink registry')
        if path.exists() and path.stat().st_size > 4 * 1024 * 1024:
            raise ValueError('artifact registry size budget exceeded')
        data = read_json(path, {'version': 1, 'task_id': task_id, 'jobs': {}, 'artifacts': {}, 'roots': {}, 'receipts': []})
        if data.get('version') != 1 or data.get('task_id') != task_id:
            raise ValueError('unsupported artifact registry')
        yield data
        _compact_jobs(data)
        if len(json.dumps(data).encode()) > 4 * 1024 * 1024:
            raise ValueError('artifact registry size budget exceeded')
        atomic_json(path, data)


def managed_root(root, task_id):
    base = _base(root, task_id) / 'scratch'
    if base.is_symlink():
        raise ValueError('symlink scratch')
    base.parent.mkdir(parents=True, exist_ok=True)
    try:
        base.mkdir(mode=0o700)
        atomic_json(base / '.owner.json', {'task_id': task_id, 'identity': _stamp(base.stat())[:3]})
    except FileExistsError:
        marker = base / '.owner.json'
        if marker.is_symlink() or not marker.is_file() or marker.stat().st_size > 4096:
            raise ValueError('unowned scratch root')
        owner = read_json(marker)
        if owner != {'task_id': task_id, 'identity': _stamp(base.stat())[:3]}:
            raise ValueError('scratch root identity changed')
    return base


def create_managed_root(root, task_id, path):
    path = Path(path).absolute()
    workspace = Path(root).resolve().parent
    if '..' in path.parts or not path.is_relative_to(workspace) or path.is_relative_to(Path(root).resolve()):
        raise ValueError('external managed root must be new workspace output directory')
    if any(part in {'src', 'source', 'tests', 'fixtures', '.git', '.agents', '.codex'} for part in path.relative_to(workspace).parts):
        raise ValueError('maintained source roots protected')
    for parent in path.parents:
        if parent.is_symlink():
            raise ValueError('symlink parent')
    path.mkdir(mode=0o700)  # Exclusive creation: never adopt an existing directory.
    with _registry(root, task_id) as data:
        data.setdefault('roots', {})[str(path)] = _stamp(path.stat())[:3]
    return path


def _roots(root, task_id, data):
    result = [managed_root(root, task_id)]
    for raw, identity in data.get('roots', {}).items():
        path = Path(raw)
        if path.is_symlink() or _stamp(path.stat())[:3] != identity:
            raise ValueError('managed root inode/ownership changed')
        if any(parent.is_symlink() for parent in path.parents):
            raise ValueError('managed root ancestor changed')
        result.append(path)
    return result


def _identity(pid):
    result = subprocess.run(['ps', '-p', str(int(pid)), '-o', 'lstart='], capture_output=True, text=True, timeout=2)
    return result.stdout.strip() if result.returncode == 0 else None


def job_start(root, task_id, job_id, pid=None):
    safe_id(job_id)
    pid = os.getpid() if pid is None else int(pid)
    identity = _identity(pid)
    if not identity:
        raise ValueError('job process absent')
    with _registry(root, task_id) as data:
        if job_id in data['jobs']:
            raise ValueError('job already registered; explicit recovery required')
        data['jobs'][job_id] = {'state': 'active', 'pid': pid, 'start_identity': identity}
    return data['jobs'][job_id]


def job_finish(root, task_id, job_id, state='completed'):
    if state not in ('completed', 'failed'):
        raise ValueError('invalid job completion')
    with _registry(root, task_id) as data:
        job = data['jobs'][job_id]
        if job['pid'] != os.getpid():
            raise ValueError('only owning controller process may complete its lease')
        if job['state'] != 'active' or _identity(job['pid']) != job['start_identity']:
            raise ValueError('lease changed/stale; explicit recovery required')
        job['state'] = state
    return job


def recover_job(root, task_id, job_id, reason):
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError('explicit recovery reason required')
    with _registry(root, task_id) as data:
        job = data['jobs'][job_id]
        if _identity(job['pid']) == job['start_identity']:
            raise ValueError('cannot recover a live lease')
        job.update(state='recovered', recovery_reason=reason[:1000])
    return job


def _stamp(info):
    return [info.st_dev, info.st_ino, info.st_uid, info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def _snapshot(path):
    result = {}
    def visit(current, relative):
        info = current.lstat()
        if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)) or info.st_uid != os.getuid():
            raise ValueError('non-owned regular file/directory or symlink')
        if stat.S_ISREG(info.st_mode) and info.st_nlink != 1:
            raise ValueError('hardlinked artifact')
        result[relative] = {'stamp': _stamp(info), 'directory': stat.S_ISDIR(info.st_mode)}
        if len(result) > 10000:
            raise ValueError('artifact registration entry budget exceeded')
        if stat.S_ISDIR(info.st_mode):
            for child in current.iterdir():
                visit(child, child.name if relative == '.' else relative + '/' + child.name)
    visit(path, '.')
    return result


def register(root, task_id, artifact_id, path, job_id, purpose, retention='disposable', consumers=None):
    safe_id(artifact_id)
    if retention not in CLASSES or not isinstance(purpose, str) or not purpose.strip():
        raise ValueError('explicit purpose and known retention required')
    base = managed_root(root, task_id)
    path = Path(path).absolute()
    if '..' in path.parts:
        raise ValueError('artifact traversal')
    for parent in [path, *path.parents]:
        if parent.is_symlink():
            raise ValueError('symlink artifact path')
    entries = _snapshot(path)
    consumers = list(consumers or [])
    with _registry(root, task_id) as data:
        if not any(path.parent == candidate for candidate in _roots(root, task_id, data)):
            raise ValueError('artifact must be direct child of owned managed root')
        if artifact_id in data['artifacts'] or job_id not in data['jobs']:
            raise ValueError('duplicate artifact or unknown job')
        if data['jobs'][job_id]['state'] != 'active':
            raise ValueError('artifact creation requires active producer')
        for consumer in consumers:
            if consumer not in data['jobs']:
                raise ValueError('consumer must be a registered job/lease')
        for row in data['artifacts'].values():
            other = Path(row['path'])
            if row['state'] != 'deleted' and (path.is_relative_to(other) or other.is_relative_to(path)):
                raise ValueError('overlapping artifact ownership')
        row = {'path': str(path), 'task_id': task_id, 'job_id': job_id, 'purpose': purpose,
               'retention': retention, 'consumers': consumers, 'state': 'ready', 'entries': entries}
        data['artifacts'][artifact_id] = row
    return row


def create(root, task_id, artifact_id, job_id, purpose, content=b'', retention='disposable', consumers=None):
    path = managed_root(root, task_id) / safe_id(artifact_id)
    with path.open('xb') as handle:
        handle.write(content.encode() if isinstance(content, str) else content)
    return register(root, task_id, artifact_id, path, job_id, purpose, retention, consumers)


def _references(root, contract_roots, max_metadata_bytes=4 * 1024 * 1024):
    paths = set()
    scanned = 0
    records = 0
    deadline = time.monotonic() + 1.0
    def collect(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if isinstance(key, str) and key.startswith('/'):
                    paths.add(Path(key).resolve())
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)
        elif isinstance(value, str) and value.startswith('/'):
            paths.add(Path(value).resolve())
    # Only task metadata, never whole-project scans. Malformed evidence fails closed.
    for directory in {Path(root), *(Path(p) for p in contract_roots)}:
        for path in (directory / 'tasks').glob('*.json*'):
            if path.suffix == '.lock':
                continue
            if time.monotonic() > deadline:
                raise ValueError('proof metadata time budget exceeded')
            scanned += path.stat().st_size
            if scanned > max_metadata_bytes:
                raise ValueError('proof metadata scan budget exceeded; explicit heavy sweep required')
            if path.name.endswith('.jsonl'):
                current = {}
                with path.open() as stream:
                    for line in stream:
                        if line.strip():
                            records += 1
                            if records > 10000 or time.monotonic() > deadline:
                                raise ValueError('proof metadata record/time budget exceeded')
                            item = json.loads(line)
                            if not isinstance(item, dict):
                                raise ValueError('malformed proof event: object required')
                            oid = item.get('obligation_id')
                            if item.get('kind') in ('edit', 'reopen', 'failed'):
                                current[oid] = []
                            elif item.get('kind') == 'proof':
                                current.setdefault(oid, []).append(item.get('artifacts', {}))
                for proofs in current.values():
                    collect(proofs)
            elif path.suffix == '.json':
                task = read_json(path)
                if path.name.endswith('.runs.json') and isinstance(task, list):
                    # Managed execution summaries are a bounded list, unlike
                    # contracts. Require the matching owning task contract;
                    # arbitrary list-shaped JSON must still fail closed.
                    owner_id = path.name[:-len('.runs.json')]
                    owner = read_json(path.with_name(owner_id + '.json'))
                    if (not isinstance(owner, dict) or owner.get('task_id') != owner_id
                            or len(task) > 16 or any(not isinstance(row, dict) for row in task)):
                        raise ValueError('malformed or unowned managed run summaries')
                    continue
                if not isinstance(task, dict):
                    raise ValueError('malformed task contract: object required')
                for key in ('acceptance', 'outcome_context', 'plan'):
                    collect(task.get(key))
    return paths


def _remove(parent_fd, name, entries, prefix='.', deleted=None, quarantine_fd=None):
    expected = entries[prefix]
    info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if _stamp(info) != expected['stamp']:
        raise ValueError('inode/ownership/content changed')
    if expected['directory']:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
        try:
            names = os.listdir(fd)
            wanted = {p.split('/')[-1] for p in entries if p != prefix and (p.rpartition('/')[0] or '.') == prefix}
            if set(names) != wanted:
                raise ValueError('unknown directory contents')
            for child in names:
                _remove(fd, child, entries, child if prefix == '.' else prefix + '/' + child, deleted, quarantine_fd)
        finally:
            os.close(fd)
        _quarantine_unlink(parent_fd, name, quarantine_fd, expected['stamp'], directory=True)
    else:
        _quarantine_unlink(parent_fd, name, quarantine_fd, expected['stamp'])
        if deleted is not None:
            deleted.append({'relative': prefix, 'logical_bytes': info.st_size})


def _quarantine_unlink(parent_fd, name, private_fd, expected, directory=False):
    """A retained writer FD cannot substitute a leaf after this atomic move.

    The private directory is outside the producer tree. This protects ordinary
    concurrent producers, not an adversarial same-UID process accessing our
    private quarantine or mutating an already-open file's contents.
    """
    if private_fd is None:
        raise ValueError('private deletion quarantine required')
    token = uuid.uuid4().hex
    os.rename(name, token, src_dir_fd=parent_fd, dst_dir_fd=private_fd)
    info = os.stat(token, dir_fd=private_fd, follow_symlinks=False)
    # Rename changes ctime; directory mtime/size changed by our child removals.
    width = 3 if directory else 5
    if _stamp(info)[:width] != expected[:width] or (stat.S_ISDIR(info.st_mode) != directory):
        raise ValueError('substituted entry preserved in private quarantine: ' + token)
    if directory:
        os.rmdir(token, dir_fd=private_fd)
    else:
        os.unlink(token, dir_fd=private_fd)


def sweep(root, task_id, dry_run=False, max_files=128, max_bytes=64 * 1024 * 1024, contract_roots=(), max_entries=128, max_seconds=1.0):
    if max_files < 1 or max_bytes < 1 or max_entries < 1 or max_seconds <= 0:
        raise ValueError('positive sweep budgets required')
    base = managed_root(root, task_id)
    before = os.statvfs(base); available_before = before.f_bavail * before.f_frsize
    report = {'task_id': task_id, 'dry_run': dry_run, 'deleted': [], 'skipped': [], 'failed': [], 'logical_bytes_deleted': 0}
    try:
        refs = _references(root, contract_roots)
    except (OSError, ValueError) as exc:
        report['failed'].append({'reason': str(exc)[:300]})
        return report
    files = 0
    with _registry(root, task_id) as data:
        roots = _roots(root, task_id, data)
        fd = None
        try:
            items = list(data['artifacts'].items())
            start = data.get('sweep_cursor', 0) % max(1, len(items))
            deadline = time.monotonic() + max_seconds
            for index in range(min(len(items), max_entries)):
                if time.monotonic() > deadline:
                    report['budget_exhausted'] = True
                    break
                aid, row = items[(start + index) % len(items)]
                data['sweep_cursor'] = (start + index + 1) % len(items)
                if row['state'] == 'deleted':
                    continue
                path = Path(row['path']); reason = None
                if row.get('task_id') != task_id or path.parent not in roots:
                    reason = 'foreign or non-direct managed ownership'
                elif row['retention'] != 'disposable':
                    reason = 'retained class'
                elif any(data['jobs'][j]['state'] not in ('completed', 'failed', 'recovered') for j in [row['job_id'], *row['consumers']]):
                    reason = 'active/stale producer or consumer; explicit recovery required'
                elif data['jobs'][row['job_id']]['state'] == 'failed' and not any(c['job_id'] == row['job_id'] for c in data.get('capsules', {}).values()):
                    reason = 'failed job requires retained failure capsule'
                elif any(path.resolve().is_relative_to(p) or p.is_relative_to(path.resolve()) for p in refs):
                    reason = 'current contract/proof reference requires explicit invalidation'
                count = len(row['entries'])
                size = sum(e['stamp'][3] for e in row['entries'].values() if not e['directory'])
                if files + count > max_files or report['logical_bytes_deleted'] + size > max_bytes:
                    reason = 'sweep budget; use explicit larger sweep'
                if reason:
                    report['skipped'].append({'id': aid, 'reason': reason}); continue
                removed = []
                private = None
                private_fd = None
                try:
                    if fd is not None:
                        os.close(fd)
                    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                    if _snapshot(path) != row['entries']:
                        raise ValueError('artifact changed or unknown contents')
                    if dry_run:
                        report['skipped'].append({'id': aid, 'reason': 'eligible dry-run'}); continue
                    # Quarantine under the already-open owned directory, validate
                    # again after rename, and restore on failure. Never follow links.
                    private = _base(root, task_id) / ('.leaf-delete-' + uuid.uuid4().hex)
                    private.mkdir(mode=0o700)
                    private_fd = os.open(private, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                    quarantine = '.delete-' + uuid.uuid4().hex
                    os.rename(path.name, quarantine, src_dir_fd=fd, dst_dir_fd=fd)
                    try:
                        # rename changes root ctime; preserve all other identity checks.
                        stamp = os.stat(quarantine, dir_fd=fd, follow_symlinks=False)
                        old = row['entries']['.']['stamp']
                        if _stamp(stamp)[:5] != old[:5]:
                            raise ValueError('ownership changed during quarantine')
                        row['entries']['.']['stamp'] = _stamp(stamp)
                        _remove(fd, quarantine, row['entries'], deleted=removed, quarantine_fd=private_fd)
                    except Exception:
                        try:
                            os.stat(quarantine, dir_fd=fd, follow_symlinks=False)
                            remains = True
                        except FileNotFoundError:
                            remains = False
                        if remains and not os.path.lexists(path):
                            os.rename(quarantine, path.name, src_dir_fd=fd, dst_dir_fd=fd)
                        raise
                    row['state'] = 'deleted'; row['entries'] = {}; files += count
                    report['logical_bytes_deleted'] += sum(item['logical_bytes'] for item in removed)
                    report['deleted'].append({'id': aid, 'path': str(path), 'logical_bytes': size})
                except (OSError, ValueError) as exc:
                    report['logical_bytes_deleted'] += sum(item['logical_bytes'] for item in removed)
                    report['failed'].append({'id': aid, 'reason': str(exc)[:300], 'partial_deleted': removed, 'preserved_quarantine': str(private) if private else None})
                finally:
                    if private_fd is not None:
                        os.close(private_fd)
                    if private is not None:
                        try:
                            private.rmdir()
                        except OSError:
                            pass
        finally:
            if fd is not None:
                os.close(fd)
        after = os.statvfs(base)
        report.update(available_before=available_before, available_after=after.f_bavail * after.f_frsize,
                      capacity_observation_is_not_attributable_reclaimed_bytes=True)
        deleted_ids = [aid for aid, row in data['artifacts'].items() if row['state'] == 'deleted']
        for aid in deleted_ids[:-256]:
            del data['artifacts'][aid]
        data['receipts'] = (data['receipts'] + [report])[-16:]
    return report


def status(root, task_id):
    with _registry(root, task_id) as data:
        return data


def _compact_jobs(data):
    referenced = set()
    for row in data.get('artifacts', {}).values():
        if row['state'] != 'deleted':
            referenced.update([row['job_id'], *row['consumers']])
    for row in data.get('capsules', {}).values():
        referenced.update([row['job_id'], *row.get('consumers', [])])
    disposable = [key for key, job in data['jobs'].items()
                  if job['state'] != 'active' and key not in referenced]
    for key in disposable[:-256]:
        del data['jobs'][key]


def _capsule_payload(task_id, job_id, command, summary, tail, max_bytes):
    from mega_task import redacted_failure
    arguments = command if isinstance(command, list) else [str(command)]
    payload = {'task_id': task_id, 'job_id': job_id, 'command': [redacted_failure(str(arg)[:1024], 512) for arg in arguments[:32]],
               'summary': redacted_failure(str(summary)[:4096], 2048),
               'tail': redacted_failure(tail.decode(errors='replace'), max_bytes),
               'diagnostic_truncated': len(arguments) > 32 or any(len(str(arg)) > 512 for arg in arguments[:32]),
               'command_argument_count': len(arguments)}
    import re
    source = re.search(r'plan_sha256=([a-f0-9]{64})', str(summary)[:4096])
    if source:
        payload['plan_sha256'] = source[1]
    if len(str(summary)) > 2048:
        payload['diagnostic_truncated'] = True
    def size():
        return len((json.dumps(payload, indent=2, sort_keys=True) + '\n').encode())
    # Account for JSON escaping, Unicode and formatting, not just Python chars.
    while size() > max_bytes:
        payload['diagnostic_truncated'] = True
        candidates = [(len(payload['summary']), 'summary'), (len(payload['tail']), 'tail')]
        candidates += [(len(arg), index) for index, arg in enumerate(payload['command'])]
        length, target = max(candidates, key=lambda pair: pair[0])
        if length == 0:
            raise ValueError('capsule byte budget cannot retain required identity/diagnostics')
        if isinstance(target, int):
            payload['command'][target] = payload['command'][target][:length // 2]
        else:
            payload[target] = payload[target][:length // 2] if target == 'summary' else payload[target][-length // 2:] if length > 1 else ''
    return payload


def failure_capsule(root, task_id, job_id, command, summary, log_path=None, max_bytes=8192, contract_roots=(), consumers=None):
    if type(max_bytes) is not int or max_bytes < 1 or max_bytes > 65536:
        raise ValueError('capsule size must be 1..65536')
    tail = b''
    if log_path:
        with open(log_path, 'rb') as stream:
            stream.seek(0, 2); stream.seek(max(0, stream.tell() - max_bytes)); tail = stream.read(max_bytes)
    payload = _capsule_payload(task_id, job_id, command, summary, tail, max_bytes)
    refs = _references(root, contract_roots)
    base = _base(root, task_id) / 'failures'
    path = base / (safe_id(job_id) + '.json')
    with _registry(root, task_id) as data:
        capsules = data.setdefault('capsules', {})
        if base.is_symlink():
            raise ValueError('symlink capsule root')
        if 'capsule_root' not in data:
            base.mkdir(mode=0o700)
            data['capsule_root'] = _stamp(base.stat())[:3]
        elif _stamp(base.stat())[:3] != data['capsule_root']:
            raise ValueError('capsule root ownership changed')
        consumers = list(consumers or [])
        if any(j not in data['jobs'] for j in consumers):
            raise ValueError('unknown capsule consumer')
        def protected(raw):
            target = Path(raw)
            item = capsules[raw]
            active = any(data['jobs'].get(j, {}).get('state') == 'active' for j in [item['job_id'], *item.get('consumers', [])])
            return active or any(target.is_relative_to(p) or p.is_relative_to(target) for p in refs)
        if str(path) in capsules and protected(str(path)):
            raise ValueError('capsule pinned by proof or active consumer')
        if str(path) not in capsules and path.exists():
            raise ValueError('unowned capsule path')
        while str(path) not in capsules and len(capsules) >= 8:
            candidate = next((raw for raw in capsules if not protected(raw)), None)
            if candidate is None:
                raise ValueError('capsule pool pressure: all retained capsules pinned')
            old = Path(candidate)
            if old.is_symlink() or _stamp(old.stat()) != capsules[candidate]['stamp']:
                raise ValueError('capsule ownership changed')
            old.unlink(); del capsules[candidate]
        if path.is_symlink():
            raise ValueError('symlink capsule')
        if str(path) in capsules and _stamp(path.stat()) != capsules[str(path)]['stamp']:
            raise ValueError('capsule content/ownership changed')
        atomic_json(path, payload)
        capsules[str(path)] = {'job_id': job_id, 'consumers': consumers, 'stamp': _stamp(path.stat())}
    return path
