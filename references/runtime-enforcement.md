# Explicit outcomes and qualified native observation

Megaskill's agent instructions orchestrate work. Python helpers store and check contracts, proof and observations. A skill invocation does not itself call native Goal tools, launch a reviewer, install hooks or certify enforcement. Keep native permissions, trust settings and user-disabled hooks intact; this adapter never denies tools.

## Task contract and actual outcomes

Use this workflow for substantial/high-risk execution. Audit/plan-only requests remain analysis. A small reversible change needs a direct relevant check and readback, not a mandatory task ledger.

Run helpers from the actual workspace, using an absolute script path if the skill lives elsewhere. All commands below share `--root /absolute/workspace/.mega`. Use the real session ID supplied by the host or `CODEX_THREAD_ID`; an arm-local environment override is not proof the native host inherited it.

```sh
python3 /path/to/megaskill/scripts/mega_task.py --root /absolute/workspace/.mega register \
  --schema-version 2 --id TASK --plan /absolute/workspace/PLAN.md \
  --goal "FULL REQUESTED OUTCOME" --session ACTUAL_SESSION \
  --context CONTEXT.json --runtime-policy RUNTIME.json --acceptance ACCEPTANCE.json
```

`CONTEXT.json` has exactly these keys:

```json
{
  "request": "Original user request, including accepted steering",
  "deliverables": ["Complete user-visible result"],
  "requirements": [{"id": "R1", "description": "Requested behavior", "obligations": ["1.1"]}],
  "constraints": ["Preserve accepted decisions and defaults"],
  "exclusions": [],
  "required_review_coverage": ["full-goal-completeness", "relevant-quality"]
}
```

Requirements cover every exact obligation ID. Preserve accepted scope changes explicitly. The context records the request; acceptance pins actual assertions against the requested result. A deployed subset, a copied template or successful test command cannot replace the original goal. Missing engineering/site inputs become named required inputs; absent algorithms remain unfinished implementation.

`RUNTIME.json` has exactly:

```json
{"native_closure":"unavailable","close_tool_available":false,"native_continuation":"manual"}
```

`native_closure` is `required` or `unavailable`; unavailable requires `close_tool_available: false`. `native_continuation` is exactly one of `hook`, `goal` or `manual`. Select actual capability and continuation ownership, not a desired assurance label. The registry remains version 1 with assigned/completed/closed states. Schema 1 tasks retain their strict legacy closure policy and explicit assurance limits.

`ACCEPTANCE.json` maps every obligation to nonempty `text`, `json` or `review` assertions with absolute paths and descriptions of actual outcomes. JSON/review reports include source inputs; proofs cover the report and every input. Qualitative work requires relevant independent review. API fixtures may omit acceptance for diagnosis, but omission cannot certify execution. Public execute registration requires acceptance.

```sh
python3 /path/to/megaskill/scripts/mega_task.py --root /absolute/workspace/.mega prove --id TASK \
  --obligation 1.1 --kind test --artifact /absolute/workspace/result.txt -- python3 check_result.py
python3 /path/to/megaskill/scripts/mega_task.py --root /absolute/workspace/.mega prove --id TASK \
  --obligation 1.1 --kind readback --artifact /absolute/workspace/result.txt -- python3 readback_result.py
python3 /path/to/megaskill/scripts/mega_task.py --root /absolute/workspace/.mega done --id TASK \
  --obligation 1.1 --proof TEST_EVENT_ID --proof READBACK_EVENT_ID
python3 /path/to/megaskill/scripts/mega_task.py --root /absolute/workspace/.mega evaluate --id TASK
python3 /path/to/megaskill/scripts/mega_state.py final-gate --plan /absolute/workspace/PLAN.md \
  --whole-plan --task TASK --root /absolute/workspace/.mega --verdict done
```

Failed proof records include a bounded output excerpt with common credential patterns redacted. Keep credentials out of verification commands and artifacts; a redactor cannot recognize arbitrary secret strings. Artifact/source changes and failed/edit/reopen events invalidate old proof.

## Native Goals and independent review

Discover the current host's actual tools and schemas. Codex may expose `goals.get_goal`, `goals.create_goal`, `goals.update_goal` (metadata names `goals__...`) and `collaboration.spawn_agent`; do not invent a Python API or assume slash commands execute from a script.

Create/reuse a persistent native Goal only on an explicit request or applicable standing instruction. Read the current Goal first. Reuse a matching active objective; preserve a different unfinished Goal and follow native pause/budget controls. No token budget is set without an explicit request. An ordinary audit, plan or skill mention does not activate a persistent Goal.

Read back the actual tool result, save its unmodified JSON wrapper containing `goal.threadId`, `goal.objective` and `goal.status`, and pin that snapshot. Register with `--native-goal NATIVE_GOAL.json` and `native_continuation: "goal"`. The association file contains exactly:

```json
{
  "schema_version": 1,
  "thread_id": "ACTUAL_NATIVE_THREAD",
  "objective": "EXACT FULL TASK GOAL",
  "status": "active",
  "source": {"path": "/absolute/path/native-goal-readback.json", "sha256": "64 lowercase hex characters"}
}
```

The snapshot must match this task's actual session and full objective. It is source-pinned readback, not authenticated live proof. If the native result exposes no goal ID, do not invent one. With native continuation, hooks report unfinished work without a competing synthetic retry. Refresh readback before final disposition; call the actual update tool with complete only after full-goal proof. Pause only at the user's explicit request and respect native blocker/budget rules.

Native Goal activation and independent reviewer dispatch are separate calls. For substantial execution, the parent launches a real reviewer with the original request, constraints/defaults, requirement matrix, changes and relevant quality criteria. Read [subagent dispatch](subagent-dispatch.md). Collect findings, fix required gaps and obtain current-source review; executor self-review under a different session identity is excluded.

Schema 2 review assertions require an observed native final result. Both the report and native final JSON require `schema_version: 1`; unknown review versions fail closed. The reviewer's final structured result includes the exact `task_id`. The report retains `reviewer_session_id`, passing `verdict`, substantive `rationale`, required `coverage`, the SHA-256 of `outcome_context.request` as `request_sha256`, all requirement IDs as `requirements`, and current source hashes as `inputs`. Its `source` locates an actual Codex final assistant JSON result under the configured session-log root with `kind: "codex_session"`, absolute `path`, pinned `sha256`, snapshot `bytes` and exact `line`. The native trace establishes reviewer identity and parent lineage; the report must match the native result and exact task. An executor-written PASS file cannot supply this provenance. Legacy caller-attested reviews remain labeled `caller-attested`; policy diagnostics distinguish them from `observed-session-source-required`.

## Binding and observation qualification

After registration/binding, inspect the next genuine native tool-event receipt. It must match actual session/task, canonical task root, plan hash, binding directory and current handler revision. `mega_task.py runtime --id TASK` exposes `binding_qualified` on that genuine tool event, allowing early diagnosis without a future Stop or another user prompt. Full prompt/tool/Stop coverage remains a separate observation and is reported only when all events actually occur.

A per-command `MEGA_BINDINGS_DIR` override can create a task invisible to native hooks. Diagnose mismatches without changing trust or claiming enforcement. Ordinary actual-outcome verification may continue without hook receipts; add `final-gate --require-native-runtime` only when explicitly required. An explicit native-runtime requirement remains unmet until actual events are observed. Fixture canaries prove protocol behavior, not production/native host coverage:

```sh
python3 scripts/mega_hook_canary.py --workspace /fresh/empty/fixture-directory
```

The retired `--execute` flag is unsupported. Do not copy synthetic receipt files into native bindings or reconstruct missing historical events.

## Scheduling without permission locks

Direct audit/review/pause/stop/cancel requests, status checkpoints and interruption suppress automatic retries. Greetings and multiline requests are recognized; quoted examples and child prompts do not pause the parent. Synthetic continuations inherit state and cannot resume a real user pause. Direct continue/execute/resume clears only Megaskill's stale scheduling hints and resets its retry budget; native permissions remain controlling.

For `native_continuation: "hook"`, unfinished authorized outcomes receive bounded retries. Fresh successful current proof, closed children or reduced unmet obligations count as progress; new UUIDs for identical proof do not. The third unchanged attempt requests diagnosis, then another unchanged Stop yields an explicit unfinished notice. `goal` and `manual` modes avoid duplicate hook retries. Timestamped Stop diagnostics record completion, blockers, invalidity, pauses and continuation, without converting any verdict into a tool denial.

## Revision, migration and rollback

`reconcile --id TASK --reason "WHY" --authority "USER REQUEST"` validates the complete revised contract before writing. Wording-only plan edits preserve existing proof kinds, dependencies and acceptance, while stale plan proof loses validity. Changed IDs require explicit `--obligations FILE --acceptance FILE`; replacements and cycles are checked before mutation. `--dry-run` previews semantic changes. `acceptance --file FILE --authority ... --reason ...` explicitly replaces acceptance and invalidates old completion.

Migrate one legacy task explicitly, never in bulk:

```sh
python3 scripts/mega_task.py --root WORKSPACE/.mega migrate --id TASK \
  --context CONTEXT.json --runtime-policy RUNTIME.json --authority "USER REQUEST" --reason "WHY"
# Inspect changes and revision_sha256, then repeat with:
# --apply --expected-revision REVISION_SHA256
```

`migrate --goal "FULL OBJECTIVE" --native-goal FILE` can explicitly align the exact native objective under the same authority/reason. Rebind afterward to refresh session goal metadata. Migration preserves the original contract snapshot and event history, validates before writes, rejects stale previews and invalidates changed-policy proof. Unknown schemas fail certification. Old readers must reject schema 2; rollback preserves those records as unsupported rather than stripping or downgrading their meaning.

## Explicit ownership handoff

A completed unclosed foreign child can be collected through an explicit logical ownership handoff, rather than silent adoption:

```sh
python3 scripts/mega_agents.py handoff --root WORKSPACE/.mega --task-id TASK \
  --agent-id ACTUAL_CHILD --from-parent-session-id OLD_OWNER \
  --to-parent-session-id NEW_OWNER --authority "EXPLICIT AUTHORITY" --reason "COLLECTED RESULT AND RECOVERY"
```

Only an exact same-task completed record can move. Assigned/closed children, recursive ownership, absent authority and target-quota overflow fail before mutation. The history preserves authority, reason and native parent. Handoff changes registry responsibility, never the native thread's parent, closure or available host slots. A genuine resumed child becomes active/blocking again. Native closure, when exposed, still needs its actual result. An unavailable-close policy permits collected completed records with a visible unverified-closure limitation.
