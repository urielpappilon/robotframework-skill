# Compliance / regulatory — v1 stub

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-11. See ../../../CHANGELOG.md for revision history.

**This is a stub, not a full compliance reference.** It acknowledges regulated-domain needs v1 only partially serves, points at the v1 capabilities that already help, and is honest about what v1 does not cover. The full compliance reference is deferred to v2 — **V2-3**.

## Disclaimer

Regulatory requirements vary by industry, jurisdiction, and the specific control framework your auditors apply. **Consult a compliance officer for your domain's specifics.** The patterns referenced here are starting points for test-suite hygiene compliance reviewers tend to ask about — they are **not a substitute for domain expertise** and not legal advice. If your auditor disagrees with a pattern below, the auditor wins.

## Audience

Teams working in regulated domains, including:

- **FDA / 21 CFR Part 11** — medical devices, pharmaceuticals, clinical systems, lab informatics
- **Financial / SOX** — public-company financial reporting controls, ITGC scope
- **Healthcare / HIPAA** — protected health information (PHI) handling
- **EU / GDPR** — personal data, data-subject-rights workflows
- Adjacent frameworks (PCI-DSS, ISO 27001, SOC 2) that share evidence and traceability concerns

## What v1 supports

Concrete v1 capabilities that already help in regulated contexts:

- **Tag-driven traceability** — `<tracker>:<id>` and `req:<id>` prefixes link each test to upstream tickets and requirements (`req:REQ-42`, `jira:PROJ-1234`). Cross-ref `tags.md`. When a tracker tag is present, **Rule 5** (in `../SKILL.md`) mandates a navigable link in `[Documentation]` plus a one-line requirement description — giving reviewers a forward link from test → requirement and a backward link from requirement → test.
- **Listener-based evidence capture** — ListenerV3 hooks fire deterministically on every keyword, test, and suite event; a custom listener can write a tamper-evident audit trail (append-only file, hash-chained entries, signed log lines). A **runnable production reference now ships** at [`examples/compliance/`](../../../examples/compliance/) — a SHA-256 hash-chained, append-only listener (`compliance_listener.py`) plus a chain verifier (`verify_chain.py`). Cross-ref [`listeners-and-hooks.md` Pattern D — Compliance / audit-trail listener](listeners-and-hooks.md#pattern-d--compliance--audit-trail-listener-pattern) for the hook surface, registration, and the signed-chain shape.
- **Output retention** — `output.xml` is RF's machine-readable run record. Cross-ref the observability subsection of `project-setup.md`: keep `output.xml` for **90 days minimum**. For production runs (release-gating, audited deployments), keep an **immutable archive** of `output.xml` and `log.html` in object storage with versioning and write-once retention — your auditors will ask.
- **Documentation-link-to-ticket discipline** — Rule 5 in `../SKILL.md` connects test artifact to controlled-document trail.
- **`state:` lifecycle** — `state:active|draft|obsolete|blocked` gives a reviewable status per test (cross-ref `tags.md`). `state:active` is the audit-relevant subset; `state:obsolete|blocked` documents excluded tests with traceable rationale.

## What v1 does NOT cover

The following are explicitly deferred to **v2-3** (see the v2 backlog) and are **not** addressed by v1:

- **21 CFR Part 11 electronic-signature patterns** — meaning, intent, and binding-to-record for test executions
- **Signed `output.xml` artifacts** — digital signature / hash-chain over the canonical XML record
- **SOX-specific ITGC test-control-evidence patterns** — control-objective mapping, evidence sufficiency, sample-size guidance
- **HIPAA PHI-aware test-data patterns** — PHI minimization, de-identification standards (Safe Harbor / Expert Determination), audit-trail content rules
- **GDPR data-subject-rights testing** — right-to-access, right-to-erasure, portability, consent-withdrawal workflows

If your domain requires any of the above today, v1 is not sufficient on its own — combine it with your compliance officer's guidance and the framework-specific tooling your organization already uses.

## What v2-3 will add

The hash-chained, append-only audit listener is **already built and runnable** — see [`examples/compliance/`](../../../examples/compliance/). What remains for **V2-3** (tracked is a full compliance *reference* covering the gaps above: framework-specific evidence templates, a signed-`output.xml` recipe, and a `req:` → test-coverage report. Until those land, this stub is the honest scope for the document set.
