# Changelog

All versions are tagged `vX.Y.Z`. Scores per version are in
[`EVAL-RESULTS.md`](EVAL-RESULTS.md).

## v0.1.14 — 2026-06-19

Adds a new `field-report` companion skill and seven real-project findings it surfaced. The headline
is `expected:fail` (red-by-design) — a test that runs and is *expected* to fail against a known
product defect, with a CI-handling contract (exclude it from the green gate and run a separate
non-blocking lane; never `robot:skip-on-failure`, never retried), an xpass conversion discipline, a
90-day review expiry, and a `flaky:true` co-presence ban enforced by the tag validator. Also: an
in-repo defect marker as a tracker-free alternative to the Rule 5 link; an "audit existing tag axes
before adding one" directive; blessed project-justified `automation:` enum extensions; an
illustrative framing for the named timeouts plus a long-running `T.BATCH` category; SPA-id stability
promoted from a caveat to a decision step; and an agent-consumption note. The `field-report` skill
turns real-project usage into a sanitized feedback report — it strips project identity before the
report leaves the machine. No existing rule was removed. Eval: no regression (see EVAL-RESULTS.md).

## v0.1.13 — 2026-06-17

Removed internal release-bookkeeping from `listeners-and-hooks.md` — backlog item-numbers and a
stale version-carry note that a public reader can't interpret. Technical guidance is unchanged:
listener overhead remains unmeasured, TMS coverage stays pointers-only, a live-RP smoke is not yet
stood up, and a chatter-grep smoke confirms the listener loads. Eval baseline unchanged from
v0.1.12 (bookkeeping-only change, cannot move scores).

## v0.1.12 — 2026-06-11

Production compliance / audit-trail listener — a real, tested SHA-256 hash-chained,
append-only listener plus a chain verifier (run and verify a tamper-evident audit
trail, not just read pseudocode). Also: a V2 listener-API variant, a KMS-signed
checkpoint backend, stacked-listener and air-gapped container examples, a Slack/Teams
notification pattern, a corrected dashboard-listener mTLS posture, and two honest
empirical updates. No rule changes — the 16-rule set and deprecation map are unchanged.

## v0.1.11 — 2026-05-30

Corrected a ReportPortal endpoint in the reference docs, empirically verified the
keyword-aggregation claim, and five documentation improvements across the dashboard,
listeners, and compliance references. No rule changes.

## v0.1.10 — 2026-05-29

Hardened the contributor and release-process experience; no end-user rule or content
changes.

## v0.1.9 — 2026-05-25

Made the v0.1.8 patterns mechanically self-checking in CI (link checks, a mock
ReportPortal smoke, and container builds).

## v0.1.8 — 2026-05-24

Three audience-facing changes: assertion-evidence capture guidance, the
library-layering model, and sharper locator advice.

## v0.1.7 — 2026-05-16

Corrected the robotframework-dashboard description and the reporting / rebot guidance.

## v0.1.6 — 2026-05-15

Added parallel-output merging, pabot auto-merge recovery, and cross-run flake tracking,
plus a load-bearing rule on post-processing discipline.

## v0.1.5 — 2026-05-12

Loose-ends cleanup (an eval-methodology gap and an enum ambiguity) before v0.2 work.

## v0.1.4 — 2026-05-11

Tightened the Rule 7 reflex-cue so the rule fires more reliably.

## v0.1.3 — 2026-05-11

Post-re-run polish: small metric/checklist fixes and a documentation clarification.

## v0.1.2 — 2026-05-11

Widened rule triggers so rules fire even when a prompt's framing is indirect.

## v0.1.1 — 2026-05-10

Folded in agentic-review findings — `validate_tags.py` bug fixes and documentation
discipline improvements.

## v0.1.0 — 2026-05-10

Initial v1 release.
