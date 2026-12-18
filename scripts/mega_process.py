"""Bounded verification runner for one explicitly owned POSIX process group.

Detached sessions are outside this runner's containment. cleanup_verified refers
only to the launched group and direct child; it is not a machine-wide guarantee.
"""
import hashlib
import math
import os
import selectors
import signal
import subprocess
import time


def run(command, timeout=600, cwd=None, env=None, max_output_bytes=65536, resource_check=None):
    if not isinstance(command, list) or not command or any(not isinstance(v, str) or not v or '\0' in v for v in command):
        raise ValueError('command must be a nonempty argv list')
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError('positive finite timeout required')
    if type(max_output_bytes) is not int or max_output_bytes < 0:
        raise ValueError('nonnegative output bound required')
    if resource_check is not None and not callable(resource_check):
        raise ValueError('resource_check must be callable or null')
    started = time.monotonic()
    proc = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, start_new_session=True)
    group = proc.pid
    selector = selectors.DefaultSelector()
    tails = {'stdout': bytearray(), 'stderr': bytearray()}
    # Both tails together obey max_output_bytes, even for noisy stderr.
    caps = {'stdout': (max_output_bytes + 1) // 2, 'stderr': max_output_bytes // 2}
    hashes = {'stdout': hashlib.sha256(), 'stderr': hashlib.sha256()}
    total = 0; timed_out = False
    cleanup_started = None; killed = False; interrupted = None; group_gone = False

    def alive():
        nonlocal group_gone
        if group_gone: return False
        try: os.killpg(group, 0); return True
        except ProcessLookupError:
            group_gone = True
            return False
        except PermissionError: return True

    def send(sig):
        if group_gone: return
        # Group is unique to this invocation (start_new_session), never inferred
        # from command names or other processes' environments.
        try: os.killpg(group, sig)
        except ProcessLookupError: pass

    def begin_cleanup():
        nonlocal cleanup_started
        if cleanup_started is None:
            cleanup_started = time.monotonic(); send(signal.SIGTERM)

    def receive_signal(signum, frame):
        nonlocal interrupted
        interrupted = signum
        begin_cleanup()

    resource_violation = None
    last_resource_check = None

    def check_resources(final=False):
        nonlocal resource_violation, last_resource_check
        tick = time.monotonic()
        if resource_check is None or (not final and last_resource_check is not None and tick - last_resource_check < .25):
            return
        last_resource_check = tick
        try:
            violation = resource_check()
            if violation is not None and (not isinstance(violation, str) or not violation.strip()):
                raise ValueError('resource checker must return null or a violation string')
        except Exception as exc:
            violation = 'resource check failed: ' + type(exc).__name__ + ': ' + str(exc)[:300]
        if violation is not None:
            if resource_violation is None: resource_violation = violation[:512]
            begin_cleanup()

    previous = {}
    try:
        # Python only permits handler installation on the main thread. A caller
        # using worker threads retains its host's interrupt handling semantics.
        import threading
        if threading.current_thread() is threading.main_thread():
            for sig in (signal.SIGINT, signal.SIGTERM):
                previous[sig] = signal.signal(sig, receive_signal)
        for name, stream in (('stdout', proc.stdout), ('stderr', proc.stderr)):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, name)
        while True:
            now = time.monotonic()
            check_resources()
            if now - started >= timeout and cleanup_started is None:
                timed_out = True; begin_cleanup()
            if cleanup_started is not None and now - cleanup_started >= .25 and not killed:
                send(signal.SIGKILL); killed = True
            for key, _ in selector.select(.03):
                try: block = os.read(key.fd, 65536)
                except BlockingIOError: continue
                if not block:
                    selector.unregister(key.fileobj); key.fileobj.close(); continue
                total += len(block)
                # Hash each full stream incrementally, independent of read chunking.
                hashes[key.data].update(block)
                tail = tails[key.data]; tail.extend(block)
                cap = caps[key.data]
                if len(tail) > cap: del tail[:len(tail) - cap]
            exited = proc.poll() is not None
            group_alive = alive()
            if exited and not selector.get_map():
                if not group_alive: break
                # A background descendant is still owned work. Bound it by the
                # original deadline rather than returning with orphan work.
            if cleanup_started is not None and time.monotonic() - cleanup_started >= 2:
                break  # Escaped pipe holders must not defeat the timeout.
        if proc.poll() is None:
            send(signal.SIGKILL)
        try: proc.wait(timeout=1)
        except subprocess.TimeoutExpired: pass
        check_resources(final=True)
        # A signalled descendant can briefly remain as an unreaped zombie under
        # a different parent. Report group presence honestly rather than claiming
        # successful machine-wide cleanup.
        verified = proc.poll() is not None and not alive() and not selector.get_map()
        result = dict(returncode=proc.returncode, timed_out=timed_out, resource_violation=resource_violation,
                      stdout_tail=bytes(tails['stdout']).decode('utf-8', errors='replace'),
                      stderr_tail=bytes(tails['stderr']).decode('utf-8', errors='replace'),
                      elapsed_seconds=time.monotonic() - started, output_hash=hashlib.sha256(hashes['stdout'].digest() + hashes['stderr'].digest()).hexdigest(),
                      output_bytes=total, diagnostic_truncated=total > sum(map(len, tails.values())),
                      cleanup_verified=verified,
                      cleanup_scope='launched process group and direct child; detached sessions are unverified')
        if interrupted is not None:
            # Preserve the capsule on the exception while respecting interruption;
            # callers must not turn this into a retry or ordinary command failure.
            exc = KeyboardInterrupt() if interrupted == signal.SIGINT else SystemExit(128 + interrupted)
            exc.process_result = result
            raise exc
        return result
    except BaseException:
        begin_cleanup(); send(signal.SIGKILL)
        try: proc.wait(timeout=1)
        except subprocess.TimeoutExpired: pass
        raise
    finally:
        selector.close()
        for stream in (proc.stdout, proc.stderr):
            if not stream.closed: stream.close()
        for sig, handler in previous.items(): signal.signal(sig, handler)
