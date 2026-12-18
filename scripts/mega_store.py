"""Small locked, atomic storage primitives shared by runtime commands."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile


@contextlib.contextmanager
def locked(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+', encoding='utf-8') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def read_json(path, default=None):
    path = Path(path)
    return json.loads(path.read_text()) if path.exists() else default


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, raw = tempfile.mkstemp(prefix='.mega-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write('\n')
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(raw, path)
    finally:
        if os.path.exists(raw):
            os.unlink(raw)


def append_jsonl(path, value):
    path = Path(path)
    with locked(path.with_suffix(path.suffix + '.lock')):
        with path.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(value, sort_keys=True) + '\n')
            handle.flush()
            os.fsync(handle.fileno())


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def safe_id(value):
    import re
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}', value):
        raise ValueError('invalid identifier')
    return value


def binding_root():
    return Path(os.environ.get('MEGA_BINDINGS_DIR', str(Path.home() / '.codex' / 'megaskill' / 'sessions')))


def identity_key(value):
    """Filesystem key for an opaque native identity; task IDs remain safe_id."""
    if not isinstance(value, str) or not value.strip() or len(value) > 512:
        raise ValueError('nonempty bounded native identity required')
    try:
        return safe_id(value)
    except ValueError:
        import hashlib
        return '.native-' + hashlib.sha256(value.encode()).hexdigest()


def append_routine_jsonl(path, value, root=None, max_bytes=256 * 1024, archives=2):
    """Bound routine observations only; never use for proof/session/review ledgers.

    Bounded metadata protection discovery precedes every append: appending to
    a pinned current log would invalidate required evidence too. Failure to
    establish safety stops append; current logs and pinned archives are retained.
    """
    path = Path(path)
    raw = (json.dumps(value, sort_keys=True) + '\n').encode()
    if len(raw) > max_bytes:
        return {'appended': False, 'reason': 'routine event exceeds bounded log size'}
    with locked(path.with_suffix(path.suffix + '.lock')):
        pool = [path] + [path.with_name(path.name + '.' + str(i)) for i in range(1, archives + 1)]
        if any(p.is_symlink() for p in pool):
            return {'appended': False, 'reason': 'routine log path is a symlink'}
        if root is None:
            return {'appended': False, 'reason': 'routine protection root unavailable'}
        try:
            from mega_artifacts import _references
            refs = _references(Path(root), ())
            def pinned(p):
                target = p.resolve()
                return any(target == ref or target.is_relative_to(ref) for ref in refs)
            if pinned(path):
                return {'appended': False, 'reason': 'routine current log pinned by required evidence; append deferred'}
            if path.exists() and path.stat().st_size + len(raw) > max_bytes:
                eligible = [p for p in pool[1:] if not p.exists() or not pinned(p)]
                if not eligible:
                    return {'appended': False, 'reason': 'routine archive pool pinned; append deferred'}
                target = min(eligible, key=lambda p: p.stat().st_mtime_ns if p.exists() else -1)
                os.replace(path, target)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            return {'appended': False, 'reason': 'routine protection unavailable: ' + str(exc)[:200]}
        with path.open('ab') as handle:
            handle.write(raw); handle.flush(); os.fsync(handle.fileno())
    return {'appended': True}
