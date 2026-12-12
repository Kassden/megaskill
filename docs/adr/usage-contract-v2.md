# Explicit outcome contracts and capability policy

Accepted 2026-12-12.

The usage audit found that unchanged obligation IDs lost dependency policy during reconciliation, while an executor could declare a deployed subset complete. Task schema 2 records the original request, deliverables, requirements mapped to every obligation, constraints, exclusions and required review coverage. Exact assertions and current proof still determine acceptance; metadata alone cannot certify work.

Wording reconciliation preserves unchanged policies. Semantic revisions validate before writing, show before/after fields and require explicit authority. Migration additionally requires an applied preview fingerprint. Revision snapshots preserve the previous contract and invalidate completion proof. Version 1 remains readable with its existing semantics; unknown versions fail closed. No task is silently migrated.

Native Goal calls remain agent-side host tool calls. The task stores a hash-pinned readback association matching the full objective and thread. A snapshot is evidence of a recorded readback, not a live API query or tamper-proof authentication. Native Goal continuation suppresses duplicate hook retries; it does not grant tool permissions. Manual continuation has the same nonduplication behavior.

The shared lifecycle resolver applies exact task/parent ownership. Required native closure stays strict. If the host exposes no close tool, an explicit unavailable policy permits collected completed owned children with a visible unverified-closure limitation. Active or uncollected children and foreign ownership still block completion; a handoff resolves ownership. Interrupt never means close.

Alternatives rejected: silently extending version 1, replacing dependencies with defaults, inventing closure receipts, and running simultaneous Goal/hook retry loops. They obscure compatibility or claim nonexistent host behavior. The tradeoff is explicit migration setup. Regression tests attack policy loss, stale proof, invalid migrations, wrong owners and unavailable closure. Rollback preserves version 2 records for a compatible reader; it never strips their semantics.
