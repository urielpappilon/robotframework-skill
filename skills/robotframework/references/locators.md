# Locators — UI selector strategy, shadow DOM, named timeouts

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-11. See ../../../CHANGELOG.md for revision history.

**Scope: UI only.** API / DB / desktop tests don't carry a locator concern. Mobile uses different strategies — AppiumLibrary entry in `libraries.md` is the v1 pointer; full mobile-locator deep-dive is v2 (V2-2. This file is the canonical source for the framework summarized in `../SKILL.md` Rule 9.

## Stability/speed weighting framework

Two axes drive every selector choice: **stability** (survives renders, refactors, theme changes) and **resolution speed**. Default weighting is **stability 0.7 / speed 0.3** — most flakes come from selectors that resolved fast yesterday and don't resolve today. Speed weight rises only on **retro stacks** (XPath-heavy, generated DOM, no semantic anchors) or systems with **strict element-resolution gates** (per-action SLA budgets, very deep DOMs). When unsure, **weight stability higher**. Over-optimizing for speed is the more common failure mode.

## Priority list (stability-weighted)

1. **`id=`** — WCAG H93 mandates page uniqueness; fastest stable selector when honored. **Decision gate — pass both steps before using `id=`:**
   - **1a. Verify id stability** — open the page; inspect the element id in DevTools; trigger a state transition (route change, form submit, modal open); re-inspect. Many React / Vue / Angular / Material UI apps emit framework-generated `id`s that regenerate every render: `:r3:`, `mui-1234`, `react-aria-:R1m6:`. These are **NOT stable.**
   - **1b.** If the id changed → unstable → use `data-testid` or a role-based selector instead. Only a **proven-stable** id stays at priority 1.
2. **Role / aria-label scoped** — `role=button[name="Save"]` plus a scoping ancestor when duplication risk exists. Short XPath nest into a form / region is acceptable when role+name alone isn't unique (e.g. `//form[@id="login"]//button[@aria-label="Save"]`). Doubles as functional a11y coverage (see a11y section).
3. **`data-testid`** — community convention, **not** WCAG-enforced. Reaches stability only when the team treats it as a contract (changing a testid reviewed like an API change). Without that discipline, testids drift and you get a fake-stable selector that breaks silently. References: [hidden danger of hardcoded data-testid](https://medium.com/@kavianrabbani/the-hidden-danger-of-hardcoded-data-testid-in-testing-8ec9e671955e), [why data-testid for test automation](https://dev.to/robort_smith/why-should-you-use-data-testid-attributes-for-test-automation-57p1).
4. **Other CSS** — class names, attribute combos. Speed-acceptable, stability lower (themes refactor classes; attribute values shift).
5. **Plain text content** — fragile to copy edits; i18n hostile. Use only when text is part of the spec.
6. **Generic XPath without semantic anchor** — `//div[3]/span[2]/button` is a last-resort marker that the DOM lacks accessible structure. Treat as a defect against the app, not a feature of your test.

## Library-prefix gotcha

Browser library and SeleniumLibrary use **different separator characters** for selector prefixes. Mixing them is the most common copy-paste error when moving selectors between libraries — and often manifests as "element not found" rather than a syntax error.

| Library | Prefixes |
|---|---|
| Browser library | `css=`, `xpath=`, `id=`, `text=` |
| SeleniumLibrary | `css:`, `xpath:`, `id:`, `link:` |

**Audit prefix syntax** when copying selectors between libraries.

## Role-based selectors — exact vs regex (Playwright-style)

The Browser library inherits Playwright's role-locator grammar. Two forms in the `[name=...]` slot mean very different things — confusing them is a frequent footgun.

    role=button[name="Save"]          # EXACT — equivalent to getByRole(..., {exact: true})
    role=button[name=/Save/]          # REGEX (substring) — equivalent to getByRole default

Bare string in brackets is exact; regex in slashes is substring. The Playwright `getByRole(name, ...)` API defaults to substring; the bracket-name attribute syntax defaults to exact. **Assuming `[name="X"]` is substring like default `getByRole` will silently miss "Save Changes" when you wrote `name="Save"`.**

## Shadow DOM

**Browser library** — `>>>` pierce syntax crosses **open** shadow boundaries:

    role=textbox >>> input
    css=my-widget >>> #search-box

**Closed shadow roots are unpiercable.** To reach inside, drop to `Evaluate JavaScript` against the shadow host and call `host.shadowRoot.querySelector(...)` from inside the page context — though closed roots often signal intent that automation should respect. When closed shadow combines with a cross-origin iframe, it's a hard wall: escalate to **API-level testing** or feature-flag the test out.

**SeleniumLibrary** — Selenium 4+ exposes `find_element(By.SHADOW, ...)`; SeleniumLibrary 6.x provides shadow-root retrieval via the WebElement `.shadow_root` accessor. For anything piercable from JS, fall back to `Execute Javascript`.

## iframes and multi-context

**Browser library** — `New Context` for separate cookie/storage scopes; `Switch Page` to move between tabs; `Frames` keyword to locate within iframe trees. Same-origin frames are transparent; cross-origin is per-browser policy.

**SeleniumLibrary** — `Select Frame    locator` enters; `Unselect Frame` returns to default content; nested frames chain. Cross-origin restrictions apply identically.

## The `tid()` chokepoint pattern

When a team commits to `data-testid` as a contract, one Python function centralizes lookups, catches typos at import, and gives you one place to change syntax if libraries swap.

    # libs/selectors.py
    import re
    _VALID = re.compile(r'^[A-Za-z0-9_:.\-]+$')

    def tid(testid: str) -> str:
        """Return a library-appropriate selector for a data-testid."""
        if not testid or not _VALID.match(testid):
            raise ValueError(f"Invalid data-testid: {testid!r}")
        return f'css=[data-testid="{testid}"]'

Validation **runs at import** for module-level constants — typos in shared selector tables fail the suite at load, not at runtime.

**Only adopt `tid()` if your team treats `data-testid` as a contract.** Otherwise the chokepoint encodes a discipline you don't have. If `data-testid` is demoted (per priority list), **drop `tid()` too**.

## Named-timeout categories

Replace magic durations with named categories. Tests express **intent** (HYDRATE vs PAINT vs AUTH); the duration is centrally retunable without touching tests. Seed values — **these are illustrative defaults — retune per project; do not 'correct' a project's values to these.**

| Category | Value | Use |
|---|---|---|
| `T.OPTIONAL` | `1s` | Best-effort presence checks where missing is OK |
| `T.DEFAULT` | `5s` | Generic action / assertion |
| `T.PAINT` | `2s` | Single-frame UI paint |
| `T.HYDRATE` | `8s` | SPA component mount / first interactive |
| `T.AUTH` | `20s` | SSO redirect chain, OAuth, MFA prompts |
| `T.BATCH` | (project-defined) | Long-running async: ETL / data-warehouse load / batch (minutes-scale) |

**Retune playbook** — track p99 timing per category in CI. Raise a category default when p99 sustains within 80% of the cap for **7 consecutive days**. Retuning happens at the **category level**, never per-test. Per-test timeout overrides defeat the central-control benefit and should be reserved for documented exceptions with a `defect:<id>` tag.

**`T.BATCH` — no seed value and no 7-day p99 playbook.** Workload shapes vary too much to prescribe a number, and the 7-day p99 retune playbook is statistically meaningless at minutes-scale (too few samples — **manual review only**). A minutes-scale batch/ETL wait is a **perf-boundary concern**: such tests should carry **`kind:perf`**, run on **isolated infra**, and stay out of default CI (cross-ref `perf-boundary.md`). Ensure the **CI job-level timeout exceeds the worst-case batch duration** — a scheduler SIGKILL before RF's own timeout prevents `output.xml` finalization; budget pabot shard duration for the batch test, not an averaged figure.

## Accessibility (a11y) integration

Tier-2 role-based selectors do double duty: a test resolving by `role=button[name="Save"]` is also asserting the button is reachable to assistive tech. Functional and a11y coverage compound — no separate a11y layer for that slice.

For deeper a11y assertions (color contrast, ARIA tree, keyboard traps):

- **`axe-core` via Browser library** — load the script with `Evaluate JavaScript`, call `axe.run()`, parse violations, assert. Standard option for WCAG-compliance-as-test.
- **Browser library `accessibility` snapshot API** — Playwright's built-in tree snapshot; lighter weight, no extra dependency.

Manual a11y review is out of scope for v1; full a11y reference deferred to v2.

## Self-healing locators

Out of scope for v1. One approach is shown in <https://github.com/MarketSquare/robotframework-selfhealing-agents> (Listener V3 + LLM-driven locator repair). A v1-supported integration pattern is a v2 backlog item (V2-11.

## References

- [W3C WCAG 2.1 H93 — Ensuring that id attributes are unique on a Web page](https://www.w3.org/WAI/WCAG21/Techniques/html/H93)
- [The hidden danger of hardcoded data-testid in testing](https://medium.com/@kavianrabbani/the-hidden-danger-of-hardcoded-data-testid-in-testing-8ec9e671955e)
- [Why should you use data-testid attributes for test automation](https://dev.to/robort_smith/why-should-you-use-data-testid-attributes-for-test-automation-57p1)
- Cross-skill summary: `../SKILL.md` Rule 9 (stability-weighted priority, SPA caveat)
- Library-prefix details: `libraries.md` Browser / SeleniumLibrary entries
- Listener-driven evidence on locator failure: `listeners-and-hooks.md`
- Parallel-context isolation (per-worker storage): `parallel-and-flake.md`
