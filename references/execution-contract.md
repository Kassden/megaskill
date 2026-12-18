# Megaskill Execution Contract

## Pre-Edit Declaration

Use this full declaration for substantial/high-risk execution; scale small reversible changes to a short goal, edit surface and relevant proof. Audit/plan-only requests remain analysis work.

Before mutating files, state:

```text
Megaskill Guardrail
- Goal:
- Acceptance criteria:
- Planned edit surface:
- Protected behaviors:
- Likely consumers:
- Damage radius:
- Branch strategy:
- Proof plan:
- Atomic units:
- Commit plan:
- SOTA/standards decision:
- Fulfillment proof:
```

## Ordered State And Plan Dashboard

For multi-phase work, Megaskill uses two ledgers plus one generated read view:

- `.mega/state.jsonl`: ordered execution state. This is the canonical timeline for plan, guardrail, subphase, edit, test, evidence, readback, Armageddon, commit, blocker, handoff, and archive events.
- `.mega/evidence.jsonl`: verification command evidence. Evidence records can optionally include `state_event_id` to link a command result to a state event.
- generated dashboard HTML: a browser-readable view over the Markdown plan, state ledger, and evidence ledger. The dashboard must not become a hand-edited parallel plan.

Rules:

- Use `scripts/mega_state.py record` to capture ordered progress when the task spans multiple phases, agents, commits, or verification surfaces.
- Use `scripts/mega_state.py validate` before final handoff for stateful multi-phase plans.
- Use `scripts/mega_state.py final-gate --plan PLAN.md --whole-plan --task TASK --root .mega --verdict done` before claiming completion on whole-plan requests.
- Use `scripts/mega_plan_dashboard.py PLAN.md --no-open` for deterministic generation and `--open` or interactive defaults when the user expects the dashboard to appear in the browser.
- In CI or noninteractive execution, suppress browser launch with `--no-open`.
- Dashboard success requires readback of the generated HTML and, for UI-facing dashboard changes, browser smoke or an explicit real blocker after tooling install/repair was attempted.

## Damage Radius

Use the highest applicable tier:

- Small: local implementation, few consumers, obvious failures.
- Moderate: shared helper, reused UI, API handler, query, parser, or config.
- Large: public contract, schema, deploy/runtime surface, broad refactor.
- Systemic: auth, startup, data migration, production deploy, high-fan-out path.

Scale proof to radius:

- Small: direct check.
- Moderate: direct check plus one adjacent flow.
- Large: contract-aware checks plus build/integration where available.
- Systemic: strongest available end-to-end or live verification plus rollback awareness.

## Branch Strategy For Regression Risk

When regression risk is high, isolate the work before editing.

Rules:

- Small or Moderate damage radius: the current branch can be acceptable when the user requested it, the repo convention supports direct commits, or the change is low blast radius. State the reason in `Branch strategy`.
- Large or Systemic damage radius: create or use a dedicated work branch before implementation. Name the branch in `Branch strategy`.
- Do not land Large/Systemic work directly on `main`, `master`, trunk, or a shared release branch unless the user explicitly instructs it or the repository policy requires it.
- If branching is blocked by a dirty worktree, detached HEAD, missing Git repo, denied permission, or conflicting user instruction, stop before edits and name the blocker.
- Before merging or pushing back to a protected/shared branch, rerun the declared proof plan and record the merge/push/readback evidence.

## SOTA, Standards, And Best-Practices Research

Before building or adding a capability, research the current state of the art and the relevant standards for that kind of work.

Required coverage:

- Current SOTA or prior art for the feature, workflow, interface, integration, or testing method.
- Official docs, standards, specs, protocol docs, platform guidance, or security/accessibility/performance rules that govern the work.
- Mature libraries, frameworks, APIs, or built-in platform mechanisms that should be preferred over hand-rolled logic for well-known domains.
- Best-practice constraints that will be integrated into the design and implementation.
- Rejected approaches and why they are not the right fit.
- The implementation decision that follows from the research.

Rules:

- Integrate selected standards and best practices into the implementation and tests; do not merely cite them.
- Prefer established general mechanisms, official APIs, mature libraries, and project-standard patterns over bespoke solutions.
- When network access is unavailable, use repo docs, installed package docs, and local source as the fallback, state the limitation, and refresh research when network access becomes available.
- For high-risk domains such as auth, payments, medical, legal, financial, deployment, data migration, browser automation, or platform integrations, prefer primary sources such as official docs, standards, specs, and maintained project docs.

## Dependency And Tooling Preflight

Missing verification tooling is an executable setup task, not a reason to skip relevant checks.

Before editing, identify the strongest verification surface implied by the work and confirm the local tooling needed for it. If the tool is absent, install or repair it in the project-local way unless a real blocker prevents that.

Examples:

- UI, browser, visual, responsive, canvas, or 3D work: install project-local Playwright or the repo's existing browser-test stack, install required browser binaries, then run browser smoke and screenshot/visual/pixel checks appropriate to the change.
- API, route, SDK, or contract work: install missing test dependencies if the repo declares them, then run unit or contract tests plus an endpoint/CLI smoke where runnable.
- CLI or script work: run help, invalid-input, fixture, and real-sample checks.
- Docs, PDF, images, or generated artifacts: render or open the artifact, inspect generated output, and verify source/readback evidence.
- Deployment work: verify build status, deployment status, and the deployed URL/API unless auth or provider outage blocks it.
- Live-device or production-adjacent work: perform the strongest read-only or smoke check available before writes, and name credentials or access as blockers if missing.

Do not use "not installed", "not configured", or "no test script" as final verification reasons unless setup was attempted, rejected by approval policy, or blocked by credentials, platform incompatibility, destructive-action boundaries, or an external outage.

## Root-Cause Baseline

For incidents, outages, live infrastructure, production-adjacent systems, telemetry gaps, data loss, auth/deployment/device/network/service failures, recovery work, or remediation work, Megaskill requires root-cause analysis before remediation planning or mutation.

A root-cause baseline must include:

- trigger scope and affected surface
- evidence inventory: timeline, current health, logs/journals, metrics/readbacks, recent changes, config/state, external dependencies, and user-observed facts
- hypothesis model: proven, likely, possible, unlikely, and disproven causes with evidence and counter-evidence
- missing-evidence policy: what could not be obtained, why, who or what could supply it, whether collection is destructive, and how uncertainty constrains remediation
- mutation boundary: allowed pre-baseline actions are read-only probes, reversible diagnostics, evidence-preserving collection, and urgent restoration to regain access or reduce active harm
- remediation mapping: every proposed fix names the proven or hypothesized failure class it addresses; generic hardening is labeled as risk reduction, not root-cause remediation

Stop before implementation when a remediation plan jumps from symptoms to hardening, conflates missing guardrails with root cause, lacks outage-window evidence, or omits uncertainty. If evidence is unavailable, record a blocker or a bounded hypothesis; do not present the resulting hardening as a proven fix.

## Deterministic Real-User Experience Test

For any interface, app, CLI, tool, workflow, agent surface, or user-facing path, first create or run a deterministic real-user experience test before broader verification.

A deterministic real-user experience test must:

- start from the user's actual entry point
- perform the core workflow as a real user would
- use stable seeded inputs, recorded fixtures, or deterministic local state
- assert user-observable outcomes, not only internals
- run repeatably without timing luck
- record evidence with `scripts/mega_evidence.py`

Examples:

- Web app: route entry -> user action -> visible UI result, verified with Playwright or the repo's browser-test equivalent.
- CLI/tool: command plus fixture input -> exact stdout/stderr/exit code.
- API-backed tool: request fixture -> exact response shape and side-effect/readback check.
- Docs/artifact: source -> render/open/readback evidence.
- Agent/tool workflow: task fixture -> deterministic structured result or output contract.

## Fulfillment And Readback Proof

Do not confuse progress with fulfillment. For output-producing workflows, Megaskill requires proof that the final user-visible result contains the requested content or side effect.

Required when work creates, mutates, exports, deploys, emails, syncs, indexes, imports, transforms, routes through agent tools, or writes to an external system:

- Name the requested final artifact, record, deployment, message, sheet, document, file, database row, API side effect, or user-visible state.
- Name the required write or mutation operation, not just discovery, routing, copying, or creation.
- Read back the final result through the same surface a user or downstream system would use when practical.
- Compare the readback against expected content, rows, fields, counts, formulas, status, metadata, or acceptance criteria.
- Treat missing write permissions, disabled APIs, failed mutation calls, partial exports, stale deployments, and template-only outputs as `not done` unless a real blocker prevents completion.

Examples:

- Google Sheet cost estimation: create/copy template -> extract quote rows -> call the sheet value update operation -> export/read the sheet -> assert quote-derived rows, totals, and expected columns are present.
- Document generation: render/export -> open/read text -> assert required clauses, tables, and values exist.
- Data import: run import -> query counts and sample rows -> assert dedupe and field mappings.
- Agent workflow: tool route selected -> required mutation tool called -> final external artifact read back and compared.
- Deployment: deploy -> verify commit served -> live route/API smoke proves changed behavior.

## Armageddon Mode

Armageddon mode is an adversarial verification pass. It tries to break the result, expose weaknesses, and identify optimization opportunities before final handoff.

Scale Armageddon by damage radius:

- Small: relevant direct and edge checks against the changed surface; avoid a fixed test count for trivial edits.
- Moderate: changed surface plus one adjacent consumer or workflow.
- Large/Systemic: full adversarial pass across entry points, contracts, and live/deploy surfaces where available.

Use the relevant attack list:

- UI/app: mobile, narrow, desktop, long text, empty data, loading, error, disabled states, repeated clicks, reload/back/forward, console errors, failed network calls, keyboard-only path where relevant, screenshots.
- CLI/tool: `--help`, missing args, invalid args, malformed input, empty input, large input when cheap, wrong cwd, missing config/env, repeated run/idempotency.
- API/backend: missing fields, wrong types, unknown fields, empty arrays, oversized input, unauthorized request, wrong tenant/user ID, replay/idempotency, downstream failure when practical, stable error shape.
- Data/query: empty result, duplicates, missing fields, timezone/boundary dates, very old/new dates, count/shape checks.
- Deploy/live: route smoke, API smoke, auth/protection caveat, stale deployment check, rollback awareness.

Armageddon output must name:

- surface attacked
- weaknesses found
- bugs found
- optimization opportunities
- edge cases tried
- evidence
- must-fix-before-done items
- safe-to-defer items

## Generality Guardrail

Before implementing, check whether the request is one instance of a broader repeated pattern.

Do not create one-off tools, routes, scripts, prompts, fixtures, UI components, validators, or services when a general mechanism should own the behavior.

Prefer a general mechanism when:

- two or more similar things already exist
- the new thing duplicates behavior with different names
- the use case is likely to recur
- future agents or users would not know which duplicate to use
- the solution would create a parallel workflow

Rules:

- Use the existing general mechanism when one exists.
- If no general mechanism exists and recurrence is likely, create the general mechanism first.
- Implement the specific request through that general mechanism.
- Only make a one-off when the use case is truly isolated, low-risk, and unlikely to recur.
- Document why a one-off is acceptable if choosing one.

Forbidden:

- Do not hard-code to the pasted example when the user is asking for a reusable tool, workflow, service, or test surface.
- Do not add a bespoke helper if a shared helper should own it.
- Do not create many narrow variants that do the same thing.

## Verification Matrix

Choose proof by work type before editing:

| Work type | Required proof floor |
| --- | --- |
| UI/browser | Browser smoke for affected routes, plus screenshot or accessibility/layout inspection when visual behavior changed. |
| Visual/layout | Desktop and mobile screenshots; verify text does not overlap or overflow. |
| Canvas/3D/game | Browser smoke plus nonblank canvas pixel check and interaction/motion check. |
| API/route | Unit or contract tests plus endpoint smoke when locally runnable. |
| Shared helper/library | Targeted tests plus at least one adjacent consumer check. |
| CLI/script | `--help`, invalid input, fixture, and real-sample check. |
| Docs/artifact | Render/open/readback check; file existence alone is insufficient. |
| Data/query | Fixture or golden check plus query/count/shape verification. |
| External write/tool workflow | Mutation call plus final readback of user-visible artifact or state; creation/copy/routing alone is insufficient. |
| Deploy/live URL | Build/deploy status plus live URL or API smoke, with auth caveats stated precisely. |
| Live device/production | Read-only probe first; write/switch actions require explicit approval and rollback awareness. |

For interface, app, CLI, tool, workflow, and user-facing work, this proof floor is in addition to the deterministic real-user experience test.

For high-risk, API/backend, UI/app, CLI/tool, data/query, deploy/live, and production-adjacent work, include an Armageddon pass scaled to the damage radius.

## Execution Loop

For each subphase:

1. Re-read the plan.
2. Confirm the subphase goal and edit surface.
3. Implement only that unit.
4. Run the deterministic real-user test when relevant.
5. Run fulfillment/readback proof when the work produces or mutates an artifact, record, deployment, external system, or agent-tool result.
6. Run the declared tests and Armageddon checks.
7. Record evidence.
8. Record ordered state when the plan spans multiple phases or agents.
9. Regenerate/read back the plan dashboard when the dashboard is in scope.
10. Check scope drift.
11. Stage only that unit.
12. Check atomicity.
13. Commit when commits are in scope.
14. Continue to the next executable subphase.

## Whole-Plan Final Gate

When the user asks to execute the whole plan, finish all phases, not drop the plan, or equivalent full-goal language, subphase completion is a checkpoint only. It is not a valid final stopping condition.

Before a final answer on multi-phase whole-plan work:

1. Run `scripts/mega_state.py final-gate --plan PLAN.md --whole-plan --task TASK --root .mega --verdict done` if claiming `done`.
2. Run `scripts/mega_state.py final-gate --plan PLAN.md --whole-plan --task TASK --root .mega --verdict blocked` if claiming `blocked`.
3. If the gate finds incomplete subphases and no blocker, continue the next executable subphase instead of sending a final answer.
4. Do not use `not done` as a final handoff for a whole-plan request unless the user explicitly asked for a progress report rather than continued execution.

Regression this prevents: completing one or two atomic slices, saying the full plan is not finished, and ending the turn without a real blocker.

## Real Blockers

Stop only for:

- missing credentials, remote, deploy target, or required auth
- destructive action needing approval
- external service outage
- incompatible platform or unavailable runtime after attempted setup
- conflicting user instructions
- material product choice that cannot be inferred
- verification failure that requires user/environment action

Everything else should be inspected, fixed, verified, and continued.

## Workflow Size and Original-Goal Coverage

The full planning and ledger procedure above applies to substantial/high-risk execution. For an audit or planning request, inspect and return the requested analysis without executing fixes or registering an execute task. For a small reversible change, a brief goal/edit-surface declaration and a relevant direct check/readback suffice. Do not require dashboards, a research document, a commit per trivial action or a fixed subagent roster. Domain-specific proof and high-risk controls still apply where the actual change warrants them.

New substantial tasks use schema 2 with `outcome_context`, exact requirement-to-obligation mappings and an explicit `runtime_policy`; see [runtime enforcement](runtime-enforcement.md). Keep the original request, accepted decisions, assumptions/defaults and exclusions visible to the executor and independent reviewer. A narrowly correct subset cannot certify a wider unfinished request. Missing engineering/site inputs must be listed as required inputs for the affected checks; missing requested design methods remain unfinished work. Continue work already authorized when omitted scope is discovered.

Substantial execution requires a real independent reviewer, current source hashes, relevant quality coverage and full-goal completeness review. Compare the final artifact through its native/editable or user-visible surface. A numerical PASS does not prove document layout, presentation quality or the complete design chain. Caller-attested review is labeled as such and cannot supply schema 2 observed-review assurance.

For registered tasks, every final-gate command above must also include `--task TASK --root .mega`. State-only history cannot certify execution. Native hook coverage is independently optional unless explicitly required; lack of receipts cannot become a tool-permission denial. Select exactly one continuation owner (`hook`, `goal` or `manual`) and follow [native Goal integration](runtime-enforcement.md#native-goals-and-independent-review).

## Active Execution and Resource-Bounded Stages

For substantial enrolled work, supervise active tool and child events independently of Stop and continuation ownership. Treat model-visible hook alerts as a requirement to diagnose a stalled approach, not as native permission denials or proof that a process was terminated. Only ever-new accepted current outcome milestones renew progress budgets. Maintain durable exhaustion until explicit user resume; a fresh report, child ID or successful command cannot reset it.

Give each assignment a bounded stage with reusable output, expected completion, time/storage/RAM envelope and work units. Run a representative measured pilot before admitting bulk execution. Project its measured runtime/storage and peak RAM; do not substitute an arbitrary universal file/panel count. Explicitly start and finish admitted stages. Only a currently active stage extends its absolute diagnostic deadline; past admission cannot prolong unrelated work. Preserve long valid computations through a declared measured stage rather than dropping time limits entirely.

Use the managed `run` entry point for work that needs owned process enforcement and artifact lifecycle; use `{scratch}` or `MEGA_RUN_DIR` for temporary output and canonical retention for reusable deliverables. `prove` defaults to a finite 600-second timeout with bounded output. A timed-out process or incomplete cleanup cannot establish passing proof even when its parent exited zero. Interruptions preserve evidence and propagate rather than restarting. The process group is owned; arbitrary detached sessions are explicitly outside guaranteed containment.

Automatically reclaim registered task-owned disposable output after completed jobs/stages, during active turns and before final handoff. Retain canonical reusable output and minimum sufficient proof/failure evidence instead of full historical copies. Protect source, maintained tests/fixtures, inputs, active/foreign consumers, final deliverables, current proof, rollback, databases and service dependencies. Resolve proof references explicitly before deletion. No file pattern, extension, age or directory name is deletion authority. Read back deletion results and protected survival; report measured logical bytes and observed free-space change separately. Partial/failing cleanup remains visible.

On a reused thread, hand off using the exact expected old task/root and current session; qualify the new native tool receipt. Merely creating a task in a command-local binding namespace cannot establish native supervision. See [runtime commands](runtime-enforcement.md#active-supervision-managed-runs-and-retention).


Managed runs retain unknown producers' active leases and scratch by default. `--foreground` explicitly declares that all writers remain in the launched group and no detached/external writer exists; only this producer contract enables eligible automatic disposal after verified group cleanup. It is not an OS containment guarantee. Managed stage storage checks during execution and final readback can terminate the owned group on a resource violation or unavailable measurement. Bounded artifact sweep controls (`--max-files`, `--max-bytes`, `--max-seconds`) and routine log rotation keep maintenance finite while preserving proof-pinned logs. Stage finish sweeps eligible output; it cannot override protected consumers or proof references.
