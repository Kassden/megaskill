# Usage improvement release and rollback

Accepted 2026-12-12.

Build and verify in a separate worktree from baseline `2f6740dc664c66a795a17111c2c47f9a07afcff8`. Require independent source review, the full standard-library suite, supported protocol canary and isolated evaluation evidence. Model comparisons report actual runs and isolation limitations; deterministic protocol fixtures cannot establish model success rates.

Push the reviewed branch, require passing CI, merge its PR, then fast-forward the clean installed checkout at a handler-idle boundary. A Git fast-forward is not a filesystem-wide atomic swap. Retain the source revision, configuration hashes and task evidence. Never change host trust/enabled preferences to manufacture successful hook invocation. Read back installed HEAD and source hashes; distinguish installed source, protocol-qualified behavior, real hook binding and complete native prompt/tool/Stop coverage.

Rollback uses a clean checkout and a reviewed revert or preserved release branch at the same idle boundary. Do not discard unrelated edits, delete proof history or downgrade version 2 records. The baseline reader must reject version 2 certification while leaving records untouched; restore a compatible reader to continue. Test this against candidate-written records before activation.

Alternative rejected: hot-editing installed handlers during implementation. Isolation makes regressions reviewable before affecting concurrent users. Source/config hashes and observed hook receipts are the disconfirming checks; an absent native event remains unverified.
