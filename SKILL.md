---
name: megaskill
description: Use for proportionate planning and end-to-end execution that preserves the user's full goal, prevents regressions, obtains independent review for substantial work, and verifies the actual result. Applies to explicit Megaskill requests, detailed agent plans, multi-step implementation, and work that must continue through shipping and readback.
---

# Megaskill

Preserve the user's full requested outcome, execute authorized work, and verify the result before calling it done. A phase, deployment, passing test or reviewer checkpoint cannot replace that outcome.

## Choose the workflow

- **Audit or plan:** inspect evidence and deliver the requested findings or plan. Do not register an execute task, create a persistent Goal or implement a fix merely because the user named Megaskill. A later execution request authorizes the next stage.
- **Small reversible change:** state the goal and affected surface briefly, make the change, and run a relevant direct check/readback. Avoid unrelated dashboards, mandatory agent rosters, research paperwork and task registration. Use a reviewer when the change's risk warrants one.
- **Substantial or high-risk execution:** use the contract below. Read [runtime enforcement](references/runtime-enforcement.md) and [execution contract](references/execution-contract.md). Retain domain-specific rigor: engineering assumptions, document formatting, numerical accuracy and visual quality need checks appropriate to the requested artifact.

Choose by actual scope and damage radius. A small edit to auth or a shared runtime can still require the full workflow.

## Substantial execution

1. Capture the original request, requested deliverables, constraints, accepted decisions/defaults, explicit exclusions and requirement-to-obligation mapping. Preserve these across steering and compaction; record authorized scope changes explicitly. Pin actual-outcome assertions for every obligation. Missing site/manufacturer information becomes a clearly named required input for affected checks; absent requested algorithms remain unfinished implementation obligations.
2. Write or validate the canonical plan with `mega_plan_check.py`. Name edit surfaces, dependencies, proof, damage radius, branch strategy and atomic units. Use a dedicated work branch for large/systemic risk. Research standards and supported APIs where the design needs it. For incidents, collect a root-cause baseline before remediation. Read [decision records](references/decision-records.md) for consequential choices; use existing mechanisms and record accepted decisions rather than reopening them repeatedly.
3. Register a **schema 2** task in the actual workspace with `mega_task.py register --schema-version 2 --id TASK --plan PLAN.md --goal "FULL OUTCOME" --session ACTUAL_SESSION --context CONTEXT.json --runtime-policy RUNTIME.json --acceptance ACCEPTANCE.json`. Context captures the original request; the runtime policy records actual closure capability and one continuation owner. Use absolute helper paths when the skill checkout and workspace differ. Registration alone proves neither hook coverage nor a native Goal.
4. Execute the next independently valid obligation. Continue obvious authorized steps, including setup, fixes, shipping and live/readback checks within scope. A partial blocker blocks affected obligations; continue independent work. If the agent discovers it omitted authorized work, complete it without asking for the same authorization again.
5. Prove each exact obligation using separate `mega_task.py prove --kind test` and `--kind readback` calls, relevant `--artifact` files and the verification command after `--`. Mark `done` with the returned event IDs. Check the user-visible result, preserved constraints and accepted defaults. Use browser/render checks when relevant; numerical correctness alone cannot certify presentation quality.
6. Launch a real independent reviewer for substantial execution. Read [subagent dispatch](references/subagent-dispatch.md); send the original request, scope changes, coverage matrix, source paths and concrete questions. Collect the actual findings, fix required gaps and obtain current-source review. A role label, caller-written PASS JSON or executor using a new session identity does not establish independence. Do not recursively delegate or overlap edit ownership by default.
7. Collect child results and inspect `mega_agents.py cleanup`. Use an actual native close tool only if exposed and retain its actual result. If unavailable, declare that capability in schema 2; retain completed records and report native closure unverified. Never invent receipts, close another owner's child or treat interruption as closure. Stop, cleanup and final-gate share the same ownership policy.
8. For multi-phase execution, run `mega_state.py final-gate --plan PLAN.md --whole-plan --task TASK --root .mega --verdict done` before handoff. Current proof and actual-outcome acceptance are required for certification. If incomplete, continue executable work. Report a precise external blocker only when one really prevents completion. State what was merged, deployed, installed and actually read back separately.

## Native Codex Goal and reviewer calls

Calling this skill is an instruction to the agent; Python helpers cannot invoke model-native tools by naming them. Discover the tools actually exposed by the current host. Codex may expose `goals.get_goal`, `goals.create_goal`, `goals.update_goal` (tool metadata may use `goals__...`) and `collaboration.spawn_agent`; use the actual supported schema.

When the user explicitly requests a persistent native Goal, or applicable standing instructions explicitly request one, read the current Goal, create the full objective if none exists, or reuse a matching active Goal. Preserve a different unfinished Goal and respect native pause/budget controls. Do not infer Goal activation from an ordinary task, question, audit, plan or skill mention. Set no token budget unless explicitly requested.

Read back the actual Goal result. Associate its actual thread reference, exact full objective and source-pinned snapshot using `--native-goal FILE`; do not invent a goal ID. Use `native_continuation: "goal"` while Codex owns continuation so hooks cannot launch competing retries. Native Goal creation and reviewer dispatch are separate real calls. Refresh the Goal readback before final disposition and mark it complete only after full-goal proof succeeds. A source-pinned snapshot is a readback record, not authenticated live enforcement.

## Hooks, user control and revisions

Hooks observe tasks and supply optional bounded completion retries. They never deny tools, assign role permission ceilings or rewrite native trust. Direct audit/review/stop requests and interruptions pause retries; quoted examples and synthetic continuations cannot resume a user pause. Direct continue/execute/resume clears only Megaskill's own stale scheduling hints. Stop retries remain bounded; active supervision additionally diagnoses stalled tool/child work and retains exhaustion until explicit resume. Continue through a diagnosed recovery approach rather than repeating the exhausted attempt.

After binding, inspect the next genuine native tool-event receipt for the same session, task, canonical root, plan hash, binding directory and handler revision. `mega_task.py runtime --id TASK` reports `binding_qualified` without demanding a future Stop or extra user prompt. Full prompt/tool/Stop coverage is a separate observation; require it only when requested. A fixture canary proves protocol behavior, not native host coverage. Preserve user-disabled hooks and trust settings.

`reconcile` preserves unchanged dependency/proof/acceptance policy, validates explicit replacements and invalidates stale proof. Structural obligation changes require explicit obligation and acceptance files. Migrate legacy tasks explicitly: preview `migrate` with context/runtime files, inspect its semantic diff, then `--apply --expected-revision HASH`. Preserve the original history; do not bulk-migrate live records or downgrade unsupported versions.

## Active execution and temporary artifacts

For substantial managed work, enroll `mega_task.py supervision --id TASK --action configure`. Supervision observes active tool and child events without waiting for Stop, in hook/manual/Goal modes. Alerts use model-visible hook context and require diagnosis; they do not impose native tool permission denials or stop arbitrary detached work. Budgets renew only on new accepted outcome IDs supplied by the authoritative evaluator, not report timestamps, copied artifacts, successful command exits or child churn. Exhaustion stays latched until explicit user resume; configuration or fresh output cannot silently clear it.

Keep assignments bounded by a measurable stage and reusable deliverable. Before bulk execution, declare expected seconds, storage bytes, peak RAM and work units, record a representative measured pilot, then admit only work fitting that envelope. This is a measured workload policy, not an arbitrary panel/file cap. Explicitly start/finish each stage; only its active absolute deadline extends the normal idle diagnostic. Reuse canonical verified output instead of generating another whole tree for every check.

Use `mega_task.py run --id TASK --session SID --plan-hash HASH -- argv` for owned managed jobs, with `{scratch}` or `MEGA_RUN_DIR` for task-owned temporary output. Set a stage, units and retention class where relevant. Unknown argv keeps its active producer lease and scratch by default; add `--foreground` only under an explicit contract that every writer belongs to the launched group, with no detached/external writers. This enables eligible disposal after group cleanup; it is not OS containment. Managed `run` and `prove` bound process runtime and retained diagnostics; proof defaults to a finite 600-second timeout. Timeout, managed-resource violation, unavailable resource measurement or incomplete cleanup is failed verification even if the direct parent exited zero. The runner controls its launched process group; escaped detached sessions remain explicitly unverified. User interruption cleans the owned group and propagates instead of restarting the attempt.

Register generated temporary output when produced. Automatically sweep positively identified task-owned disposable output after job/stage completion, during long active work and before handoff. This authorized housekeeping needs no repeated confirmation. Preserve source, maintained tests/fixtures, inputs, canonical deliverables, current proof, unresolved failure evidence, rollback, databases, dependencies and active/foreign consumers. Names, extensions, age and `.mega` membership do not establish deletion authority. Keep bounded failure capsules rather than every full failed copy, and resolve proof references explicitly before deletion. Use bounded sweeps and routine log rotation; proof-pinned logs remain protected. Stage finish and managed run boundaries sweep within their bounded maintenance budgets. Diagnose partial cleanup and report measured logical bytes deleted separately from observed free-space changes.

When reusing a thread for a different task, explicitly hand off with the expected old task/root and actual session; qualify the next real tool receipt against the new binding. An environment-local task binding invisible to native hooks cannot supply supervision coverage. See [operational commands](references/runtime-enforcement.md#active-supervision-managed-runs-and-retention) and [artifact lifecycle decision](docs/adr/active-execution-artifact-lifecycle.md).

## Helpers and references

- Plan skeleton/validation: `mega_plan_init.py`, `mega_plan_check.py`.
- Outcome task/proof: `mega_task.py register|prove|done|evaluate|runtime|reconcile|migrate`, plus `supervision`, `stage`, `run`, `artifacts` and explicit task `handoff`.
- State, evidence and generated dashboard for substantial multi-phase work: `mega_state.py`, `mega_evidence.py`, `mega_plan_dashboard.py`. A dashboard is a read view, never a parallel plan.
- Scope/atomicity before scoped commits: `mega_scope_check.py`, `mega_commit_check.py`.
- [Agent plan template](references/agent-plan-template.md) and [final handoff](references/final-handoff-template.md).
