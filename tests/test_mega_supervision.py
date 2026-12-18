import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import mega_supervision as s
from mega_store import digest


class SupervisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / '.mega'
        self.task = {'task_id': 'work', 'root': str(self.root.resolve()), 'session_id': 'parent'}
        s.configure(self.root, 'work')

    def event(self, tick, **changes):
        payload = dict(session_id='parent', hook_event_name='PostToolUse', tool_name='poll',
                       tool_input={'job': 'stable'}, tool_response={'state': 'running'})
        payload.update(changes)
        return s.observe(self.root, self.task, payload, now=tick)

    def test_hours_without_stop_and_goal_manual_policies_are_diagnosed(self):
        for continuation in ('hook', 'goal', 'manual'):
            self.task['runtime_policy'] = {'native_continuation': continuation}
            s.resume(self.root, 'work', 'user continue', now=0)
            self.assertEqual(self.event(0)['status'], 'active')
            result = self.event(12 * 3600, tool_response='different output')
            self.assertEqual(result['status'], 'exhausted')
            self.assertTrue(result['messages'])
            self.assertNotIn('decision', result)

    def test_volatile_ids_and_timestamps_cannot_defeat_repetition_guard(self):
        for i in range(3):
            result = self.event(i, tool_response=json.dumps({'state': 'running', 'timestamp': str(i),
                'request_id': f'new-{i}'}), tool_input={'job': 'stable', 'uuid': str(i)})
        self.assertEqual(result['status'], 'exhausted')
        self.assertEqual(self.event(4, tool_response='novel file artifact-123')['status'], 'exhausted')
        s.configure(self.root, 'work')
        self.assertTrue(s.status(self.root, 'work')['exhausted'])

    def test_only_ever_new_accepted_ids_renew_progress_and_never_clear_latch(self):
        self.event(0)
        s.record_progress(self.root, 'work', ['1.1'], now=800)
        self.assertEqual(self.event(1000, tool_response='different')['status'], 'active')
        s.record_progress(self.root, 'work', ['1.1'], now=1600)
        self.assertEqual(self.event(1800, tool_response='new report timestamp')['status'], 'exhausted')
        s.record_progress(self.root, 'work', ['1.2'], now=1801)
        self.assertTrue(s.status(self.root, 'work')['exhausted'])
        with self.assertRaises(ValueError): s.resume(self.root, 'work', '')
        s.resume(self.root, 'work', 'explicit user resume', now=1802)
        self.assertEqual(self.event(1803)['status'], 'active')

    def test_looping_child_and_waiting_parent_share_outcome_deadline(self):
        self.event(0, agent_id='/root/child')
        self.event(1, tool_name='wait_agent', tool_response='still running')
        self.event(2, agent_id='/root/child')
        result = self.event(3, agent_id='/root/child')
        self.assertEqual(result['status'], 'exhausted')
        self.assertIn('/root/child', result['messages'][0])
        s.resume(self.root, 'work', 'continue', now=4)
        for i in range(10): self.event(100 * i + 4, hook_event_name='SubagentStop', agent_id=f'/root/new{i}')
        self.assertTrue(s.status(self.root, 'work')['exhausted'])

    def test_binding_mismatch_and_unknown_schema_diagnose_without_rewrite(self):
        before = s._path(self.root, 'work').read_bytes()
        self.assertEqual(self.event(0, session_id='foreign')['status'], 'invalid')
        self.assertEqual(self.event(0, task_id='other')['status'], 'invalid')
        self.assertEqual(s._path(self.root, 'work').read_bytes(), before)
        path = s._path(self.root, 'work'); data = json.loads(path.read_text()); data['schema_version'] = 99
        path.write_text(json.dumps(data)); before = path.read_bytes()
        self.assertEqual(self.event(1)['status'], 'invalid')
        self.assertEqual(path.read_bytes(), before)

    def test_actor_churn_is_bounded_and_cannot_renew_deadline(self):
        s.configure(self.root, 'work', {'max_actors': 2})
        for i in range(3): result = self.event(i, agent_id=f'child{i}')
        self.assertEqual(result['status'], 'exhausted')
        self.assertEqual(len(s.status(self.root, 'work')['actors']), 2)

    def test_measured_pilot_admission_and_resource_envelope(self):
        envelope = dict(expected_seconds=7200, storage_bytes=1000, ram_bytes=500, units=10)
        s.declare_stage(self.root, 'work', 'stage', envelope)
        with self.assertRaises(ValueError): s.admit(self.root, 'work', 'stage', 10)
        measured = dict(seconds=600, storage_bytes=100, ram_bytes=400, units=1)
        source = Path(self.tmp.name) / 'pilot.json'; source.write_text(json.dumps(measured))
        s.record_pilot(self.root, 'work', 'stage', measured, {'path': str(source), 'sha256': digest(source)})
        s.admit(self.root, 'work', 'stage', 10)
        s.start_stage(self.root, 'work', 'stage', now=0)
        self.event(0)
        self.assertEqual(self.event(3600, tool_response='valid long work')['status'], 'active')
        self.assertEqual(self.event(7201, tool_response='still no accepted progress')['status'], 'exhausted')
        before = s._path(self.root, 'work').read_bytes()
        with self.assertRaises(ValueError): s.admit(self.root, 'work', 'stage', 1)
        self.assertEqual(s._path(self.root, 'work').read_bytes(), before)

    def test_pilot_mismatch_and_changed_source_refuse_bulk(self):
        s.declare_stage(self.root, 'work', 'stage', dict(expected_seconds=100, storage_bytes=100, ram_bytes=100, units=10))
        measured = dict(seconds=1, storage_bytes=1, ram_bytes=1, units=1)
        source = Path(self.tmp.name) / 'pilot.json'; source.write_text('{}')
        with self.assertRaises(ValueError):
            s.record_pilot(self.root, 'work', 'stage', measured, {'path': str(source), 'sha256': digest(source)})
        source.write_text(json.dumps(measured))
        s.record_pilot(self.root, 'work', 'stage', measured, {'path': str(source), 'sha256': digest(source)})
        source.write_text('{}')
        with self.assertRaises(ValueError): s.admit(self.root, 'work', 'stage', 2)

    def test_alternating_poll_wait_loop_is_bounded_without_stop(self):
        for i in range(5):
            result = self.event(i, tool_name='poll' if i % 2 == 0 else 'wait_agent')
        self.assertEqual(result['status'], 'exhausted')

    def test_optional_budget_renews_only_for_new_accepted_outcome(self):
        s.configure(self.root, 'work', {'budget_seconds': 100})
        self.event(0)
        s.record_progress(self.root, 'work', ['1.1'], now=90)
        self.assertEqual(self.event(110, tool_response='changed')['status'], 'active')
        self.assertEqual(self.event(191, tool_response='new output')['status'], 'exhausted')

    def test_historical_admission_and_finished_stage_never_extend_idle(self):
        s.declare_stage(self.root, 'work', 'long', dict(expected_seconds=7200, storage_bytes=100, ram_bytes=100, units=10))
        measured = dict(seconds=10, storage_bytes=1, ram_bytes=1, units=1)
        path = Path(self.tmp.name) / 'pilot.json'; path.write_text(json.dumps(measured))
        s.record_pilot(self.root, 'work', 'long', measured, {'path': str(path), 'sha256': digest(path)})
        s.admit(self.root, 'work', 'long', 1)
        self.event(0)
        self.assertEqual(self.event(901, tool_response='different')['status'], 'exhausted')
        s.resume(self.root, 'work', 'continue measured stage', now=1000)
        s.start_stage(self.root, 'work', 'long', now=1000)
        self.assertEqual(self.event(2000, tool_response='long valid work')['status'], 'active')
        s.finish_stage(self.root, 'work', 'long', now=2001)
        self.assertEqual(self.event(2002, tool_response='unrelated work')['status'], 'exhausted')
        with self.assertRaises(ValueError): s.start_stage(self.root, 'work', 'long', now=2003)

    def test_active_stage_has_absolute_deadline_despite_accepted_progress(self):
        s.declare_stage(self.root, 'work', 'long', dict(expected_seconds=100, storage_bytes=100, ram_bytes=100, units=10))
        measured = dict(seconds=10, storage_bytes=1, ram_bytes=1, units=1)
        path = Path(self.tmp.name) / 'pilot.json'; path.write_text(json.dumps(measured))
        s.record_pilot(self.root, 'work', 'long', measured, {'path': str(path), 'sha256': digest(path)})
        s.admit(self.root, 'work', 'long', 1)
        s.start_stage(self.root, 'work', 'long', now=0)
        self.event(0)
        s.record_progress(self.root, 'work', ['1.1'], now=99)
        self.assertEqual(self.event(101, tool_response='new accepted artifact')['status'], 'exhausted')

    def test_identical_heartbeats_within_active_stage_allowance_then_absolute_deadline(self):
        s.declare_stage(self.root, 'work', 'long', dict(expected_seconds=7200, storage_bytes=100, ram_bytes=100, units=10))
        measured = dict(seconds=100, storage_bytes=1, ram_bytes=1, units=1)
        path = Path(self.tmp.name) / 'pilot.json'; path.write_text(json.dumps(measured))
        s.record_pilot(self.root, 'work', 'long', measured, {'path': str(path), 'sha256': digest(path)})
        s.admit(self.root, 'work', 'long', 1)
        s.start_stage(self.root, 'work', 'long', now=0)
        for tick in range(0, 7200, 100):
            self.assertEqual(self.event(tick)['status'], 'active')
        self.assertEqual(s.status(self.root, 'work')['accepted'], [])
        self.assertEqual(self.event(7200)['status'], 'exhausted')

    def test_active_stage_repeat_allowance_does_not_override_overall_budget(self):
        s.configure(self.root, 'work', {'budget_seconds': 50})
        s.declare_stage(self.root, 'work', 'long', dict(expected_seconds=100, storage_bytes=100, ram_bytes=100, units=10))
        measured = dict(seconds=1, storage_bytes=1, ram_bytes=1, units=1)
        path = Path(self.tmp.name) / 'pilot.json'; path.write_text(json.dumps(measured))
        s.record_pilot(self.root, 'work', 'long', measured, {'path': str(path), 'sha256': digest(path)})
        s.admit(self.root, 'work', 'long', 1)
        s.start_stage(self.root, 'work', 'long', now=0)
        for tick in (0, 10, 20, 30): self.assertEqual(self.event(tick)['status'], 'active')
        self.assertEqual(self.event(50)['status'], 'exhausted')
