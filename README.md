# Megaskill

<pre align="center">
███╗   ███╗███████╗ ██████╗  █████╗ ███████╗██╗  ██╗██╗██╗     ██╗     
████╗ ████║██╔════╝██╔════╝ ██╔══██╗██╔════╝██║ ██╔╝██║██║     ██║     
██╔████╔██║█████╗  ██║  ███╗███████║███████╗█████╔╝ ██║██║     ██║     
██║╚██╔╝██║██╔══╝  ██║   ██║██╔══██║╚════██║██╔═██╗ ██║██║     ██║     
██║ ╚═╝ ██║███████╗╚██████╔╝██║  ██║███████║██║  ██╗██║███████╗███████╗
╚═╝     ╚═╝╚══════╝ ╚═════╝ ╚═╝  ╚═╝╚══════╝╚═╝  ╚═╝╚═╝╚══════╝╚══════╝
</pre>

<p align="center"><strong>A high-rigor execution skill for AI coding agents</strong></p>

<p align="center">
  <a href="https://github.com/Kassden/megaskill/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/Kassden/megaskill?style=for-the-badge&logo=github"></a>
  <a href="https://github.com/Kassden/megaskill/forks"><img alt="GitHub forks" src="https://img.shields.io/github/forks/Kassden/megaskill?style=for-the-badge&logo=github"></a>
  <a href="https://github.com/Kassden/megaskill/watchers"><img alt="GitHub watchers" src="https://img.shields.io/github/watchers/Kassden/megaskill?style=for-the-badge&logo=github"></a>
  <img alt="Repo size" src="https://img.shields.io/github/repo-size/Kassden/megaskill?style=for-the-badge">
  <a href="https://tokei.kojix2.net/github/Kassden/megaskill"><img alt="Lines of code" src="https://img.shields.io/endpoint?style=for-the-badge&url=https%3A%2F%2Ftokei.kojix2.net%2Fbadge%2Fgithub%2FKassden%2Fmegaskill%2Flines"></a>
  <img alt="Files" src="https://img.shields.io/badge/Files-20-blue?style=for-the-badge">
  <img alt="Languages" src="https://img.shields.io/github/languages/count/Kassden/megaskill?style=for-the-badge">
  <img alt="Top language" src="https://img.shields.io/github/languages/top/Kassden/megaskill?style=for-the-badge">
  <a href="https://github.com/Kassden/megaskill/commits/main"><img alt="Commits" src="https://img.shields.io/github/commit-activity/t/Kassden/megaskill?style=for-the-badge"></a>
  <a href="https://github.com/Kassden/megaskill/commits/main"><img alt="Last commit" src="https://img.shields.io/github/last-commit/Kassden/megaskill?style=for-the-badge"></a>
  <a href="https://github.com/Kassden/megaskill/blob/main/LICENSE"><img alt="License" src="https://img.shields.io/github/license/Kassden/megaskill?style=for-the-badge"></a>
</p>

<p align="center">
  <a href="https://github.com/Kassden/megaskill#install"><img alt="Install for Codex" src="https://img.shields.io/badge/Codex-install-0A84FF?style=for-the-badge"></a>
  <a href="https://github.com/Kassden/megaskill#quick-start"><img alt="Quick start" src="https://img.shields.io/badge/Quick%20Start-commands-2EA44F?style=for-the-badge"></a>
  <a href="https://github.com/Kassden/megaskill#execution-loop"><img alt="Execution loop" src="https://img.shields.io/badge/Loop-plan%20%7C%20execute%20%7C%20prove-7B61FF?style=for-the-badge"></a>
</p>

Megaskill helps agents preserve the user's full goal, finish authorized work and verify the actual result. It scales from a direct check for a small reversible change to a task contract, independent review and end-to-end readback for substantial execution.

## Choose the Right Workflow

| Request | Expected workflow |
| --- | --- |
| Audit or plan | Inspect usage/source evidence and deliver the findings or plan; no implicit implementation or persistent Goal. |
| Small reversible change | Brief goal and edit surface, implement, relevant direct check/readback; avoid unrelated paperwork. |
| Substantial or high-risk execution | Canonical plan, schema 2 original-request context and outcome assertions, fresh proof, actual independent reviewer, full-goal final gate. |

A small auth/runtime/schema edit may still be high-risk. Preserve engineering, visual, numerical and document-quality checks appropriate to the actual requested artifact.

## Native Goals, Reviewers and Hooks

When a user explicitly requests a persistent native Goal (or an applicable standing instruction does), the agent discovers and calls the host's actual Goal tools, reads back the result and associates its exact full objective with the task. Codex may expose `goals.get_goal/create_goal/update_goal`; tool names and supported schemas are discovered at runtime. A skill invocation, task JSON or Python hook cannot itself invoke those model-native tools. Do not silently activate a persistent Goal for ordinary audits, plans or skill mentions.

Substantial execution separately launches a real independent reviewer with the original request, constraints/defaults and coverage matrix. Schema 2 review assurance requires an observed native final result, reviewer lineage and current source hashes. A caller-written PASS report and role name are insufficient. Numerical correctness does not certify presentation quality or a complete engineering process.

Hooks never deny tools or change native trust. Real registration is qualified against the next genuine tool-event receipt for the same session/task/root/plan/binding directory/revision; `runtime` exposes early `binding_qualified` without demanding a future Stop. Full prompt/tool/Stop coverage is reported separately. Use one continuation owner: native `goal` and `manual` modes suppress competing hook retries. If native closure is unavailable, declare that capability and retain completed child results with an explicit unverified-closure limitation. No receipt or native API is invented.

See [runtime enforcement](references/runtime-enforcement.md), [subagent dispatch](references/subagent-dispatch.md) and [execution contract](references/execution-contract.md) for executable interfaces, schema compatibility and honest assurance levels.

## Active Execution and Temporary Output

Enrolled substantial tasks are supervised during tool and child activity, including native Goal/manual continuation and long turns without Stop. Advisory hook context surfaces repeated work and missing accepted progress. Only new accepted outcome milestones renew budgets; timestamps, fresh report copies and child churn do not. Exhaustion requires explicit user resume instead of silently rearming the same attempt.

Measured stages declare expected time, storage, peak RAM and work units before bulk execution. A representative source-linked pilot gates admission; explicit start/finish gives each active stage a bounded deadline. Reuse canonical outputs rather than rerunning or copying an entire workload for every check. This policy scales to the measured workload rather than imposing an arbitrary panel/file cap.

Managed `run` and `prove` processes have deadlines and bounded diagnostics. The runner cleans its owned process group and preserves interruption; arbitrarily detached sessions remain unverified. Advisory hooks do not promise a universal hard stop of native tools. Exact session/task/root/plan handoff checks keep reused threads from monitoring an old task.

Task-owned disposable artifacts are registered when produced and automatically swept during work and at completion. Active/foreign consumers, inputs, maintained source/tests, canonical deliverables, necessary proof/failure evidence, dependencies, databases and rollback material survive. Names, extensions, age and `.mega` membership are insufficient deletion authority. Receipts distinguish actual logical deletion from observed free-space changes.

See [operational commands](references/runtime-enforcement.md#active-supervision-managed-runs-and-retention) and the [architecture decision](docs/adr/active-execution-artifact-lifecycle.md). Small reversible changes and audit-only requests retain their lean workflow.

## What It Provides

- Goal locking with acceptance criteria and out-of-scope boundaries.
- Plan validation for SOTA/standards research, dependency/tooling preflight, deterministic real-user tests, fulfillment/readback proof, Armageddon mode, generality guardrails, phases, subphases, tests, success criteria, planned touch files, and checklist items.
- Root-cause baseline enforcement for incidents, outages, production-adjacent remediation, telemetry gaps, data loss, and live-system recovery.
- Regression guardrail prompts before file edits.
- Branch isolation for Large/Systemic regression risk before implementation.
- Ordered execution state recording for multi-phase or multi-agent work.
- Generated HTML plan dashboards that show source-of-truth files, phases, damage radius, branch strategy, proof surfaces, evidence, blockers, and archive status.
- Scope drift checks against changed, staged, and untracked files.
- Atomic commit checks for staged changes.
- Evidence recording for verification commands, optionally linked to ordered state events.
- A whole-plan final gate that rejects partial-progress handoffs when the user asked the agent to finish the entire plan.
- Final handoff structure with a clear `done`, `blocked`, or `not done` verdict.

## Autonomy Rule

Missing verification tooling is setup work, not a reason to skip relevant checks. If the requested work needs a verification surface, Megaskill expects the agent to install or repair project-local tooling and continue.

For UI, visual, browser, canvas, 3D, or game work, use the repo's existing browser-test stack or add project-local Playwright tooling when absent, install required browser binaries, and run the browser smoke, screenshot, visual, or pixel checks that match the change. Only skip relevant verification for a real blocker: denied approval, missing credentials, incompatible platform, external outage, destructive-action boundary, or product decision that cannot be inferred.

## SOTA And Standards Rule

For substantial work or a design governed by external standards/APIs, research current standards, official guidance and existing mechanisms before implementation. A trivial reversible edit does not need a separate research document. The plan must cover prior art, official docs/specs/platform guidance, mature libraries or built-in mechanisms, best-practice constraints to integrate, rejected approaches, and the resulting implementation decision.

The research is not decorative. The selected standard, official API, mature library, or project pattern must shape the implementation and tests.

## Real-User And Armageddon Checks

For interfaces, apps, tools, CLIs, workflows, and user-facing surfaces, Megaskill requires a deterministic real-user experience test before broader verification. The test starts from the user's actual entry point, performs the core workflow with stable inputs or fixtures, and asserts user-observable outcomes.

For artifact-producing and external-write workflows, Megaskill also requires fulfillment/readback proof. Creating a file, copying a template, routing to the right tool family, or returning a link is not enough. The plan must identify the required write or mutation operation, read back the final user-visible result, and compare the content, rows, fields, counts, behavior, or side effect against the acceptance criteria.

Armageddon mode is the adversarial pass: it tears apart UI, APIs, tools, data paths, deploys, and workflows with bad inputs, edge states, repeated actions, failed dependencies, screenshots, console/network checks, error-shape checks, and optimization probes. Scale it to the damage radius before calling work done.

## General-Solution Guardrail

Before implementing, Megaskill checks whether the request is one instance of a broader pattern. Use the existing general mechanism when one exists. If no general mechanism exists and recurrence is likely, create the general mechanism first, then implement the specific request through it. Only choose a one-off when it is truly isolated, low-risk, and unlikely to recur.

## Decision Awareness And ADRs

Megaskill should make important agent choices inspectable, not just the final diff. The planned direction is a first-class decision record system for choices that a reviewer would reasonably ask about later: UI structure, architecture patterns, branch strategy, scope expansion, verification tradeoffs, one-off versus general mechanisms, and incident remediation paths.

The target shape is a third ledger beside ordered state and evidence:

```text
.mega/state.jsonl       what happened
.mega/evidence.jsonl    how it was verified
.mega/decisions.jsonl   why choices were made
```

Decision records should stay small and structured: question, chosen option, rejected alternatives, evidence references, tradeoffs, reversibility, and self-critique. For UI work, this means the agent records why it chose tabs over a sidebar, a modal over an inline panel, or a compact control over a verbose one, then names what would prove that choice wrong.

Decision records are implemented through `scripts/mega_decision.py`; see [decision-records.md](references/decision-records.md). Use them for material choices and preserved accepted decisions, rather than documenting every routine edit.

## Execution Loop

```mermaid
flowchart LR
    A(["Lock goal"]) --> B(["Acceptance criteria"])
    B --> C(["Plan subphases"])
    C --> D(["Declare guardrails"])
    D --> E(["Execute one unit"])
    E --> F(["Verify"])
    F --> G(["Record evidence"])
    G --> H(["Record ordered state"])
    H --> I(["Read back dashboard"])
    I --> J(["Scope check"])
    J --> K(["Atomic commit check"])
    K --> L{"Whole-plan final gate?"}
    L -- "continue" --> E
    L -- "done" --> M(["Final handoff: done"])
    L -- "blocked" --> N(["Final handoff: blocked"])
    F -- "fails" --> O{"Real blocker?"}
    O -- "fixable" --> E
    O -- "blocked" --> N

    classDef action fill:#F8FAFC,stroke:#334155,stroke-width:1.5px,color:#0F172A;
    classDef decision fill:#FEF3C7,stroke:#B45309,stroke-width:1.5px,color:#78350F;
    classDef terminal fill:#ECFDF5,stroke:#047857,stroke-width:1.5px,color:#064E3B;
    class A,B,C,D,E,F,G,H,I,J,K action;
    class L,O decision;
    class M,N terminal;
```

## Install

### Codex

Recommended Codex install:

```bash
python3 ~/.codex/skills/.system/skill-installer/scripts/install-skill-from-github.py \
  --repo Kassden/megaskill \
  --path . \
  --name megaskill
```

For an editable install, clone this repo directly into your Codex skills directory:

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/Kassden/megaskill.git ~/.codex/skills/megaskill
```

Restart Codex or start a new session, then ask for `$megaskill`.

### Claude Code

Install as a personal Claude Code skill:

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/Kassden/megaskill.git ~/.claude/skills/megaskill
```

Or install it for one project:

```bash
mkdir -p .claude/skills
git clone https://github.com/Kassden/megaskill.git .claude/skills/megaskill
```

Restart Claude Code or start a new session, then ask Claude to use Megaskill for guarded execution planning and verification.

## Quick Start

For helper discovery, inspect the installed Megaskill folder:

```bash
cd ~/.codex/skills/megaskill
```

Run execution commands in the actual project workspace, using absolute helper paths when needed. The default task root is the current workspace's `.mega`; do not accidentally register the project in the skill checkout. Substantial execution registers with `--schema-version 2 --context CONTEXT.json --runtime-policy RUNTIME.json --acceptance ACCEPTANCE.json`; see the [complete registration example](references/runtime-enforcement.md#task-contract-and-actual-outcomes).

Create a plan skeleton:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_plan_init.py \
  "Execution Plan" \
  --goal "Ship the requested change with tests and evidence" \
  --phases "Discovery,Implementation,Verification" \
  --output PLAN.md
```

Validate a plan before execution:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_plan_check.py PLAN.md
```

Check scope drift against the plan:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_scope_check.py PLAN.md
```

Check only staged files before committing:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_scope_check.py PLAN.md --staged
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_commit_check.py
```

Record evidence for checks:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_evidence.py run \
  --phase "1.1" \
  -- npm test
```

Summarize recorded evidence:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_evidence.py summary
```

Record ordered execution state:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_state.py record \
  --plan PLAN.md \
  --phase "1" \
  --subphase "1.1" \
  --kind test \
  --status done \
  --summary "Targeted tests passed"
```

Generate a dashboard without opening a browser:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_plan_dashboard.py PLAN.md \
  --output .mega/dashboards/PLAN.html \
  --no-open
```

Generated dashboards belong to the project workspace and are read views over the canonical plan and ledgers.

Create a plan and dashboard together:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_plan_init.py \
  "Execution Plan" \
  --goal "Ship the requested change with tests and evidence" \
  --output PLAN.md \
  --dashboard \
  --no-open
```

Use `--open` for an explicit browser launch. In CI and deterministic test runs, use `--no-open`.

Check that a whole-plan final handoff is allowed:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 scripts/mega_state.py final-gate \
  --plan PLAN.md \
  --task TASK --root .mega \
  --whole-plan \
  --verdict done
```

For a blocked handoff, record a typed task blocker with external evidence, attempted alternatives and required resolution, plus the corresponding state event; then run the same command with `--verdict blocked`. Continue any independently executable obligations. If the gate reports incomplete subphases and no blocker, the agent must continue instead of sending a final answer.

## Example Goal And Research Plan

Use this shape when assigning work to a lower-level coding agent. The important part is that each subphase is decision-complete: it names what to inspect, what may be edited, what proves success, and what must be checked off before moving on.

```markdown
# Add Cached Customer Search

## GOAL
- Add server-side caching to customer search so repeated identical queries return faster without changing search results, permissions, or API response shape.

## Acceptance Criteria
- [ ] Identical customer search requests reuse cached results within a 60 second TTL.
- [ ] Users only receive results they are authorized to see.
- [ ] Existing search response JSON remains backward compatible.
- [ ] Cache behavior is covered by targeted tests.
- [ ] Verification evidence is recorded before final handoff.

## Research
- Built-in options:
  - Inspect the existing search API route, service layer, auth checks, and cache utilities already in the repo.
  - Prefer existing framework cache primitives if the app already uses them.
- Off-the-shelf options:
  - Consider Redis or the platform cache only if the repo already has that dependency or production config.
  - Do not introduce a new cache service for this subphase unless existing infrastructure proves it is available.
- Official / standards sources:
  - Check framework docs for cache invalidation and runtime constraints if a built-in cache is used.
  - Check existing project docs for data privacy, tenancy, or authorization rules.

## SOTA, Standards, And Best Practices
- Current SOTA / prior art:
  - Use a cache boundary close to the query service, with explicit key construction and TTL.
- Official docs, standards, specs, or platform guidance:
  - Framework caching/runtime docs and project authorization rules.
- Mature libraries, frameworks, or built-in mechanisms:
  - Existing cache helper or platform cache if already present.
- Best-practice constraints to integrate:
  - Include tenant/user identity and normalized query params in the key.
  - Do not cache authorization failures.
- Rejected approaches:
  - Global in-memory cache without tenant isolation.
- Implementation decision:
  - Reuse the project cache utility and add response-shape tests.

## Dependency and Tooling Preflight
- Required verification tools:
  - Existing project test runner.
  - TypeScript typecheck.
  - Local API smoke tool such as `curl` if the app exposes a dev server.
- Existing tooling found:
  - To be filled after reading `package.json` and existing test files.
- Install or repair commands:
  - Use the repo package manager to install missing declared dependencies.
  - Add narrowly scoped project-local test dependencies only when the required proof surface is absent.
- Browser/runtime binaries:
  - Not required unless the cache behavior is exposed through browser-only UI behavior.
- Real blockers that would prevent setup:
  - Missing credentials, denied dependency-install approval, incompatible platform, or external package registry outage.

## Fulfillment and Readback Proof
- Requested final user-visible result:
  - Repeated identical authorized customer searches reuse cached results without response-shape changes.
- Required write/mutation operation:
  - Update the shared customer search service to use the project cache utility.
- Readback surface:
  - API response from cached and uncached requests.
- Expected content, rows, fields, counts, or behavior:
  - Same JSON shape, pagination, sorting, and authorization filtering.
- Command or tool call evidence:
  - Targeted tests and local API smoke when runnable.
- Not-done conditions:
  - Cache code exists but no response readback proves unchanged behavior.

## Regression Guardrails
- Planned edit surface:
  - `src/api/customers/search.ts`
  - `src/services/customer-search.ts`
  - `tests/customer-search-cache.test.ts`
- Protected behaviors:
  - Authorization filtering, response schema, pagination, sorting, and empty-state behavior.
- Likely consumers:
  - Customer search UI, saved-search workflows, API clients, and support tooling.
- Damage radius:
  - Moderate: API behavior and shared service path.
- Branch strategy:
  - Current branch is acceptable because the example is Moderate damage radius; Large/Systemic work must use a dedicated work branch.
- Proof plan:
  - Run targeted cache tests, existing customer search tests, typecheck, and one manual API smoke if the app has a local dev server.

## Phase 1: Discovery

### Subphase 1.1: Map Search Flow
- Commit: docs/plan only if a durable plan file is being committed; otherwise no commit.
- Tests: no code tests; evidence is file/path inventory and confirmed call flow.
- Success Criteria: exact API route, service function, auth boundary, and test locations are known.
- Planned Touch Files:
  - `MEGA_PLAN.md`
- Checklist:
  - [ ] Read the search route and identify request parameters.
  - [ ] Trace the service function that produces search results.
  - [ ] Identify where authorization or tenant filtering happens.
  - [ ] Identify existing tests that must keep passing.
  - [ ] Record findings in the plan before editing code.

## Phase 2: Implementation

### Subphase 2.1: Add Cache Key And TTL
- Commit: add customer search cache key and TTL handling.
- Tests: `npm test -- customer-search-cache`
- Success Criteria: identical authorized queries can hit the cache while distinct users, tenants, query params, sort order, and pages produce separate cache keys.
- Planned Touch Files:
  - `src/services/customer-search.ts`
  - `tests/customer-search-cache.test.ts`
- Checklist:
  - [ ] Build the cache key from user/tenant identity and normalized search params.
  - [ ] Set TTL to 60 seconds.
  - [ ] Avoid caching authorization failures.
  - [ ] Add tests for cache hit, cache miss, and cross-user isolation.
  - [ ] Run targeted tests and record evidence.
  - [ ] Run `scripts/mega_scope_check.py MEGA_PLAN.md --staged` before commit.

### Subphase 2.2: Preserve API Contract
- Commit: preserve customer search API response shape with cached results.
- Tests: `npm test -- customer-search` and `npm run typecheck`
- Success Criteria: cached and uncached responses have the same JSON shape, status codes, pagination fields, and sorting behavior.
- Planned Touch Files:
  - `src/api/customers/search.ts`
  - `tests/customer-search-cache.test.ts`
- Checklist:
  - [ ] Confirm the route still delegates authorization to the same boundary.
  - [ ] Add or update a response-shape assertion.
  - [ ] Run targeted search tests.
  - [ ] Run typecheck.
  - [ ] Record evidence for each verification command.
  - [ ] Run `scripts/mega_commit_check.py` before commit.

## Phase 3: Verification

### Subphase 3.1: Final Evidence And Handoff
- Commit: none unless verification docs are committed.
- Tests: targeted tests, typecheck, and optional local API smoke.
- Success Criteria: final handoff can state `done` with evidence, or name a precise blocker.
- Planned Touch Files:
  - `.mega/evidence.jsonl`
- Checklist:
  - [ ] Run `scripts/mega_evidence.py summary`.
  - [ ] Confirm no unplanned files remain changed.
  - [ ] Confirm commits are pushed if publishing is in scope.
  - [ ] Write final handoff with verified surfaces, unverified surfaces, and verdict.
```

## Scripts

| Script | Purpose |
| --- | --- |
| `scripts/mega_plan_init.py` | Creates a canonical execution plan skeleton with SOTA research, tooling preflight, real-user testing, fulfillment/readback proof, Armageddon, and generality guardrails. |
| `scripts/mega_plan_check.py` | Validates plan structure, required SOTA/tooling/fulfillment sections, UI/browser proof, and skip-on-missing-tooling loopholes. |
| `scripts/mega_state.py` | Records, summarizes, validates ordered execution state, and gates whole-plan final handoffs against `.mega/state.jsonl`. |
| `scripts/mega_plan_dashboard.py` | Generates a browser-readable HTML dashboard from the canonical plan, ordered state, and evidence ledgers. |
| `scripts/mega_scope_check.py` | Compares planned touch files with working-tree, staged, and untracked changes; reports artifact-evidence fallback outside Git repos. |
| `scripts/mega_commit_check.py` | Checks whether staged files look like one atomic commit; reports artifact-evidence fallback outside Git repos. |
| `scripts/mega_evidence.py` | Records and summarizes verification evidence, with optional `state_event_id` correlation. |

## Validation

Run the bundled checks from the Megaskill folder:

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m py_compile scripts/*.py tests/*.py
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

The tests cover:

- valid generated plans passing `mega_plan_check.py`
- missing dependency/tooling preflight failing validation
- missing SOTA/standards research failing validation
- artifact creation without write/readback proof failing validation
- UI plans without browser proof failing validation
- Playwright availability loopholes failing validation
- ordered state schema/order validation
- whole-plan final gate rejection of partial-progress handoffs
- dashboard generation, readback, and no-open behavior
- evidence records linked to state events without breaking old records
- non-Git scope and commit helpers returning clear fallback evidence guidance

## Skill Files

- `SKILL.md`: skill entrypoint and routing instructions.
- `references/execution-contract.md`: full execution loop and blocker rules.
- `references/agent-plan-template.md`: template for lower-level agent plans.
- `references/final-handoff-template.md`: final response proof block.
- `agents/openai.yaml`: OpenAI agent interface metadata.

## License

MIT

## Outcome verification, ADRs, and subagents

Megaskill includes explicit task-scoped completion checks (`mega_task.py` / `mega_completion.py`), append-only decisions and ADR promotion (`mega_decision.py`), and bounded assignments with native closure receipts (`mega_agents.py`). See [outcome verification](references/runtime-enforcement.md), [decision records](references/decision-records.md), and [subagent dispatch](references/subagent-dispatch.md).

The hook retains completion retries without the inferred permission locks. Direct `continue`, `execute` or `resume` clears Megaskill's own stale review/status pause and resets stalled retries for the same goal. Review/cancel/interrupt pauses automatic continuation, with no tool denial or role permission ceiling. Quoted failure text cannot impose a review lock. Genuine controlling instructions and native permissions still apply. After unchanged retries the loop requests diagnosis/review, then yields as unfinished; an explicit resume restarts it.

### Outcome enforcement, not checkpoint certification

Execute-mode registration now requires `--acceptance ACCEPTANCE.json`: pinned exact-text, JSON-value or independent-review assertions for every obligation. A successful command, screenshot file or CSS animation cannot substitute for the requested outcome. Report/review source hashes and proof coverage must be current. Existing tasks replace acceptance explicitly with `mega_task.py acceptance`; replacement revokes prior done receipts. Task-schema migration uses the separate `migrate` preview/apply command. Unfinished bound goals cannot silently be replaced by a smaller task.

`mega_task.py runtime --id TASK` is optional observer diagnostics. Missing hook coverage does not block normal work or explicit outcome verification. Use `final-gate --task TASK --root .mega` to verify results; add `--require-native-runtime` only when observer coverage is specifically required. See [outcome schemas and coverage limits](references/runtime-enforcement.md).

Regression cases retain rejection of nonzero PCB routing counts, missing proof and rejected quality reviews. The disposable canary verifies review -> resume -> continuation, stale-lock removal, wrong-output rejection and successful completion. It does not install hooks or alter native trust or enablement settings.

Roles are selected when useful: thinker, planner, executor, tester, verifier, with the parent as orchestrator. Three open children is the default limit. Collect completed children and use Codex's native close tool when available, retaining its actual receipt. With an explicit schema 2 unavailable-closure policy, retain completed records and report native closure unverified; never invent a close result. Do not deploy a fixed six-agent chain or recursively fan out.

## Validation and Evaluation

```sh
python3 -m unittest discover -s tests -v
python3 scripts/mega_eval.py validate --spec evals/evals.json
python3 scripts/mega_hook_canary.py --workspace /fresh/empty/fixture-directory
```

The evaluator validates scenarios by default. Explicit fixture runs are protocol evidence; controlled model comparisons require isolated skill catalogs, helper paths, inputs and profiles. Unit/fixture success cannot establish native enforcement, historical efficacy or time/token savings. The canary's retired `--execute` flag is unsupported. New task readers support strict schema 1 and 2; unknown versions fail certification, and migration is explicit, dry-run-first and history preserving.


Managed runs retain unknown producers' active leases and scratch by default. `--foreground` explicitly declares that all writers remain in the launched group and no detached/external writer exists; only this producer contract enables eligible automatic disposal after verified group cleanup. It is not an OS containment guarantee. Managed stage storage checks during execution and final readback can terminate the owned group on a resource violation or unavailable measurement. Bounded artifact sweep controls (`--max-files`, `--max-bytes`, `--max-seconds`) and routine log rotation keep maintenance finite while preserving proof-pinned logs. Stage finish sweeps eligible output; it cannot override protected consumers or proof references.
