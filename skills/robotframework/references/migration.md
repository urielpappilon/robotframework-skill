# Migration: RF 4 / 5 / 6 → 7+

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-11. See ../../../CHANGELOG.md for revision history.

Canonical RF deprecation map + mechanical recipes for modernizing legacy `.robot` / `.resource` files. Scope per design spec §7.1. Load when editing pre-RF 7 files or when `robotidy` / `robocop` reports legacy constructs.

## Deprecation table

Apply the new form in greenfield code unconditionally; for the legacy-edit transition exception, see the note below the table.

| Deprecated | Modern | Since | Example (old then new) |
|---|---|---|---|
| `[Return]    ${x}` | `RETURN    ${x}` | RF 5 | `[Return] ${r}` → `RETURN ${r}` |
| `Run Keyword If    ${cond}    Kw` | `IF    ${cond}    Kw` | RF 4–5 | `Run Keyword If ${ok} Log y` → `IF ${ok} Log y` |
| `Run Keyword Unless    ${cond}    Kw` | `IF    not ${cond}    Kw` | RF 4–5 | `Run Keyword Unless ${ok} Log n` → `IF not ${ok} Log n` |
| `: FOR ... \ ...` (backslash continuation) | `FOR ... END` block | RF 3.1 | `: FOR ${x} IN @{xs} \ Log ${x}` → `FOR ${x} IN @{xs} Log ${x} END` |
| `Exit For Loop` / `Exit For Loop If` | `BREAK` (in `IF` for conditional) | RF 5 | `Exit For Loop If ${done}` → `IF ${done} BREAK` |
| `Continue For Loop` / `Continue For Loop If` | `CONTINUE` (in `IF` for conditional) | RF 5 | `Continue For Loop If ${skip}` → `IF ${skip} CONTINUE` |
| `Return From Keyword` / `Return From Keyword If` | `RETURN` (in `IF` for conditional) | RF 5 | `Return From Keyword If ${d} ${v}` → `IF ${d} RETURN ${v}` |
| `Set Test Variable    ${x}    v` | `VAR    ${x}    v    scope=TEST` | RF 7 | `Set Test Variable ${id} 42` → `VAR ${id} 42 scope=TEST` |
| `Set Suite Variable    ${x}    v` | `VAR    ${x}    v    scope=SUITE` | RF 7 | `Set Suite Variable ${h} api` → `VAR ${h} api scope=SUITE` |
| `Set Global Variable    ${x}    v` | `VAR    ${x}    v    scope=GLOBAL` | RF 7 | `Set Global Variable ${u} https://x` → `VAR ${u} https://x scope=GLOBAL` |
| `${x}=    Set Variable    v` | `VAR    ${x}    v` (no scope = local) | RF 7 | `${n}= Set Variable 5` → `VAR ${n} 5` |
| `Set Variable If    ${cond}    a    b` | `IF` / `ELSE` block + `VAR` (or `Evaluate` ternary) | RF 7 | `${m}= Set Variable If ${ok} a b` → `IF ${ok} VAR ${m} a ELSE VAR ${m} b END` |
| `Force Tags` (suite) | `Test Tags` | RF 6 / 7 | `Force Tags smoke` → `Test Tags smoke` |
| `Default Tags` (suite) | `Test Tags` (per-test `[Tags]` already overrides) | RF 6 / 7 | `Default Tags api` → `Test Tags api` |
| `*** Setting ***` (singular) | `*** Settings ***` | RF 7 | `*** Setting ***` → `*** Settings ***` |
| `Library X    WITH NAME    Y` | `Library X    AS    Y` | RF 6 | `Library Browser WITH NAME B` → `Library Browser AS B` |
| `--critical` / `--noncritical` | `--skiponfailure <tag>` + `robot:skip-on-failure` tag | RF 4 | `robot --critical smoke .` → `robot --skiponfailure flaky .` |
| `Run Keyword And Ignore Error` + branching | `TRY` / `EXCEPT` / `FINALLY` | RF 5 | `${s} ${r}= Run Keyword And Ignore Error Kw` → `TRY Kw EXCEPT AS ${e} Log ${e} END` |
| `Run Keyword And Continue On Failure` everywhere | `robot:continue-on-failure` tag | RF 4 | `Run Keyword And Continue On Failure Kw` → `[Tags] robot:continue-on-failure` + `Kw` |
| `Comment` keyword | `#` line | always | `Comment deprecated` → `# deprecated` |
| `Tidy` (bundled RF tool) | `robotidy` (separate `pip install`) | n/a | `python -m robot.tidy f.robot` → `robotidy f.robot` |
| `tidy` keyword family / pre-3.2 invocations | `robotidy` external project | n/a | `robot.tidy.Tidy()` → `robotidy --transform NormalizeSeparators` |
| `Telnet` library | `SSHLibrary` or HTTP check (Python 3.13 drops `telnetlib`) | Python 3.13 | `Library Telnet` → `Library SSHLibrary` |
| `Run Keywords A AND B AND C` (setup chain) | Purpose-named user keyword | always (works, smell) | `Suite Setup Run Keywords Connect DB AND Seed` → `Suite Setup Init DB And Fixtures` |
| RIDE IDE | VS Code + RobotCode; RIDE only as last resort | n/a | RIDE → VS Code + RobotCode |

26 data rows + header.

## Transition-period exception

Legacy code already in production MAY keep `Set Test Variable`, `Set Suite Variable`, `Set Global Variable` during a planned migration window. New code and rewritten tests MUST use `VAR    ${x}    value    scope=TEST|SUITE|GLOBAL`. This is the only sanctioned exception to modern-syntax rules. Cross-reference Rule 12 in `../SKILL.md`: implicit-mutation patterns are hidden-coupling and Python-side refactor hazards. Tolerate in legacy, never extend.

## Recipe 1: Modernize a single `.robot` file

Ordering matters: `[Return]` migrates last so the `Return From Keyword If` → `IF ... RETURN` transform finds its source pattern.

1. Baseline: `robot --dryrun path/to/file.robot`. If dryrun already fails, this is a bug-fix, not a syntax sweep.
2. Run `robotidy path/to/file.robot`. Most table rows (`Set * Variable` → `VAR`, `Run Keyword If` → `IF`, `Force Tags` → `Test Tags`, `WITH NAME` → `AS`, singular `*** Setting ***`) are handled by a default tidy pass.
3. Manual sweep for what `robotidy` does not own:
   - `grep -nE 'Run Keyword And Ignore Error' file.robot` — convert to `TRY` / `EXCEPT` / `FINALLY` only where status was inspected. Pure suppression maps to `TRY` + `EXCEPT` that logs.
   - `grep -nE 'Run Keyword And Continue On Failure' file.robot` — lift to `robot:continue-on-failure` in `[Tags]`.
   - `grep -nE '^\s*Comment\s' file.robot` — replace with `#` or delete (usually no-op).
4. Loops: `grep -nE 'Exit For Loop|Continue For Loop' file.robot`. Replace with `BREAK` / `CONTINUE`, lifting any `... If` suffix into an enclosing `IF`.
5. Last: `grep -nE '^\s*\[Return\]' file.robot`. Replace each `[Return]` with `RETURN`. Doing this last leaves earlier conditional-return transforms intact.
6. Verify: re-run `robot --dryrun`. Dryrun catches syntax regressions (unbalanced `END`, dangling `\`, missing `RETURN` args). `robotidy --check` confirms format; `robocop` flags remaining deprecation rules.

Common `sed` shapes (preview with `sed -n` before `sed -i`):

    sed -n 's/^\([[:space:]]*\)\[Return\]/\1RETURN/p' file.robot
    sed -n 's/^\([[:space:]]*\)Comment[[:space:]]\+/\1# /p' file.robot

## Recipe 2: Modernize a `.resource` file

Resource files share the same syntax surface as `.robot` files; migration follows Recipe 1 with three additions:

1. Confirm extension. A `*.robot` containing only `*** Keywords ***` / `*** Variables ***` should be renamed to `*.resource` first — `robocop` and the VS Code RobotCode extension branch on the extension for resource-only rules.
2. Resource files have no suite-level `Force Tags` / `Default Tags`; Recipe 3 does not apply.
3. After Recipe 1, run `robotidy --transform AlignKeywords` — resource files benefit from the alphabetized ordering Robocop expects.

## Recipe 3: Migrate `Force Tags` / `Default Tags` → `Test Tags`

`Default Tags` is fully redundant in modern RF — per-test `[Tags]` already overrides any suite default. Treat as pure deletion unless per-test tags depend on its values.

`Force Tags` historically prepended to every test regardless of `[Tags]`. `Test Tags` is the direct replacement: applies to every test unless explicitly opted out.

Steps:

1. Locate: `grep -nE '^(Force|Default) Tags' suite.robot`.
2. Copy each `Force Tags` value into a `Test Tags    <tag1>    <tag2>` line in the same `*** Settings ***` block.
3. For `Default Tags`, copy only if the suite has tests with NO `[Tags]` line; otherwise delete outright.
4. If a test was opting out via absence of `[Tags]` on a `Force Tags`-using suite, add explicit opt-out: `[Tags]    -<tag>`. The minus prefix removes a tag inherited from `Test Tags`.
5. Delete the old `Force Tags` / `Default Tags` lines.
6. Verify: `robot --dryrun suite.robot`; confirm membership with `robot --listtests --include <tag> suite.robot`.

## Common pitfalls during migration

- `RETURN` is valid only inside `*** Keywords ***`, never `*** Test Cases ***`. A `RETURN` in a test is a parse-time syntax error.
- `BREAK` / `CONTINUE` are valid only inside `FOR` / `WHILE` loops. Hoisting them out of a loop is a parse-time error.
- `VAR    ${x}    v    scope=SUITE` is single-suite only. RF 7 added `scope=SUITES` (plural) for propagate-to-children — the legacy `Set Suite Variable    children=${True}` semantics. Pick what matches intended propagation.
- `Run Keyword And Ignore Error` as soft-assert glue has no `TRY` / `EXCEPT` replacement preserving soft-fail semantics. If intent was suppressing a failure, modern equivalent is `robot:continue-on-failure` on the test plus a plain `Should Be Equal`. Bare `TRY` / `EXCEPT` silently flips soft-fail to never-fail.
- `robotidy` does not always migrate `[Return]`. Verify with `grep -nE '\[Return\]' file.robot` after the tidy pass.
- `--skiponfailure` takes a tag pattern, not a test name. Carry the matching `robot:skip-on-failure` tag; naming a test directly matches nothing..
