# Libraries — decision support per library and keyword

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-11. See ../../../CHANGELOG.md for revision history.

Picks the right RF library and keyword for a task. Cheatsheet, externals one-paragraph each, "I need to do X" matrix, type-strict gotcha. Scope per spec §7.3. Locator-prefix differences live in `locators.md`. Custom library design lives in `library-design.md`.

## BuiltIn — special focus

`BuiltIn` is imported implicitly into every suite; agents reach for it most.

**Variables.** `Set Local Variable`, `Set Test Variable`, `Set Suite Variable`, `Set Global Variable`, `Set Variable`, `Get Variable Value`, `Get Variables`. RF 7 prefers `VAR    ${x}    v    scope=TEST|SUITE|GLOBAL`; the `Set * Variable` family stays only in transition legacy code (`migration.md`). Gotcha: `Set Suite Variable` from a child suite propagates up only with `children=True`.

**Control / retry.** `Wait Until Keyword Succeeds`, `Run Keyword And Ignore Error`, `Run Keyword And Return Status`, `Run Keyword And Expect Error`, `Repeat Keyword`. `Run Keyword If` is deprecated — use native `IF/ELSE`. `Run Keywords    A    AND    B` for setup is a smell; prefer a named user keyword. `Run Keyword And Expect Error    *` is too loose — pin the pattern.

**Assertions.** `Should Be Equal`, `Should Be Equal As Strings`, `Should Be Equal As Numbers`, `Should Match`, `Should Match Regexp`, `Should Contain`, `Should Be True`. Gotchas: `Should Be Equal` is type-strict — `'1' != 1` (see type-strict subsection). `Should Match` is glob; `Should Match Regexp` is Python regex — easy to confuse. Per Rule 13 in `../SKILL.md`, use the tightest assertion the spec allows. **Loose-spec edge case**: when the spec itself is ambiguous (e.g. "shows a Welcome greeting" — no exact wording given), do not fabricate exact text to satisfy Rule 13; use the tightest matcher the spec *literally* requires (`Should Contain    Welcome` is correct, not `Should Be Equal    Welcome to Acme Dashboard`). If the agent finds itself inventing text to make `Should Be Equal` work, the spec needs clarification — surface that to the user rather than guess.

**Logging.** `Log`, `Log To Console`, `Log Many`, `Log Variables`. `Log` writes to the HTML report; `Log To Console` writes to stdout (no HTML unless paired). Default `INFO`; `DEBUG` / `TRACE` need `--loglevel DEBUG|TRACE`.

**Library introspection.** `Get Library Instance`, `Import Library`, `Reload Library`. `Get Library Instance` is the supported way to call Python methods on a running library from another library — returns the live instance. See `listeners-and-hooks.md` for the Python-side `BuiltIn().get_library_instance(...)` escape hatch.

**Conversion.** `Convert To Integer`, `Convert To Number`, `Convert To String`, `Convert To Boolean`, `Convert To Bytes`. Gotcha: `Convert To Boolean` follows Python truthiness — the non-empty string `'False'` converts to `True`. For string-to-bool intent parse explicitly (`Evaluate    "${s}".lower() == "true"`).

## Standard libraries cheatsheet

| Library | Purpose | Top keywords | Common gotchas | What NOT to use it for |
|---|---|---|---|---|
| **BuiltIn** | Universal primitives | see special-focus section above | type-strict `Should Be Equal`; deprecated `Run Keyword If`; `Run Keywords AND` smell | anything a domain library does better |
| **Collections** | List / dict / set ops | `Append To List`, `Remove From List`, `Get From Dictionary`, `Set To Dictionary`, `Dictionary Should Contain Key`, `List Should Contain Value` | most keywords mutate in place — use `Copy List` / `Copy Dictionary` if the original must survive | scalar math (use `Evaluate`) |
| **DateTime** | Date / time / duration | `Get Current Date`, `Add Time To Date`, `Subtract Date From Date`, `Convert Time` | `result_format=` controls output type; returns naive `datetime` by default; TZ is opt-in | high-precision benchmarks (use `time.perf_counter` from a custom lib) |
| **Process** | Robust subprocess | `Run Process`, `Start Process`, `Wait For Process`, `Terminate Process`, `Get Process Result` | use whenever exit code matters; `shell=True` = injection risk — pass `args` as a list; specify `stdout=` / `stderr=` paths | fire-and-forget where output is the only signal |
| **OperatingSystem** | Files, env, quick `Run` | `Create File`, `Remove File`, `Get Environment Variable`, `Run`, `File Should Exist` | `Run` returns combined output without exit code — use `Process` when exit matters; watch Windows path separators | non-zero exit must fail the test |
| **String** | Regex / manipulation | `Get Regexp Matches`, `Replace String Using Regexp`, `Split String`, `Should Match Regexp`, `Generate Random String` | Python regex flavor; `Get Regexp Matches` returns a `list` (empty, not `None`) | trivial substring replace (use `Replace String`) or comparisons (BuiltIn) |
| **XML** | Parse / query / assert XML | `Parse XML`, `Get Element`, `Get Element Text`, `Element Should Exist`, `Elements Should Be Equal` | install `lxml` and pass `use_lxml=True` at import for namespace support; default `ElementTree` is namespace-naive | HTML scraping (use Browser library DOM queries) |
| **Telnet** | Telnet — **deprecated relic** | (avoid) | Python 3.13 removed `telnetlib`; library no longer imports on modern Python | any modern project — use `SSHLibrary` or HTTP |
| **Dialogs** | Blocking manual interaction | `Pause Execution`, `Get Value From User`, `Execute Manual Step` | **CI-incompatible** — blocks in headless; needs display; gate behind `automation:manual` tag and wrap as a `Manual: <action>` keyword (see `tags.md`) | automated CI runs |
| **Screenshot** | Desktop screenshots | `Take Screenshot`, `Set Screenshot Directory` | needs a display; useless in headless containers without Xvfb; for web tests use the browser library's native capture | web tests |

## External libraries

**Browser** — Playwright-backed; default for new web work (Rule 8 in `../SKILL.md`). Auto-waits, multi-context, modern selectors (role, text, CSS, XPath, `>>>` pierce for open shadow roots), built-in tracing and video. Per-worker `New Browser` / `New Context` under Pabot (`parallel-and-flake.md`).

**SeleniumLibrary** — WebDriver-based. Choose for legacy stacks, IE, Selenium Grid investments, or compliance requiring real-WebDriver fidelity. Shadow-DOM support more constrained than Browser's. Cross-ref `../SKILL.md` Rule 8.

**RequestsLibrary** — HTTP / REST; default for API tests. Wraps `python-requests`; supports sessions (`Create Session`), JSON body assertions. Prefer over `Process` + `curl`.

**RPA Framework** — Robocorp's curated bundle (Browser, Files, Excel, PDF, Email, Cloud). Aimed at RPA bots, not test suites; bot-flavored API mismatches assertion-rich testing.

**DatabaseLibrary** — Generic DB-API client (PostgreSQL, MySQL, Oracle, MSSQL, SQLite, others). Connect at suite setup; SQL for fixtures and assertions (`Row Count Is Equal To X`, `Check If Exists In Database`). Always parameterize queries — injection is a vector even in test code.

**AppiumLibrary** — Mobile (iOS / Android) via Appium server. Only viable RF option for native mobile; supports UIAutomator2, XCUITest, Espresso drivers. Mobile locator deep-dive deferred to v2 (V2-2).

**robotframework-pabot** — Parallel runner; CLI tool `pabot`. Ships PabotLib for locks / value sets. Mechanics, context isolation, DB tenancy, flake tree live in `parallel-and-flake.md`.

**DataDriver** — Data-driven test expansion from CSV / XLSX / JSON / SQL. Use for parameterized tests instead of hand-rolling `Test Template` rows. One test per row, row-level tags, integrates with `--include` / `--exclude`.

### Cross-language libraries

Robot Framework's **remote library interface** (XML-RPC) lets libraries be authored in any language — Java, C#, Node.js, Go, Perl, Lua, anything that hosts an XML-RPC server. The downstream toolchain (`rebot`, `robotframework-dashboard`, Allure, ReportPortal) is language-agnostic because `output.xml`'s shape is identical regardless of where keywords ran.

See `library-design.md` §Remote library for the canonical treatment (architecture, use cases, parallel-and-flake caveats).

## "I need to do X, which library?" decision matrix

| Task | Recommended library | Notes |
|---|---|---|
| Web UI (new) | Browser | Default; auto-waits, multi-context |
| Web UI (legacy / IE / grid / compliance) | SeleniumLibrary | Real-WebDriver fidelity; `../SKILL.md` Rule 8 |
| API tests | RequestsLibrary | Sessions, JSON assertions; prefer over `Process` + `curl` |
| Mobile (native iOS / Android) | AppiumLibrary | Only viable RF option; deep dive v2 |
| Database fixture / assertion | DatabaseLibrary | Parameterize all queries; per-worker tenancy under Pabot |
| Subprocess (exit code matters) | Process | `Run Process` with `args` as a list; capture stdout / stderr |
| Subprocess (fire-and-forget) | OperatingSystem | `Run` is fine if exit code is not the signal |
| Files / env vars | OperatingSystem | `Create File`, `Get Environment Variable`, path helpers |
| Date / time / duration | DateTime | `result_format=` picks output type; naive TZ by default |
| Random string generation | String | `Generate Random String`; seed via `Evaluate` for reproducibility |
| Regex matching | String | Python regex; `Get Regexp Matches` returns a list |
| XML parsing / assertion | XML | `lxml` + `use_lxml=True` for namespaces |
| Parallel runs | robotframework-pabot | Mechanics in `parallel-and-flake.md` |
| Parameterized data-driven | DataDriver | Beats hand-rolled `Test Template` |
| Manual checkpoint | Dialogs | Gate behind `automation:manual`; wrap as `Manual: <action>` (see `tags.md`) |

## Deprecated keywords / patterns to avoid

Subset of `migration.md` focused on library context.

| Deprecated | Modern replacement |
|---|---|
| `Run Keyword If    ${cond}    Kw` | Native `IF` / `ELSE` block |
| `[Return]    ${x}` setting | `RETURN    ${x}` statement |
| `Comment    deprecated` | `# deprecated` line |
| `Set Test/Suite/Global Variable` family | `VAR    ${x}    v    scope=TEST|SUITE|GLOBAL` (RF 7) |
| `Run Keywords    A    AND    B    AND    C` | Named user keyword |
| `Telnet` library | `SSHLibrary` or HTTP health check |

## Type-strict comparison gotcha

`Should Be Equal` requires both operands to share a Python type. `Should Be Equal    1    1` passes; `Should Be Equal    1    "1"` fails — first is `int`, second is `str`. For cross-type compares, use the explicit variant: `Should Be Equal As Strings` coerces to `str`; `Should Be Equal As Numbers` coerces to `float` (optional `precision=`). The most common assertion-failure trap when an API returns a string-formatted integer or a DB driver returns a `Decimal`. Cross-ref `../SKILL.md` Rule 13 — tight assertions include type discipline.
