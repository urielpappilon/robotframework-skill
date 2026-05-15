# Rebot — post-processing, --combine vs --merge, log slimming, pabot fallback

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-15. See ../../../CHANGELOG.md for revision history.

Rebot is Robot Framework's post-processor — the same code path `robot` uses internally to write `output.xml` / `report.html` / `log.html`. Run it standalone for rerun-merge, cross-run aggregation, log slimming, and re-generating reports from a kept `output.xml`. Scope per design spec §5. Load when post-processing pabot output, recovering from failed default processing, slimming oversized logs, or regenerating reports. Cross-refs: `parallel-and-flake.md` (pabot mechanics, rerunfailed flow), `project-setup.md` (CI integration, secret-leak prevention), `dashboard.md` (run-over-run trends), `perf-boundary.md` (perf-test exclusion), `tags.md` (tag-based replay).

## What rebot is, when you need it

Rebot is read-only over a kept `output.xml`: nothing re-executes; reports re-render from XML. Standalone uses: **rerun-merge** (original + `--rerunfailed` rerun, rerun supersedes), **cross-run aggregation** (peer suites from multiple runs in one report — staging + prod, Monday + Tuesday), **log slimming** (strip passed-keyword detail from oversized `log.html`), **regeneration** (produce `report.html` / `log.html` from an `output.xml` that survived a build whose default rendering failed).

`output.xml` is the canonical record of a test run; rebot is a read-only renderer over it. The "no hand-edit" rule lands as integrity, not aesthetics — every report, dashboard, and CI gate downstream trusts that file.

**report.html vs log.html** (the non-coder anchor): `report.html` is the pass/fail summary for triage and stakeholder sharing; `log.html` is the step-by-step keyword drilldown for failure investigation. Open `report.html` first, then click into `log.html` for any specific failure.

## Symptom to section map

| Symptom                                              | Section          |
|---|---|
| CI produced no report.html; I have output.xml        | §CLI essentials  |
| Pabot said "merge skipped" or auto-merge crashed     | §Pabot fallback A |
| Some pabot workers crashed; output is partial        | §Pabot fallback B |
| Want to view staging + prod runs in one report       | §Pabot fallback C |
| Screenshots in pabot run don't render in log.html    | §Pabot fallback D |
| Reran failed tests; want one report with both passes | §Rerun-merge      |
| output.xml or log.html too big / too slow to load    | §Slimming         |
| Need to rerun all my P1 failures from yesterday      | §Tag-based replay |
| Same suite name overwrites my local output.xml       | §Output naming    |
| CI failed; want to triage locally from the artifact  | §From CI to local |

## Glossary

- **test path** — dotted form `suite.subsuite.test` that uniquely identifies a test across an `output.xml`. `--merge` matches on test path.
- **peer suites** — sibling top-level suites in a combined report. When given multiple inputs, rebot creates a synthetic root suite and attaches each input as a peer.
- **merge metadata** — badges rebot writes into a merged report marking which input each test's result came from (e.g. "was FAIL in original; merge: rerun").
- **`output.xml`** — the canonical XML record of one robot run (suites, tests, keywords, timings, status). Always kept; rebot is a read-only renderer over it.
- **rebot** — the post-processor that ships with Robot Framework. Same binary internally used by `robot` to write report / log / output; standalone-callable.

## Rebot CLI essentials

- `--output FILE` / `--report FILE` / `--log FILE` — name the artifact outputs. `--report NONE` / `--log NONE` suppress when only `output.xml` matters (a CI gate that reads `output.xml` programmatically and never opens the report).
- `--processemptysuite` — don't fail when input has no tests (e.g. an `--include` tag filter excluded everything in CI). Does NOT rescue truncated or malformed XML.
- `--include TAG` / `--exclude TAG` — filter tests at rebot time. Read by tag (`priority:P1`, `kind:smoke`).
- `--skiponfailure TAG` — re-classify failures with this tag as skipped (used with downstream `--report-status` policy).
- `--name "Suite Name"` — set the top-level suite name. **Required when combining inputs whose test names overlap** (see §Pabot fallback C).
- `--starttime YYYYMMDD-HHMMSS` / `--endtime YYYYMMDD-HHMMSS` — set report timeline when combining runs from different days (otherwise the timeline reads as gibberish).
- `--xunit FILE` — emit JUnit XML alongside (CI gating, GitLab / Jenkins test-results consumption).

Note: `--rerunfailed` is a `robot` flag, NOT a rebot flag. It only appears in §Rerun-merge below where it's the right tool.

## Exit codes

Standard RF exit codes: `0` all passed (or empty suite with `--processemptysuite`); `1-249` count of failed tests (capped at 249); `250` 250+ failures (the cap value); `251-255` internal error (malformed input, file not found, etc.).

CI handling pattern:

```bash
rebot ... || rc=$?
if [ ${rc:-0} -ge 251 ]; then echo "rebot failed: $rc"; exit $rc; fi
# rc 1-250 = test failures; let downstream policy decide
```

`--report NONE --log NONE` does NOT change exit semantics.

## Combine vs --merge

The single largest source of rebot confusion. There is NO `--combine` flag. The two modes:

- **Combine (default — no flag)**: `rebot A.xml B.xml` → A and B become peer top-level suites in one report. Use for cross-run aggregation: staging + prod, env-A + env-B, Monday + Tuesday runs. Suite trees stay separate.
- **Merge (`--merge`)**: `rebot --merge A.xml B.xml` → B's results OVERWRITE A's at matching test paths. **Last input wins.** Use for rerun supersedes (the rerun's pass replaces the original's failure). The merged report shows merge-metadata badges marking the override.

**Side-by-side example.** Two inputs A and B, each with one test `Login.Valid Credentials`, A=FAIL, B=PASS.

`rebot A.xml B.xml` (combine, the default):

    Combined report
    ├── A
    │   └── Login.Valid Credentials  FAIL
    └── B
        └── Login.Valid Credentials  PASS

`rebot --merge A.xml B.xml` (merge):

    Merged report
    └── Login.Valid Credentials  PASS  (was FAIL in A; merge: B)

Rule of thumb: same suite shape between inputs → `--merge`. Different shapes or different environments → default (no flag).

## Slimming oversized output

- `--removekeywords passed | for_loop | wait | name:<Keyword>` — drops keyword detail from the named class. **Intentional data loss; passed keywords are noise for triage; never re-run rebot on an output you already slimmed (the data is gone).** Keep the unslimmed `output.xml` as source of truth.
- `--flattenkeywords name:<Keyword>` — collapses retry noise (e.g. `Wait Until Keyword Succeeds` ladders) into a single row.
- `--splitlog` — chunks `log.html` into multiple files. Preserves drilldown for >10 MB logs at the cost of one extra HTTP request per chunk.

**Order matters**: filter first, then format. Re-running rebot can't recover dropped keyword data. The disciplined pattern is "keep the unslimmed `output.xml` as source of truth, emit slim artifacts alongside."

**Secrets-leak callout.** Credentials passed as keyword arguments land in `output.xml` verbatim. `--removekeywords name:Login With Credentials` is the last-mile post-hoc redaction tool when prevention (env-var or vault lookup inside the library) didn't happen. This is mitigation, not a substitute for the prevention pattern — cross-ref `project-setup.md` §Output-leak prevention.

**Perf carve-out.** For `kind:perf` runs, do NOT slim — keyword-level timing IS the forensic record. Slimming is for functional-suite log size, not perf outputs.

## Rerun-merge canonical pattern

The recipe:

```bash
robot --output original.xml tests/
robot --rerunfailed original.xml --output rerun.xml tests/
rebot --merge original.xml rerun.xml
```

Why `--merge` (not default combine): the rerun has the same suite shape as the original; we want the rerun's outcome to supersede. Chained reruns work: `rebot --merge original.xml rerun1.xml rerun2.xml` produces a report whose merge chain shows the supersede history. Last input wins.

**Determinism boundary callout.** `--merge` masks intermittent failures by design. A merged green over a non-deterministic SUT looks ship-ready but isn't. Pair with a flake-detection signal (see `dashboard.md` §Flaky-test triage) before treating a merged green as release-ready.

**Perf-test exclusion callout.** NEVER include `kind:perf` tests in `--rerunfailed` inputs. Perf retries launder real regressions into "passed"; perf failures are signal, not noise. Cross-ref `perf-boundary.md` §Retry forbidden for perf tests.

## Tag-based replay at rebot time

Rerun a tag subset from yesterday's output and merge the replay back in:

```bash
robot --rerunfailed yesterday.xml --include priority:P1 \
      --output p1-rerun.xml tests/
rebot --merge yesterday.xml p1-rerun.xml
```

For a tag-filtered view of an existing output (no rerun, just a re-render):

```bash
rebot --include priority:P1 --output p1-view.xml yesterday.xml
```

## Output naming for iterative local runs

Default `output.xml` silently overwrites between local debugging runs. Pick one pattern: per-second filename `robot --output output-$(date +%H%M%S).xml`, or per-run directory `robot --outputdir runs/$(date +%Y%m%d-%H%M%S)/`. CI typically pins fixed names plus artifact upload; this is for local iteration where you want to compare yesterday's failure to today's.

## From CI failure to local triage

1. CI failed → download the `output.xml` artifact from the run.
2. Locally regenerate report and log: `rebot --report local-report.html --log local-log.html output.xml`.
3. Open `local-report.html` → click the failing test → drills into `local-log.html` at the failing keyword.
4. If you need just the failures rerun locally:

   ```bash
   robot --rerunfailed output.xml --output rerun.xml tests/
   rebot --merge output.xml rerun.xml --report final.html
   ```

## Pabot recovery and fallback templates

Each template leads with the symptom a dev would search for, then the cause, then the recipe.

**A. "Rebot was skipped" / pabot summary says no merge ran.** Cause: `--no-rebot` flag (memory pressure) skipped auto-merge.

```bash
rebot --merge pabot_results/*/output.xml \
  --output output.xml --log log.html --report report.html
```

**B. `ExpatError: not well-formed` or similar XML parse error on `pabot_results/` merge.** Cause: one or more worker processes crashed mid-write, leaving truncated `output.xml` files. Default-empty-glob and shell-strict concerns made the prior recipe fragile; the resilient version validates each input through Python (an RF dependency, so portable) before adding it to the merge set:

```bash
shopt -s nullglob
declare -a intact
for f in pabot_results/*/output.xml; do
  python -c "import xml.etree.ElementTree as ET, sys; ET.parse(sys.argv[1])" "$f" 2>/dev/null \
    && intact+=("$f")
done
if [ ${#intact[@]} -eq 0 ]; then
  echo "No intact pabot outputs to merge" >&2; exit 1
fi
rebot --merge "${intact[@]}" --output output.xml
```

**C. Cross-env report needed (staging + prod, same tag taxonomy, overlapping test names).** Cause: same test name in both envs without disambiguation → two peer suites both named "Tests" with identical inner test names, which collapses the report.

```bash
rebot --name staging --output staging-named.xml staging/output.xml
rebot --name prod --output prod-named.xml prod/output.xml
rebot staging-named.xml prod-named.xml \
  --output combined.xml --report combined-report.html
```

(Alternative: stamp each input with `--metadata env:staging` / `--metadata env:prod` and filter on `env` in a downstream dashboard.)

**D. Pabot finished, `report.html` opens, but screenshots / videos / per-step artifacts don't render (broken-image links).** Cause: pabot run forgot `--artifactsinsubfolders` — artifacts live under per-process subfolders but the report links them at the top level. Rebot CAN'T fix this — artifacts are already scattered. Manual workaround: `find pabot_results -name '*.png' -exec cp {} report-dir/screenshots/ \;`. Prevention: use `pabot --artifacts png,mp4,txt --artifactsinsubfolders` next run. Cross-ref `parallel-and-flake.md` §Artifact aggregation.

## Scale notes

rebot loads `output.xml` fully into memory. Rough cliffs:

| output.xml size  | rebot RAM       | wall-time (mid-tier laptop) | tactic                                  |
|---|---|---|---|
| <50 MB           | <500 MB         | seconds                     | normal                                  |
| 50-200 MB        | 500 MB - 2 GB   | tens of seconds             | normal                                  |
| 200-500 MB       | 2-5 GB          | minute-scale                | pre-slim each input via `--removekeywords passed` before merging |
| 500 MB+          | 5+ GB; OOM risk | many minutes; failure mode  | slim aggressively; consider `--splitlog`; on CI raise the runner's RAM |

Combine (default mode) of N inputs is roughly O(N × input-size) in memory. For matrix runs with 20+ outputs, slim each input first (per-worker `rebot --removekeywords passed`) then combine.

## Anti-patterns

- Hand-editing `output.xml` to mask failures.
- Treating `--combine` as a flag (it isn't — combine is the default mode when given multiple inputs).
- Confusing combine and merge modes (the most common rebot user error).
- `--removekeywords ALL` to make logs smaller "for CI" — loses debug data; use `--removekeywords passed` instead.
- Re-running rebot to "fix" stats — rebot is deterministic over its input.
- Treating rebot as a substitute for a trend dashboard (rebot is per-run; the dashboard is across-run).
- Slimming `kind:perf` outputs — keyword-level timing IS the forensic record.
- Including `kind:perf` tests in `--rerunfailed` + `rebot --merge` recipes — perf retries launder real regressions.
- Treating a merged-green report as ship-ready without checking flake history (see §Rerun-merge determinism boundary).

## Cross-refs

- `parallel-and-flake.md` — pabot mechanics, `--rerunfailed` flow, artifact aggregation prevention.
- `project-setup.md` — CI integration, `output.xml` consumption pipelines, Output-leak prevention (secrets in keyword args).
- `dashboard.md` — trend visualization across many rebot outputs; flake-history when rerun-merge masks the underlying flake.
- `perf-boundary.md` — why `kind:perf` is excluded from rerun-merge and slimming.
- `tags.md` — tracker-tag conventions for tag-based replay.
