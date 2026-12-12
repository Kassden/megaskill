# Review assurance and original-request coverage

Accepted 2026-12-12.

A caller could previously invent an independent reviewer name in a passing report. Version 1 reports remain explicitly caller-attested. Version 2 review assertions require an observed native session result, as does a version 1 assertion explicitly requesting observed assurance.

The reviewer reads the original request and explicit scope changes, not only an executor-written specification. Its final structured result identifies the task, requirement IDs, review dimensions, rationale and hashes of inspected source inputs. A report links the exact native final-result line, source prefix length and SHA-256. Validation checks child lineage, nonexecutor identity, the actual returned values, full requested coverage and current input hashes. Appended follow-up records do not invalidate the pinned prefix; altered reviewed bytes do.

This detects ordinary invented identities, unrelated reviews, altered verdicts and narrower numerical-only approvals. Local logs and hashes are not cryptographic authentication against a malicious local writer. The session-log root override exists for isolated fixtures and alternative host layouts; callers must retain the actual host source when claiming observed runtime evidence. Missing host evidence leaves observed review unmet.

Alternatives rejected: an `observed=true` flag, trusting a registry label alone, and treating any numerical PASS as presentation/domain review. The extra source lookup costs work but is justified for substantive execution; small reversible edits need proportionate checks. Tests exercise genuine synthetic lineage fixtures and each rejection condition; these test fixtures are never presented as live native receipts.
