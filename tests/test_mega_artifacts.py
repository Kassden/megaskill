import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import mega_artifacts as a


class ArtifactsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.workspace = Path(self.temp.name).resolve(); self.root = self.workspace / '.mega'
        a.job_start(self.root, 'task', 'job')

    def artifact(self, name='scratch', retention='disposable', consumers=None):
        return a.create(self.root, 'task', name, 'job', 'temporary check output', b'x' * 4096, retention, consumers)

    def finish(self):
        a.job_finish(self.root, 'task', 'job')

    def test_completed_output_deleted_retained_result_survives(self):
        row = self.artifact(); retained = self.artifact('result', 'canonical'); self.finish()
        report = a.sweep(self.root, 'task')
        self.assertFalse(Path(row['path']).exists()); self.assertTrue(Path(retained['path']).exists())
        self.assertEqual(report['logical_bytes_deleted'], 4096)
        self.assertIn('available_after', report)
        self.assertTrue(report['capacity_observation_is_not_attributable_reclaimed_bytes'])

    def test_active_consumer_and_stale_producer_require_explicit_recovery(self):
        a.job_start(self.root, 'task', 'consumer'); row = self.artifact(consumers=['consumer']); self.finish()
        self.assertFalse(a.sweep(self.root, 'task')['deleted'])
        a.job_finish(self.root, 'task', 'consumer')
        self.assertTrue(a.sweep(self.root, 'task')['deleted'])
        a.job_start(self.root, 'task', 'stale')
        with patch.object(a, '_identity', return_value=None):
            with self.assertRaises(ValueError): a.job_finish(self.root, 'task', 'stale')
            a.recover_job(self.root, 'task', 'stale', 'producer exited; output collected')
        with self.assertRaises(ValueError): a.recover_job(self.root, 'task', 'job', 'live owner')

    def test_foreign_and_source_never_adopted(self):
        foreign = a.managed_root(self.root, 'foreign') / 'file'; foreign.write_text('foreign')
        for path in (foreign, self.workspace / 'tests/test.py'):
            path.parent.mkdir(exist_ok=True); path.touch()
            with self.assertRaises(ValueError): a.register(self.root, 'task', 'foreign', path, 'job', 'scratch')
        with self.assertRaises(ValueError): a.create_managed_root(self.root, 'task', self.workspace / 'tests/output')
        self.assertTrue(foreign.exists())

    def test_new_external_output_root_and_tree_cleanup(self):
        output = a.create_managed_root(self.root, 'task', self.workspace / 'build-output')
        tree = output / 'attempt'; tree.mkdir(); (tree / 'nested').mkdir(); (tree / 'nested/log').write_bytes(b'a' * 8192)
        a.register(self.root, 'task', 'tree', tree, 'job', 'completed temporary run'); self.finish()
        self.assertEqual(a.sweep(self.root, 'task')['logical_bytes_deleted'], 8192)
        self.assertFalse(tree.exists())
        with self.assertRaises(FileExistsError): a.create_managed_root(self.root, 'task', output)

    def test_symlink_traversal_changed_inode_and_unknown_files_fail_closed(self):
        base = a.managed_root(self.root, 'task'); outside = self.workspace / 'input'; outside.write_text('source')
        (base / 'link').symlink_to(outside)
        with self.assertRaises(ValueError): a.register(self.root, 'task', 'link', base / 'link', 'job', 'temporary')
        with self.assertRaises(ValueError): a.register(self.root, 'task', 'traversal', base / '../input', 'job', 'temporary')
        row = self.artifact(); path = Path(row['path']); path.unlink(); path.write_text('replacement')
        tree = base / 'tree'; tree.mkdir(); (tree / 'known').write_text('known')
        a.register(self.root, 'task', 'tree', tree, 'job', 'scratch'); (tree / 'unknown').write_text('unknown')
        self.finish(); report = a.sweep(self.root, 'task')
        self.assertEqual(len(report['failed']), 2); self.assertTrue(path.exists()); self.assertTrue((tree / 'unknown').exists())
        self.assertEqual(outside.read_text(), 'source')

    def test_current_proof_and_acceptance_from_other_contract_root_protects(self):
        row = self.artifact(); self.finish(); other = self.workspace / 'other/.mega'; (other / 'tasks').mkdir(parents=True)
        contract = other / 'tasks/current.json'
        contract.write_text(json.dumps({'acceptance': {'1': [{'path': row['path']}]}}))
        self.assertFalse(a.sweep(self.root, 'task', contract_roots=[other])['deleted'])
        # Explicitly remove obsolete proof reference; disposal then becomes eligible.
        contract.write_text(json.dumps({'acceptance': {}}))
        self.assertTrue(a.sweep(self.root, 'task', contract_roots=[other])['deleted'])

    def test_retained_proof_bytes_remain_valid_after_scratch_cleanup(self):
        proof = self.artifact('proof', 'proof'); scratch = self.artifact(); self.finish()
        before = Path(proof['path']).read_bytes(); a.sweep(self.root, 'task')
        self.assertEqual(Path(proof['path']).read_bytes(), before); self.assertFalse(Path(scratch['path']).exists())

    def test_dryrun_and_budget_then_explicit_heavy_sweep(self):
        row = self.artifact(); self.finish()
        self.assertFalse(a.sweep(self.root, 'task', dry_run=True)['deleted'])
        self.assertFalse(a.sweep(self.root, 'task', max_bytes=100)['deleted'])
        self.assertTrue(Path(row['path']).exists()); self.assertTrue(a.sweep(self.root, 'task')['deleted'])

    def test_failure_capsules_are_bounded_and_do_not_read_whole_log(self):
        log = self.workspace / 'log'; log.write_bytes(b'a' * 100000 + b'END')
        for n in range(12):
            path = a.failure_capsule(self.root, 'task', 'attempt' + str(n), 'run', 'failed', log, max_bytes=512)
        self.assertEqual(len(list(path.parent.glob('*.json'))), 8)
        capsule = json.loads(path.read_text()); self.assertTrue(capsule['tail'].endswith('END')); self.assertLessEqual(path.stat().st_size, 512)

    def test_capsule_total_serialized_bytes_bound_long_argv_summary_unicode_log(self):
        log = self.workspace / 'large.log'; log.write_bytes(b'x' * 100000 + b'END')
        path = a.failure_capsule(self.root, 'task', 'large', ['password=secret'] + ['ARG' * 10000] * 1000,
                                 'plan_sha256=' + 'a' * 64 + '\n' + '漢字' * 100000, log, max_bytes=2048)
        self.assertLessEqual(path.stat().st_size, 2048)
        value = json.loads(path.read_text()); self.assertTrue(value['diagnostic_truncated'])
        self.assertEqual(value['plan_sha256'], 'a' * 64); self.assertNotIn('secret', path.read_text())
        self.assertLessEqual(len(value['command']), 32); self.assertEqual(value['command_argument_count'], 1001)

    def test_completed_job_compaction_preserves_active_artifact_and_capsule_references(self):
        row = self.artifact(); self.finish()
        with a._registry(self.root, 'task') as registry:
            registry['jobs']['active'] = {'state': 'active'}
            for index in range(300): registry['jobs']['old' + str(index)] = {'state': 'completed'}
        jobs = a.status(self.root, 'task')['jobs']
        self.assertIn('job', jobs); self.assertIn('active', jobs)
        self.assertEqual(len(jobs), 258)

    def test_pinned_capsule_survives_pool_rotation_and_failure_requires_capsule(self):
        row = self.artifact(); a.job_finish(self.root, 'task', 'job', 'failed')
        self.assertFalse(a.sweep(self.root, 'task')['deleted'])
        capsule = a.failure_capsule(self.root, 'task', 'job', 'run', 'failure')
        (self.root / 'tasks').mkdir()
        (self.root / 'tasks/proof.json').write_text(json.dumps({'acceptance': {'1': [{'path': str(capsule)}]}}))
        for n in range(12): a.failure_capsule(self.root, 'task', 'attempt' + str(n), 'run', 'failure')
        self.assertTrue(capsule.exists())
        self.assertTrue(a.sweep(self.root, 'task')['deleted'])

    def test_foreign_live_controller_cannot_be_finished(self):
        a.job_start(self.root, 'task', 'other', pid=os.getppid())
        with self.assertRaises(ValueError): a.job_finish(self.root, 'task', 'other')

    def test_directory_partial_deletion_counts_only_successful_unlinks(self):
        base = a.managed_root(self.root, 'task'); tree = base / 'tree'; tree.mkdir()
        (tree / 'one').write_bytes(b'123'); (tree / 'two').write_bytes(b'4567')
        a.register(self.root, 'task', 'tree', tree, 'job', 'temporary'); self.finish()
        original = a._remove
        def fail_second(fd, name, entries, prefix='.', deleted=None, quarantine_fd=None):
            if prefix == 'two': raise OSError('busy second file')
            return original(fd, name, entries, prefix, deleted, quarantine_fd)
        with patch.object(a, '_remove', side_effect=fail_second): report = a.sweep(self.root, 'task')
        self.assertTrue(report['failed']); self.assertEqual(report['logical_bytes_deleted'], 3)
        self.assertTrue((tree / 'two').exists())

    def test_leaf_substituted_before_atomic_move_is_preserved_not_deleted(self):
        base = a.managed_root(self.root, 'task'); tree = base / 'tree'; tree.mkdir()
        (tree / 'one').write_bytes(b'owned')
        a.register(self.root, 'task', 'tree', tree, 'job', 'temporary'); self.finish()
        rename = os.rename
        def substitute(source, target, **kwargs):
            if source == 'one':
                rename('one', 'original-preserved', src_dir_fd=kwargs['src_dir_fd'], dst_dir_fd=kwargs['src_dir_fd'])
                fd = os.open('one', os.O_CREAT | os.O_WRONLY, 0o600, dir_fd=kwargs['src_dir_fd'])
                os.write(fd, b'unknown replacement'); os.close(fd)
            return rename(source, target, **kwargs)
        with patch.object(a.os, 'rename', side_effect=substitute): report = a.sweep(self.root, 'task')
        self.assertTrue(report['failed']); self.assertEqual(report['logical_bytes_deleted'], 0)
        quarantine = Path(report['failed'][0]['preserved_quarantine'])
        self.assertIn(b'unknown replacement', [p.read_bytes() for p in quarantine.rglob('*') if p.is_file()])
        self.assertEqual((tree / 'original-preserved').read_bytes(), b'owned')

    def test_retained_parent_writer_after_move_cannot_substitute_deleted_leaf(self):
        base = a.managed_root(self.root, 'task'); tree = base / 'tree'; tree.mkdir()
        (tree / 'one').write_bytes(b'owned')
        a.register(self.root, 'task', 'tree', tree, 'job', 'temporary'); self.finish()
        rename = os.rename
        def substitute(source, target, **kwargs):
            result = rename(source, target, **kwargs)
            if source == 'one':
                fd = os.open('one', os.O_CREAT | os.O_WRONLY, 0o600, dir_fd=kwargs['src_dir_fd'])
                os.write(fd, b'unknown concurrent output'); os.close(fd)
            return result
        with patch.object(a.os, 'rename', side_effect=substitute): report = a.sweep(self.root, 'task')
        self.assertTrue(report['failed']); self.assertEqual(report['logical_bytes_deleted'], 5)
        quarantine = Path(report['failed'][0]['preserved_quarantine'])
        self.assertIn(b'unknown concurrent output', [p.read_bytes() for p in quarantine.rglob('*') if p.is_file()])

    def test_partial_failure_remains_visible(self):
        row = self.artifact(); self.finish()
        with patch.object(a, '_remove', side_effect=OSError('busy')):
            report = a.sweep(self.root, 'task')
        self.assertTrue(report['failed']); self.assertEqual(report['logical_bytes_deleted'], 0)
        self.assertTrue(Path(row['path']).exists())

    def test_known_bounded_runs_summary_does_not_block_later_cleanup(self):
        row = self.artifact(); self.finish()
        tasks = self.root / 'tasks'; tasks.mkdir()
        (tasks / 'task.json').write_text(json.dumps({'task_id': 'task', 'acceptance': {}}))
        (tasks / 'task.runs.json').write_text(json.dumps([{'job_id': 'previous-run', 'failed': False}]))
        report = a.sweep(self.root, 'task')
        self.assertFalse(report['failed']); self.assertFalse(Path(row['path']).exists())

    def test_malformed_contract_or_run_summaries_fail_closed(self):
        row = self.artifact(); self.finish()
        tasks = self.root / 'tasks'; tasks.mkdir()
        (tasks / 'task.json').write_text(json.dumps({'task_id': 'task'}))
        for name, value in [('bad.json', []), ('task.runs.json', [None]),
                            ('task.runs.json', [{}] * 17), ('orphan.runs.json', [])]:
            path = tasks / name; path.write_text(json.dumps(value))
            report = a.sweep(self.root, 'task')
            self.assertTrue(report['failed']); self.assertTrue(Path(row['path']).exists())
            path.unlink()


if __name__ == '__main__': unittest.main()
