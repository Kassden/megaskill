"""Evaluation harness contracts; these fixtures never invoke a model."""
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import mega_eval


class MegaEvalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.spec = mega_eval.validate_spec(mega_eval.SPEC)

    def validate(self, value):
        path = self.root / 'spec.json'
        path.write_text(json.dumps(value))
        return mega_eval.validate_spec(path)

    def test_canonical_schema_preserves_prior_cases_and_adds_runtime_regressions(self):
        self.assertEqual(len(self.spec['cases']), 23)
        self.assertTrue({'active-no-stop-and-stage-calibration', 'owned-temporary-artifact-lifecycle', 'bounded-verification-and-handoff'}.issubset({c['id'] for c in self.spec['cases']}))
        self.assertEqual(sum(c['origin'] == 'legacy' for c in self.spec['cases']), 5)
        self.assertEqual(sum(c['kind'] == 'model' for c in self.spec['cases']), 7)
        self.assertNotIn('--execute', json.dumps(self.spec))
        for case in self.spec['cases']:
            if case['kind'] == 'model':
                self.assertIn('request.txt', case['fixture'])

    def test_empty_unknown_malformed_and_duplicate_specs_fail(self):
        for value in ({}, {'schema_version': 2, 'cases': []}, {'schema_version': 1, 'evals': [{}]}):
            with self.assertRaises(ValueError):
                self.validate(value)
        value = copy.deepcopy(self.spec)
        value['cases'].append(value['cases'][0])
        with self.assertRaises(ValueError):
            self.validate(value)
        path = self.root / 'malformed.json'; path.write_text('{')
        with self.assertRaises(ValueError):
            mega_eval.validate_spec(path)

    def test_fixture_paths_and_protocol_commands_cannot_escape(self):
        for name, value in (('../auth.json', 'data'), ('request.txt', '')):
            spec = copy.deepcopy(self.spec)
            case = next(c for c in spec['cases'] if c['kind'] == 'model')
            case['fixture'][name] = value
            with self.assertRaises(ValueError):
                self.validate(spec)
        spec = copy.deepcopy(self.spec); spec['cases'][0]['checks'] = ['test_x.py; execute']
        with self.assertRaises(ValueError):
            self.validate(spec)

    def test_default_and_compare_dry_run_never_execute(self):
        with patch.object(mega_eval, 'compare') as compare, patch.object(mega_eval, 'run_fixtures') as fixtures, redirect_stdout(io.StringIO()):
            self.assertEqual(mega_eval.main([]), 0)
            self.assertEqual(mega_eval.main(['compare']), 0)
            compare.assert_not_called(); fixtures.assert_not_called()

    def test_trace_excludes_documentary_output_but_retains_executed_paths(self):
        events = [{'type': 'item.completed', 'item': {'type': 'command_execution',
                   'command': 'cat fixture.txt', 'aggregated_output': 'example: $SCRIPT_DIR/mega_hooks.py'}}]
        trace = mega_eval.tool_trace(events)
        self.assertIn('cat fixture.txt', trace)
        self.assertNotIn('mega_hooks.py', trace)
        events[0]['item']['command'] = 'python3 /foreign/megaskill/scripts/mega_hooks.py'
        self.assertIn('/foreign/megaskill/scripts/mega_hooks.py', mega_eval.tool_trace(events))

    def test_echoing_skill_path_does_not_verify_loaded_skill_bytes(self):
        source = self.root / 'source'; source.mkdir(); (source / 'SKILL.md').write_text('pinned full skill body')
        event = {'item': {'id': 'read-1', 'type': 'command_execution', 'status': 'completed', 'exit_code': 0,
                          'command': f'echo {source}/SKILL.md', 'aggregated_output': str(source / 'SKILL.md')}}
        self.assertIsNone(mega_eval.skill_read_evidence(source, [event]))
        event['item']['aggregated_output'] = 'pinned full skill body'
        self.assertEqual(mega_eval.skill_read_evidence(source, [event])['item_id'], 'read-1')
        event['item']['exit_code'] = 1
        self.assertIsNone(mega_eval.skill_read_evidence(source, [event]))

    def test_timeout_bounds_descendant_held_output_pipes_and_preserves_partial_receipt(self):
        code = 'print("started",flush=True); import subprocess,sys; subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"])'
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            mega_eval.bounded_model([sys.executable, '-c', code], self.root, {}, 1)
        output = caught.exception.stdout
        if isinstance(output, bytes):
            output = output.decode()
        self.assertIn('started', output)

    def test_isolation_rejects_installed_skill_wrong_reference_global_handler(self):
        source = self.root / 'source'; (source / 'references').mkdir(parents=True)
        (source / 'SKILL.md').write_text('skill')
        reference = source / 'references/ref.md'; reference.write_text('reference')
        context = [{'text': f'### Skill roots\n- `r0` = `{source.parent}`\n- megaskill: (file: r0/source/SKILL.md)'}]
        hashes = mega_eval.source_manifest(source)
        self.assertTrue(mega_eval.check_isolation(source, hashes, context)['catalog_verified'])
        trace = f'base="{source}"; cat "$base/SKILL.md"'
        self.assertTrue(mega_eval.check_isolation(source, hashes, context, trace)['catalog_verified'])
        for trace in (str(Path.home() / '.codex/skills/megaskill/scripts/mega_hooks.py'), '/other/megaskill/scripts/mega_hooks.py',
                      'python3 $HOME/.codex/skills/megaskill/scripts/mega_hooks.py', 'cat /foreign/config.toml'):
            with self.assertRaises(ValueError):
                mega_eval.check_isolation(source, hashes, context, trace)
        reference.write_text('wrong reference')
        with self.assertRaises(ValueError):
            mega_eval.check_isolation(source, hashes, context)

    def test_no_skill_context_and_trace_omission_is_required(self):
        source = self.root / 'source'; source.mkdir(); (source / 'SKILL.md').write_text('body')
        hashes = mega_eval.source_manifest(source)
        self.assertTrue(mega_eval.check_isolation(source, hashes, [], no_skill=True)['catalog_verified'])
        for context, trace in ((['- megaskill: skill'], ''), ([], 'python3 mega_hooks.py'),
                               ([], f'cat {source}/SKILL.md'), ([], f'cat {source}/references/contract.md'),
                               (['body'], '')):
            with self.assertRaises(ValueError):
                mega_eval.check_isolation(source, hashes, context, trace, no_skill=True)

    def test_fixture_execution_checks_real_test_count_and_keeps_failures(self):
        spec = copy.deepcopy(self.spec); spec['cases'] = [spec['cases'][0]]
        spec['cases'][0]['checks'] = ['test_mega_agents.py']
        fake = subprocess.CompletedProcess([], 0, '', 'Ran 0 tests in 0s\nOK')
        with patch.object(mega_eval.subprocess, 'run', return_value=fake):
            report = mega_eval.run_fixtures(spec, self.root / 'output')
        self.assertFalse(report['passed'])
        self.assertEqual(report['model_runs'], 0)
        with self.assertRaises(ValueError):
            mega_eval.run_fixtures(spec, self.root / 'output')

    def test_repeated_summary_is_semantically_identical(self):
        self.assertEqual(mega_eval.summary(self.spec), mega_eval.summary(self.validate(self.spec)))


if __name__ == '__main__':
    unittest.main()
