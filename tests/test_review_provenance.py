"""Synthetic native-log fixtures exercise provenance; they are not host receipts."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mega_outcomes import (_observed_review, native_goal_errors, outcome_errors,
                           review_assurance, validate_outcome_context)
from mega_store import digest


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = patch.dict(os.environ, MEGA_SESSION_LOG_ROOT=str(self.root))
        self.env.start(); self.addCleanup(self.env.stop)
        self.context = dict(request='Deliver both requested outputs with accepted decisions preserved',
            deliverables=['A', 'B'], requirements=[dict(id='R1', description='A and B', obligations=['1.1'])],
            constraints=['Preserve accepted decisions'], exclusions=[], required_review_coverage=['scope', 'quality'])
        self.task = dict(schema_version=2, task_id='task', session_id='parent', executor_sessions=['parent'],
                         goal='full goal', root=str(self.root), outcome_context=self.context, obligations=[dict(id='1.1')])
        self.source = self.root/'artifact.txt'; self.source.write_text('both outputs')
        self.report = dict(schema_version=1, task_id='task', reviewer_session_id='reviewer', verdict='pass', rationale='Read both original deliverables and checked constraints',
            coverage=['scope', 'quality'], request_sha256=hashlib.sha256(self.context['request'].encode()).hexdigest(),
            requirements=['R1'], inputs={str(self.source):digest(self.source)})

    def trace(self, result=None, parent='parent', reviewer='reviewer', phase='final_answer'):
        self.log = self.root/'review.jsonl'
        self.log.write_text(json.dumps(dict(type='session_meta', payload=dict(id=reviewer, source=dict(subagent=dict(thread_spawn=dict(parent_thread_id=parent))))))+'\n'+
            json.dumps(dict(type='response_item', payload=dict(type='message', role='assistant', phase=phase,
                 content=[dict(type='output_text', text=json.dumps(result or self.report))])))+'\n')
        self.report['source'] = dict(kind='codex_session', path=str(self.log), bytes=self.log.stat().st_size, sha256=digest(self.log), line=2)
        return self.report

    def checks(self):
        report_file = self.root/'report.json'; report_file.write_text(json.dumps(self.report))
        self.task['acceptance'] = {'1.1':[dict(kind='review', description='Whole requested outcome', path=str(report_file), inputs=[str(self.source)])]}
        return outcome_errors(self.task, '1.1', [dict(artifacts={str(report_file):digest(report_file), str(self.source):digest(self.source)})])

    def test_observed_native_result_passes_and_append_preserves_prefix(self):
        self.trace(); self.assertEqual(self.checks(), [])
        with self.log.open('a') as stream: stream.write('{"followup":true}\n')
        self.assertEqual(_observed_review(self.task, self.report), 'observed-session-review')

    def test_invented_identity_has_no_observed_source(self):
        self.assertIn('observed Codex', str(self.checks()))

    def test_unknown_review_schemas_fail_closed(self):
        for value in (None, True, 999):
            self.report['schema_version'] = value; self.trace()
            with self.assertRaisesRegex(ValueError, 'schema'):
                _observed_review(self.task, self.report)
        self.report['schema_version'] = 1
        self.trace(result=dict(self.report, schema_version=999))
        with self.assertRaisesRegex(ValueError, 'schema'):
            _observed_review(self.task, self.report)

    def test_unrelated_task_parent_or_reviewer_rejected(self):
        for field in ('task_id', 'reviewer_session_id'):
            with self.subTest(field=field):
                original = self.report[field]; self.trace(); self.report[field] = 'invented'
                if field == 'task_id':
                    self.trace(result=dict(self.report, task_id='unrelated'))
                with self.assertRaises(ValueError): _observed_review(self.task, self.report)
                self.report[field] = original
        self.trace(parent='unrelated')
        with self.assertRaises(ValueError): _observed_review(self.task, self.report)

    def test_altered_result_wrong_phase_and_stale_source_rejected(self):
        self.trace(); self.report['rationale'] = 'edited'
        with self.assertRaises(ValueError): _observed_review(self.task, self.report)
        self.trace(phase='commentary')
        with self.assertRaises(ValueError): _observed_review(self.task, self.report)
        self.trace(); self.log.write_text('tampered')
        with self.assertRaises(ValueError): _observed_review(self.task, self.report)

    def test_scope_and_quality_cannot_be_substituted_by_numerical_pass(self):
        self.report['coverage'] = ['numerical']; self.trace()
        self.assertIn('full-goal dimensions', str(self.checks()))

    def test_original_request_and_each_requirement_must_be_reviewed(self):
        self.report['request_sha256'] = 'narrowed'; self.trace()
        self.assertIn('original user request', str(self.checks()))
        self.report['request_sha256'] = hashlib.sha256(self.context['request'].encode()).hexdigest()
        self.report['requirements'] = []; self.trace()
        self.assertIn('omitted original', str(self.checks()))

    def test_executor_cannot_review_and_source_changes_invalidate(self):
        self.trace(); self.task['executor_sessions'].append('reviewer')
        self.assertIn('other than', str(self.checks()))
        self.task['executor_sessions'] = ['parent']; self.source.write_text('changed')
        self.assertIn('current source', str(self.checks()))

    def test_executor_cannot_hide_behind_native_path_alias(self):
        self.trace()
        rows = [json.loads(line) for line in self.log.read_text().splitlines()]
        rows[0]['payload']['agent_path'] = '/root/writer'
        rows[1]['payload']['content'][0]['text'] = json.dumps(dict(self.report, reviewer_session_id='/root/writer'))
        self.log.write_text(''.join(json.dumps(row)+'\n' for row in rows))
        self.report['source'].update(bytes=self.log.stat().st_size, sha256=digest(self.log))
        self.report['reviewer_session_id'] = '/root/writer'
        with self.assertRaisesRegex(ValueError, 'executor'):
            _observed_review(self.task, self.report, {'reviewer'})

    def test_provenance_locator_and_size_fail_closed(self):
        for changes in (dict(line=1), dict(line=True), dict(bytes=0), dict(bytes=True), dict(bytes=999999), dict(path=str(self.root.parent/'outside.jsonl'))):
            self.trace(); self.report['source'].update(changes)
            with self.subTest(changes=changes), self.assertRaises((ValueError, OSError)):
                _observed_review(self.task, self.report)

    def test_context_mapping_covers_all_obligations_and_rejects_unknown(self):
        self.assertEqual(validate_outcome_context(self.context, ['1.1']), self.context)
        for update in (dict(request=''), dict(extra=True), dict(deliverables=[]), dict(requirements=[])):
            context = dict(self.context, **update)
            with self.assertRaises(ValueError): validate_outcome_context(context, ['1.1'])
        with self.assertRaises(ValueError): validate_outcome_context(self.context, ['1.1', '1.2'])

    def test_legacy_assurance_is_explicit(self):
        self.task['acceptance'] = {'1.1':[dict(kind='review')]}
        self.assertEqual(review_assurance(self.task), ['observed-session-source-required'])
        self.task['schema_version'] = 1
        self.assertEqual(review_assurance(self.task), ['caller-attested'])

    def test_native_goal_snapshot_matches_full_goal_and_host_state(self):
        self.task['runtime_policy'] = dict(native_continuation='goal')
        self.assertTrue(native_goal_errors(self.task))
        path = self.root/'goal.json'
        path.write_text(json.dumps(dict(goal=dict(threadId='parent', objective='full goal', status='active'))))
        self.task['native_goal'] = dict(schema_version=1, thread_id='parent', objective='full goal', status='active', source=dict(path=str(path), sha256=digest(path)))
        self.assertEqual(native_goal_errors(self.task), [])
        self.task['goal'] = 'subset'
        self.assertIn('full task outcome', str(native_goal_errors(self.task)))
        self.task['goal'] = 'full goal'; path.write_text('{}')
        self.assertIn('changed', str(native_goal_errors(self.task)))


if __name__ == '__main__': unittest.main()
