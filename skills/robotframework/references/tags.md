# Tags — taxonomy, reserved tags, carrier convention, Manual prefix

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-12. See ../../../CHANGELOG.md for revision history.

Canonical tag taxonomy, reserved `robot:*` tags, CLI selection grammar, `pattern:carrier` rules, the `Manual:` keyword prefix, flake-tag policy, the exploratory→regression conversion workflow, and the v1 validator script. This file is the source of truth summarized in `../SKILL.md` Tags section. Cross-refs: `parallel-and-flake.md` (carrier banned from Pabot, perf-retry exclusion), `perf-boundary.md` (`kind:perf` gating), `libraries.md` (Dialogs / CI-incompatibility), `project-setup.md` (pre-commit wiring).

## Mandatory baseline

- `id:<unique>` — test identity, one per test, no duplicates. **Uniqueness scope = repo.** Format `id:<a>.<g>.<n>` (e.g. `id:5.2.1`) recommended but not strictly enforced — what matters is that no two tests share an `id:`.
- `state:active|draft|obsolete|blocked` — lifecycle. **State takes precedence over all other tags.** `state:obsolete|blocked` excludes from any run regardless of other tags; `state:draft` runs only on opt-in (`--include state:draft`); `state:active` is the default-runnable state.

## Recommended (always)

- `automation:<subset>` — `{automated, manual, hybrid, planned}` is the **starting set**; pick only the values the project actually exercises. **`state:draft` REQUIRES `automation:`** to indicate intent (planned automation, manual exploratory, etc.). Picking values you don't exercise is enum bloat — the validator does not flag it, but reviewers should.

  A project **may add a value** that reflects a real distinction its suite exercises **and that the existing values don't cover**. Guardrails: introduce a new value only in a PR that includes a test using it; "pick only what you exercise" applies to extensions too.

  **Example of a justified extension — `automation:attended`:** a flow that runs automated but requires a human to *authorize* each run (e.g. a release-gate that executes all steps unattended but blocks at the start until an operator explicitly approves). This is distinct from `hybrid`: `hybrid` is an otherwise-automated flow with one or more `Manual:` steps embedded *inside* the flow — the manual action is a step, not an authorization gate. If your project already uses `hybrid` for both patterns, the two meanings are conflated and reporting loses the distinction. `automation:attended` captures "fully automated steps, human-authorized trigger" without inheriting `hybrid`'s CI-exclusion semantics. Do **not** introduce `automation:attended` as a synonym for `hybrid` — coin it only when the authorization-gate pattern is genuinely present and distinct.

  - `automated` — runs unattended in CI.
  - `manual` — entirely human-driven; never runs unattended.
  - `hybrid` — has at least one manual step (Dialogs / paper-receipt verification / data-warehouse-style hours-later check) embedded in an otherwise automated flow. **Behaves like `manual` for CI gating** — cannot run unattended, must be excluded from headless CI (`--exclude automation:manualORhybrid` is the canonical filter when both are in use). Distinct from `manual` for reporting: hybrid tests carry value as "automated except for step X" and reviewers should push back on the manual step before accepting that it can't be automated.
  - `planned` — automation intended but not yet written. Pairs with `state:draft`.
- `owner:<handle>` — triage routing. Single owner per test (a team handle is fine; an unassigned test is unowned).

## Recommended (mandatory when applicable)

When the project integrates with any tracker, the matching prefix is mandatory on every test:

| Prefix | Meaning |
|---|---|
| `jira:PROJ-1234` | Jira issue |
| `defect:BUG-99` | Defect tracker (or an in-repo slug — see §In-repo defect marker) |
| `epic:E-12` | Epic |
| `tcid:<id>` | TestRail case ID |
| `xray:<id>` | Xray |
| `zephyr:<id>` | Zephyr Scale |
| `req:<id>` | Upstream requirement, when separate from the ticket |

When a tracker tag is present, `[Documentation]` MUST carry a navigable link + a one-line requirement description (per `../SKILL.md` Rule 5):

    [Documentation]    [PROJ-1234](https://example.atlassian.net/browse/PROJ-1234) — User can reset password via emailed link.

### In-repo defect marker (no external tracker)

In a tracker-less project, defects are recorded in a `defects/` directory at repo root (alongside `tests/`), one file per defect: `defects/<slug>.md`. The tag `defect:<slug>` points at that record.

**Value-shape convention:** tracker IDs are uppercase-with-dash (`defect:BUG-99`); in-repo slugs are lowercase-hyphenated (`defect:order-total-rounding`). The shape disambiguates at a glance.

**Mixed project (tracker *and* in-repo):** use `defect-local:<slug>` for in-repo markers so the two namespaces stay unambiguous. Pure tracker-only projects use `defect:` as-is.

**Record schema** — create `defects/<slug>.md` with this template:

    # <slug>
    symptom: <one line>
    asserting tests: <id:...>[, <id:...>]
    status: open            # open | fixed
    owner: <handle>
    filed: <YYYY-MM-DD>
    observed-on: <SUT version>
    fixed-when: <observable criterion>

**Creation order:** `defects/<slug>.md` MUST be committed in the **same PR** as the first test that carries its tag. No dangling links.

**Lifecycle:**

- Multiple asserting tests → list all their `id:` values in `asserting tests:`; update the list in the same PR that adds or removes a linked test.
- When the asserting test goes green (defect fixed), the conversion PR flips `status: fixed`. Do not delete the record — it is historical evidence.

## NFR slices (recommended for non-functional concerns)

- `nfr:perf`, `nfr:security`, `nfr:a11y`, `nfr:load`, `nfr:soak`, `nfr:reliability` — orthogonal slices for non-functional coverage; a test may carry one.
- `kind:perf` (or `pattern:perf`) — excludes the test from default CI runs; gated behind explicit `--include kind:perf`. **Retry / rerun logic MUST NOT apply to `kind:perf` tests** — perf failures are signal, not noise. Cross-refs: `parallel-and-flake.md`, `perf-boundary.md`.

## Extensions (project-specific, mentioned not enforced)

Before adding a classification axis in a project, detect the suite's existing axes and reuse a matching one; introduce a new axis only when none exists. When introducing one, **surface a notice to the user and obtain explicit confirmation.** To enumerate existing prefixes: `grep -rhoE '\b[a-z]+:' tests/ | sort -u`.

- `tier:` — smoke / regression / e2e (or project-specific values)
- `priority:` — major / medium / stretch (renamed from `prio:`)
- `risk:` — `r1`..`r5`
- `capability:`, `feature-group:` — domain slicing
- `env:` — dev / uat / any
- `data:` — seeded / scratch / ephemeral
- `flaky:true`, `noncon:true` — quarantine flags (see flake-tag policy below)
- `path:happy | path:negative` — **strongly recommended for API regression suites** and any suite where negative-path coverage matters. SKILL.md Rule 14 says negative paths are first-class; the `path:` tag is how you slice them in reports and CI. An API regression suite should carry a `path:negative` tag on every test that asserts a 4xx / 5xx / expired-auth / invalid-input scenario. Run negative paths separately when iterating on error-message changes (`--include path:negative`), and together with happy paths in nightly (`--exclude path:negative` is wrong — you want both). (see the axis-audit note above before adding `path:` if the suite already slices happy/negative another way).

## State precedence (the precedence rule)

`state:` overrides every other tag. The three deterministic effects:

- `state:obsolete|blocked` — excluded from any run regardless of `--include` filters. Obsolete = retired; blocked = waiting on a defect / dependency.
- `state:draft` — runs only on opt-in (`--include state:draft`). Default CI runs skip drafts.
- `state:active` — default-runnable.

`expected:fail` is a complement to `state:active`, not to `state:blocked` — see `### expected:fail (red-by-design)`.

## Reserved `robot:*` tags

Robot Framework reserves the `robot:*` namespace for built-in execution semantics. These are not project-defined.

| Tag | Effect |
|---|---|
| `robot:skip` | Skip this test / suite |
| `robot:skip-on-failure` | Mark failure as skip (replaces old `--noncritical`) |
| `robot:exclude` | Pre-filter out at parse time |
| `robot:continue-on-failure` | Continuable failures inside this test / keyword |
| `robot:recursive-continue-on-failure` | Same, applied to nested keywords |
| `robot:stop-on-failure` | Stop immediately on failure |
| `robot:recursive-stop-on-failure` | Same, nested |
| `robot:flatten` | Flatten this keyword's children in log / report |
| `robot:private` | Resource keyword not meant for outside use; warns when called externally |
| `robot:no-dry-run` | Run normally even under `--dryrun` |
| `robot:exit` | Sentinel set when `--exitonfailure` triggered |

## CLI selection grammar

Logical operators on `--include` / `--exclude` filters:

    --include "smokeANDapi"        # AND
    --exclude "slowORflaky"        # OR
    --include "stateNOTdraft"      # NOT
    --include "tier:smoke*"        # glob — *, ?, [abc] all supported

Per-test removal via `[Tags]    -<tag>` opts out of an inherited `Test Tags` block — useful when one test in a suite must drop a suite-wide tag (e.g. dropping `tier:regression` from a quick smoke probe within a regression suite).

## Carrier-test convention (Rule 2 escape valve)

`pattern:carrier` marks an order-dependent flow — the documented escape valve from the order-independence rule. Constraints:

- **Max one carrier flow per file**, suite-level cleanup.
- **Excluded from default Pabot sharding** — require explicit `--include pattern:carrier` to run.
- Must carry `defect:<id>` or `jira:<id>` linkage **and** a named `owner:`.
- `state:active` only on the carrier-flow tests; **non-carrier tests in the same file MUST NOT depend on the carrier's state.**
- Anti-abuse: violations are caught by the tag-taxonomy validator (below).

Carrier exists for high-visibility E2E culprit-finding flows where step ordering carries diagnostic value. It is not a license for ordinary order-dependence.

## `Manual:` keyword prefix convention (manual / hybrid suites)

Manual or planned-manual steps wrap a Dialogs keyword behind a keyword whose name starts with `Manual:`. **`Dialogs.Pause Execution` is the canonical primitive** — a single OK button, no value capture, runs until the human clicks. Use `Dialogs.Get Value From User` only when the test must capture a value (PII confirmation, OTP, free-form note); use `Dialogs.Get Selection From User` when the manual outcome is one of N choices. Default to `Pause Execution`:

    Manual: Verify Receipt Looks Correct
        Dialogs.Pause Execution    Inspect the receipt PDF; press OK if header / total / tax look correct.

    Manual: Confirm OTP From SMS
        ${otp}=    Dialogs.Get Value From User    Enter the 6-digit OTP from your phone

    Manual: Pick Shipping Method
        ${choice}=    Dialogs.Get Selection From User    Which shipping method?    Standard    Express    Overnight

Two reasons for the prefix:

1. **Grep-visible.** A `grep -rn '^Manual:' resources/` enumerates every manual step in the suite — auditable, not buried.
2. **CI-skippable.** Pair with `automation:manual` (fully-manual test) or `automation:hybrid` (otherwise-automated test with one or more `Manual:` steps) on owning tests. Either tag excludes the test from headless CI — use `--exclude automation:manualORhybrid` when both are in use, or `--exclude automation:manual` if your project picked only `manual`. The Dialogs library is CI-incompatible by design — see `libraries.md` Dialogs entry.

**Rename-on-automation contract.** When a `Manual: <action>` keyword body is replaced with real RF-driven calls, the keyword is renamed in the **same PR** to drop the prefix. One mechanical sweep through callers — easy to review, no stale `Manual:` callers left dangling.

## Flake-tag policy

`flaky:true` requires **both**:

- `defect:<id>` linkage (or `jira:<id>`).
- A review date in `[Documentation]`, e.g. `[Documentation]    flaky: review by 2026-08-01`.

Flake without ticket linkage is broken, not flaky — fix it; reject the `flaky:true` tag at lint time.

**Expiry: 90 days.** Tags older than 90 days without resolution must be re-evaluated — move to `state:blocked` until the underlying defect is fixed, or fix it. Quarterly audits surface stale entries via the review-date field. Cross-ref `../SKILL.md` Rule 15.

### expected:fail (red-by-design)

`expected:fail` marks a test that is `state:active` and **runs**; it asserts the correct behavior against a **known product defect**, so it is **expected to fail** until the defect is fixed. Required companions: `defect:<id>` linkage (tracker or in-repo — see the tracker-prefix table under `## Recommended (mandatory when applicable)`) and a **review date** in `[Documentation]` (same requirement as `flaky:true`).

**Discriminator vs `state:blocked`:** Use `expected:fail` when the test is correct and its red proves the product is broken; use `state:blocked` when the test itself is wrong/blocked, or when the defect prevents the test from *reaching its assertion* (e.g. a crash that kills the runner). `expected:fail` requires the test to reach its assertion.

**Orthogonality:** `state:` governs run-inclusion; `expected:fail` governs failure-classification within a run — orthogonal axes, not competing precedences.

**`automation:hybrid` interaction:** `expected:fail` composes with `automation:hybrid`. The `automation:hybrid` CI-exclusion takes precedence — the test is still not run headless. The `expected:fail` tag is preserved so intent survives until the test runs manually or in a hybrid-capable environment.

**Abuse prevention:** requires a review date in `[Documentation]` + a **90-day max age**. Past that, re-evaluate: escalate the defect, move to `state:blocked`, or obsolete the test. Mirrors `flaky:true` expiry policy.

**Never:**
- Retry an `expected:fail` test.
- Tag it `flaky:true`. **`expected:fail` and `flaky:true` MUST NOT co-occur** — a known-defect test that also fails non-deterministically is not understood; investigate. (Mirrors `perf-boundary.md`'s "`flaky:true` must NOT appear alongside `kind:perf`.")
- Weaken the assertion to make it green on the bug.

Example (the `[Documentation]` carries the defect link + the review date):

    [Tags]    id:7.3.1    state:active    expected:fail    defect:order-total-rounding    owner:cart-team
    [Documentation]    defects/order-total-rounding.md — Cart total off by a cent on 3-for-2; review by 2026-09-17

#### CI handling

`expected:fail` tests run and fail by design. To keep the build indicator honest:

- **Exclude from the green gate:** `--exclude expected:fail`. A raw `output.xml` cannot tell an expected red from a regression — mixing them corrupts the gate signal.
- **Run a separate non-blocking lane:** `--include expected:fail` for visibility. Same isolation shape as `kind:perf` (cross-ref `perf-boundary.md`).
- **Do not** use `robot:skip-on-failure` — it hides the red.
- **Exclude from pabot `--rerunfailed`** — a known-failing test that re-runs on failure becomes an infinite-rerun candidate; exclude it explicitly.

#### Going green (xpass)

A green `expected:fail` test is the defect-fixed signal **only after verifying the defect is actually resolved** (not masked). Rules for conversion:

- Don't convert on a single lucky run.
- The conversion PR is **owned by whoever merges the defect fix** and in one PR drops `expected:fail` + the defect link (and flips the in-repo record to `status: fixed`). The PR references the fix.
- Multiple tests on one defect convert independently.
- **Until xpass tooling lands, run a manual post-CI scan** — flag any `expected:fail`-tagged test whose `output.xml` `<test>` element has `status="PASS"`.
- If an `expected:fail` test is slow, prefer moving it to `state:blocked` rather than leaving it in a long-running non-blocking lane.

## Exploratory → regression conversion workflow

When a manual exploratory run finds a bug, the test enters the codebase as:

    [Tags]    id:<n>    state:draft    automation:planned    defect:<id>    owner:<qa-handle>

Once an automation engineer implements it:

1. `state:draft` → `state:active`
2. `automation:planned` → `automation:automated`
3. `[Documentation]` updated — drop the "manual finding" note, keep the navigable defect link.

Same PR; one diff; reviewable as a single conversion.

## Tag-taxonomy validator (v1)

A minimal Python script at `skills/robotframework/scripts/validate_tags.py` (pattern adapted from a prior project's validation script). Validates:

- `id:` uniqueness across repo.
- `state:` enum membership (`active|draft|obsolete|blocked`).
- `state:draft` REQUIRES `automation:`.
- `pattern:carrier` constraints (≤1 per file, has `defect:` / `jira:`, has `owner:`).

Wired as a `pre-commit` hook — see `project-setup.md`. Full automation (broader enum coverage, fix-up suggestions) is deferred to v2 (V2-1 eval harness).
