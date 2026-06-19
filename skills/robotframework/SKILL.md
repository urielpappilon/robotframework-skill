---
name: robotframework
description: Opinionated Robot Framework best-practices guide for writing and maintaining RF tests, libraries, and resources. Covers RF 7+ syntax, test design, locator strategy, deprecation migration, parallel/flake handling, and library architecture. Use when editing .robot/.resource files, modernizing legacy RF syntax, or designing custom RF libraries.
---

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x · robotframework-dashboard 1.9.x
> Last reviewed: 2026-05-29. See ../../CHANGELOG.md for revision history.

## Activation

**Use this skill when:**
- Editing or authoring `.robot`, `.resource`, or RF Python library files
- Modernizing legacy RF syntax (RF 4 / 5 → 7+)
- Designing a custom RF test library or page-object architecture
- Setting up Robocop / robotidy / `robot.args` conventions
- Choosing a locator strategy or library (Browser vs SeleniumLibrary etc.)
- Designing a tag taxonomy for a test suite
- Diagnosing flake or designing parallel-safe tests

**Skip this skill when:**
- Working on `pytest` / `unittest` / Python-only test code
- Working on Cypress / Playwright (pure JS / TS) tests
- Editing application code (the SUT) rather than the test code
- General-purpose Python that happens to live near a test suite

## Architecture (the mental model)

The canonical Robot Framework stack (from the acceptance-driven testing materials):

    +--------------------------+
    |        Test Data         |
    +-------------+------------+
                  |  Test data syntax (.robot / .resource)
    +-------------v------------+
    |     Robot Framework      |
    +-------------+------------+
                  |  Test library API (@keyword / Dynamic / Hybrid)
    +-------------v------------+
    |  Test Libraries / Tools  |
    +-------------+------------+
                  |  Application interfaces (HTTP, DB, drivers...)
    +-------------v------------+
    |    System Under Test     |
    +--------------------------+

Within "Test Libraries", the 4-layer hierarchy that all "where does this logic live?" decisions resolve against:

    Layer 4 - Resources (.resource aggregators, occasional)
                  ^
    Layer 3 - Product library (business actions: Place Order, Approve Refund)
                  ^
    Layer 2 - Extension library (project-specific SUT helpers, custom JS, retry shims)
                  ^
    Layer 1 - Base library (Browser, SeleniumLibrary, RESTinstance, RequestsLibrary, Appium...)
                  ^
              System Under Test

    [side track] Remote library - deployed on SUT host or another machine, when
    in-process / hardware / mainframe access is required from the test runner.

Test data is **not a fifth layer** — it is the consumer that orchestrates through layers 1–4. Full incremental adoption path (Phase 0 → Phase 3) lives in `references/library-design.md`.

## Test-type matrix

**Pyramid posture** — API + DB layers carry the assertion-rich business logic; the UI layer asserts UX behavior, not business rules; NFR (perf / security / a11y / load / soak / reliability) is sliced out by `kind:` / `nfr:` tags and runs on dedicated infra, not as part of every CI run.

| Rule / area | UI | API | DB | Desktop | Mobile | NFR |
|---|---|---|---|---|---|---|
| No `Sleep` for sync | yes | yes | yes | yes | yes | yes |
| Order-independent | yes | yes | yes | yes | yes | yes |
| Cleanup in `[Teardown]` (resilient) | yes | yes | yes | yes | yes | yes |
| Variable casing | yes | yes | yes | yes | yes | yes |
| Tags + tracker-link docs | yes | yes | yes | yes | yes | yes |
| Prose-readable, cyclomatic ≈ 1 | yes | yes | yes | yes | yes | yes |
| Logic in libraries (4-layer) | yes | yes | yes | yes | yes | yes |
| Browser default for new web | UI only | — | — | — | — | — |
| Locator priority list | yes | — | — | partial (UIA) | mobile-specific (`locators.md` / Appium entry) | scope-dependent |
| ≤10-step soft cap | component / simple | unit-style | partial | yes | yes | n/a |
| No comments in `.robot` | yes | yes | yes | yes | yes | yes |
| Modern syntax (RF 7+) | yes | yes | yes | yes | yes | yes |
| Tight assertions | yes (UX) | yes (contract) | yes (state) | yes | yes | yes (SLA) |
| Negative paths first-class | yes | yes (4xx/5xx) | yes (constraint) | yes | yes | yes (degradation) |
| Retry forbidden | — | — | — | — | — | yes (perf) |

Mobile-locator deep dive is v2 (V2-2 in the backlog); start from the AppiumLibrary entry in `references/libraries.md`.

## Load-bearing rules

1. **No `Sleep` for synchronization.** Use `Wait Until ...` polling keywords (library-native: `Wait For Elements State`, `Wait Until Element Is Visible`, etc.) or `Wait Until Keyword Succeeds` for whole-keyword retry. `Sleep` is acceptable only as a deliberate pacing throttle (e.g. rate-limited API), and never as a fix for "flake".

2. **Tests are order-independent.** Two narrowly-scoped exceptions, both **tag-gated** so the carve-out is visible: (a) `pattern:carrier` for high-visibility E2E culprit-finding flows — **max one carrier flow per file**, suite-level cleanup, **banned from default Pabot sharding** (require explicit `--include pattern:carrier`), **must carry `defect:<id>` or `jira:<id>` plus a named `owner:`**; (b) conditional create-if-missing setup with suite-level cleanup — preferred over fail-on-exists for shared scarce fixtures. Full carrier convention in `references/tags.md`.

3. **Cleanup always in `[Teardown]`, never inline. Teardown chains must be resilient.** Wrap each cleanup step in `TRY/EXCEPT` (or `Run Keyword And Ignore Error`) so a failure in step 1 does not skip step 2. The test fails on any teardown error, but all cleanups still attempt. Bailing on the first failure leaks state into the next run.

4. **Variable casing is semantic.** `${UPPER}` = global / suite / test scope (anything that outlives the keyword). `${lower}` = local variable or keyword argument. Mixed-case is reserved for class-style library references. The casing carries scope, not aesthetic preference.

5. **`[Tags]` for categorization, not `[Documentation]`.** When a tracker tag is present (`jira:`, `defect:`, `epic:`, `tcid:`, `xray:`, `zephyr:`, `req:`), `[Documentation]` **MUST** carry a navigable link to that ticket plus a one-line requirement description. Format: `[Documentation]    [PROJ-1234](url) — <one-line requirement>`. When an in-repo defect marker is used instead (`defect:<slug>` or `defect-local:<slug>` in a mixed project), `[Documentation]` carries a **root-anchored relative path** to `defects/<slug>.md` — navigable from the repo and code host, but **not** clickable in `log.html` (RF `[Documentation]` renders as plain text; filesystem paths are not linkified). Format: `[Documentation]    defects/order-total-rounding.md — Cart total off by a cent on 3-for-2.` Without any tracker or in-repo tag, `[Documentation]` defaults to absent.

6. **Tests read as human-readable prose.** Cyclomatic complexity measured down to the library boundary, target ≈ 1; small deviations OK. No `FOR` / `IF` / `${var}=` assignments in test bodies — that logic belongs in a library keyword. **Stakeholder-readable names**: not `TC_001_Login_Test`, but `Login With Valid Credentials Redirects To Dashboard`. The test name is the first thing a non-developer reads; treat it as production prose.

7. **Logic lives in libraries (4-layer architecture).** Base → Extension → Product → Resources. Resource files aggregate occasional business-action compositions; test data orchestrates. **Wrapping a third-party stateful client (e.g. `pyfoobar.Client(host, token)`) is canonical Layer 2 — Extension; credentials/tokens must NOT be accepted as keyword arguments** (RF logs every call's args to `output.xml` / `log.html` — read the secret inside the library from env / vault instead). Don't build all 4 layers on day 1 — Phase 0–3 adoption path, per-worker scope rules, and the credentials-in-args mitigation menu all live in `references/library-design.md`.

8. **Browser library is the default for new web work.** Reach for `SeleniumLibrary` only when real-WebDriver fidelity, compliance posture, legacy Selenium Grid, or browsers Playwright does not target (e.g. IE) make it necessary. Mixing the two libraries in the same suite is an anti-pattern. See `references/libraries.md` for the SeleniumLibrary entry, IE-mode notes, and the library-prefix-syntax table.

9. **Locator priority is stability-weighted (stability 0.7, resolution-speed 0.3).** Priority: `id=` (WCAG-unique, verified-stable) → role / aria-label scoped via short XPath nest → `data-testid` (only with team discipline) → other CSS → text → generic XPath. **SPA caveat**: framework-generated `id`s like `:r3:` or `mui-1234` (React / Vue / Angular / Material UI) regenerate per render and are NOT stable — verify ID stability across renders before relying. Full framework + SPA detection in `references/locators.md`.

10. **Soft step cap of ~10 per test for component and simple integration tests.** End-to-end tests are exempt. Single-file suite test cap ~10 applies to leaf suites; parent suites that compose children freely are fine. Hitting the cap is a signal to extract a Product-layer keyword, not to add a comment.

11. **No comments in `.robot` files.** Use self-explanatory keyword names or `[Documentation]`. Sole exception: a short-lived task-tracker marker tied to a ticket (e.g. `# jira:PROJ-123 — short-lived workaround, remove with PROJ-456`). If a comment feels necessary, the keyword name is wrong — rename it.

12. **Default to explicit `RETURN` for value passing.** `Set Test/Suite/Global Variable` is allowed only during legacy-code transition periods, never in a greenfield production test. Same applies to `VAR scope=...` over `Set * Variable`. The implicit-mutation pattern is a Python-side hidden-coupling source.

13. **Assertions are as tight as the spec allows.** Prefer `Should Be Equal` over `Should Contain`; prefer `Should Be Equal As Strings` over `Should Match` when the value is fixed; reserve loose matchers (`Should Match`, `Should Match Regexp`, `Should Contain`) for inputs that the spec says vary. **The spec is the authority on tightness** — do not fabricate exact text to satisfy a tight matcher. Side-by-side: spec says *"shows `Welcome, ${user}` on the dashboard"* → `Should Be Equal    ${greeting}    Welcome, ${user}` (tight). Spec says *"shows a Welcome greeting"* (no exact wording) → `Should Contain    ${greeting}    Welcome` (the tightest the spec literally requires). If you find yourself inventing text to make the tight form work, the spec needs clarification — surface that to the user. **Assert on observable behavior, not implementation** — UI chrome you don't own (theme classes, layout containers) is not your assertion target. Type-strict gotcha: `Should Be Equal` requires same type; use `As Strings` / `As Numbers` for cross-type comparisons.

14. **Negative paths are first-class.** For every happy-path test, ask "what unhappy paths exist?" — invalid input, boundary values (off-by-one, empty, max, unicode, null), 4xx / 5xx API responses, expired auth, partial-failure rollback. Use `Run Keyword And Expect Error    pattern    Kw    args` with **specific** expected error messages (not bare `*`). Negative tests carry the same rule discipline as positive tests.

15. **Flake has expiry.** This rule fires on BOTH directions: **designing** a `flaky:true`-tagged test AND **diagnosing** an existing flaky test (any prompt mentioning "flaky", "intermittent", "fails ~N% of the time"). The `flaky:true` tag requires both `defect:<id>` and a review date in `[Documentation]`. Flake without ticket linkage is broken, not flaky — fix it. `>50%` pass-on-retry rate triggers an automatic STOP-RETRY rule: move from retry to fix. Retry MUST NOT be applied to `kind:perf` tests — perf failures are signal, not noise. Likewise, retry/flake handling MUST NOT be applied to `expected:fail` tests — their failure is deterministic, known-defect signal, not flake; never tag them `flaky:true` (the two MUST NOT co-occur). See `references/tags.md` §expected:fail. Tags older than 90 days without resolution must be re-evaluated (move to `state:blocked` or fix). When fixing a flake, do NOT slap `flaky:true` as a shortcut — diagnose the cause first (cross-ref `references/parallel-and-flake.md` decision tree).

16. **Post-processing artifacts go through rebot, not manual edits.** `output.xml` is the canonical record of a test run — don't hand-edit it to mask failures, rewrite timing, or fudge stats. Run `rebot` to re-derive `report.html` / `log.html` from a kept `output.xml`. The two combination modes are NOT interchangeable: `rebot A.xml B.xml` (default, no flag) produces PEER top-level suites for cross-run aggregation; `rebot --merge A.xml B.xml` OVERWRITES A's results at matching test paths with B's (rerun pattern, last-input-wins). Picking the wrong mode ships a wrong report to stakeholders. Detail in `references/rebot.md`.

## Modern syntax (use these, never the legacy forms)

| Deprecated | Modern | Since |
|---|---|---|
| `[Return]    ${x}` | `RETURN    ${x}` | RF 5 |
| `Run Keyword If    ${cond}    Kw` | `IF    ${cond}    Kw` block or inline | RF 4–5 |
| `Run Keyword Unless    ${cond}    Kw` | `IF    not ${cond}    Kw` | RF 5 |
| `: FOR ...` with `\` continuation | `FOR ... END` block | RF 3.1 |
| `Exit For Loop` / `Continue For Loop` (and `... If`) | `BREAK` / `CONTINUE` | RF 5 |
| `Set Test/Suite/Global Variable` | `VAR    ${x}    v    scope=...` | RF 7 (transition acceptable) |
| `Force Tags` / `Default Tags` (suite-level) | `Test Tags` | RF 6 / 7 |
| `Library X    WITH NAME    Y` | `Library X    AS    Y` | RF 6 |
| `Run Keyword And Ignore Error` + status check | `TRY/EXCEPT/FINALLY` block | RF 5 |
| `Run Keyword And Return Status` for control flow | `TRY/EXCEPT` returning a boolean | RF 5 |

Full deprecation map and migration recipes → `references/migration.md`.

## Locators (summary)

Stability-weighted (0.7) over resolution speed (0.3); speed weight rises only on retro stacks with strict element-resolution gates. Priority list:

1. `id=` — WCAG H93 unique; fastest stable selector. **Verify ID stability** before relying on SPAs.
2. Role / aria-label, scoped via a short XPath nest into a form / region container when duplication risk exists.
3. `data-testid` — community convention only, not WCAG-enforced; stable only if the team treats it as a contract.
4. Other CSS (class combinations, attribute selectors).
5. Plain text content — fragile to copy edits.
6. Generic XPath without a semantic anchor — last resort.

**Library-prefix gotcha** — frequent copy-paste error: Browser library uses `css=` / `xpath=` / `id=` / `text=`; SeleniumLibrary uses `css:` / `xpath:` / `id:` / `link:`. Audit the prefix syntax when copying selectors between libraries.

Full priority framework, role-based exact-vs-regex, shadow DOM / iframes / closed-shadow workarounds, the `tid()` chokepoint pattern, and named-timeout default values → `references/locators.md`.

## Synchronization & flake (summary)

- **No `Sleep`** for synchronization — see Rule 1.
- **`Wait Until Keyword Succeeds    N x    timeout    Kw    args`** for whole-keyword retry. Use `strict:` modifier when you want a single canonical failure rather than an aggregated one.
- **Named timeout categories** — name the intent so the duration can be retuned centrally:
  - `T.OPTIONAL = 1s` — best-effort presence check; missing is OK
  - `T.DEFAULT = 5s` — generic action / assertion
  - `T.PAINT = 2s` — single-frame UI paint
  - `T.HYDRATE = 8s` — SPA component mount / first interactive
  - `T.AUTH = 20s` — SSO redirect chain, OAuth, MFA prompts
  - `T.BATCH = (project-defined)` — long-running async / ETL / batch; manual retune only; a perf-boundary concern (`references/perf-boundary.md`)
- **Retune playbook**: track p99 timing per category in CI; raise the category default when p99 sustains within 80% of the cap for 7+ consecutive days. Retune at the category level, never per-test.

Full Pabot mechanics, flake decision tree, browser-context isolation, DB tenancy, grid throttling, and the perf-retry-forbidden callout → `references/parallel-and-flake.md`.

## Tags (summary)

**Mandatory baseline**:
- `id:<unique>` — repo-wide uniqueness; format `id:<a>.<g>.<n>` recommended, not enforced.
- `state:active|draft|obsolete|blocked` — lifecycle. `state:obsolete|blocked` excludes from any run regardless of other tags; `state:draft` runs only on opt-in (`--include state:draft`).

**Recommended (always)**:
- `automation:<subset>` — project picks values from `{automated, manual, hybrid, planned}`. **`state:draft` REQUIRES `automation:`** to indicate intent. `hybrid` covers tests with manual steps embedded in otherwise-automated flows and behaves like `manual` for CI gating. Projects MAY add a justified value beyond the standard set (full semantics in `references/tags.md`).
- `owner:<handle>` — triage routing.

**Recommended (mandatory when applicable)**:
- `<tracker>:<id>` — `jira:`, `defect:`, `epic:`, `tcid:` (TestRail), `xray:`, `zephyr:`, `req:`. When a tracker tag is present, Rule 5 mandates a navigable link in `[Documentation]`.

**NFR slices**: `nfr:perf`, `nfr:security`, `nfr:a11y`, `nfr:load`, `nfr:soak`, `nfr:reliability`. Plus `kind:perf` (or `pattern:perf`) for tests excluded from default CI runs; gated behind explicit `--include kind:perf`.

**Extensions (project-specific, mentioned not enforced)**: `tier:` (smoke / regression / e2e), `priority:` (renamed from `prio:`), `risk:` (r1..r5), `capability:`, `feature-group:`, `env:`, `data:`, `flaky:true`, `noncon:true`.
- `expected:fail` — runs and is expected to fail against a known product defect; never retry/flaky/green (`references/tags.md`).

Before adding a tag axis, audit existing axes and reuse a match — `references/tags.md`.

Full taxonomy, reserved `robot:*` tags, `pattern:carrier` constraints, `Manual:` keyword prefix convention, the exploratory-to-regression workflow, and the v1 tag-taxonomy validator script → `references/tags.md`.

## Library architecture (summary)

Recap (full content in `references/library-design.md`):

- **Layer 1 — Base library**: community primitives (Browser / SeleniumLibrary / RESTinstance / RequestsLibrary / AppiumLibrary).
- **Layer 2 — Extension library**: project-specific low-level SUT helpers on top of Layer 1.
- **Layer 3 — Product library**: business-action keywords (`Place Order`, `Approve Refund`) on top of Layer 2.
- **Layer 4 — Resources**: occasional `.resource` aggregators composing Layer 3 actions into named flows.
- **Remote library** — side track for SUT-host / hardware / mainframe execution.

Phase 0 (1 base + flat resources) → Phase 1 (extract Product when business actions repeat) → Phase 2 (Extension when 3+ Product keywords need the same low-level shim) → Phase 3 (base class with `__init_subclass__` wrapping only at ≥10 page objects with a cross-cutting concern). Don't skip phases.

Listener V3 patterns and the `BuiltIn()` escape hatch (`get_library_instance`, `replace_variables`, `set_local_variable`) live in `references/listeners-and-hooks.md`. The library-vs-resource decision matrix and DynamicCore composition live in `references/library-design.md`.

## Tooling

- **`robotidy`** — mandatory formatter. Default ruleset unless a project's `pyproject.toml` / `.robotidy` overrides. Respect project-level configuration.
- **`robocop`** — recommended linter. Run as a pre-commit hook in CI mode.
- **Alternative tooling** — if a project already uses a different formatter or a divergent ruleset, **surface a notice to the user and obtain explicit confirmation** before recommending or applying changes.
- **`pre-commit`** — use the `pre-commit` framework with hooks for `robotidy --check`, `robocop`, the tag-taxonomy validator (see `references/tags.md`), and a secret scanner (`gitleaks` / `trufflehog`) at minimum.

**Reporting & dashboards:**

- **`rebot`** — the post-processor that ships with Robot Framework. Same binary used internally by `robot` to write `output.xml` / `log.html` / `report.html`. Run it standalone for: rerun-merge, cross-run combine, log slimming (`--removekeywords` / `--flattenkeywords` / `--splitlog`), re-generating reports from a kept `output.xml`. See Rule 16 and `references/rebot.md` for the recipes (incl. pabot fallback templates when default processing failed).

- **`robotframework-dashboard`** — pip-installed SQLite-backed dashboard for run-over-run trends, flaky-test detection, multi-run comparison. **Reach for this when point-in-time `report.html` isn't enough — it is the natural complement to Rule 16's rebot discipline.** Install: `pip install robotframework-dashboard[server]`. CLI flags, workflow recipes, security/scale/MySQL notes, and the decision matrix vs Allure / ReportPortal all live in `references/dashboard.md` (single source of truth — don't duplicate flag spellings here).

Full tooling configuration patterns and CLI option reference → `references/project-setup.md`.

## Anti-patterns (top ~20)

- **`Sleep` as a flake fix** — masks the synchronization bug. Use `Wait Until ...` (Rule 1; `references/parallel-and-flake.md`).
- **Hardcoded credentials in `.resource` files** — and the often-overlooked leak path: credentials passed as keyword arguments are logged to `output.xml` / `log.html`. Mitigation in `references/project-setup.md` secrets section.
- **Hardcoded UUIDs / tenant IDs pinned across runs** — resolve lazily via a `Get Or Create Tenant`-style keyword.
- **Carrier-test exception used as default** — must carry `pattern:carrier`, max one per file, banned from default Pabot, requires defect linkage + owner (Rule 2; `references/tags.md`).
- **`flaky:true` without `defect:<id>` + review date** — flake without ticket linkage is broken, not flaky (Rule 15).
- **Retry / rerun applied to `kind:perf` tests** — masks real degradation; perf failures are signal (Rule 15; `references/perf-boundary.md`).
- **Retrying, re-flaking, or greening an `expected:fail` test** — its red asserts correct behavior against a known defect; never retry, never tag `flaky:true`, never weaken to pass (Rule 15; `references/tags.md` §expected:fail).
- **`Run Keyword And Expect Error    *    Kw    args`** — bare `*` defeats negative-path discipline; specify the expected error (Rule 14).
- **Teardown that bails on first failure** — wrap each step in `TRY/EXCEPT` so subsequent cleanups still attempt (Rule 3).
- **`Should Contain` where `Should Be Equal` would work** — loose assertions hide regressions (Rule 13).
- **Mixing library-selector prefixes** — `css=` (Browser) vs `css:` (SeleniumLibrary) when copy-pasting between suites.
- **SPA-generated `id`s used as stable locators** — verify per-render stability (Rule 9; `references/locators.md`).
- **Closed shadow root + cross-origin iframe** — a hard wall; escalate to API-level testing rather than fighting through it.
- **Module-level state in custom Python libs under Pabot** — initialize per worker; no module-level singletons.
- **Browser-context cross-pollination under Pabot** — `storage_state` shared across workers; use per-worker context.
- **DB rows shared across parallel workers** — schema-namespace per worker (`test_<worker>_<table>`).
- **Auto-firing context-injection listener hooks** — non-RF prompts get RF context injected (a documented agentskills regression); register listeners explicitly via `--listener`.
- **Sidecar Python CLIs instead of listener / library extension points** — work that should be RF keywords / listeners ends up as separate CLIs and loses traceability.
- **JSON-spec'd Python scripts that generate `.robot` syntax** — model writes RF directly; codegen permitted only for FSM-derived path enumeration.
- **`automation:` enum bloat** — carrying `{automated, manual, hybrid, planned}` values the project doesn't exercise. Projects MAY add a justified value that reflects a real distinction the standard set doesn't cover (introduced in a PR with a test using it); the bloat is unused values, not justified extensions (`references/tags.md` §automation).
- **Comments in `.robot` files** — rename the keyword (Rule 11).
- **`Set Test/Suite/Global Variable` in greenfield tests** — use `RETURN` and `VAR scope=...` instead (Rule 12).

Per-domain anti-pattern detail lives in the matching reference file.

## When to load a reference

| If your task is... | Load |
|---|---|
| Modernizing legacy `.robot` syntax (`Run Keyword If`, `[Return]`, `Force Tags`, etc.) | `references/migration.md` |
| Diagnosing or designing for parallel runs / Pabot / flake | `references/parallel-and-flake.md` |
| Post-processing output.xml — rerun-merge, cross-run combine, slimming oversized logs, pabot fallback recovery | `references/rebot.md` |
| Run-over-run trend visualization / flaky-test history across runs | `references/dashboard.md` |
| Picking which RF library / which keyword to reach for | `references/libraries.md` |
| Designing or extending a custom Python library | `references/library-design.md` |
| Writing or debugging a Listener V3 (authoring patterns A–D inc. Compliance / audit-trail), or using `BuiltIn()` from inside a library | `references/listeners-and-hooks.md` |
| Configuring off-the-shelf listener-mode CI (robotdashboard, ReportPortal, Allure, TestRail / Xray / Zephyr) | `references/listeners-and-hooks.md` §Off-the-shelf listeners |
| Choosing or fixing locators (UI tests), incl. shadow DOM / iframes / a11y | `references/locators.md` |
| Designing a tag taxonomy or auditing existing tags | `references/tags.md` |
| Project layout, secrets, test data, observability, CI/CD, Docker, CLI options | `references/project-setup.md` |
| Performance smoke / SLA assertions / orchestrating an external perf tool from RF | `references/perf-boundary.md` |
| Pointers for regulated domains (FDA / SOX / HIPAA / GDPR) — v1 stub | `references/compliance-stub.md` |

### Agent consumption note

Turn-budgeted or headless agents: treat `SKILL.md` as the **minimal core** and load references **on demand** per the table above — not all at once.

When adapting these rules to a specific project, maintain a **per-rule override checklist** — a small table tracking where project conventions diverge:

| rule / topic | project override | reason |
|---|---|---|
| _(add rows as collisions surface)_ | | |

A single "project conventions win" line is insufficient to prevent convention bleed; named per-rule rows are. To feed real-project collisions back to the maintainer, see the sibling skill noted in Constraints below.

## Constraints

- This skill is **reference-shaped**, not generative. It does not run code, modernize files autonomously, or iterate to success. Reach for sibling action skills — `rf-migrate`, `rf-locator-fix`, `rf-rebot-recover` (for messy pabot artifact triage), etc. — when they exist, for those outcomes.
- **User-stated overrides take precedence.** Team-agreed line-length cap, alternative tooling, project-specific tag extensions: surface the deviation and proceed.
- The skill does **not decide architecture beyond the encoded patterns**. Bigger choices (build a custom library? introduce DynamicCore? add a base class?) are guidance, not mandates — surface the tradeoffs.
- The skill does **not apply outside Robot Framework projects** (skip for `pytest`, Cypress, Playwright-pure-JS, etc.).
- The skill **assumes basic Robot Framework familiarity**. It is not a learning resource for first-time users.
- **Hit friction adapting this guidance to your project?** Use the `field-report` skill to produce a sanitized feedback report for the maintainer (real-project collisions are how these rules improve).
