# Field report — robotframework adapter

> Load only when the report is about the robotframework skill. Walk each rule below
> and record whether it held up or collided with a project convention. Rules are named
> by topic (not number) so this survives renumbering.
>
> Adapter for the robotframework skill — re-check the version-specific facts below
> (named-timeout values, the `automation:` enum) when the skill's rules change.
> Last reviewed: 2026-06-17.

---

## Per-rule checklist

For each item: state **held** (rule applied cleanly) or **collided** (it hit a team convention, needed a carve-out, or was silently skipped). A collision must produce a finding in § 3 of the report.

- **Tag axes** (`tier:` / `path:`)
  Did adding a skill-recommended axis (especially the "strongly recommended" `path:`) duplicate an axis the suite already had — including a project-specific axis the skill does not define? Audit the suite's existing classification axes before adding a new one; if the project already slices tests under another prefix (its own, or a skill axis like `tier:`), that is a collision.

- **`automation:` enum**
  Did the project legitimately need a value outside the closed enum `{automated, manual, hybrid, planned}`? If a new value was introduced (e.g. `exploratory`, `semi-automated`), that is a collision; confirm whether it was driven by a real gap in the enum or by enum bloat.

- **Tracker-link rule for defects**
  When a `defect:` (or `jira:` / `xray:` / `zephyr:`) tag was present, did the `[Documentation]` block carry a navigable link plus a one-line requirement description? Does the project link defects via an external tracker at all, or does it use an in-repo marker scheme instead? If the project has no external tracker and the rule mandates one, that is a collision.

- **Locator ranking (`id=`-first)**
  Are the application's element ids render-stable across page loads and SPA navigations, or are they framework-generated (e.g. React `:r3:` / MUI `mui-1234`)? If the suite relied on `id=` selectors that turned out to be render-unstable, that is a collision; note which SPA framework is in use and whether the stability caveat in the skill was surfaced in time.

- **Flake policy / retry**
  Is any consistently-failing test actually correct-when-failing (red-by-design, e.g. a `kind:perf` SLA breach or a known-broken-environment canary) rather than genuinely flaky? If retry or `flaky:true` was applied to a test of this kind, that is a collision with the STOP-RETRY rule. Conversely, if a `flaky:true` tag was present without `defect:<id>` or a review date, confirm whether that was caught or silently accepted.

- **Named-timeout values**
  Did the five named categories (`T.OPTIONAL 1s` / `T.DEFAULT 5s` / `T.PAINT 2s` / `T.HYDRATE 8s` / `T.AUTH 20s`) cover the suite's real timing needs, or did the project require retuning or a category the skill does not define (e.g. a long-running ETL / data-warehouse load step)? If a per-test timeout was introduced outside the named-category scheme, that is a collision.

- **Browser-vs-SeleniumLibrary default**
  Did the suite already use `SeleniumLibrary`, or did it mix both libraries in the same suite? The skill defaults new web work to Browser library; if the project was greenfield but chose `SeleniumLibrary` for a reason not listed in the skill's carve-out (WebDriver fidelity, compliance, legacy Grid, IE), that is a collision. If the suite mixes both libraries, that is also a collision.

- **Negative-path discipline**
  Did the suite's negative-path coverage match the skill's expectation that negative paths are first-class? Check: are 4xx / 5xx / invalid-input / expired-auth scenarios present and tagged (`path:negative` or equivalent)? Is `Run Keyword And Expect Error` used with a specific pattern rather than bare `*`? If negative tests were absent, under-tagged, or used bare `*` matchers, that is a collision.

---

## How to record a collision

Add a `### 3.x` block in the report (per `template.md`) with:

- **Rule (as written):** cite the topic name above and the skill's file:line if known.
- **Convention it hit:** the real-world practice that conflicted — generic, no project names.
- **Suggestion:** one concrete change to the skill (add / soften / reword / scope).
