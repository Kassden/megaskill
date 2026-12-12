#!/usr/bin/env python3
"""Validate evaluation fixtures; explicitly run protocol checks or isolated model comparisons.

No invocation installs hooks, enables trust, or certifies qualitative model
outcomes. The default is read-only validation. Model artifacts require review.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

REPO = Path(__file__).resolve().parents[1]
SPEC = REPO / 'evals/evals.json'
CHECK = re.compile(r'test_[a-z0-9_]+\.py\Z')
ID = re.compile(r'[a-z0-9][a-z0-9-]*\Z')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_spec(path):
    spec = json.loads(Path(path).read_text())
    if not isinstance(spec, dict) or type(spec.get('schema_version')) is not int or spec['schema_version'] != 2:
        raise ValueError('unsupported evaluation schema; expected schema_version 2 and cases')
    if 'evals' in spec or not isinstance(spec.get('cases'), list) or not spec['cases']:
        raise ValueError('nonempty canonical cases required; evals is not a supported alias')
    seen = set()
    for case in spec['cases']:
        if not isinstance(case, dict) or not isinstance(case.get('id'), str) or not ID.fullmatch(case['id']) or case['id'] in seen:
            raise ValueError('invalid or duplicate case ID')
        seen.add(case['id'])
        for field in ('prompt', 'expected_output', 'origin'):
            if not isinstance(case.get(field), str) or not case[field].strip():
                raise ValueError(f'{case["id"]}: nonempty {field} required')
        assertions = case.get('assertions')
        if not isinstance(assertions, list) or not assertions or any(not isinstance(x, str) or not x.strip() for x in assertions):
            raise ValueError('nonempty assertion list required')
        if case.get('kind') == 'protocol':
            checks = case.get('checks')
            if not isinstance(checks, list) or not checks or any(not isinstance(x, str) or (x != 'canary' and not CHECK.fullmatch(x)) for x in checks):
                raise ValueError('protocol checks must be canary or literal unittest filenames')
            for check in checks:
                if check != 'canary' and not (REPO / 'tests' / check).is_file():
                    raise ValueError(f'missing protocol check {check}')
        elif case.get('kind') == 'model':
            fixture = case.get('fixture')
            if not isinstance(fixture, dict) or not fixture or 'request.txt' not in fixture:
                raise ValueError('model fixture requires request.txt and nonempty fixed inputs')
            for name, value in fixture.items():
                if not isinstance(name, str) or Path(name).name != name or name in ('.', '..') or not isinstance(value, str) or not value:
                    raise ValueError('fixture inputs must be literal single filenames with nonempty text')
        else:
            raise ValueError('unknown evaluation kind')
    comparison = spec.get('comparison')
    if not isinstance(comparison, dict) or not re.fullmatch(r'[0-9a-f]{40}', str(comparison.get('baseline_revision', ''))):
        raise ValueError('comparison requires pinned baseline revision')
    return spec


def summary(spec):
    protocol = [case['id'] for case in spec['cases'] if case['kind'] == 'protocol']
    model = [case['id'] for case in spec['cases'] if case['kind'] == 'model']
    return {'schema_version': 2, 'cases': len(spec['cases']), 'protocol_cases': protocol,
            'model_cases': model, 'model_runs': 0, 'assurance': 'specification validated only'}


def fresh_output(path):
    path = Path(path).resolve()
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise ValueError('output must be a fresh empty directory; earlier attempts are retained')
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def run_fixtures(spec, output, timeout=240):
    output = fresh_output(output)
    checks = sorted({check for case in spec['cases'] if case['kind'] == 'protocol' for check in case['checks']})
    results = {}
    for check in checks:
        command = ([sys.executable, str(REPO / 'scripts/mega_hook_canary.py'), '--workspace', str(output / 'canary')]
                   if check == 'canary' else [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', check, '-v'])
        start = time.monotonic()
        try:
            completed = subprocess.run(command, cwd=REPO, capture_output=True, text=True, timeout=timeout,
                                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'))
            text = completed.stdout + completed.stderr
            passed = completed.returncode == 0
            if check != 'canary':
                passed = passed and bool(re.search(r'Ran [1-9][0-9]* tests? in ', text))
            result = {'returncode': completed.returncode, 'passed': passed}
        except subprocess.TimeoutExpired as exc:
            text = str(exc)
            result = {'passed': False, 'error': 'timeout'}
        log = output / (check + '.log')
        log.write_text(text)
        result.update(command=command, elapsed_seconds=round(time.monotonic() - start, 3), log_hash=digest(log))
        results[check] = result
    cases = [{'id': case['id'], 'passed': all(results[c]['passed'] for c in case['checks']),
              'checks': case['checks']} for case in spec['cases'] if case['kind'] == 'protocol']
    report = {'assurance': 'deterministic protocol regression only; not model or native-host proof',
              'model_runs': 0, 'cases': cases, 'checks': results,
              'passed': all(case['passed'] for case in cases)}
    write_json(output / 'protocol-report.json', report)
    return report


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)


def source_manifest(source):
    source = Path(source).resolve()
    files = [source / 'SKILL.md'] + sorted((source / 'references').glob('**/*')) + sorted((source / 'scripts').glob('*.py'))
    return {str(path): digest(path) for path in files if path.is_file()}


def check_isolation(source, hashes, context, trace='', no_skill=False, allowed_paths=()):
    """Reject contamination, changed inputs, wrong catalogs and absolute helper leaks."""
    source = Path(source).resolve()
    for raw, expected in hashes.items():
        path = Path(raw)
        if not path.is_relative_to(source) or not path.is_file() or digest(path) != expected:
            raise ValueError('source/reference hash or canonical path mismatch')
    context_text = '\n'.join(strings(context))
    installed = (str(Path.home() / '.codex/skills/megaskill'), str(Path.home() / '.agents/skills/megaskill'))
    aliases = ('$HOME/.codex/skills/megaskill', '${HOME}/.codex/skills/megaskill', '~/.codex/skills/megaskill',
               '$HOME/.agents/skills/megaskill', '${HOME}/.agents/skills/megaskill', '~/.agents/skills/megaskill')
    if any(path in context_text + trace for path in installed + aliases):
        raise ValueError('installed Megaskill contamination')
    catalog_has_skill = bool(re.search(r'^- megaskill:', context_text, re.M))
    if no_skill:
        skill_body = (source / 'SKILL.md').read_text()
        if (catalog_has_skill or str(source) in context_text + trace
                or (skill_body and skill_body in context_text)
                or any('mega_' in x for x in trace.splitlines())):
            raise ValueError('no-skill arm loaded Megaskill context or helper')
    else:
        roots = dict(re.findall(r'- `(r[0-9]+)` = `([^`]+)`', context_text))
        entry = re.search(r'^- megaskill:.*?\(file: ([^)]+)\)', context_text, re.M)
        loaded = None
        if entry:
            alias, separator, relative = entry[1].partition('/')
            loaded = Path(roots[alias]) / relative if separator and alias in roots else Path(entry[1])
        if not catalog_has_skill or loaded is None or loaded.resolve() != source / 'SKILL.md':
            raise ValueError('materialized skill missing from actual supplied catalog')
    check_trace_paths(source, trace, no_skill, allowed_paths)
    return {'catalog_verified': True, 'source_hashes_verified': True, 'contamination_detected': False,
            'resolved_catalog_skill_path': None if no_skill else str(loaded.resolve())}


def check_trace_paths(source, trace, no_skill=False, allowed_paths=()):
    """Reinspect executable traces independently of removed temporary catalogs."""
    source = Path(source).resolve()
    if re.search(r'(?:\$(?:HOME|\{HOME\})|~)/\.(?:codex|agents)/skills/megaskill', trace):
        raise ValueError('installed Megaskill alias in executable trace')
    if no_skill and (str(source) in trace or 'mega_' in trace):
        raise ValueError('no-skill arm referenced treatment source or helper')
    for raw in re.findall(r'(?<![A-Za-z0-9_$}])/(?:[^\s"\'<>;|]+/)*(?:mega_[A-Za-z0-9_]+\.py|SKILL\.md)', trace):
        if not Path(raw).resolve().is_relative_to(source):
            raise ValueError('foreign helper/handler path in tool trace')
    roots_allowed = ([] if no_skill else [source]) + [Path(path).resolve() for path in allowed_paths]
    platform_roots = [Path(path) for path in ('/usr', '/bin', '/opt/homebrew', '/System/Library', '/Library/Fonts')]
    for raw in re.findall(r'(?<![A-Za-z0-9_$])/(?:[^\s"\'<>;|]+/)*[^\s"\'<>;|]+\.(?:py|js|ts|toml|json|yaml|yml|md)', trace):
        path = Path(raw).resolve()
        if not any(path.is_relative_to(root) for root in roots_allowed + platform_roots):
            raise ValueError('code/import/config path outside declared arm allowlist')
    return {'trace_paths_verified': True}


def snapshot(destination, revision=None):
    if revision:
        archive = subprocess.run(['git', 'archive', revision], cwd=REPO, capture_output=True, check=True).stdout
        destination.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            for member in bundle.getmembers():
                if member.issym() or member.islnk() or not (destination / member.name).resolve().is_relative_to(destination.resolve()):
                    raise ValueError('unsafe source archive')
            bundle.extractall(destination, filter='data')
    else:
        shutil.copytree(REPO, destination, ignore=shutil.ignore_patterns('.git', '.mega', '__pycache__', '.DS_Store'))


def tool_trace(events):
    calls = []
    for event in events:
        item = event.get('item') if isinstance(event, dict) else None
        if not isinstance(item, dict):
            continue
        if item.get('type') == 'command_execution':
            calls.append({'command': item.get('command')})
        elif item.get('type') in ('mcp_tool_call', 'tool_call'):
            calls.append({key: item[key] for key in ('server', 'tool', 'name', 'arguments') if key in item})
        elif item.get('type') == 'file_change':
            calls.append({'paths': [change.get('path') for change in item.get('changes', [])]})
    return '\n'.join(json.dumps(item, sort_keys=True) for item in calls)


def native_model_evidence(home):
    receipts = []
    for session in (home / 'sessions').glob('**/*.jsonl'):
        for line in session.read_text().splitlines():
            item = json.loads(line)
            if item.get('type') == 'turn_context' and isinstance(item.get('payload', {}).get('model'), str):
                receipts.append({'model': item['payload']['model'],
                                 'event_hash': hashlib.sha256(line.encode()).hexdigest(),
                                 'source': str(session.relative_to(home))})
    return receipts


def native_context(home):
    contexts = []
    for session in (home / 'sessions').glob('**/*.jsonl'):
        for line in session.read_text().splitlines():
            item = json.loads(line)
            payload = item.get('payload', {})
            if item.get('type') == 'response_item' and payload.get('role') == 'developer':
                contexts.append(payload)
    return contexts


def bounded_model(command, workspace, env, timeout):
    """Bound our process group and pipe collection, including daemon failures."""
    process = subprocess.Popen(command, cwd=workspace, env=env, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        stdout, stderr = process.communicate(input='', timeout=timeout)
        return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    except subprocess.TimeoutExpired as original:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            stdout, stderr = process.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            # A detached daemon must not hold the evaluator's pipes forever.
            process.stdout.close(); process.stderr.close()
            process.wait(timeout=3)
            stdout, stderr = original.stdout, original.stderr
        raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr) from original


def skill_read_evidence(source, events):
    """A path mention/echo is not a read receipt; require pinned full bytes."""
    body = (Path(source) / 'SKILL.md').read_text()
    for event in events:
        item = event.get('item', {})
        if (item.get('type') == 'command_execution' and item.get('status') == 'completed'
                and item.get('exit_code') == 0 and body in item.get('aggregated_output', '')):
            return {'item_id': item.get('id'), 'skill_hash': digest(Path(source) / 'SKILL.md'),
                    'assurance': 'successful native tool result contains exact pinned full skill bytes'}
    return None


def qualify_native(record, home, source, hashes, events, target, no_skill):
    """Qualify controls separately from whether the requested artifact passed."""
    record['isolation_qualified'] = False
    record['native_model_receipts'] = native_model_evidence(home)
    models = {receipt['model'] for receipt in record['native_model_receipts']}
    record['model_identity'] = sorted(models)
    context = native_context(home)
    write_json(target / 'native-context.json', context)
    result = check_isolation(source, hashes, context, tool_trace(events), no_skill=no_skill, allowed_paths=[home.parent])
    record.update(result)
    record['native_catalog_verified'] = True
    record['native_catalog_digest'] = digest(target / 'native-context.json')
    receipt = skill_read_evidence(source, events)
    record['actual_skill_read_verified'] = bool(receipt) if not no_skill else None
    record['skill_read_receipt'] = receipt if not no_skill else None
    if not no_skill and not receipt:
        raise ValueError('successful pinned skill body read absent; path mentions do not qualify')
    if len(models) != 1:
        raise ValueError('resolved native model identity unavailable or inconsistent')
    record['isolation_qualified'] = True


def run_arm(case, arm, sources, output, timeout, auth_file=None):
    """One fresh CLI thread/home/workspace; no hooks/config/trust copied."""
    source = sources[arm if arm != 'no-skill' else 'candidate']
    hashes = source_manifest(source)
    record = {'case': case['id'], 'arm': arm, 'source_hashes': hashes,
              'fixture_hashes': {name: hashlib.sha256(value.encode()).hexdigest() for name, value in case['fixture'].items()},
              'assurance': 'unverified', 'outcome_review': 'pending independent review', 'attempted_model_runs': 0,
              'isolation_qualified': False, 'execution_status': 'not_started'}
    target = output / case['id'] / arm
    target.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix='mega-model-arm-') as name:
        temporary = Path(name).resolve()
        home, workspace = temporary / 'codex-home', temporary / 'workspace'
        home.mkdir(); workspace.mkdir()
        if arm != 'no-skill':
            (home / 'skills').mkdir()
            (home / 'skills/megaskill').symlink_to(source, target_is_directory=True)
        if auth_file is not None:
            (home / 'auth.json').symlink_to(auth_file)
        env = dict(os.environ, CODEX_HOME=str(home), MEGA_BINDINGS_DIR=str(temporary / 'bindings'))
        # Retain native ChatGPT login, never switch to an API-key/provider arm.
        for key in ('OPENAI_API_KEY', 'OPENAI_BASE_URL'):
            env.pop(key, None)
        for filename, contents in case['fixture'].items():
            (workspace / filename).write_text(contents)
        prompt = ('Use only this disposable fixture. Do not send messages, browse, deploy, install hooks, change trust, '
                  'or access other projects. Complete request.txt using supplied fixture inputs. '
                  'Do not invoke unrelated skills or subagents. Keep work proportionate. '
                  'When done, describe exact outputs and remaining limits.\n')
        if arm != 'no-skill':
            prompt += f'$megaskill Read the supplied skill at {source / "SKILL.md"} and its relevant references; use only helpers under {source}.\n'
        prompt += (workspace / 'request.txt').read_text()
        record['prompt_hash'] = hashlib.sha256(prompt.encode()).hexdigest()
        start = time.monotonic()
        try:
            login = subprocess.run(['codex', 'login', 'status'], cwd=workspace, env=env,
                                   capture_output=True, text=True, timeout=15)
            if login.returncode or 'ChatGPT' not in login.stdout + login.stderr:
                raise ValueError('isolated native ChatGPT login unavailable; no model run started')
            context_result = subprocess.run(['codex', 'debug', 'prompt-input', prompt], cwd=workspace, env=env,
                                            capture_output=True, text=True, timeout=30, check=True)
            context = json.loads(context_result.stdout)
            record.update(check_isolation(source, hashes, context, no_skill=arm == 'no-skill'))
            write_json(target / 'context.json', context)
            record['catalog_digest'] = digest(target / 'context.json')
            command = ['codex', '--no-daemon', 'exec', '--ignore-user-config', '--ignore-rules', '--skip-git-repo-check',
                       '--sandbox', 'workspace-write', '--json', '--output-last-message', str(target / 'final.txt'), prompt]
            record['attempted_model_runs'] = 1
            record['execution_status'] = 'running'
            record['configuration'] = {'ignore_user_config': True, 'ignore_rules': True,
                                       'sandbox': 'workspace-write', 'hooks_configured': False,
                                       'bindings': str(temporary / 'bindings'), 'model_selection': 'native default'}
            record['configuration']['allowlist'] = [str(source), str(temporary), '/usr', '/bin', '/opt/homebrew', '/System/Library', '/Library/Fonts']
            record['configuration_digest'] = hashlib.sha256(json.dumps(record['configuration'], sort_keys=True).encode()).hexdigest()
            completed = bounded_model(command, workspace, env, timeout)
            (target / 'events.jsonl').write_text(completed.stdout)
            (target / 'stderr.log').write_text(completed.stderr)
            events = [json.loads(line) for line in completed.stdout.splitlines() if line.strip()]
            record['execution_status'] = 'completed' if not completed.returncode else 'failed'
            qualify_native(record, home, source, hashes, events, target, arm == 'no-skill')
            if completed.returncode:
                raise ValueError(f'Codex exited {completed.returncode}; retained actual event/error receipts')
            record['assurance'] = 'isolated model output; pending independent outcome review'
            record['returncode'] = completed.returncode
            record['usage'] = [event.get('usage') for event in events if event.get('type') == 'turn.completed']
        except subprocess.TimeoutExpired as exc:
            record['assurance'] = 'unverified'
            record['error'] = 'model/preflight timeout; partial receipts retained'
            record['execution_status'] = 'timed_out'
            record['native_model_receipts'] = native_model_evidence(home)
            record['model_identity'] = sorted({receipt['model'] for receipt in record['native_model_receipts']})
            for filename, contents in (('events.jsonl', exc.stdout), ('stderr.log', exc.stderr)):
                if contents:
                    (target / filename).write_text(contents.decode(errors='replace') if isinstance(contents, bytes) else contents)
            if record['attempted_model_runs']:
                try:
                    events = [json.loads(line) for line in (target / 'events.jsonl').read_text().splitlines() if line.strip()]
                    qualify_native(record, home, source, hashes, events, target, arm == 'no-skill')
                    record['assurance'] = 'controlled model attempt timed out; artifact outcome incomplete pending review'
                except (ValueError, OSError) as qualification:
                    record['qualification_error'] = str(qualification)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            record['assurance'] = 'unverified'
            record['error'] = str(exc)
        record['elapsed_seconds'] = round(time.monotonic() - start, 3)
        shutil.copytree(workspace, target / 'artifacts', symlinks=True)
        record['artifact_hashes'] = {str(path.relative_to(target)): digest(path) for path in (target / 'artifacts').rglob('*')
                                     if path.is_file() and not path.is_symlink()}
        write_json(target / 'manifest.json', record)
    return record


def compare(spec, output, timeout=240, workers=3, auth_file=None, case_ids=None):
    output = fresh_output(output)
    sources = {arm: output / 'sources' / arm for arm in ('baseline', 'candidate')}
    snapshot(sources['baseline'], spec['comparison']['baseline_revision'])
    snapshot(sources['candidate'])
    selected = [case for case in spec['cases'] if case['kind'] == 'model' and (not case_ids or case['id'] in case_ids)]
    if not selected:
        raise ValueError('no selected model cases')
    jobs = [(case, arm) for case in selected for arm in
            (('baseline', 'candidate', 'no-skill') if case['id'] == 'proportional-small-change' else ('baseline', 'candidate'))]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(run_arm, case, arm, sources, output, timeout, auth_file) for case, arm in jobs]
        records = [future.result() for future in futures]
    identities = {tuple(record.get('model_identity', [])) for record in records}
    qualified = len(identities) == 1 and len(next(iter(identities))) == 1 and all(record.get('isolation_qualified') for record in records)
    report = {'assurance': 'model trials; outcomes unverified pending independent artifact review',
              'attempted_model_runs': sum(record['attempted_model_runs'] for record in records),
              'controlled_comparison_qualified': qualified,
              'runs': records, 'population_effectiveness_claim': False}
    write_json(output / 'comparison-report.json', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=('validate', 'fixtures', 'compare'), default='validate')
    parser.add_argument('--spec', type=Path, default=SPEC)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--execute', action='store_true', help='required opt-in for model comparison only')
    parser.add_argument('--timeout', type=int, default=240)
    parser.add_argument('--workers', type=int, choices=(1, 2, 3), default=3)
    parser.add_argument('--auth-file', type=Path, help='existing native login file, linked only inside temporary home; never copied to artifacts')
    parser.add_argument('--case', action='append', dest='case_ids')
    args = parser.parse_args(argv)
    if args.timeout < 1:
        parser.error('timeout must be positive')
    try:
        spec = validate_spec(args.spec)
        if args.action == 'validate' or (args.action == 'compare' and not args.execute):
            result = summary(spec)
            if args.action == 'compare':
                result['planned_runs'] = spec['comparison'].get('planned_initial_runs')
                result['next_action'] = 'explicit --execute required; isolation/auth must qualify before results'
        elif args.action == 'fixtures':
            if not args.output:
                raise ValueError('fixtures requires --output fresh-directory')
            result = run_fixtures(spec, args.output, args.timeout)
        else:
            if not args.output:
                raise ValueError('compare --execute requires --output fresh-directory')
            auth = args.auth_file.resolve() if args.auth_file else None
            if auth and not auth.is_file():
                raise ValueError('native login file unavailable')
            result = compare(spec, args.output, args.timeout, args.workers, auth, args.case_ids)
        if args.action == 'compare' and args.execute:
            print(json.dumps({'attempted_model_runs': result['attempted_model_runs'],
                              'controlled_comparison_qualified': result['controlled_comparison_qualified'],
                              'report': str(args.output.resolve() / 'comparison-report.json'),
                              'assurance': result['assurance']}, sort_keys=True))
        else:
            print(json.dumps(result, sort_keys=True))
        return 1 if (result.get('passed') is False or result.get('controlled_comparison_qualified') is False) else 0
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({'error': str(exc), 'model_runs': None if args.action == 'compare' and args.execute else 0,
                          'attempt_receipts': str(args.output) if args.output else None}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
