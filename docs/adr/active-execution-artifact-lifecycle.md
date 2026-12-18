# Active execution supervision and owned artifact lifecycle

Status: accepted for the progress/retention upgrade. Release and native effectiveness require separate verification.

## Problem and evidence

The runtime RCA found that Stop-only retry counting could not diagnose long active tool/poll loops, native Goal/manual modes bypassed the counter, and reused-thread bindings could monitor an old task. Verification lacked a process deadline. Fresh generated copies and expanding assignments amplified runtime and storage. Exact attribution of every reported hour remains uncertain; source/fixture success cannot establish historical savings.

The accepted requirements are active parent/child monitoring, task identity, bounded assignments, measured time/storage/RAM before bulk admission, accepted-outcome renewal, durable recovery, bounded owned verification processes, canonical output reuse and automatic cleanup of positively identified owned temporary artifacts. Ordinary audits/small edits should not acquire unnecessary process paperwork.

## Decision

Keep strict task contracts unchanged and use versioned, bounded per-task sidecars for supervision and artifact lifecycle. Observe active tool/child events across continuation modes. Expose concise model-visible advisory context without permission denials, native trust changes or a competing Goal continuation loop. Renew budgets only through authoritative accepted outcome IDs. Persist exhaustion until explicit user resume; volatile output, child churn and reconfiguration cannot silently clear it.

Declare stage resource envelopes and measure representative pilots before bulk admission. Use workload-specific units and projected runtime/storage/peak RAM rather than arbitrary panel/file caps. Explicit active-stage start/finish anchors an absolute deadline; historical admissions cannot extend later work. Stage completion itself is not accepted proof.

Use a unique owned process group for managed `run`/`prove`, bounded incremental stdout/stderr tails and hashes, finite deadlines and termination/escalation with direct-child reaping. Propagate user interruption with its failure capsule. Held descendant pipes remain within the deadline. Arbitrarily detached/untracked processes cannot be universally contained on POSIX/macOS; report precise unverified cleanup instead of scanning other process environments or killing unrelated programs. Advisory hooks do not universally terminate native tools.

Register generated output at production with task/job ownership, canonical managed root, purpose, retention and consumers. Reuse a canonical verified result across checks. Automatically sweep positively identified disposable artifacts at completed attempts/stages, active-turn maintenance, approached budgets and handoff. Select from registry candidates, avoid repeated project scans/whole-file hashing, bound sweep/logging costs and retain compact receipts/failure capsules.

Protect active/stale/foreign consumers, inputs, maintained source/tests/fixtures, current final/canonical deliverables, databases/service dependencies, backups/rollback and necessary proof or unresolved failure evidence. Stale ownership requires a recorded recovery decision. Validate path/inode/ownership and concurrent-use conditions, reject symlink escapes, and never infer disposability from extension, age or directory name. Explicitly replace/invalidate referenced proof before deleting its artifact. Cleanup receipts distinguish actual logical bytes deleted from observed filesystem free-space changes; shared APFS storage can differ.

On task handoff, compare exact expected old task/root and actual session before replacing the binding, then qualify the next genuine native tool receipt. A command-local binding namespace is not native hook coverage. Child logical handoff, native closure, process termination and artifact deletion remain separate evidence.

## Alternatives and tradeoffs

- Stop-only guards miss active execution and looping children; retained only for optional continuation, not the entire watchdog.
- Universal tool denial, native trust changes or automatic Goal status changes would exceed the intended scope; use advisory hooks and owned process enforcement.
- Extension/age/directory-based recursive deletion risks maintained source and deliverables; require positive ownership and lifecycle evidence.
- Keeping every failed generated copy wastes storage; retain a bounded capsule and current required evidence.
- An arbitrary panel count is not a resource model; measured representative stages provide an inspectable admission decision.
- Detached-session containment needs stronger platform facilities and is not claimed by this runner. Honest unverified cleanup may require targeted operator recovery.

## Verification and reversibility

Use deterministic fake-clock tool/child events without Stop, all continuation modes, accepted/repeated outcome IDs, latch/resume, stage lifecycle, binding mismatch and corrupt sidecars. Run short real processes for bounded output, timeouts, descendants holding pipes and interruption. Verify actual disposable deletion plus survival of protected/foreign/active/proof paths, race/symlink rejection, bounded failed-attempt retention and truthful byte receipts. Review native handler observations separately from fixtures.

Changes live in an isolated candidate and require independent review, merged source, installed revision readback and current-task native tool qualification. Preserve existing sidecars on rollback; unsupported state must fail diagnosis/certification rather than be silently downgraded. Do not claim universal native hard stops, bulk legacy cleanup or measured efficacy from unit tests.


Managed runs retain unknown producers' active leases and scratch by default. `--foreground` explicitly declares that all writers remain in the launched group and no detached/external writer exists; only this producer contract enables eligible automatic disposal after verified group cleanup. It is not an OS containment guarantee. Managed stage storage checks during execution and final readback can terminate the owned group on a resource violation or unavailable measurement. Bounded artifact sweep controls (`--max-files`, `--max-bytes`, `--max-seconds`) and routine log rotation keep maintenance finite while preserving proof-pinned logs. Stage finish sweeps eligible output; it cannot override protected consumers or proof references.
