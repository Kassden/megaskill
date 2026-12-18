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

For `native_continuation: "hook"`, unfinished authorized outcomes receive bounded retries. Only new accepted outcome milestones supplied by the authoritative evaluator renew active supervision budgets; proof/artifact novelty, closed children and reduced diagnostic list sizes are not accepted progress. The third unchanged attempt requests diagnosis, then another unchanged Stop yields an explicit unfinished notice. `goal` and `manual` modes avoid duplicate hook retries. Timestamped Stop diagnostics record completion, blockers, invalidity, pauses and continuation, without converting any verdict into a tool denial.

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

## Active supervision, managed runs and retention

The task contract stays schema 2; versioned task sidecars hold bounded supervision and artifact ownership. Ordinary audits and small reversible edits still avoid unnecessary enrollment. For enrolled substantial work, active Pre/Post tool and child observations operate in `hook`, `manual` and `goal` modes without waiting for Stop. They keep bounded per-actor repetition state and accepted-progress deadlines rather than appending a complete tool-history copy. Hook alerts are advisory `hookSpecificOutput.additionalContext`; they cannot universally terminate native tools or change a native Goal. Actual process deadlines are enforced only for jobs launched through the managed runner.

All examples use the same task root and actual binding. Run `--help` for required arguments on the installed revision:

```sh
python3 scripts/mega_task.py --root WORKSPACE/.mega supervision --id TASK --action configure --policy POLICY.json
python3 scripts/mega_task.py --root WORKSPACE/.mega supervision --id TASK --action status
python3 scripts/mega_task.py --root WORKSPACE/.mega supervision --id TASK --action resume --authority "EXPLICIT USER RESUME"
```

Default policy is `{"idle_seconds":900,"repeat_limit":3,"budget_seconds":null,"max_actors":64}`. Limits diagnose absent meaningful progress; they are not a universal stop time for valid long computations. New accepted current obligation IDs renew the budget once each. Repeating acceptance of an old ID, editing report timestamps, generating new paths, or closing/spawning children does not renew it. Exhaustion is durable across tool calls and reconfiguration. An explicit real user resume clears the latch; synthetic continuation and arbitrary output do not. Preserve the controlling user pause and native permission settings.

Assignments need a bounded stage, a canonical reusable output and observable completion. Declare a resource envelope, measure a representative pilot, admit the intended units, then explicitly begin/end execution:

```sh
python3 scripts/mega_task.py --root WORKSPACE/.mega stage --id TASK --action declare --stage extraction --file ENVELOPE.json
python3 scripts/mega_task.py --root WORKSPACE/.mega stage --id TASK --action pilot --stage extraction --file MEASURED_PILOT.json
python3 scripts/mega_task.py --root WORKSPACE/.mega stage --id TASK --action admit --stage extraction --units 20
python3 scripts/mega_task.py --root WORKSPACE/.mega stage --id TASK --action start --stage extraction
python3 scripts/mega_task.py --root WORKSPACE/.mega stage --id TASK --action finish --stage extraction
```

Envelope keys: `expected_seconds`, `storage_bytes`, `ram_bytes`, `units`. Pilot measurement keys: `seconds`, `storage_bytes`, `ram_bytes`, `units`; retain its actual measurement source and current hash. Admission projects measured runtime/storage and peak RAM against the declared envelope and rejects bulk work without a current pilot. Choose units appropriate to the workload; do not replace measurement with a fixed panel or file count. Admission alone does not extend idle time. Only an explicitly active stage extends its deadline, anchored to its start; historical/finished stages cannot excuse later unrelated stagnation. A stage reaching its absolute expected deadline requires diagnosis even if another accepted milestone appeared. Identical poll heartbeats within an admitted, explicitly active stage do not trigger the semantic-repeat latch before its absolute deadline; this bounded allowance neither renews accepted progress nor overrides the overall budget. Stage finish is not outcome proof.

```sh
python3 scripts/mega_task.py --root WORKSPACE/.mega run --id TASK --session SID --plan-hash HASH \
  --stage extraction --units 20 --retention disposable --foreground --timeout 600 -- tool --output '{scratch}/result.json'
```

`run` requires the exact live task/session/plan identity and uses an owned scratch directory, also exposed as `MEGA_RUN_DIR`. By default, unknown argv retains an active producer lease and scratch even after its group stops: group disappearance cannot prove that detached/external writers are finished. Use `--foreground` only when the producer contract declares all writers belong to the launched group and there are no detached/external writers. This explicit contract permits automatic disposable-output reclamation after group cleanup; it does not supply OS containment or make an arbitrary command safe to classify as foreground. Use `--retention canonical` for results that must survive temporary cleanup. Build one canonical verified result and let checks consume it rather than duplicating large working trees. The managed runner drains stdout/stderr incrementally into a bounded tail and full-stream hash; it creates no unbounded capture file. `prove` also has a finite default timeout of 600 seconds. Choose an explicit justified deadline for a valid longer computation. Managed stage runs also check bounded task-managed storage during execution and at final readback. A resource violation or unavailable resource measurement triggers owned-group cleanup and a distinct failed result, even if the parent later exits zero.

The runner starts a unique owned process group, includes descendants holding pipes after parent exit in its deadline, terminates/escalates the owned group, reaps the direct child and reports cleanup verification. Timeout or unverified cleanup cannot become successful proof merely because the parent return code is zero. SIGINT/SIGTERM preserve a bounded capsule and propagate interruption; they must not be swallowed as a reason to restart. Arbitrarily detached/untracked sessions cannot be universally contained on macOS/POSIX: report that limitation; do not scan other processes' environments or kill unrelated programs.

Generated output is registered with owner task/job, purpose, managed root, retention and consumers. Routine cleanup of registered disposable output is automatic after completed attempts/stages, on active-turn maintenance and before handoff; the user's accepted housekeeping instruction authorizes it without repeated confirmation. The registry, not a filename pattern or broad project scan, selects candidates:

```sh
python3 scripts/mega_task.py --root WORKSPACE/.mega artifacts --id TASK --action status
python3 scripts/mega_task.py --root WORKSPACE/.mega artifacts --id TASK --action sweep
# Explicit bounded larger sweep when justified:
python3 scripts/mega_task.py --root WORKSPACE/.mega artifacts --id TASK --action sweep --max-files 1000 --max-bytes 67108864 --max-seconds 2
python3 scripts/mega_task.py --root WORKSPACE/.mega artifacts --id TASK --action managed-root --path NEW_MANAGED_DIRECTORY
python3 scripts/mega_task.py --root WORKSPACE/.mega artifacts --id TASK --action recover --job JOB --reason "RECORDED RECOVERY EVIDENCE"
```

Sweeps use safe bounded defaults; explicit `--max-files`, `--max-bytes` and `--max-seconds` control larger maintenance work. Managed run boundaries may use a larger bounded sweep within the registered snapshot limit (up to 10,000 entries) and declared stage envelope; stage finish also sweeps eligible output. These are maintenance budgets, not authority to remove protected files. Routine logs rotate within bounded retention; proof-pinned logs remain protected and rotation failure is visible.

A custom managed root must be positively created/enrolled for this task; directory names such as `.mega`, `build`, `test-results` and `logs` confer no deletion authority. Legacy/unclassified output stays outside automatic deletion. Protect active jobs and all consumers, foreign ownership, user inputs, maintained source/tests/fixtures, current final/canonical output, databases/dependencies, backups/rollback and necessary acceptance/failure evidence. No extension or age-only sweep is authorized. Changed inode/ownership, symlink escape and concurrent consumers prevent unsafe reclamation; stale jobs require an explicit recorded recovery decision.

Keep compact bounded failure capsules containing command, source/input identity, error context and result. Once sufficient evidence is retained, obsolete failed intermediates may be swept; unresolved diagnosis need not retain every bulk duplicate. Current proof/acceptance references remain protected. Establish durable replacement evidence and explicitly update/invalidate the referencing proof before deleting any referenced output. A cleanup failure or budget-limited partial sweep remains visible. Receipts report actual logical bytes deleted and observed free-space changes separately; APFS shared blocks can make them differ. Never claim an estimate as measured storage reclaimed.

Reused threads require an explicit task handoff, separate from child-result ownership transfer:

```sh
python3 scripts/mega_task.py --root NEW_WORKSPACE/.mega handoff --id NEW_TASK --session SID \
  --expected-task OLD_TASK --expected-root /absolute/old/workspace/.mega --replace-authority "USER REQUEST"
```

Expected old identity protects against racing/stale replacement. Preserve the original task history and qualify the next genuine tool receipt against the new session/task/root/plan/handler/binding directory. Task-local `MEGA_BINDINGS_DIR` overrides alone do not prove native hook coverage; a mismatch must be diagnosed rather than silently monitoring the old task.
