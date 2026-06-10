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

| Role            | Primary view                       | Question answered                                   | Listener-mode / patterns |
|---|---|---|---|
| Engineer        | Flaky-test table, latest-run drill | "Is my fix sticking? What's flaky?"                 | post-run ingest (listener optional) |
| Automation QA   | Multi-run compare, history         | "Did the new pipeline change behavior?"             | `robotdashboardlistener.py` CI feed → shared trend DB |
| Manual QA       | Latest pass/fail by tag/env + listener-mode kiosk view (see [`listeners-and-hooks.md`](listeners-and-hooks.md#off-the-shelf-listeners)) | "Is this build worth my regression hours?"          | kiosk trend via listener (see Off-the-shelf listeners) |
| QA lead         | Weekly trend chart                 | "Is the regression suite stable enough to release?" | trend via listener-fed shared DB |
| Release manager | Multi-env compare, last N runs     | "Same red across both envs, or env-specific?"       | per-run tags + `--projectversion` (no dedicated listener) |
| BA / product    | Tag/epic-filtered trend            | "Is the area I care about regressing?"              | tag-filtered trend (no listener needed) |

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

### Schema reference (read-only analysis + escape hatch)

4 tables, all keyed by `run_start TEXT`. Use this for both ad-hoc read-only analysis AND write-side cleanup when the `-r/--removeruns` CLI path doesn't fit the job (e.g., needing to compute a JOIN before deleting).

| Table | Key | Granularity | Notable columns |
|---|---|---|---|
| `runs` | `run_start` | One row per ingested `output.xml` | `full_name`, `name`, `total/passed/failed/skipped` (counts), `elapsed_s`, `start_time`, `tags`, `path`, `project_version` |
| `suites` | `(run_start, id)` | One row per suite under that run | `full_name`, `total/passed/failed/skipped`, `elapsed_s`, `start_time`, `id` (e.g. `s1`) |
| `tests` | `(run_start, id)` | One row per test under that suite | `full_name`, `passed/failed/skipped` (mutex 1/0), `elapsed_s`, `start_time`, `message` (failure message), `tags`, `id` (e.g. `s1-t1`) |
| `keywords` | `(run_start, name, owner)` | **AGGREGATED** per unique (keyword name, source library) per run — NOT per-call; `owner` is the source library or keyword-file basename (e.g. `BuiltIn`, `SeleniumLibrary`, `MyKeywords`) | `times_run`, `total_time_s`, `average_time_s`, `min_time_s`, `max_time_s`, `passed/failed/skipped` (aggregate counts), `owner` (e.g. `BuiltIn`, `SeleniumLibrary`) |

(multi-suite re-verification 2026-05-30: a keyword called 30× across a 10-test/2-suite run shows one row with `times_run=30` and `average_time_s ≈ total_time_s/times_run` — confirms aggregation is across all calls in the run, not per-test or per-suite; timing values were sub-millisecond in this run — stored as `0.0`; the structural aggregation `times_run=30` is the load-bearing assertion, the avg≈total/times relationship was confirmed within 1 ms tolerance

**Schema verified against `robotframework-dashboard 1.9.0` (T1 venv 2026-05-24).** No FK cascade declared; manual cascade-delete order is `keywords` → `tests` → `suites` → `runs`.

**Timing-column precision**: stored as `TEXT` decimal seconds (e.g., `"0.015"`, `"0.0"`). `start_time` is full datetime with microsecond resolution (e.g., `"2026-05-24 21:01:36.131385"`). Effective duration resolution observed: millisecond (3 decimal places). For sub-millisecond perf analysis, instrument outside the dashboard.

**Read-only analysis example** — flake rate per test across recent runs:

```sql
SELECT name AS test_name,
       COUNT(*) FILTER (WHERE failed=1) AS fails,
       COUNT(*) AS total,
       ROUND(COUNT(*) FILTER (WHERE failed=1) * 1.0 / COUNT(*), 3) AS flake_rate
  FROM tests
 WHERE run_start > '2026-05-01'
 GROUP BY name
HAVING fails > 0
 ORDER BY flake_rate DESC, total DESC;
```

**Keyword performance trend example** — slowest keywords by average call duration (note: `keywords` is per-run aggregated, so a JOIN to `runs` filters by recency; aggregate is call-volume-weighted across runs):

```sql
SELECT k.name, k.owner,
       -- call-volume-weighted across runs: sum(total_time) / sum(times_run)
       ROUND(SUM(CAST(k.total_time_s AS REAL)) / NULLIF(SUM(CAST(k.times_run AS INTEGER)), 0), 4) AS weighted_avg_call_s,
       SUM(CAST(k.times_run AS INTEGER)) AS total_calls
  FROM keywords k JOIN runs r ON k.run_start = r.run_start
 WHERE r.start_time > '2026-05-01'
 GROUP BY k.name, k.owner
HAVING total_calls > 100
 ORDER BY weighted_avg_call_s DESC
 LIMIT 20;
```

**Write-side cleanup recipe** — cascade-delete a run cleanly. Use `BEGIN IMMEDIATE` (not bare `BEGIN`) to acquire the write lock up-front and fail fast if `robotdashboard --server` is holding it. Stop the server first if it is.

```sql
BEGIN IMMEDIATE;
DELETE FROM keywords WHERE run_start = '2026-05-20 17:11:00';
DELETE FROM tests    WHERE run_start = '2026-05-20 17:11:00';
DELETE FROM suites   WHERE run_start = '2026-05-20 17:11:00';
DELETE FROM runs     WHERE run_start = '2026-05-20 17:11:00';
COMMIT;
VACUUM;  -- on large DBs (>500MB) VACUUM can take minutes and locks the DB —
         -- schedule during a maintenance window or use --novacuum posture
```

**Windows / shell-portability**: place the SQL in a file (`cleanup.sql`) and invoke `sqlite3 <db> < cleanup.sql` rather than inline heredoc (PowerShell quoting differs).

**When this is preferable to `-r/--removeruns`**: the CLI handles index/run_start/alias/tag/limit deletion well, but anything requiring a JOIN or computed predicate (e.g., "delete all keyword rows where avg_time_s > 5 across recent runs") lives in SQL.

Cross-ref: §Backup / RPO posture (use `sqlite3 .backup`, not `cp`).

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
- **Auto-update on upload**: by default the server regenerates the dashboard on every upload/delete. Disable with `--noautoupdate` (or `--noautoupdate true` — both forms work per T1 verification against 1.9.0) if write contention or render cost becomes an issue (then use the admin page's "Refresh Dashboard" button manually). See §Anti-patterns for the broader boolean-flag arg-form rule.

Listener-mode interaction (how workers POST results to a running server) is documented in [`listeners-and-hooks.md` §Off-the-shelf listeners → `robotdashboardlistener.py`](listeners-and-hooks.md#robotdashboardlistenerpy).

Client-identity caveat: the listener does HTTPS + server-cert verification but presents **no** client certificate, so it can't authenticate to an **mTLS**-required ingest endpoint on its own — terminate the client cert at a sidecar/proxy. See [`listeners-and-hooks.md` → `robotdashboardlistener.py` "Client-identity / mTLS posture"](listeners-and-hooks.md#robotdashboardlistenerpy).

### Container deployment

For a containerized `robotdashboard --server` deployment with a paired pabot worker, see [`examples/container/`](../../../examples/container/). Source-of-truth files:

- [`examples/container/Dockerfile`](../../../examples/container/Dockerfile) — pinned `python:3.12.7-slim-bookworm`, bakes `robotdashboardlistener.py` at build time from upstream `v1.9.0` tag, non-root user, HEALTHCHECK on `:8543`, named volume at `/data` for SQLite. Binds the server to `0.0.0.0:8543` (NOT `default`/`127.0.0.1`) so the published port is reachable from outside the container.
- [`examples/container/docker-compose.yml`](../../../examples/container/docker-compose.yml) — two services: `rfdash-server` (the dashboard) + `rf-worker` (RF + pabot + listener). Worker uses `depends_on: rfdash-server: condition: service_healthy` to close the "Listener with no running server" anti-pattern. Worker addresses the server via service name `host=rfdash-server` — NOT `host=127.0.0.1` (loopback inside the worker container does not reach the server). The `--listener` path is absolute (`/opt/listener/robotdashboardlistener.py`) because WORKDIR `/home/rfdash` wouldn't resolve a bare filename.

Excerpt (Dockerfile, abridged — see file for full):

<!-- excerpt-source: examples/container/Dockerfile -->
```dockerfile
FROM python:3.12.7-slim-bookworm
ARG LISTENER_TAG=v1.9.0
ADD https://raw.githubusercontent.com/marketsquare/robotframework-dashboard/${LISTENER_TAG}/example/listener/robotdashboardlistener.py /opt/listener/robotdashboardlistener.py
RUN pip install --no-cache-dir 'robotframework-dashboard[server]==1.9.0' 'robotframework==7.4.2' 'robotframework-pabot==2.20.0'
EXPOSE 8543
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 CMD curl -fsS -o /dev/null http://127.0.0.1:8543/ || exit 1
CMD ["robotdashboard", "--server", "0.0.0.0:8543"]
```

Note: the example pins to `robotframework-dashboard 1.9.0` (skill/v0.1.8 verification baseline). Bump the pin when the upstream `dashboard.md Verified against:` header updates.

### Debugging a blank dashboard

**SYMPTOMS**: dashboard page loads but charts are blank / "Loading..." never resolves / devtools console silent. Two distinct sub-symptoms route to two fixes:

- **Overview tab blank but other tabs load** → project-name CSS-meta issue (field-reported; not reproduced on any PyPI version 1.8.2/1.9.0/2.0.0 — see §Anti-patterns "Ingesting runs with CSS-meta or whitespace in project names").
- **All tabs blank** → most commonly opened via `file://`. The generic failure mode: if a dashboard build emits runtime `fetch()` / ES-module / external-`src` loads, browsers refuse them on `file://` for CORS / module-loading reasons and the page stays blank. **However**, the robotdashboard **1.9.0** single-file export does NOT hit this — it is fully self-contained (no runtime `fetch()`, no `type="module"`, no external `<script src>` / `<link href>`), so it renders identically under `file://` and `http://` with an empty console on both (empirically captured 2026-06-11 via non-MCP Playwright + cached Chromium — D22, see note below). If your tabs are blank on a self-contained export, `file://` is **not** the cause; look elsewhere (corrupt/empty `dash.db`, a genuinely older or server-emitted build, or a JS error visible in devtools). Serving over HTTP remains the cheap, always-safe move regardless.

**FIX**:

1. **If `robotdashboard --server` is already running**, use it: `http://127.0.0.1:8543/`. The embedded server handles MIME / CORS correctly.
2. **No server but Python available**: serve via http.server.
   - macOS / Linux: `python3 -m http.server 8080 --directory <dashboard-output-dir>`
   - Windows: `py -m http.server 8080 --directory <dashboard-output-dir>` (Python 3.8+; for older or no Python, see step 3).
3. **No Python**: use any static HTTP server you have — `npx http-server <dir>`, VSCode "Live Server" extension, IIS / Apache / nginx — anything that serves over HTTP. Or ask your automation engineer to host the dashboard.
   - If you already use Docker: `docker run --rm -p 8080:80 -v "$PWD/<dashboard-output-dir>:/usr/share/nginx/html:ro" nginx:alpine`, then open `http://localhost:8080/dashboard.html` (nginx:alpine has autoindex off and no `index.html`, so the bare `/` 404s — hit the file directly, or rename your output to `index.html`). This is a throwaway static-serve, distinct from the `robotdashboard --server` container recipe (§Server-mode posture).

Then open browser devtools → Console. Real errors (404s, JSON parse failures, missing data files, CSS-selector syntax errors) become visible.

(Empirical update (2026-06-11): the `file://` JS-failure was tested with a **non-MCP** Playwright (Playwright MCP blocks `file://` at the tool level; raw Playwright + cached Chromium does not). On the robotdashboard 1.9.0 single-file export it did **NOT** reproduce — `file://` and `http://` render byte-identically (`body.innerHTML` 701,980 on both) with a fully-empty console on both legs, and a no-flag control (without `--allow-file-access-from-files`) was identical. Static analysis confirms why: the export has 0 runtime `fetch()`, 0 `type="module"`, 0 external `<script src>` / `<link href>` — nothing for `file://` to break. The generic browser-security mechanism above still holds for any build that *does* emit external loads, but the current export is self-contained, so file:// is a non-issue for it. See §D22 and the prior carry-forward §D22.)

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

Listener-mode integration moved to [`listeners-and-hooks.md` §Off-the-shelf listeners → `robotdashboardlistener.py`](listeners-and-hooks.md#robotdashboardlistenerpy). Pattern 1 (single-writer consolidator) remains here.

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
- **Pin `robot --name <Project>` for stable trend identity**. The Overview tab uses the project name as a CSS selector; names with CSS metacharacters (whitespace, `.`, `#`, `(`, `)`, `:`, `/`, `[`) may break it (field-reported against unspecified 1.9.x; NOT reproduced on any PyPI version 1.8.2/1.9.0/2.0.0 — see §Anti-patterns "Ingesting runs with CSS-meta or whitespace in project names"). Use kebab-case or snake_case (`my-suite-name`) as a precaution; select tests via `--include` / `--suite` rather than encoding them into the project name.
- **Flaky-test triage**: filter by test name + date range; the tool surfaces tests with mixed pass/fail history. Then walk through `parallel-and-flake.md` §Flake decision tree — the dashboard is the *historical* lens; the decision tree is the *per-test* triage path. When triage settles on a defect, file with the `defect:<id>` convention from `tags.md`.
- **Multi-env comparison**: ingest staging + prod outputs into the same DB. Disambiguate via per-run tags (`-o output.xml:staging` / `-o output.xml:prod`) or `--projectversion=staging-1.2.3` so the dashboard's filter separates them. Without env disambiguation, overlapping test names confuse the UI.
- **Perf-trend workflow** (`kind:perf` runs only): ingest perf outputs into a SEPARATE DB (`robot_results_perf.db`) — never mix with functional-suite trends. Use the dashboard's per-test timing chart to monitor p95/p99 against `perf-boundary.md` §Retune playbook (the "p99 sustains within 80% for 7 days → raise the cap" rule consumes these trend lines) (see [`listeners-and-hooks.md` §Anti-patterns "Listener + perf measurement"](listeners-and-hooks.md#anti-patterns) for why perf and listener share no run).
- **Sharing dashboard URLs**: when handing a link to a teammate, include filters in the URL (env, date range, test-name pattern) so context travels. Otherwise the link opens to the default view and the receiver doesn't know what to look at.
- **Offline kiosk / air-gapped dashboard**: pass `--offlinedependencies` to embed Chart.js / Bootstrap locally instead of CDN-loading them — required for environments without outbound internet.
- For listener-driven kiosk / trend-dashboard workflows, see [`listeners-and-hooks.md` §Off-the-shelf listeners → `robotdashboardlistener.py`](listeners-and-hooks.md#robotdashboardlistenerpy).

## CLI essentials

Optional flags beyond the core ingest/render verbs that earn space in real workflows. Reach for them when the situation matches.

- **`-j/--forcejsonconfig [true|false]`** — force the provided `--jsonconfig` to override the browser localStorage cache. Accepts both forms: bare `--forcejsonconfig` (presence flips the default `False` → `True`), OR explicit `--forcejsonconfig true|false`. Reach for it when editing the JSON config between runs and the browser-cached settings are stale.

- **`-m/--messageconfig FILE`** — regex-based grouping of failure messages. Aggregates "same root cause, many affected tests" failures into one bucket in the trend view. Reach for it on suites where flake produces clusters of near-identical stacktraces.

- **`-q/--quantity N`** — limit the rendered dashboard to the most recent N runs in trend charts (default `20`). Reach for it when team history is large but the visible view should focus on the past sprint/month.

- **`-t/--dashboardtitle <STRING>`** — set a custom dashboard HTML title (default: `Robot Framework Dashboard - <timestamp>`). Reach for it on branded / multi-team kiosks where the team or product name should appear in the browser tab.

- **`-z/--timezone <OFFSET>`** — set timeline display timezone. Takes a **UTC offset string only** (e.g. `+02:00`, `-05:00`, `+00:00`) — IANA names like `Europe/Paris` are not documented as supported. Use `--timezone=-05:00` (with `=`) for negative offsets so `-` isn't parsed as a new flag. Default is auto-detected from the machine's local timezone. Reach for it when stakeholders are global and the default UTC timeline reads off-by-a-day for non-UTC audiences.

- **`--novacuum [true|false]`** — skip the post-ingest SQLite `VACUUM` step. Accepts both forms (presence flips `False` → `True`). Reach for it on large historical DBs (>500MB) where `VACUUM` dominates ingest time; downside is bloat over many runs without compaction.

- **`--offlinedependencies [true|false]`** — bundle Chart.js + Bootstrap into the rendered HTML instead of CDN-loading them. Accepts both forms: bare `--offlinedependencies` (presence flips the default `False` → `True`), OR explicit `--offlinedependencies true` / `--offlinedependencies false`. Reach for environments without outbound internet egress: air-gapped or kiosk viewing, hospital intranets, classified networks, SCIFs, factory-floor kiosks.

- **`--projectversion LABEL`** — tag each ingested run with a project-version label (e.g., `release-2026.05`). Reach for it on multi-release histories where you want to filter / compare by release line in the dashboard UI. Cannot be mixed with `version_*` tags on the same run.

## Anti-patterns

**Operator concerns** (engineer / DevOps):

- Manually editing the SQLite DB (schema evolves; use CLI / API).
- Hosting the SQLite DB on a network share with multiple writers (file locks bite; use MySQL via `-c/--databaseclass` or a single-writer-consolidator architecture).
- Exposing the `-s/--server` HTTP service to the public internet without auth and TLS — defaults are unauthenticated. Pair `host:port:user:pass` with `--ssl-certfile`/`--ssl-keyfile`, or front-door with a reverse proxy.
- **Misreading boolean-flag arg-forms** — every boolean flag in `robotdashboard --help` accepts BOTH forms: bare `--flag` (presence flips the default) AND explicit `--flag true|false`. The trap is the DEFAULT direction (read `--help` for each):
  - Flags defaulting **True** (passing the flag DISABLES): `-g/--generatedashboard`, `-l/--listruns`. **Counterintuitive** — `-l` reads like "enable list" but means "do NOT list."
  - Flags defaulting **False** (passing the flag ENABLES — standard semantics): `-u/--uselogs`, `--noautoupdate`, `--offlinedependencies`, `--novacuum`, `-j/--forcejsonconfig`. Double-negative names (`--no*`) mean "presence ENABLES the no-behavior" (i.e., disables the underlying thing — `--noautoupdate` disables auto-regen).
- **Believing the old "presence-only-flip" claim** — earlier versions of this doc framed these flags as presence-only. Verified against `robotdashboard 1.9.0` (2026-05-24): ALL boolean flags accept the explicit `true|false` form too. If a CI script previously avoided explicit values because of the old framing, you can simplify.
- `actions/cache` on a writable SQLite DB across parallel matrix jobs (last-writer-wins; concurrent writes corrupt — use the single-consolidator pattern with a `concurrency:` key).
- Mixing perf-trend and functional-trend data in one DB.
- **Ingesting runs with CSS-meta or whitespace in project names** — **Status**: field-reported on an unspecified 1.9.x; NOT reproduced on ANY PyPI version tested — 1.8.2, 1.9.0, and 2.0.0 (last 1.8.x → first 2.x, the full bisection window) — treat as precautionary. SYMPTOM: Overview tab is blank with no console error under `file://` (other tabs load fine). Under HTTP (see §Debugging a blank dashboard), the console shows a CSS-selector syntax error. CAUSE: `robot --name "QA Suite (Smoke)"` writes a `run_start`-keyed row, but the Overview-tab JS uses the name as a CSS selector and the metacharacters (whitespace, `.`, `#`, `(`, `)`, `:`, `/`, `[`) break it. Unicode letters/digits are fine if no metacharacters (per CSS Selectors Level 3 §10.2). (Empirical: tested against pinned robotdashboard 1.9.0 (2026-05-30) and cross-version 1.8.2 + 2.0.0 (2026-06-10) via Chromium/Playwright over HTTP — the Overview-blank/CSS-selector SyntaxError did NOT reproduce on any leg; `QA Suite (Smoke)` rendered fully with zero console errors each time. No *documented* CSS-selector or name-escaping change appears in the 1.8.2→2.0.0 changelog/releases, consistent with (but not proof of) the non-reproduction — absence of a changelog entry is not proof that no relevant code changed. The 2026-05-20 field report was against an unspecified 1.9.x build not represented on PyPI; the field symptom (blank under `file://` with no console error) was previously hypothesized to relate to a `file://` module-load failure (D22), but that hypothesis was **tested and did NOT reproduce** on the 1.9.0 self-contained export (D22, 2026-06-11: file:// == http://, both render fully with an empty console; the export has no runtime fetch/module/external loads for file:// to break), so it no longer explains the field symptom for this build — the field cause remains unresolved (likely an unobtainable pre-release build or an environment-specific issue). The kebab/snake_case naming guidance remains precautionary — safe names avoid the risk regardless of version. See §D21 and §D21.) FIX: pin `robot --name <kebab-or-snake-case>`; select via `--include` / `--suite` for disambiguation. **What to file**: report the exact project name + URL + browser-console screenshot to your automation engineer; don't file as "dashboard is broken."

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
