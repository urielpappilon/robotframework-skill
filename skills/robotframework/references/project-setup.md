# Project setup — layout, secrets, test data, observability, CI/CD, tooling

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-15. See ../../../CHANGELOG.md for revision history.

Folder layout, suite-level `__init__.robot` patterns, argument files, secrets, test data, observability beyond `report.html`, CI/CD skeletons, container guidance, tooling config, CLI options worth knowing. Load when scaffolding a project, adding a CI stage, hardening a leak path, or auditing artifact retention. Cross-refs: `tags.md` (pre-commit validator), `parallel-and-flake.md` (Pabot artifacts, retry policy), `listeners-and-hooks.md` (evidence-capture), `../SKILL.md` (load-bearing rules), `rebot.md` (post-processing), `dashboard.md` (trend visualization).

## Folder layout

The canonical shape. Adjust names, not topology.

    project-root/
      tests/                          # .robot test files
        __init__.robot                # project-wide setup/teardown
        billing/
          __init__.robot              # area-specific overrides
          invoicing/
            001_create_invoice.robot
            002_refund_invoice.robot
        identity/
          __init__.robot
          login/
            001_password_login.robot
      resources/                      # aggregator keywords (layer 4 — see library-design.md)
        billing/
          invoicing.resource
        identity/
          login.resource
        common/
          waits.resource
      libs/                           # custom Python libraries (layers 1-3)
        billing/__init__.py
        common/timeouts.py
      data/
        ci/                           # per-env test data: CSV / JSON / YAML
          users.yaml
        local/
          users.yaml
      environments/                   # env-specific .resource (URLs, env names — NOT secrets)
        ci.resource
        staging.resource
      args/                           # argument files (also fine at project root)
        ci.args
        nightly.ci.args
        local.args
        debug.args
      defects/                        # in-repo defect records (no external tracker)
        order-total-rounding.md
      .github/workflows/robot.yml     # CI pipeline
      .pre-commit-config.yaml         # pre-commit hooks
      pyproject.toml                  # [tool.robotidy], [tool.robocop], deps
      .robocop                        # optional standalone robocop config
      README.md

Per-directory purpose:

- `tests/` — `.robot` files; pattern `tests/<area>/<feature>/<id>_<slug>.robot`. One feature per file, ≤10 tests per non-data-driven suite.
- `resources/` — `.resource` aggregator keywords (business-action layer; cross-ref `library-design.md`). Tests import from here; never from `libs/` directly.
- `libs/` — custom Python libraries (layers 1-3). Tests don't import these directly.
- `data/<env>/` — test data. Same filenames per env so `--variable ENV:ci` swaps the data lookup.
- `environments/` — `.resource` files with env names + URLs. **Never secrets.**
- `args/` — argument files (goal-based; below). Living at project root is also fine.
- `defects/` — in-repo defect records (`defects/<slug>.md`), one file per defect, used when there is no external tracker. Committed in the same PR as the first test that carries its `defect:<slug>` tag. See `tags.md` §In-repo defect marker. Lives in the project repo alongside `tests/`.
- `pyproject.toml` — Python project config plus `[tool.robotidy]` and `[tool.robocop]` sections.

## Suite-level `__init__.robot` patterns

Suite directories can carry `__init__.robot` for suite-level setup, teardown, metadata, and shared variables. Two-tier hierarchy:

- **Root `tests/__init__.robot`** — project-wide setup/teardown. Validate environment (required env vars present, `${ENV}` resolved). Tear down anything global (close browsers, drop temp namespaces).
- **Per-area `tests/<area>/__init__.robot`** — area-specific setup overriding root selectively. Identity tests run a login fixture; billing tests seed a tenant. Each area owns its lifecycle.

Cleanup hierarchy:

- **Suite teardown** — shared resources (a browser, a logged-in session, a seeded tenant). Use `TRY/EXCEPT` per step (Rule 3 — `../SKILL.md`); a failure must not bail the chain.
- **Test teardown** — per-test fixtures (rows inserted, files written). Pair with per-test setup so tests stay self-contained (Rule 1).

Omit `__init__.robot` when a suite needs no extra orchestration; don't add an empty stub.

## Argument files (goal-based naming)

Argument files capture run intent. Many can coexist; each documents the choice in comments. Usage: `robot -A ci.args tests/`.

`ci.args` — default CI run:

    # Default CI: active tests only, skip known flakes, pin env
    --include    state:active
    --exclude    flaky:true
    --variable   ENV:ci
    --variablefile  environments/ci.resource
    --xunit      xunit.xml
    --output     output.xml
    --report     report.html
    --log        log.html

`nightly.ci.args` — extended overnight matrix:

    # Nightly: include drafts, extended timeouts, more retries (via listener)
    --argumentfile  ci.args
    --include       state:draft
    --variable      DEFAULT_TIMEOUT:60s
    --listener      RetryFailed:3

`local.args` — dev / recorder / semi-manual runs:

    # Local dev: include drafts + manual, dialogs allowed, verbose logs
    --include    state:active OR state:draft
    --include    automation:manual
    --variable   ENV:local
    --variablefile  environments/local.resource
    --loglevel   DEBUG

`debug.args` — single-test debugging:

    # Debug: trace logs, smaller subset, custom listener, no teardown bail
    --loglevel        TRACE:INFO
    --listener        DebugListener
    --include         id:5.2.1
    --skipteardownonexit
    --name            DebugRun
    --metadata        Purpose:debugging

Combine via `--argumentfile` includes (see `nightly.ci.args`). Keep each file goal-focused; resist a monolithic `robot.args`.

## Secrets handling

The cardinal rule: **never commit credentials to `.resource` or `.robot`**. Three legitimate sources:

1. **Environment variables** — reference via `%{VAR}` syntax in tests and resources. CI injects from its secret store.
2. **Vault-backed variable file** — `--variablefile vault_secrets.py:env=ci` where the Python file pulls from Hashicorp Vault, AWS Secrets Manager, Doppler, or 1Password CLI at run time.
3. **Per-worker value sets** — pre-provisioned credential pools via PabotLib `Acquire Value Set` (cross-ref `parallel-and-flake.md`).

`environments/` resource files hold env names and URLs **only**; they get committed and reviewed in the open. Secrets live elsewhere.

### Output-leak prevention

RF logs argument values to `output.xml` and `log.html` by default. `Login    alice@example.com    hunter2` writes both values to the log. Mitigations:

- **`${EMPTY}`-defaulted variable resolved at runtime** — declare `${PASSWORD}=    ${EMPTY}` and assign inside the keyword (`${PASSWORD}=    Get Secret    user_password`) so the literal never crosses the keyword boundary.
- **`BuiltIn().log_to_console` with `level=NONE`** — silences the log entry for that call site from Python.
- **Sanitizing listener** — V3 listener that scrubs sensitive arg patterns in `end_keyword`; pair with `Set Log Level`. Cross-ref `listeners-and-hooks.md`.
- **`gitleaks` / `trufflehog` pre-commit hook** — catches accidental commits before push.

Anti-pattern: hardcoded UUIDs pinning across runs (a tenant ID, a feature-flag GUID). Resolve lazily via a keyword (`Get Or Create Tenant`).

## Test data

Where data lives, how it's classified, how parallel workers stay isolated.

- **Location** — structured under `data/<env>/`. Programmatic generation via fixtures (Faker in `libs/`) for most cases; DB seeding for high-fidelity history.
- **Data classification** — every dataset is labeled PII / PHI / financial / public. Classification informs storage location, access, and retention. Production-derived data MUST be masked (Faker / static substitution) before commit.
- **Synthetic vs anonymized vs production-derived** — prefer synthetic; anonymized only when production fidelity matters; production-derived only with explicit data-protection sign-off and a documented masking pipeline.
- **Parallel-worker isolation** — `${PROCESS_ID}` suffix or UUIDv7 in artifact names; per-worker DB schema namespace (`test_<worker_id>_<table>`). Never share mutable rows. Cross-ref `parallel-and-flake.md`.
- **Random vs deterministic** — deterministic by default. If random is required, log the seed (`${SEED}=    Generate Random Seed`, `Log    Seed: ${SEED}`) so CI captures the value and failure reproduction can replay it.
- **Fixture rotation** — refresh long-lived data (admin accounts, payment cards) on a documented cadence (quarterly is typical). Rotation runbook lives next to the fixture.
- **Snapshot vs seed** — seed (programmatic) for fast / deterministic / parallel-safe; snapshot (DB dump) only for high-fidelity legacy state, with refresh runbook to prevent schema drift.

## Observability beyond `report.html`

Default RF outputs (`output.xml`, `log.html`, `report.html`) cover small-suite needs. For shared visibility, evidence retention, and large-scale parallelism:

- **`output.xml` consumption pipelines** — Allure (`robotframework-allure`) for stakeholder reports; ReportPortal for trend analysis and defect linkage; ELK for structured log ingestion. Full IaC deferred to v2 (backlog V2-4).
- **`robotframework-dashboard`** — lightweight SQLite-backed run-over-run trend dashboard; the middle ground between raw `report.html` and ReportPortal. See `dashboard.md` for setup, security posture, and decision matrix.
- **Failure evidence** — screenshot listener on `Run Keyword On Failure`, `Take Screenshot` in teardown, Browser library `--video=on-failure`. Cross-ref `listeners-and-hooks.md`.
- **Artifact size budget under heavy parallelism** — under 100+ workers, `output.xml` reaches hundreds of MB and `log.html` becomes unviewable. Full slimming recipes — `--removekeywords` / `--flattenkeywords` / `--splitlog`, order-of-operations, and the secret-leak post-hoc mitigation framing — in `rebot.md` §Slimming oversized output.
- **Retention policy** — `output.xml` 90 days, `log.html` 30, screenshots 14, videos only on failure. Override per regulatory context (cross-ref `compliance-stub.md`).
- **Custom listeners** — capture API responses, network logs, assertion deltas into a per-test evidence bundle. Cross-ref `listeners-and-hooks.md`.

## CI/CD pipeline skeletons

Minimal shapes; agents adapt to project conventions. Full IaC is deferred to v2-4.

`.github/workflows/robot.yml`:

    name: robot
    on: [push, pull_request]
    jobs:
      run:
        runs-on: ubuntu-latest
        strategy:
          matrix:
            python-version: ['3.11', '3.12']
        steps:
          - uses: actions/checkout@v4
          - uses: actions/setup-python@v5
            with:
              python-version: ${{ matrix.python-version }}
          - uses: actions/cache@v4
            with:
              path: |
                ~/.cache/pip
                ~/.cache/ms-playwright
              key: rf-${{ matrix.python-version }}-${{ hashFiles('pyproject.toml') }}
          - run: pip install -e . && rfbrowser init
          - run: robot -A ci.args tests/
          - if: failure()
            run: robot --rerunfailed output.xml -A ci.args tests/ && rebot --merge output.xml output_rerun.xml
          - if: always()
            uses: actions/upload-artifact@v4
            with:
              name: rf-results-${{ matrix.python-version }}
              path: |
                output.xml
                log.html
                report.html
                xunit.xml

`.gitlab-ci.yml` (equivalent shape, less verbose):

    robot:
      image: marketsquare/robotframework-browser:18-jammy
      cache:
        paths:
          - .cache/pip
          - .cache/ms-playwright
      script:
        - pip install -e .
        - robot -A ci.args tests/ || robot --rerunfailed output.xml -A ci.args tests/
        - rebot --merge output.xml output_rerun.xml
      artifacts:
        when: always
        paths: [output.xml, log.html, report.html, xunit.xml]
        reports:
          junit: xunit.xml

### Flaky-test alert policy

| Retry-pass rate | Action |
|---|---|
| <10% | Silent retry; no alert |
| 10-50% | Slack / PagerDuty webhook to owner |
| >50% | Hard fail; STOP retrying (cross-ref `../SKILL.md` Rule 15 + `parallel-and-flake.md`) |

## Container / Docker guidance

- **Pinned base images** — `marketsquare/robotframework-browser:18-jammy` (Browser), `ppodgorsek/robot-framework` pinned by digest (Selenium). Never `:latest` in production.
- **`--ipc=host` and `--shm-size=2g`** — required for Chromium under Pabot. Default `/dev/shm` (64MB) is a well-known crash source.
- **`xvfb-run` wrapper** — when headed Selenium fidelity is required in a headless container (`xvfb-run -a robot tests/`).
- **K8s Job/CronJob templates** — deferred to v2-10.

## Tooling config

- **`robotidy`** — **mandatory**. Auto-formats `.robot`/`.resource`. Config in `pyproject.toml` `[tool.robotidy]` (preferred) or `.robotidy`. Pre-commit runs `robotidy --check`.
- **`robocop`** — **recommended**. Lints code smells / style. Config in `pyproject.toml` `[tool.robocop]` or `.robocop`. Distinguish required rules (parser errors, missing tags) from nice-to-have.
- **Alternative tooling** — requires user notice + explicit confirmation. The skill warns; doesn't override.
- **`pre-commit` hook** — minimally `robotidy --check` + `robocop` + `validate_tags.py` (cross-ref `tags.md`) + `gitleaks`.

## CLI options worth knowing

The top 17. Each one-line.

| Option | Purpose |
|---|---|
| `--variable NAME:value` | Override a single variable at run time |
| `--variablefile path[:args]` | Load variables from Python/YAML file (vault-backed pattern) |
| `--include tag` / `--exclude tag` | Tag-based selection (queryable taxonomy) |
| `--rerunfailed output.xml` | Re-run only failed tests from a prior output |
| `--randomize tests/suites/all/none[:seed]` | Surface order dependencies; log the seed |
| `--dryrun` | Parse + resolve without executing (catches syntax / import errors) |
| `--listener LISTENER` | Attach a listener (V3 preferred — see `listeners-and-hooks.md`) |
| `--exitonfailure` | Stop the run on first test failure (debug aid; never in CI) |
| `--skipteardownonexit` | Skip teardowns on Ctrl-C; leaves state for inspection |
| `--name X` / `--doc X` / `--metadata K:V` | Run-level identity for downstream consumers |
| `--output file` / `--log file` / `--report file` / `--xunit file` | Output file paths (xunit for native CI surfacing) |
| `--loglevel TRACE:INFO` | Verbose internally, default visible (debug pattern) |
| `--removekeywords passed` | Drop passed-keyword detail from log (artifact-budget mitigation) |
| `--flattenkeywords name:Wait*` | Collapse retry / poll noise into a single entry |
