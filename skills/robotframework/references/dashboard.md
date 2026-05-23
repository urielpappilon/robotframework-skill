# Dashboard — run-over-run trends with robotframework-dashboard

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x · robotframework-dashboard 1.9.x
> Last reviewed: 2026-05-15. See ../../../CHANGELOG.md for revision history.

`robotframework-dashboard` is a pip-installed SQLite-backed dashboard for run-over-run trends, flaky-test detection, and multi-run comparison (up to 4 side-by-side). Scope per design spec §6. Load when point-in-time `report.html` isn't enough — when run-over-run trends or web-served result browsing matters. Cross-refs: `rebot.md` (what produces the output.xml you ingest), `project-setup.md` (Observability beyond report.html, Container/Docker, Secrets handling), `parallel-and-flake.md` (Flake decision tree consumed after the dashboard's historical lens flags a flake), `perf-boundary.md` (perf-trend workflow consumer), `tags.md` (defect/jira/req/tcid filter dimensions), `compliance-stub.md` (retention in regulated contexts).

## What it is, when you reach for it

SQLite-backed by default; ingests `output.xml` across many runs and renders interactive HTML (Chart.js, Datatables, Bootstrap). The console-script entry point is `robotdashboard` (single word, matching the `robotidy` / `robocop` pattern). Version floor: RF 6.0+, Python 3.8+.

**Reporting-maturity ladder** (BA-facing escalation): point-in-time `report.html` → cross-run `rebot` combined report → run-over-run dashboard trend → (large-team) ReportPortal/TMS integration. Dashboard is the lightweight middle ground — heavier than `rebot.md`'s combine workflow, lighter than full TMS integration.

## Who uses what — stakeholder view

Same dashboard, different default views — surface this table early so non-implementers self-identify into the right view before reading install/ops:

| Role            | Primary view                       | Question answered                                   |
|---|---|---|
| Engineer        | Flaky-test table, latest-run drill | "Is my fix sticking? What's flaky?"                 |
| Automation QA   | Multi-run compare, history         | "Did the new pipeline change behavior?"             |
| Manual QA       | Latest pass/fail by tag/env        | "Is this build worth my regression hours?"          |
| QA lead         | Weekly trend chart                 | "Is the regression suite stable enough to release?" |
| Release manager | Multi-env compare, last N runs     | "Same red across both envs, or env-specific?"       |
| BA / product    | Tag/epic-filtered trend            | "Is the area I care about regressing?"              |

## Install

Three pip variants:

```
pip install robotframework-dashboard            # core: ingest + render
pip install robotframework-dashboard[server]    # + HTTP service / API
pip install robotframework-dashboard[all]       # + listener-integration deps
```

Pin in `requirements.txt` (e.g. `robotframework-dashboard==1.9.*`) so verification-header drift triggers a deliberate review, not a silent upgrade.

Or via uv (Astral's pip+venv+pyenv replacement; faster, lock-friendly):

```
uv pip install 'robotframework-dashboard[server]'
```

Both pip and uv resolve identically — pick whichever your team's Python toolchain standardizes on. The dashboard CLI (`robotdashboard`) and listener template work the same way under either.

> The single quotes around `'robotframework-dashboard[server]'` are zsh-safe: bare brackets are zsh glob characters and will error with `no matches found` outside of bash. Use the quoted form even when the existing pip lines are unquoted — the upstream README's bare-bracket form breaks in default macOS shells.

## Core workflow: ingest → render → view

```
# 1. After a robot run, ingest the output.xml (default DB: robot_results.db)
robotdashboard -o output.xml -d robot_results.db

# 2. Render a named HTML dashboard from the accumulated DB
robotdashboard -o output.xml -d robot_results.db -n dashboard.html

# 3. (Optional) Serve via HTTP for shared team access — see §Server-mode
```

Notes:

- Database accumulates: re-ingesting with NEW `output.xml` extends history. Default DB filename: `robot_results.db` in cwd; move with `-d <path>`.
- **DEDUPES on `(run_start, output_filename)`**: re-ingesting the SAME `output.xml` (same `run_start` + same filename) prints `ERROR: you are trying to add the same output again, ...` to stdout but **exits 0** — silent in CI if `$?` is the only check. To override (e.g. corrupted run, replaced XML), explicitly remove the prior row first: `robotdashboard -r run_start=<ts> -d <db>`, then re-ingest.
- Multi-input ingest: repeat `-o` per file, or use `-f <folder>` for recursive `*output*.xml` scan.
- **Tracker-tag traceability**: ingest preserves test tags; the dashboard surfaces tag filters in its UI. When skill rules require `jira:`, `defect:`, `tcid:` tags (see `tags.md`), those become filter dimensions — requirement traceability survives into trend views.
- **`automation:manual` / `automation:hybrid` exclusion**: suites tagged for manual execution are CI-excluded per `tags.md`; they don't normally ingest. Trend signal stays from `automation:automated` runs.
- **Run tagging at ingest**: append `:tag1:tag2` to the `-o` path (`-o output.xml:nightly:prod`) or use `--projectversion=1.2.3` to stamp a project version on the run. Useful for multi-env / multi-branch filtering downstream.

## Database management

- Default: SQLite — single transportable file, ideal for small / medium teams.
- Schema is owned by the tool. Don't hand-edit; use CLI / API.
- Automatic `VACUUM` runs after writes; disable with `--novacuum` only if you've profiled the cost (rare).
- **Retention is built-in via `-r/--removeruns`** — the tool DOES prune on demand. Sub-args:
  - `index=N` — by index (supports ranges: `index=0:4;9`)
  - `run_start=<timestamp>` — by exact `run_start` (the dedup key)
  - `alias=<name>` — by alias
  - `tag=<tag>` — by tag (one or many)
  - `limit=N` — keep only the newest N runs (the common nightly-rotation form)

Example nightly trim:

```
robotdashboard -d robot_results.db -r limit=200       # keep newest 200 runs
robotdashboard -d robot_results.db -r tag=experimental  # prune scratch runs
```

Retention policy ties to `project-setup.md` artifact-retention guidance — different decay profile (DB is append-only and dedupes per `run_start`) so `output.xml` retention windows don't directly apply.

### Scale and switching to MySQL

| Scale                          | SQLite  | Notes                                                |
|---|---|---|
| <1K runs total                 | OK      | MB-scale file; queries fast.                         |
| 1K–10K runs                    | OK      | tens of MB; trend queries seconds.                   |
| 10K–100K runs                  | careful | 100s of MB; verify indexed columns for trends.       |
| 100K+ runs OR multi-writer CI  | swap    | move to MySQL or run a single-writer consolidator.   |

MySQL switchover sketch:

```
# 1. Provision MySQL; create rfdash schema; user/password in CI secrets.
# 2. Set RFDASH_DB_URL=mysql+pymysql://user:pass@host/rfdash
#    (env-driven, never inline in YAML — same secrets posture as
#    project-setup.md §Secrets handling).
# 3. Reconfigure ingest with -c/--databaseclass <path-to-custom-class.py>:
robotdashboard -o output.xml -c rfdash_mysql.py
# 4. One-shot migrate: sqlite3 .dump → transform → MySQL import (one-time).
```

The custom DB class file must implement the upstream-documented database handler interface; reference the docs site for the exact contract.

### Backup / RPO posture

- **RPO target**: 1 hour acceptable for trend data (loss of last hour of ingests).
- **Use `sqlite3 .backup` (online backup API), NOT `cp`** — raw file copy under concurrent writes produces corrupt snapshots:

```
sqlite3 robot_results.db ".backup /backups/dash-$(date +%H).db"
```

- For MySQL: `mysqldump` on a 1-hour schedule, retention by tier.

## Server-mode posture

`-s/--server` starts an HTTP webserver with an admin page and API. Forms:

```
robotdashboard -d robot_results.db -s                           # default host/port
robotdashboard -d robot_results.db -s default                   # explicit default
robotdashboard -d robot_results.db -s 0.0.0.0:8080              # custom bind
robotdashboard -d robot_results.db -s 0.0.0.0:8080:admin:secret # + basic-auth
```

**Defaults are unauthenticated** — anyone reaching the bound port reaches the admin page. TLS is built-in via `--ssl-certfile` + `--ssl-keyfile` (BOTH required together; either alone is a config error):

```
robotdashboard -d robot_results.db -s 0.0.0.0:8443:admin:secret \
  --ssl-certfile cert.pem --ssl-keyfile key.pem
```

- **Production posture**: never expose bare HTTP to the public internet. Either pair `-s host:port:user:pass` with `--ssl-certfile`/`--ssl-keyfile`, or front-door with a reverse proxy (nginx + oauth2-proxy / TLS termination). Cross-ref `project-setup.md` §Container/Docker.
- **Container split**: ingest (`robotdashboard -o ... -d ...`) runs alongside `robot` in the test container; the HTTP server is a separate process with its own lifecycle and security boundary.
- **Auto-update on upload**: by default the server regenerates the dashboard on every upload/delete. Disable with `--noautoupdate` if write contention or render cost becomes an issue (then use the admin page's "Refresh Dashboard" button manually).

**Listener-mode interaction**: when running `robotdashboard --server` to receive listener-mode POSTs (see §CI Pattern 2), the server is BOTH the result ingest endpoint AND the public-facing dashboard. The same auth/CORS/TLS posture applies — front-door with reverse-proxy + auth in any non-trivial deployment. The listener POST endpoint should NOT be exposed to the public internet without authentication.

## CI integration patterns

**Pattern 1 — post-run ingest, single-writer consolidator (RECOMMENDED):**

```yaml
# GitHub Actions excerpt — test matrix fans out to per-axis output.xml
# files; one ingest job consolidates them into the shared trend DB.
name: rfdash-trend
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        os: [ubuntu, macos]
        py: ['3.11', '3.12']
    steps:
      - run: robot --output output-${{ matrix.os }}-${{ matrix.py }}.xml tests/
      - uses: actions/upload-artifact@v4
        with:
          name: robot-output-${{ matrix.os }}-${{ matrix.py }}
          path: output-${{ matrix.os }}-${{ matrix.py }}.xml
  ingest:
    needs: test
    runs-on: ubuntu-latest
    concurrency: rfdash-ingest   # serialize writers (SQLite single-writer)
    steps:
      - uses: actions/download-artifact@v4
        with:
          pattern: robot-output-*
          merge-multiple: true
      - uses: actions/cache@v4
        with:
          path: robot_results.db
          key: rfdash-${{ github.ref }}-${{ github.run_id }}
          restore-keys: rfdash-${{ github.ref }}-
      - run: robotdashboard -o output-*.xml -d robot_results.db -n public/index.html
      - uses: actions/upload-artifact@v4
        with:
          name: rfdash-html
          path: public
# Pages publishing requires additional actions/configure-pages +
# actions/deploy-pages — the above is ingest+render only.
```

Cache notes: `concurrency: rfdash-ingest` serializes ingest jobs (SQLite single-writer); `restore-keys` falls back to the most recent ref-keyed cache for history continuity. For self-hosted runners with persistent storage, prefer a mounted writable volume to the DB path — `actions/cache` is a github.com fallback.

### Pattern 2 — listener-mode (real-time updates via server)

**Architecture**: three roles, mediated by HTTP.

- **Worker** (one or many) — runs `robot --listener 'robotdashboardlistener.py:host=<host>:port=<port>:tags=<tags>:version=<label>'`. The listener POSTs the gzipped `output.xml` to the server at suite-finalization boundaries (`end_suite` + `output_file`). Realtime feedback is **suite-level**, not per-test — there's no per-test streaming.
- **Server** — a single long-running `robotdashboard --server` process. Default bind `127.0.0.1:8543`. Sole writer to the SQLite DB; multi-worker contention is serialized at the HTTP layer, NOT at SQLite. This is why **pabot IS compatible** — the listener never touches the DB directly.
- **Browser** — connects to the same server URL for the live dashboard.

**Listener file source**: the listener template is **NOT shipped with the wheel** (T1 confirmed). Copy it from upstream:

```
# Source: https://github.com/marketsquare/robotframework-dashboard/blob/main/example/listener/robotdashboardlistener.py
curl -fsSL https://raw.githubusercontent.com/marketsquare/robotframework-dashboard/main/example/listener/robotdashboardlistener.py \
  > robotdashboardlistener.py
```

Place it at your project root (or somewhere on `PYTHONPATH`) and pass it with `--listener <file-path>:key=value:...`.

**Listener arg form** (per upstream template): the listener is a **file path**, NOT a module reference. Args are `:`-separated `key=value` pairs. Recognized keys (defaults shown):

| Key | Default | Purpose |
|---|---|---|
| `host` | `127.0.0.1` | Server hostname |
| `port` | `8543` | Server port |
| `protocol` | `http` | `http` or `https` |
| `sslverify` | `true` | `true`, `false`, or path to CA bundle |
| `tags` | (none) | Comma-separated run tags |
| `version` | (none) | Version label for the run (`v1.2.3`) |
| `uploadlog` | `false` | Also push `log.html` |
| `output` | (none) | Custom output filename — required for pabot custom `-o` |
| `limit` | `0` | Max runs in DB, `0` = unlimited |
| `customfilters` | (none) | Custom filter key=value pairs |

Quote the whole `--listener` argument (the path-with-colons would otherwise be parsed as multiple listeners).

**Canonical recipe** (pabot + listener, with server-readiness probe and perf isolation):

```bash
# Terminal 1 / sidecar: start the dashboard server (long-running)
robotdashboard --server default &

# Wait for server to bind. GET / returns 405 until a dashboard HTML exists,
# so probe with HEAD (-sSI) and accept any HTTP response as proof-of-life.
until curl -sSI http://127.0.0.1:8543/ >/dev/null 2>&1; do sleep 0.5; done

# Terminal 2 / CI step: pabot with listener + testlevelsplit + perf isolation
pabot \
    --testlevelsplit \
    --listener 'robotdashboardlistener.py:host=127.0.0.1:port=8543:tags=nightly:version=$RUN_LABEL:output=merged.xml' \
    --exclude kind:perf \
    -o merged.xml \
    tests/
```

`--testlevelsplit` parallelizes at the test level (vs default suite level). The listener's `output=merged.xml` MUST match pabot's `-o merged.xml` for pabot integration to work — listener uses it to find the merged file at end-of-run. `--exclude kind:perf` is mandatory — see §Anti-patterns for why perf + listener are mutually exclusive.

**When to reach for listener-mode**: long-running shared dashboard at a team workstation, always-on kiosk, multi-engineer ad-hoc workflow. **NOT a typical CI fit** — listener requires a persistent server. For CI, Pattern 1 (post-run ingest) remains recommended.

**Trade-offs**: listener gives near-real-time updates (results visible at each suite-finalization boundary; no per-test streaming — see Architecture above); Pattern 1 batches at run-end. Pattern 1 has zero server dependency; Pattern 2 requires a persistent server process. Pick by team workflow.

## When dashboard vs Allure vs ReportPortal vs raw rebot

Decision matrix framed as questions (not just needs):

| Question                                                  | Tool                                                                                                            |
|---|---|
| "What happened in this single run?"                       | `report.html` (no extra tool)                                                                                   |
| "What's the union of N runs (envs / days)?"               | `rebot` combine/merge — see `rebot.md`                                                                          |
| "Is the regression suite stable enough to release?"       | robotframework-dashboard                                                                                        |
| "Which area has the worst flake debt?"                    | robotframework-dashboard (then `parallel-and-flake.md` §Flake decision tree)                                    |
| "Stakeholder narrative with screenshots, single run"      | Allure                                                                                                          |
| "Defect linkage, TMS integration, large-team triage"      | ReportPortal                                                                                                    |
| "Which acceptance criteria are green this sprint?"        | (gap — combine tag taxonomy + dashboard filters; or escalate to ReportPortal/TMS-integrated tool)               |

- The dashboard is **TMS-agnostic** — it surfaces tags as filter dimensions but has no Jira / TestRail / Xray push.
- For acceptance-criteria coverage views, the closest tactic is filtering by `req:` / `tcid:` tags from `tags.md`; deeper traceability lives in your TMS.
- Cross-ref `project-setup.md` "Observability beyond report.html" for Allure / ReportPortal entries.

## Common workflows

- **Nightly trend** (most common): ingest each CI run into a shared DB; serve via GitHub Pages or an internal HTTP host. Front-door with auth for any non-toy team.
- **Flaky-test triage**: filter by test name + date range; the tool surfaces tests with mixed pass/fail history. Then walk through `parallel-and-flake.md` §Flake decision tree — the dashboard is the *historical* lens; the decision tree is the *per-test* triage path. When triage settles on a defect, file with the `defect:<id>` convention from `tags.md`.
- **Multi-env comparison**: ingest staging + prod outputs into the same DB. Disambiguate via per-run tags (`-o output.xml:staging` / `-o output.xml:prod`) or `--projectversion=staging-1.2.3` so the dashboard's filter separates them. Without env disambiguation, overlapping test names confuse the UI.
- **Perf-trend workflow** (`kind:perf` runs only): ingest perf outputs into a SEPARATE DB (`robot_results_perf.db`) — never mix with functional-suite trends. Use the dashboard's per-test timing chart to monitor p95/p99 against `perf-boundary.md` §Retune playbook (the "p99 sustains within 80% for 7 days → raise the cap" rule consumes these trend lines).
- **Sharing dashboard URLs**: when handing a link to a teammate, include filters in the URL (env, date range, test-name pattern) so context travels. Otherwise the link opens to the default view and the receiver doesn't know what to look at.
- **Offline kiosk / air-gapped dashboard**: pass `--offlinedependencies` to embed Chart.js / Bootstrap locally instead of CDN-loading them — required for environments without outbound internet.
- **Listener-mode trend dashboard (kiosk)**: run `robotdashboard --server default[:user:pass]` on a team workstation or CI sidecar. Each `robot --listener robotdashboardlistener.py tests/` from any engineer POSTs results live. Team views the always-on dashboard via the served HTTP endpoint. Trade-off: server is a stateful piece of infrastructure (vs Pattern 1's stateless ingest job). See §CI Pattern 2 for the canonical recipe.

## CLI essentials

Optional flags beyond the core ingest/render verbs that earn space in real workflows. Reach for them when the situation matches.

- **`-m/--messageconfig FILE`** — regex-based grouping of failure messages. Aggregates "same root cause, many affected tests" failures into one bucket in the trend view. Reach for it on suites where flake produces clusters of near-identical stacktraces.

- **`-q/--quantity N`** — limit the rendered dashboard to the most recent N runs in trend charts (default `20`). Reach for it when team history is large but the visible view should focus on the past sprint/month.

- **`-z/--timezone <OFFSET>`** — set timeline display timezone. Takes a **UTC offset string only** (e.g. `+02:00`, `-05:00`, `+00:00`) — IANA names like `Europe/Paris` are not documented as supported. Use `--timezone=-05:00` (with `=`) for negative offsets so `-` isn't parsed as a new flag. Default is auto-detected from the machine's local timezone. Reach for it when stakeholders are global and the default UTC timeline reads off-by-a-day for non-UTC audiences.

- **`--offlinedependencies [true|false]`** — bundle Chart.js + Bootstrap into the rendered HTML instead of CDN-loading them. Accepts both forms: bare `--offlinedependencies` (presence flips the default `False` → `True`), OR explicit `--offlinedependencies true` / `--offlinedependencies false`. Reach for environments without outbound internet egress: air-gapped or kiosk viewing, hospital intranets, classified networks, SCIFs, factory-floor kiosks.

- **`--projectversion LABEL`** — tag each ingested run with a project-version label (e.g., `release-2026.05`). Reach for it on multi-release histories where you want to filter / compare by release line in the dashboard UI. Cannot be mixed with `version_*` tags on the same run.

## Anti-patterns

**Operator concerns** (engineer / DevOps):

- Manually editing the SQLite DB (schema evolves; use CLI / API).
- Hosting the SQLite DB on a network share with multiple writers (file locks bite; use MySQL via `-c/--databaseclass` or a single-writer-consolidator architecture).
- Running the listener without a running `robotdashboard --server` process — the listener will fail silently to POST results. Verify the server is reachable (`curl -sSI http://127.0.0.1:8543/` or your configured bind) before starting the run; use a `until curl -sSI http://127.0.0.1:8543/ >/dev/null 2>&1; do sleep 0.5; done` loop in CI. Use **HEAD (`-sSI`), not `-sf`** — `GET /` returns 405 until a dashboard HTML exists in cwd, so `-sf` would never resolve.
- Using listener-mode for one-shot CI runs where Pattern 1 (post-run ingest) would be simpler and stateless. Listener-mode is for persistent dashboards, not ephemeral CI.
- Passing `--listener robotdashboardlistener` (module form) or omitting the colon-separated args — the listener is a **file path** (`robotdashboardlistener.py`), not a Python module reference. Arg form is `'robotdashboardlistener.py:key=value:key=value'`, quoted to protect the embedded colons from being parsed as multiple listeners.
- Combining `kind:perf` tests with listener-mode — the per-event POST overhead (5-15%) contaminates timing measurements. **Mutually exclusive — full stop.** Use `--exclude kind:perf` in any listener-mode invocation; run perf separately under Pattern 1 with no listener.
- Exposing the `-s/--server` HTTP service to the public internet without auth and TLS — defaults are unauthenticated. Pair `host:port:user:pass` with `--ssl-certfile`/`--ssl-keyfile`, or front-door with a reverse proxy.
- Passing `-g`, `-l`, or `--noautoupdate` expecting it to ENABLE the behavior — these are presence-only-flip flags whose default is True; flag presence DISABLES (counterintuitive argparse design — read `--help` carefully).
- `actions/cache` on a writable SQLite DB across parallel matrix jobs (last-writer-wins; concurrent writes corrupt — use the single-consolidator pattern with a `concurrency:` key).
- Mixing perf-trend and functional-trend data in one DB.

**Consumer concerns** (QA / BA / stakeholder):

- Re-ingesting the same `output.xml` twice (DEDUPES on `(run_start, output_filename)` but emits ERROR to stdout with exit 0 — silent CI failure if you ignore stderr/stdout). To overwrite, remove first with `-r run_start=<ts>` then re-ingest.
- Using the dashboard as a CI gate (descriptive, not prescriptive — gating lives in `robot`'s exit code or `rebot`'s `--xunit` output).
- Treating a green dashboard trend over a flaky-merge history as ship-ready (cross-ref `rebot.md` §Rerun-merge determinism boundary).

## Cross-refs

- `rebot.md` — what produces the `output.xml` you ingest (incl. cross-run combine BEFORE ingest for multi-env stories).
- `project-setup.md` — Observability beyond report.html (Allure / ReportPortal alternatives); Secrets handling (DB connection URLs); Container / Docker (server-host vs test-container split); artifact-retention policy.
- `parallel-and-flake.md` — Flake decision tree (per-test triage path consumed after the dashboard's historical lens flags a flake); artifact-aggregation prevention.
- `perf-boundary.md` — perf-trend workflow consumer; retune playbook.
- `tags.md` — `defect:<id>`, `jira:`, `req:`, `tcid:` conventions for filter dimensions and bug-filing handoff.
- `compliance-stub.md` — retention policy in regulated contexts.
