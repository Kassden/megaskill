import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mega_process import run


class ProcessTests(unittest.TestCase):
    def test_success_nonzero_and_bounded_output(self):
        result = run([sys.executable, '-c', 'import sys; print("ok"); print("bad",file=sys.stderr); sys.exit(7)'])
        self.assertEqual(result['returncode'], 7)
        self.assertEqual(result['stdout_tail'], 'ok\n')
        self.assertEqual(result['stderr_tail'], 'bad\n')
        self.assertFalse(result['timed_out'])
        self.assertTrue(result['cleanup_verified'])
        result = run([sys.executable, '-c', 'import sys; sys.stdout.write("x"*2000000);sys.stderr.write("y"*1000000)'], max_output_bytes=1000)
        self.assertEqual(result['output_bytes'], 3000000)
        self.assertEqual(len(result['stdout_tail']) + len(result['stderr_tail']), 1000)
        self.assertTrue(result['diagnostic_truncated'])
        self.assertEqual(len(result['output_hash']), 64)

    def test_timeout_kills_direct_child(self):
        result = run([sys.executable, '-c', 'import time; print("started",flush=True); time.sleep(30)'], timeout=.15)
        self.assertTrue(result['timed_out'])
        self.assertIn('started', result['stdout_tail'])
        self.assertTrue(result['cleanup_verified'])
        self.assertLess(result['elapsed_seconds'], 4)

    def test_parent_exit_with_child_holding_pipes_is_bounded(self):
        result = run([sys.executable, '-c', 'import subprocess,sys; subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"])'], timeout=.15)
        self.assertTrue(result['timed_out'])
        self.assertLess(result['elapsed_seconds'], 4)
        self.assertEqual(result['returncode'], 0)
        self.assertIn('detached sessions are unverified', result['cleanup_scope'])

    def test_sigterm_resistant_group_is_escalated(self):
        result = run([sys.executable, '-c', 'import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print("ready",flush=True); time.sleep(30)'], timeout=.15)
        self.assertTrue(result['timed_out'])
        self.assertEqual(result['returncode'], -signal.SIGKILL)
        self.assertTrue(result['cleanup_verified'])

    def test_interrupt_preserves_capsule_and_never_becomes_returned_failure(self):
        code = '''
import os, signal, threading, sys
from mega_process import run
threading.Timer(.15, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
try:
    run([sys.executable, '-c', 'import time; print("ready",flush=True); time.sleep(30)'])
except KeyboardInterrupt as exc:
    assert exc.process_result['cleanup_verified']
    assert 'ready' in exc.process_result['stdout_tail']
    sys.exit(23)
raise SystemExit(99)
'''
        result = subprocess.run([sys.executable, '-c', code], env={**os.environ, 'PYTHONPATH':str(Path(__file__).resolve().parents[1] / 'scripts')}, timeout=5)
        self.assertEqual(result.returncode, 23)

    def test_detached_child_is_explicit_limit_and_never_killed_by_scan(self):
        # An escaped, known fixture child is cleaned by the test itself. The
        # runner cannot claim ownership of arbitrary detached sessions.
        with tempfile.TemporaryDirectory() as directory:
            pidfile = Path(directory) / 'pid'
            code = 'import subprocess,sys; p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(10)"],start_new_session=True);open(sys.argv[1],"w").write(str(p.pid))'
            try:
                result = run([sys.executable, '-c', code, str(pidfile)], timeout=.15)
                self.assertTrue(result['timed_out'])
                self.assertLess(result['elapsed_seconds'], 4)
                self.assertIn('detached sessions are unverified', result['cleanup_scope'])
                self.assertFalse(result['cleanup_verified'])
                os.kill(int(pidfile.read_text()), 0)
            finally:
                if pidfile.exists():
                    try: os.kill(int(pidfile.read_text()), signal.SIGKILL)
                    except ProcessLookupError: pass

    def test_hash_is_independent_of_pipe_read_chunking(self):
        one = run([sys.executable, '-c', 'import sys;sys.stdout.write("ab"*10000)'])
        two = run([sys.executable, '-c', 'import sys,time;sys.stdout.write("ab"*5000);sys.stdout.flush();time.sleep(.05);sys.stdout.write("ab"*5000)'])
        self.assertEqual(one['output_hash'], two['output_hash'])

    def test_invalid_inputs(self):
        for command, timeout in [('echo hello', 1), ([], 1), (['true'], 0)]:
            with self.assertRaises(ValueError): run(command, timeout)

    def test_resource_storage_violation_terminates_owned_producer(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'growing.bin'
            calls = []
            def check():
                calls.append(time.monotonic())
                return 'managed storage exceeded' if output.exists() and output.stat().st_size > 4096 else None
            code = 'import sys,time;f=open(sys.argv[1],"wb",buffering=0)\nwhile True: f.write(b"x"*4096);time.sleep(.01)'
            result = run([sys.executable, '-c', code, str(output)], timeout=5, resource_check=check)
            self.assertEqual(result['resource_violation'], 'managed storage exceeded')
            self.assertFalse(result['timed_out'])
            self.assertTrue(result['cleanup_verified'])
            self.assertLess(result['elapsed_seconds'], 2)
            self.assertGreaterEqual(len(calls), 2)
            # The final check is explicit and exempt from the regular interval.
            self.assertTrue(all(b - a >= .24 for a, b in zip(calls[:-2], calls[1:-1])))

    def test_resource_checker_error_and_final_check_fail_closed(self):
        def broken(): raise OSError('measurement unavailable')
        result = run([sys.executable, '-c', 'import time;time.sleep(30)'], resource_check=broken)
        self.assertIn('resource check failed: OSError', result['resource_violation'])
        self.assertTrue(result['cleanup_verified'])
        calls = []
        def final_only():
            calls.append(1)
            return 'final storage violation' if len(calls) > 1 else None
        result = run([sys.executable, '-c', 'print("done")'], resource_check=final_only)
        self.assertEqual(result['resource_violation'], 'final storage violation')
        self.assertEqual(result['returncode'], 0)
        self.assertTrue(result['cleanup_verified'])
