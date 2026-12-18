import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import mega_hooks as hooks
import mega_supervision as supervision
from mega_store import identity_key, safe_id, atomic_json

class ActiveRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / '.mega'
        self.path = Path(self.temp.name) / 'binding.json'
        self.task = {'task_id': 'task', 'root': str(self.root), 'session_id': '/root/parent',
                     'runtime_policy': {'native_continuation': 'manual'}}
        self.state = dict(self.task, mode='execute')
        supervision.configure(self.root, 'task', {'repeat_limit': 3})
        self.loader = patch('mega_completion.load_contract', return_value=self.task)
        self.loader.start(); self.addCleanup(self.loader.stop)

    def payload(self, event='PostToolUse', **values):
        return dict(hook_event_name=event, session_id='/root/parent', tool_name='exec',
                    tool_input={'cmd': 'poll'}, tool_response={'status': 'unchanged'}, **values)

    def test_manual_and_goal_no_stop_observation_is_model_visible(self):
        for mode in ('manual', 'goal'):
            with self.subTest(mode=mode):
                self.task['runtime_policy']['native_continuation'] = mode
                supervision.resume(self.root, 'task', 'explicit fixture resume')
                for _ in range(3): out = hooks.active_observation(self.payload(), self.state, self.path)
                self.assertIn('diagnosis', out['hookSpecificOutput']['additionalContext'])
                self.assertNotIn('decision', out)
                self.assertTrue(supervision.status(self.root, 'task')['exhausted'])

    def test_exhaustion_survives_novelty_and_synthetic_resume(self):
        for _ in range(3): hooks.active_observation(self.payload(), self.state, self.path)
        hooks.active_observation(self.payload(tool_result='new'), self.state, self.path)
        hooks.user_control({'prompt': 'resume', 'synthetic': True}, self.state, self.path)
        self.assertTrue(supervision.status(self.root, 'task')['exhausted'])
        hooks.user_control({'prompt': 'Megaskill continuation: resume'}, self.state, self.path)
        self.assertTrue(supervision.status(self.root, 'task')['exhausted'])
        hooks.user_control({'prompt': 'resume', 'hook_event_name': 'UserPromptSubmit'}, self.state, self.path)
        self.assertFalse(supervision.status(self.root, 'task')['exhausted'])

    def test_handoff_hint_mismatch_never_attributes_progress(self):
        out = hooks.active_observation(self.payload(task_id='different-task'), self.state, self.path)
        self.assertIn('binding mismatch', out['hookSpecificOutput']['additionalContext'])
        self.assertEqual(supervision.status(self.root, 'task')['actors'], {})

    def test_native_identity_paths_are_opaque_keys(self):
        with self.assertRaises(ValueError): safe_id('/root/child')
        self.assertNotIn('/', identity_key('/root/child'))
        self.assertEqual(identity_key('native-uuid'), 'native-uuid')
        with patch.dict(os.environ, {'MEGA_BINDINGS_DIR': str(Path(self.temp.name)/'bindings')}):
            atomic_json(hooks.state_for({'session_id': '/root/parent'}), self.state)
            with patch('mega_agents.observe', return_value={}):
                hooks.handle(self.payload('SubagentStart', agent_id='/root/child', turn_id='child-turn'))
                child = json.loads(hooks.state_for({'session_id': '/root/child'}).read_text())
                self.assertEqual(child['session_id'], '/root/child')
                self.assertTrue(child['is_child'])
                out = hooks.handle(self.payload('PostToolUse', agent_id='/root/child', turn_id='child-turn'))
                self.assertNotIn('decision', out)
        self.assertEqual(len(supervision.status(self.root, 'task')['actors']), 1)

    def test_stop_exhaustion_is_durable_and_hygiene_counts_do_not_renew(self):
        self.task.update(plan_hash='pinned', obligations=[{'id': '1.1'}, {'id': '1.2'}], goal='whole outcome')
        self.state.update(goal='whole outcome')
        result = {'verdict': 'continue', 'reason': 'unfinished', 'unmet': ['1.1', '1.2'], 'plan_hash': 'pinned'}
        hygiene = {'blocking': ['child'], 'owned_open': [{'agent_id': 'child'}], 'foreign_open': []}
        with patch('mega_hooks.evaluate', return_value=result), patch('mega_agents.completion_hygiene', return_value=hygiene):
            for _ in range(4): hooks.completion_stop({}, self.state, self.path)
            # Manual mode correctly owns continuation; no synthetic Stop retry loop.
            self.assertNotIn('exhausted', self.state.get('completion_control', {}))
            self.task['runtime_policy']['native_continuation'] = 'hook'
            for _ in range(4): hooks.completion_stop({}, self.state, self.path)
            self.assertTrue(self.state['completion_control']['exhausted'])
            self.assertEqual(self.state['completion_control']['seen_accepted'], [])
            result['unmet'] = ['1.2']
            out = hooks.completion_stop({}, self.state, self.path)
            self.assertTrue(self.state['completion_control']['exhausted'])
            self.assertNotIn('decision', out)
            self.assertEqual(self.state['completion_control']['seen_accepted'], ['1.1'])

    def test_cleanup_throttled_and_explicitly_bounded(self):
        registry = self.root / 'artifacts/task/registry.json'
        atomic_json(registry, {})
        with patch('mega_artifacts.sweep', return_value={'failed': []}) as sweep:
            hooks.active_observation(self.payload(), self.state, self.path)
            hooks.active_observation(self.payload(), self.state, self.path)
            self.assertEqual(sweep.call_count, 1)
            self.assertEqual(sweep.call_args.kwargs['max_seconds'], 0.25)
            self.assertEqual(sweep.call_args.kwargs['max_entries'], 32)

class RoutineLogTests(unittest.TestCase):
    def test_rotation_bounded_and_pinned_pool_stops(self):
        from mega_store import append_routine_jsonl
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw); log = root / 'hook-audit.jsonl'
            for i in range(30):
                self.assertTrue(append_routine_jsonl(log, {'i': i, 'body': 'x'*20}, root, max_bytes=80)['appended'])
            pool = [log, root/'hook-audit.jsonl.1', root/'hook-audit.jsonl.2']
            self.assertTrue(all(p.exists() and p.stat().st_size <= 80 for p in pool))
            # Both archive slots are pinned, regardless of which slot is oldest.
            atomic_json(root/'tasks/task.json', {'acceptance': {'inputs': [str(p) for p in pool[1:]]}})
            before = {p: p.read_bytes() for p in pool}
            out = append_routine_jsonl(log, {'body': 'z'*60}, root, max_bytes=80)
            self.assertFalse(out['appended'])
            self.assertEqual(before, {p: p.read_bytes() for p in pool})

    def test_current_pin_malformed_metadata_and_oversize_fail_closed(self):
        from mega_store import append_routine_jsonl
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw); log = root/'hook-audit.jsonl'
            log.write_text('x'*70)
            atomic_json(root/'tasks/task.json', {'acceptance': {'inputs': [str(log)]}})
            self.assertFalse(append_routine_jsonl(log, {'body': 'z'*30}, root, max_bytes=80)['appended'])
            self.assertEqual(log.read_text(), 'x'*70)
            (root/'tasks/task.json').write_text('{')
            self.assertFalse(append_routine_jsonl(log, {'body': 'z'*30}, root, max_bytes=80)['appended'])
            self.assertFalse(append_routine_jsonl(log, {'body': 'z'*100}, root, max_bytes=80)['appended'])
            self.assertEqual(log.read_text(), 'x'*70)

    def test_nonfull_current_log_pin_preserves_exact_bytes(self):
        from mega_store import append_routine_jsonl, digest
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw); log = root / 'hook-audit.jsonl'
            log.write_text('small existing proof log\n')
            atomic_json(root/'tasks/task.json', {'acceptance': {'inputs': [str(log)]}})
            before = log.read_bytes(); before_hash = digest(log)
            result = append_routine_jsonl(log, {'event': 'next'}, root)
            self.assertFalse(result['appended'])
            self.assertEqual(log.read_bytes(), before)
            self.assertEqual(digest(log), before_hash)
            self.assertFalse(log.with_name(log.name + '.1').exists())

    def test_full_log_diagnostic_is_model_visible_and_no_permission_denial(self):
        def observed(payload):
            hooks.routine_append(Path('/fixture/receipt.jsonl'), {'root': '/fixture'})
            return {}
        with patch('mega_hooks.append_routine_jsonl', return_value={'appended': False, 'reason': 'pinned pool full'}), patch('mega_hooks._handle', side_effect=observed):
            out = hooks.handle({'hook_event_name': 'PostToolUse'})
        self.assertIn('pinned pool full', out['hookSpecificOutput']['additionalContext'])
        self.assertNotIn('decision', out)

    def test_opaque_identity_namespace_cannot_collide_with_safe_name(self):
        import hashlib
        raw = '/root/child'
        old_collision = 'native-' + hashlib.sha256(raw.encode()).hexdigest()
        self.assertNotEqual(identity_key(raw), identity_key(old_collision))
        with self.assertRaises(ValueError): safe_id(identity_key(raw))

if __name__ == '__main__': unittest.main()
