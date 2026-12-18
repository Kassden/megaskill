import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mega_task import register, event, bind
from mega_runtime_cli import managed_run, accepted_progress
from mega_store import digest, read_json
import mega_supervision as supervision


class RuntimeCliTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.workspace = Path(t.name).resolve(); self.root = self.workspace / '.mega'
        p = patch.dict(os.environ, MEGA_BINDINGS_DIR=str(self.workspace / 'bindings'))
        p.start(); self.addCleanup(p.stop)
        self.plan = self.workspace / 'PLAN.md'; self.plan.write_text('### Subphase 1.1: Outcome\n')
        self.final = self.workspace / 'final.txt'; self.final.write_text('accepted')
        self.task = register(self.root, 'task', self.plan, 'deliver final', session='/root/parent',
                             acceptance={'1.1':[{'kind':'text','description':'requested final','path':str(self.final),'equals':'accepted'}]})
        supervision.configure(self.root, 'task')

    def run_job(self, code, **kw):
        return managed_run(self.root, 'task', '/root/parent', self.task['plan_hash'], [sys.executable, '-c', code, '{scratch}'], foreground=kw.pop('foreground',True), **kw)

    def test_real_managed_cleanup_preserves_full_completion(self):
        report = self.run_job("import pathlib,sys; (pathlib.Path(sys.argv[1])/'temporary.log').write_bytes(b'x'*8192)")
        self.assertFalse(report['failed']); self.assertFalse(Path(report['scratch']).exists())
        self.assertEqual(report['cleanup']['logical_bytes_deleted'], 8192)
        refs=[]
        for k in ('test','readback'):
            refs.append(event(self.root,'task','proof','1.1',proof_kind=k,exit_code=0,artifacts={str(self.final):digest(self.final)})['event_id'])
        event(self.root,'task','done','1.1',proof_ids=refs)
        self.assertEqual(accepted_progress(self.root,'task')['verdict'],'complete')
        self.assertEqual(supervision.status(self.root,'task')['accepted'],['1.1'])
        self.assertEqual(self.final.read_text(),'accepted')

    def test_changed_plan_or_binding_rejects_before_execution(self):
        marker = self.workspace / 'should-not-exist'
        code = 'open(' + repr(str(marker)) + ',"w").write("executed")'
        with self.assertRaises(ValueError):
            managed_run(self.root,'task','/root/parent','0'*64,[sys.executable,'-c',code])
        other = register(self.root,'other',self.plan,'new goal',session='/root/parent',replace_authority='new explicit task')
        with self.assertRaises(ValueError): self.run_job(code)
        self.assertFalse(marker.exists())
        self.assertTrue((self.root/'tasks/task.json').exists())

    def test_timeout_bounded_diagnostic_capsule_and_no_scratch_bloat(self):
        report = self.run_job('import sys,time; print("password=secretvalue",flush=True); time.sleep(5)',timeout=.1)
        self.assertTrue(report['failed']); self.assertTrue(report['timed_out'])
        self.assertTrue(report['cleanup_verified']); self.assertFalse(Path(report['scratch']).exists())
        self.assertNotIn('secretvalue',json.dumps(read_json(self.root/'tasks/task.runs.json')))
        capsules = list((self.root/'artifacts/task/failures').glob('*.json'))
        self.assertEqual(len(capsules),1); self.assertNotIn('secretvalue',capsules[0].read_text())

    def test_canonical_output_and_exhaustion_remain_explicit(self):
        report = self.run_job('import pathlib,sys; (pathlib.Path(sys.argv[1])/"result").write_text("final")',retention='canonical')
        self.assertTrue(Path(report['scratch']).exists())
        supervision.observe(self.root,self.task,{'hook_event_name':'PreToolUse','session_id':'/root/parent','tool_name':'poll'},now=0)
        supervision.observe(self.root,self.task,{'hook_event_name':'PreToolUse','session_id':'/root/parent','tool_name':'poll'},now=1000)
        with self.assertRaises(ValueError): self.run_job('pass')

    def test_cli_proof_timeout_is_failed_receipt(self):
        script = Path(__file__).resolve().parents[1]/'scripts/mega_task.py'
        r=subprocess.run([sys.executable,str(script),'--root',str(self.root),'prove','--id','task','--obligation','1.1','--kind','test','--artifact',str(self.final),'--timeout','.1','--',sys.executable,'-c','import time; time.sleep(5)'],capture_output=True,text=True,timeout=5)
        self.assertEqual(r.returncode,1,r.stderr)
        receipt=json.loads(r.stdout);self.assertTrue(receipt['timed_out']);self.assertEqual(receipt['exit_code'],1)
        self.assertEqual(supervision.status(self.root,'task')['accepted'],[])

    def test_unknown_detached_producer_retains_scratch_and_active_lease(self):
        report = self.run_job('pass', foreground=False)
        self.assertTrue(Path(report['scratch']).exists())
        registry=read_json(self.root/'artifacts/task/registry.json')
        self.assertEqual(registry['jobs'][report['job_id']]['state'],'active')
        self.assertEqual(report['artifact_writer_quiescence'],'unverified-retained-active-lease')

    def test_handoff_compare_and_swap_inside_binding_commit(self):
        from mega_runtime_cli import dispatch
        from argparse import Namespace
        register(self.root,'target',self.plan,'target goal')
        register(self.root,'third',self.plan,'third goal')
        real_bind=bind
        def racing_bind(*args,**kwargs):
            real_bind(self.root,'third','/root/parent','newer authority')
            return real_bind(*args,**kwargs)
        a=Namespace(cmd='handoff',id='target',session='/root/parent',expected_task='task',expected_root=self.root,replace_authority='replace task with target')
        with patch('mega_task.bind',side_effect=racing_bind):
            with self.assertRaises(ValueError): dispatch(a,self.root)
        from mega_store import identity_key
        self.assertEqual(read_json(self.workspace/'bindings'/(identity_key('/root/parent')+'.json'))['task_id'],'third')

    def test_live_storage_envelope_cancels_and_reclaims_owned_foreground_output(self):
        envelope={'expected_seconds':10,'storage_bytes':4096,'ram_bytes':1024*1024,'units':2}
        supervision.declare_stage(self.root,'task','bulk',envelope)
        measurement={'seconds':.01,'storage_bytes':1024,'ram_bytes':1024,'units':1}
        source=self.workspace/'pilot.json';source.write_text(json.dumps(measurement))
        supervision.record_pilot(self.root,'task','bulk',measurement,{'path':str(source),'sha256':digest(source)})
        report=self.run_job('import pathlib,sys,time; (pathlib.Path(sys.argv[1])/"large").write_bytes(b"x"*8192); time.sleep(5)',stage='bulk')
        self.assertTrue(report['failed']);self.assertIn('storage',report['resource_violation'])
        self.assertTrue(report['cleanup_verified']);self.assertFalse(Path(report['scratch']).exists())
        self.assertEqual(report['cleanup']['logical_bytes_deleted'],8192)

    def test_completed_tree_larger_than_hook_budget_is_cleaned_at_job_boundary(self):
        report=self.run_job('import pathlib,sys; p=pathlib.Path(sys.argv[1]); [(p/str(i)).write_text("scratch") for i in range(180)]')
        self.assertFalse(Path(report['scratch']).exists());self.assertEqual(report['cleanup']['logical_bytes_deleted'],180*7)

    def test_expired_stage_rejection_does_not_consume_admission(self):
        supervision.declare_stage(self.root,'task','done',{'expected_seconds':2,'storage_bytes':1000,'ram_bytes':1000,'units':2})
        measurement={'seconds':.01,'storage_bytes':1,'ram_bytes':1,'units':1}
        source=self.workspace/'pilot.json';source.write_text(json.dumps(measurement))
        supervision.record_pilot(self.root,'task','done',measurement,{'path':str(source),'sha256':digest(source)})
        supervision.admit(self.root,'task','done',1);supervision.start_stage(self.root,'task','done',now=0)
        before=supervision.status(self.root,'task')['stages']['done']['admitted_units']
        with self.assertRaises(ValueError):self.run_job('pass',stage='done')
        self.assertEqual(supervision.status(self.root,'task')['stages']['done']['admitted_units'],before)

    def test_io_error_never_claims_process_did_not_launch(self):
        with patch('mega_runtime_cli.run',side_effect=OSError('read failed after launch')):
            report=self.run_job('pass')
        self.assertTrue(report['failed']);self.assertFalse(report['cleanup_verified'])
        self.assertTrue(Path(report['scratch']).exists())
        registry=read_json(self.root/'artifacts/task/registry.json')
        self.assertEqual(registry['jobs'][report['job_id']]['state'],'active')

    def test_detached_unknown_writer_survives_with_owned_scratch_preserved(self):
        import signal,time
        pidfile=self.workspace/'detached.pid';witness=self.workspace/'witness'
        child='import time,pathlib; time.sleep(.15); pathlib.Path('+repr(str(witness))+').write_text("alive"); time.sleep(5)'
        code='import subprocess,sys,pathlib; p=subprocess.Popen([sys.executable,"-c",'+repr(child)+'],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); pathlib.Path('+repr(str(pidfile))+').write_text(str(p.pid))'
        pid=None
        try:
            report=self.run_job(code,foreground=False);pid=int(pidfile.read_text())
            self.assertTrue(Path(report['scratch']).exists());self.assertEqual(report['artifact_writer_quiescence'],'unverified-retained-active-lease')
            deadline=time.monotonic()+2
            while not witness.exists() and time.monotonic()<deadline:time.sleep(.02)
            self.assertEqual(witness.read_text(),'alive')
        finally:
            if pid is not None:
                try:os.kill(pid,signal.SIGTERM)
                except ProcessLookupError:pass

    def test_repeated_success_and_failures_bound_logs_capsules_and_scratch(self):
        import mega_artifacts
        for index in range(20):
            report=self.run_job('import pathlib,sys; (pathlib.Path(sys.argv[1])/"log").write_bytes(b"x"*4096); sys.exit(1 if '+str(index)+'%2 else 0)')
            self.assertEqual(report['failed'],bool(index%2))
            self.assertFalse(Path(report['scratch']).exists())
        self.assertEqual(len(list((self.root/'artifacts/task/failures').glob('*.json'))),8)
        self.assertEqual(len(read_json(self.root/'tasks/task.runs.json')),16)
        self.assertEqual(list((mega_artifacts.managed_root(self.root,'task')).glob('run-*')),[])
