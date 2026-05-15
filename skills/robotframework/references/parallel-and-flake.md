# Parallel execution & flake handling

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-15. See ../../../CHANGELOG.md for revision history.

Pabot mechanics, parallel-safe test design, the flake decision tree, browser-context isolation, DB tenancy, and grid throttling. Scope per design spec §7.2. Load when designing for parallel runs, debugging non-deterministic failures, or auditing a suite for Pabot readiness. Cross-refs: `tags.md` (carrier convention, `kind:perf`), `perf-boundary.md` (retry exclusion for perf), `listeners-and-hooks.md` (listener mechanics), `rebot.md` (post-processing recipes, pabot fallback templates).

## Top 5 directives for parallel-safe RF

1. **Every test self-contained.** Own setup, own teardown, no inter-test ordering assumptions. If test B needs state that test A created, B is broken — even if it passes serially.
2. **No fixed shared identifiers.** Randomize ports, paths, names, tenants, accounts. Never hardcode. Use `${PROCESS_ID}` suffix, UUIDv7, or a per-worker namespace.
3. **Stateless libraries.** No module-level or class-level globals in custom Python libraries. Instantiate per test or declare `ROBOT_LIBRARY_SCOPE = "TEST"`. Module singletons race across worker processes.
4. **Lock only scarce real resources.** Prefer tests that need no shared state at all. Use `Acquire Lock` / `Acquire Value Set` only when a real-world resource (a license seat, a single shared device) cannot be parallelized. Locks serialize execution and erode parallel speedup — they are a tax, not a tool.
5. **Idempotent Suite Setup.** Under `--testlevelsplit`, Suite Setup runs N times (once per worker). Write it so re-execution is a no-op: create-if-missing, not create-fresh.

## Pabot CLI essentials

- `--processes N` — number of worker processes. Default = 2 × CPU count. Tune down if the SUT is the bottleneck or a grid/DB caps concurrency.
- `--testlevelsplit` — each process picks up one test at a time. Default is suite-level (one worker = one suite). Test-level parallelism gives finer load balancing but multiplies Suite Setup invocations.
- `--ordering FILE` — control execution order via a `.pabotsuitenames`-style file. Supports `#WAIT` (barrier), `#DEPENDS` (after-clause), `{}` (group: same worker), `#SLEEP` (delay before run). Use for carrier flows or for known-incompatible suite pairs.
- `--pabotlib --pabotlibhost HOST --pabotlibport PORT` — start the PabotLib server for locks / value sets. Default `127.0.0.1:8270`. Required for `Acquire Lock` / `Acquire Value Set`.
- `--resourcefile <ini>` — INI file holding value-set sections. PabotLib hands one section per `Acquire Value Set` call; sections do not overlap across workers.
- Multiple `--argumentfile1` / `--argumentfile2` / ... — runs the same suites in parallel under different argument files (different envs, different browser matrices). Per-run artifact names get an `ARGUMENT_INDEX` suffix so outputs don't collide.

## PabotLib resource locking

- `Acquire Lock <name>` / `Release Lock <name>` — mutex around a critical section (singleton DB row, file write, port-bind on a fixed port). Pair with a `[Teardown]` that releases on failure.
- `Acquire Value Set` / `Release Value Set` — reserve a section from the resource INI for the duration of the test. Use for pools of pre-provisioned credentials, tenants, payment cards: each worker gets a section, no two workers share.
- Locks-vs-independence: a lock around the wrong thing makes the suite serial in disguise. Audit periodically: a `Acquire Lock` held for most of a test's runtime is a sign the test should own its resource, not borrow one.

## Common pitfalls

- **Output collisions.** Pabot writes per-process artifacts under `pabot_results/` and runs `rebot --merge` at the end. Subsequent runs overwrite `pabot_results/` — copy or rename between runs if you need history. Use `--no-rebot` to skip the auto-merge when memory-constrained, then run `rebot --merge pabot_results/*/output.xml` offline. Full pabot fallback templates (incl. partial-run recovery via Python ET.parse filtering, cross-run combine with `--name` disambiguation, artifact-aggregation recovery, scale notes for 500MB+ output.xml) in `rebot.md` §Pabot recovery and fallback templates.
- **Artifact aggregation.** `pabot --artifacts png,mp4,txt --artifactsinsubfolders` copies per-process artifacts into the final report so screenshots / videos render from `log.html` instead of dangling.
- **Listener races.** Custom listeners with module-level state race across processes. Keep listener state in `self` (V3 instance attributes), never in module-level dicts or class-level mutables.
- **Hardcoded ports.** Use `port=0` and read back the OS-assigned port. Hardcoded port 8080 in three workers = two failures.
- **Browser-context isolation under Pabot.** Call `New Browser` and `New Context` per worker (not once shared at suite level). `storage_state` files for SSO reuse must be **per-worker** (e.g. `storage_state_${PROCESS_ID}.json`) — sharing one file across workers causes session-cookie collisions and auth flakes. Prefer `New Page` over reusing tabs.
- **DB tenancy patterns.** Three viable shapes: (a) schema namespace per worker (`test_<worker_id>_<table>`), (b) per-worker DB user with row-level scope (workers see only their rows), (c) transactional rollback when the SUT supports it. Never share mutable rows across workers.
- **Selenium grid session-cap throttling.** Set `--processes` ≤ the grid's concurrent-session limit. When the grid returns 503, back off via `Wait Until Keyword Succeeds 30s 2s    Open Browser    ...` rather than failing immediately.
- **Multiple `--argumentfile1/2/...`** runs duplicate suites under different configs in parallel. Watch artifact filenames: they carry `ARGUMENT_INDEX` to disambiguate — downstream consumers (CI, Allure) must respect that suffix.

## Flake decision tree

The canonical artifact. Other docs cite this tree by name.

    Flaky test detected
    |
    +-- Inside a single keyword? (UI poll, eventual consistency)
    |     -> Wait Until Keyword Succeeds  (Nx interval, strict cap)
    |
    +-- Whole test, known-flaky cause, want fast in-suite retry?
    |     -> RetryFailed listener + [Tags] test:retry(1 or 2)
    |        (the test must also carry defect:<id> AND review date in [Documentation])
    |
    +-- CI environment failure (network, infra), accept post-hoc rerun?
    |     -> robot --rerunfailed + rebot --merge
    |
    +-- Fails >50% even with retry, or cause unknown?
          -> STOP retrying. Fix the test or the system under test.

Notes on each branch:

- `Wait Until Keyword Succeeds` is for *intra-keyword* polling against eventual consistency. Cap the total wait (named timeout category — see `locators.md`). Do not wrap an entire business-action keyword in it.
- `RetryFailed` listener (`pabot.PabotLib` ships one; `robotframework-retryfailed` is the standalone) reads `[Tags] test:retry(N)` and re-executes a failed test up to N times in the same run. Required companion tags: `defect:<id>` (or `flaky:true` plus `defect:<id>`) and a review date in `[Documentation]`. Flake without ticket linkage is broken, not flaky.
- `robot --rerunfailed output.xml` then `rebot --merge original.xml rerun.xml` is the post-hoc CI pattern. Surfaces the original failure plus the rerun outcome in one report.
- The `>50%` stop-retry rule is non-negotiable: a test that needs more than half its attempts to pass is a defect masquerading as flake.

## Perf-test callout

Retry / rerun / merge logic **MUST NOT** be applied to `kind:perf` tests. Perf failures are signal, not noise. A perf test that flakes is either measuring the wrong thing or hitting a real regression — either way, retrying hides the answer. See `perf-boundary.md` for the SLA-assertion idiom and the full perf-retry exclusion.

## Carrier-test interaction

Carrier flows (`pattern:carrier`) are the documented escape valve from Rule 2 (order-independence). They are **banned from default Pabot sharding** — runs only opt in via `--include pattern:carrier`. Carrier tests must carry `defect:<id>` or `jira:<id>` plus a named `owner:` and max one carrier flow per file. When a carrier flow is included, schedule it on a single worker (`--ordering` with `{}` group syntax) so its ordered steps don't interleave with parallel siblings. Full convention in `tags.md`.

## Summary — Top 5 directives (restated)

1. Self-contained tests, every time.
2. No fixed shared identifiers; randomize or namespace by worker.
3. Stateless libraries; `ROBOT_LIBRARY_SCOPE = "TEST"` when in doubt.
4. Lock only scarce real resources; treat locks as a tax.
5. Idempotent Suite Setup; assume N invocations under `--testlevelsplit`.
