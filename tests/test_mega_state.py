import subprocess
import argparse
from contextlib import redirect_stdout
import io
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "scripts" / "mega_state.py"
sys.path.insert(0, str(ROOT / "scripts"))
import mega_agents
import mega_state


def run_state(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(STATE), *args],
        cwd=cwd,
        text=True,
        capture_output=True,
    )


class MegaStateTests(unittest.TestCase):
    def gate_fixture(self, directory, version=1):
        root = directory / '.mega'
        (root / 'tasks').mkdir(parents=True)
        plan = directory / 'PLAN.md'
        plan.write_text('plan')
        task = {'schema_version': version, 'task_id': 'task', 'session_id': 'parent', 'plan': str(plan)}
        if version == 2:
            task['runtime_policy'] = {'native_closure': 'unavailable', 'close_tool_available': False,
                                      'native_continuation': 'goal'}
        (root / 'tasks/task.json').write_text(json.dumps(task))
        args = argparse.Namespace(task='task', root=str(root), plan=str(plan), verdict='done',
                                  require_native_runtime=False)
        return root, args

    def gate(self, args, verdict='complete'):
        output = io.StringIO()
        with patch('mega_completion.evaluate', return_value={'verdict': verdict, 'unmet': ['original']}), redirect_stdout(output):
            status = mega_state.cmd_final_gate(args)
        return status, output.getvalue()

    def add_child(self, root, owner='parent'):
        mega_agents.assign(root, 'task', owner, 'child', 'executor', 'bounded work', [], 'readback')

    def test_task_gate_reports_foreign_owner_and_preserves_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, args = self.gate_fixture(Path(tmp))
            self.add_child(root, 'old-parent')
            status, output = self.gate(args, 'blocked')
            self.assertEqual(status, 1)
            report = json.loads(output.splitlines()[0])
            self.assertEqual(report['verdict'], 'unverified')
            self.assertEqual(report['outcome']['verdict'], 'blocked')
            self.assertEqual(report['outcome']['unmet'], ['original'])
            self.assertEqual(report['completion_hygiene']['owned_open'], [])
            self.assertIn('old-parent', output)
            self.assertIn('handoff', output)

    def test_task_gate_unavailable_close_is_truthful_and_outcome_stays_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, args = self.gate_fixture(Path(tmp), 2)
            self.add_child(root)
            self.assertEqual(self.gate(args)[0], 1)
            mega_agents.complete(root, 'task', 'parent', 'child')
            status, output = self.gate(args)
            self.assertEqual(status, 0, output)
            self.assertIn('closure unverified', output)
            self.assertNotIn('close_receipt', output)
            self.assertEqual(self.gate(args, 'executable')[0], 1)
            args.require_native_runtime = True
            with patch('mega_outcomes.runtime_status', return_value={'verified': False}):
                status, output = self.gate(args)
            self.assertEqual(status, 1)
            report = json.loads(output.splitlines()[0])
            self.assertEqual(report['verdict'], 'unverified')
            self.assertEqual(report['outcome']['verdict'], 'complete')

    def test_task_gate_strict_closure_and_corrupt_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, args = self.gate_fixture(Path(tmp))
            self.add_child(root)
            mega_agents.complete(root, 'task', 'parent', 'child')
            self.assertEqual(self.gate(args)[0], 1)
            receipt = {'tool': 'close_agent', 'arguments': {'target': 'child'}, 'result': {'status': 'shutdown'}}
            mega_agents.close(root, 'task', 'parent', 'child', receipt)
            self.assertEqual(self.gate(args)[0], 0)
            (root / 'agents.json').write_text('{')
            status, output = self.gate(args)
            self.assertEqual(status, 1)
            self.assertIn('invalid task contract', output)

    def test_records_and_summarizes_ordered_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            state_file = cwd / ".mega" / "state.jsonl"
            result = run_state(
                cwd,
                "record",
                "--file",
                str(state_file),
                "--plan",
                "PLAN.md",
                "--phase",
                "1",
                "--subphase",
                "1.1",
                "--kind",
                "test",
                "--status",
                "done",
                "--summary",
                "targeted tests passed",
                "--damage-radius",
                "large",
                "--branch",
                "feat/example",
                "--event-id",
                "evt-1",
                "--timestamp",
                "2026-08-28T00:00:00+00:00",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            validate = run_state(cwd, "validate", "--file", str(state_file))
            self.assertEqual(validate.returncode, 0, validate.stdout + validate.stderr)
            summary = run_state(cwd, "summary", "--file", str(state_file))
            self.assertEqual(summary.returncode, 0, summary.stdout + summary.stderr)
            self.assertIn("targeted tests passed", summary.stdout)

    def test_duplicate_event_id_fails_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            state_file = cwd / "state.jsonl"
            line = (
                '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-1",'
                '"kind":"test","metadata":{},"phase":"1","plan":"PLAN.md",'
                '"related_event_ids":[],"status":"done","subphase":"1.1",'
                '"summary":"ok","timestamp":"2026-08-28T00:00:00+00:00"}\n'
            )
            state_file.write_text(line + line, encoding="utf-8")
            result = run_state(cwd, "validate", "--file", str(state_file))
            self.assertEqual(result.returncode, 1)
            self.assertIn("duplicate event_id", result.stdout)

    def test_nonmonotonic_state_fails_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            state_file = cwd / "state.jsonl"
            state_file.write_text(
                "\n".join(
                    [
                        '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-2","kind":"test","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":[],"status":"done","subphase":"1.1","summary":"later","timestamp":"2026-08-28T00:00:02+00:00"}',
                        '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-1","kind":"test","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":[],"status":"done","subphase":"1.1","summary":"earlier","timestamp":"2026-08-28T00:00:01+00:00"}',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            result = run_state(cwd, "validate", "--file", str(state_file))
            self.assertEqual(result.returncode, 1)
            self.assertIn("event order moved backwards", result.stdout)

    def test_missing_related_event_fails_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            state_file = cwd / "state.jsonl"
            state_file.write_text(
                '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-1","kind":"test","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":["evt-missing"],"status":"done","subphase":"1.1","summary":"ok","timestamp":"2026-08-28T00:00:00+00:00"}\n',
                encoding="utf-8",
            )
            result = run_state(cwd, "validate", "--file", str(state_file))
            self.assertEqual(result.returncode, 1)
            self.assertIn("related_event_id not found", result.stdout)

    def test_final_gate_rejects_whole_plan_partial_without_blocker(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            plan = cwd / "PLAN.md"
            state_file = cwd / "state.jsonl"
            plan.write_text(
                "# Plan\n\n"
                "## Phase 1: One\n\n"
                "### Subphase 1.1: First\n"
                "- Commit: first\n- Tests: test\n- Success Criteria: ok\n- Checklist:\n  - [ ] work\n\n"
                "### Subphase 1.2: Second\n"
                "- Commit: second\n- Tests: test\n- Success Criteria: ok\n- Checklist:\n  - [ ] work\n",
                encoding="utf-8",
            )
            state_file.write_text(
                '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-1","kind":"subphase","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":[],"status":"done","subphase":"1.1","summary":"first done","timestamp":"2026-08-28T00:00:00+00:00"}\n',
                encoding="utf-8",
            )
            result = run_state(
                cwd,
                "final-gate",
                "--plan",
                str(plan),
                "--file",
                str(state_file),
                "--verdict",
                "not-done",
                "--whole-plan",
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("whole-plan execution cannot final as not-done", result.stdout)

    def test_final_gate_rejects_done_with_incomplete_subphase(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            plan = cwd / "PLAN.md"
            state_file = cwd / "state.jsonl"
            plan.write_text(
                "# Plan\n\n## Phase 1: One\n\n### Subphase 1.1: First\n- Commit: first\n- Tests: test\n- Success Criteria: ok\n- Checklist:\n  - [ ] work\n\n### Subphase 1.2: Second\n- Commit: second\n- Tests: test\n- Success Criteria: ok\n- Checklist:\n  - [ ] work\n",
                encoding="utf-8",
            )
            state_file.write_text(
                '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-1","kind":"subphase","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":[],"status":"done","subphase":"1.1","summary":"first done","timestamp":"2026-08-28T00:00:00+00:00"}\n',
                encoding="utf-8",
            )
            result = run_state(cwd, "final-gate", "--plan", str(plan), "--file", str(state_file), "--verdict", "done")
            self.assertEqual(result.returncode, 1)
            self.assertIn("done verdict has incomplete plan subphases", result.stdout)

    def test_state_only_history_cannot_certify_done_even_when_all_marked_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            plan = cwd / "PLAN.md"
            state_file = cwd / "state.jsonl"
            plan.write_text(
                "# Plan\n\n## Phase 1: One\n\n### Subphase 1.1: First\n- Commit: first\n- Tests: test\n- Success Criteria: ok\n- Checklist:\n  - [ ] work\n\n### Subphase 1.2: Second\n- Commit: second\n- Tests: test\n- Success Criteria: ok\n- Checklist:\n  - [ ] work\n",
                encoding="utf-8",
            )
            state_file.write_text(
                "\n".join(
                    [
                        '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-1","kind":"subphase","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":[],"status":"done","subphase":"1.1","summary":"first done","timestamp":"2026-08-28T00:00:00+00:00"}',
                        '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-2","kind":"subphase","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":[],"status":"done","subphase":"1.2","summary":"second done","timestamp":"2026-08-28T00:00:01+00:00"}',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            state_file.write_text(state_file.read_text().replace('"cwd":"/tmp"', '"cwd":' + __import__('json').dumps(str(cwd))), encoding='utf-8')
            result = run_state(cwd, "final-gate", "--plan", str(plan), "--file", str(state_file), "--verdict", "done", "--whole-plan")
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("state-only history cannot certify", result.stdout)

    def test_final_gate_accepts_blocked_with_blocker_event(self):
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            plan = cwd / "PLAN.md"
            state_file = cwd / "state.jsonl"
            plan.write_text(
                "# Plan\n\n## Phase 1: One\n\n### Subphase 1.1: First\n- Commit: first\n- Tests: test\n- Success Criteria: ok\n- Checklist:\n  - [ ] work\n",
                encoding="utf-8",
            )
            state_file.write_text(
                '{"branch":"","cwd":"/tmp","damage_radius":"","event_id":"evt-1","kind":"blocker","metadata":{},"phase":"1","plan":"PLAN.md","related_event_ids":[],"status":"blocked","subphase":"1.1","summary":"missing credentials","timestamp":"2026-08-28T00:00:00+00:00"}\n',
                encoding="utf-8",
            )
            state_file.write_text(state_file.read_text().replace('"cwd":"/tmp"', '"cwd":' + __import__('json').dumps(str(cwd))), encoding='utf-8')
            result = run_state(cwd, "final-gate", "--plan", str(plan), "--file", str(state_file), "--verdict", "blocked", "--whole-plan")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("Mega final gate passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
