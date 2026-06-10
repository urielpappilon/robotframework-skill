# Listeners and hooks — ListenerV3 + `BuiltIn()` escape-hatch primitives

> Verified against:
>   Robot Framework 7.4.2 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
>   robotframework-dashboard v1.9.0 (`robotdashboardlistener.py` shape verified in venv @ 2026-05-24; tested against the 1.9.0 pin only — 1.9.0 IS the latest 1.9.x as of verification date, so no drift between pins)
>   robotframework-reportportal 5.7.0 (listener class + V2 API + module-path invocation + pabot launch-correlation env-vars verified in venv @ 2026-05-24)
>   RF user-guide §setting-listeners + §listener-interface verified against v7.4 @ 2026-05-24; V2 still functional on RF ≤6.x per upstream deprecation map; ReportPortal agent 5.7.0 still uses V2 (note for regulated teams on older RF)
>   robotframework-allure brief mention — not venv-verified, adoption pointer only
> Last reviewed: 2026-05-24. See ../../../CHANGELOG.md for revision history.

This file is the **canonical source** for Listener V3 mechanics and the `BuiltIn()` escape-hatch primitives. `library-design.md` cross-references this file for hook surface, registration, and `BuiltIn()` access from Python; it does not re-explain them. Load when authoring or debugging a listener, when reaching for `BuiltIn()` from inside a Python library, or when designing evidence-capture pipelines.

## Listener V3 vs V2

| Aspect | V2 (legacy) | V3 (preferred, RF 3.0+) |
|---|---|---|
| Signature | `method(name, attrs_dict)` — strings + plain dicts | `method(data, result)` — model objects (`running.TestCase`, `result.TestCase`, etc.) |
| Mutability | Read-only-ish — `attrs` mutations don't propagate to the run model | Mutable — modifying `data` / `result` affects the running model |
| API version flag | `ROBOT_LISTENER_API_VERSION = 2` | `ROBOT_LISTENER_API_VERSION = 3` |
| New listeners | Avoid | **Always prefer** |

Set `ROBOT_LISTENER_API_VERSION = 3` on the class. Calling V2-style methods in a V3 listener (or vice versa) silently no-ops — RF dispatches by version flag, not method name.

## Hook surface (V3)

| Hook | Fires when |
|---|---|
| `start_suite(data, result)` | Suite start — `data` holds the suite, `result` is a placeholder being populated |
| `end_suite(data, result)` | Suite end — `result` is final |
| `start_test(data, result)` | Test start |
| `end_test(data, result)` | Test end — `result` carries status / message / elapsed |
| `start_keyword(data, result)` | Keyword start (every keyword call, including nested) |
| `end_keyword(data, result)` | Keyword end — `result.failed`, `result.status`, `result.owner` available |
| `log_message(message)` | Every log entry emitted during execution |
| `message(message)` | Engine-level messages (parser, importer, framework) |
| `library_import(data, importer)` | A library is imported |
| `resource_import(data, importer)` | A resource file is imported |
| `variables_import(data, importer)` | A variables file is imported |
| `output_file(path)` | `output.xml` finalized |
| `log_file(path)` | `log.html` finalized |
| `report_file(path)` | `report.html` finalized |
| `close()` | Engine shutdown — last call; respects `ROBOT_LIBRARY_SCOPE` |

## Registration

Prefer **explicit CLI registration**: `robot --listener path/to/listener.py:arg1:arg2 tests/`. Surfaces the dependency, makes it grep-visible, lets consumers opt in.

Avoid auto-registration via library import (`ROBOT_LIBRARY_LISTENER = self` on an imported library). It surprises consumers who imported the library for its keywords and didn't ask for a listener — and breaks the "listeners are explicit" expectation downstream tooling assumes. The exception is a library that is **inseparable** from its listener (e.g. an internal evidence-capture pair); document the coupling loudly.

## Listener-source attribution

`result.owner` (RF 7+; was `result.libname` prior) identifies the source library of a keyword call. Use it to filter — handle Browser / SeleniumLibrary failures only, skip BuiltIn assertions, ignore user-defined keywords. The attribute lives on `result.Keyword`; check before dereferencing on older RF.

## Pattern A — assertion evidence capture (the assertion-evidence pattern)

Fire screenshots / aria-tree dumps on assertion-keyword failure. Hooks on `end_keyword`.

    from robot.api.interfaces import ListenerV3
    from robot.libraries.BuiltIn import BuiltIn

    ASSERTION_PREFIXES = ("Should ", "Verify ", "Assert ", "Fail If")
    SKIP_PREFIXES = ("Wait For ",)  # load-bearing

    class EvidenceListener(ListenerV3):
        ROBOT_LISTENER_API_VERSION = 3
        ROBOT_LIBRARY_SCOPE = "GLOBAL"

        def end_keyword(self, data, result):
            if not result.failed:
                return
            name = result.kwname or ""
            if name.startswith(SKIP_PREFIXES):
                return  # Browser re-issues Wait For * internally
            if result.owner == "EvidenceListener":
                return  # avoid recursion via this listener's own keywords
            if not name.startswith(ASSERTION_PREFIXES):
                return
            try:
                browser = BuiltIn().get_library_instance("Browser")
                browser.take_screenshot()
            except RuntimeError:
                BuiltIn().log("EvidenceListener: Browser not loaded; disabling", level="WARN")
                self.end_keyword = lambda *_: None  # self-disable

**`Wait For *` exclusion is load-bearing.** The Browser library re-issues `Wait For *` keywords internally during polling; without the skip, a single failing assertion produces dozens of nested failure events and your evidence pipeline storms. The recursion guard via `result.owner` prevents listener-sourced keywords from re-triggering the capture. Self-disable with one WARN if the dependent library isn't loaded, so the listener degrades cleanly instead of erroring on every keyword.

## Pattern B — per-keyword failure screenshot

The cheaper sibling of Pattern A: any failing keyword gets a screenshot, no assertion-name filter.

    class FailureScreenshotListener:
        ROBOT_LISTENER_API_VERSION = 3
        def __init__(self):
            self._disabled = False
        def end_keyword(self, data, result):
            if self._disabled or not result.failed:
                return
            try:
                browser = BuiltIn().get_library_instance("Browser")
                browser.take_screenshot()
            except RuntimeError:
                BuiltIn().log(
                    "FailureScreenshotListener: Browser library not loaded; "
                    "self-disabling for the rest of the run.",
                    level="WARN",
                )
                self._disabled = True

For SeleniumLibrary swap `"Browser"` for `"SeleniumLibrary"` and call `capture_page_screenshot()`. Pair with `Run Keyword On Failure` for keyword-scoped redundancy.

**Discipline note**: the bare `except RuntimeError: pass` form (no log, no self-disable) is an anti-pattern — it silently swallows the failure and leaves the listener firing on every subsequent keyword. Always pair the catch with a WARN + a one-shot self-disable, as above. Same shape as Pattern A.

## Pattern C — test-result aggregation for downstream consumers

Append one JSON record per test to a side file, optionally POST in `close()`.

    import json, pathlib

    class AggregatorListener(ListenerV3):
        ROBOT_LISTENER_API_VERSION = 3
        ROBOT_LIBRARY_SCOPE = "GLOBAL"

        def __init__(self, path="results.jsonl"):
            self._path = pathlib.Path(path)

        def end_test(self, data, result):
            record = {
                "id": data.id,
                "name": result.name,
                "status": result.status,
                "elapsed_ms": result.elapsedtime,
                "tags": list(result.tags),
            }
            with self._path.open("a") as f:
                f.write(json.dumps(record) + "\n")

        def close(self):
            # Optional: POST to ReportPortal / Allure here, or leave for CI to upload.
            pass

Per-worker file naming under Pabot — suffix with `${PROCESS_ID}` or pass it as a listener arg (`--listener AggregatorListener.py:results_${PROCESS_ID}.jsonl`).

## Pattern D — Compliance / audit-trail listener pattern

*Skip if your environment isn't regulated (FDA / SOX / HIPAA / GDPR / classified). The three patterns above cover non-regulated needs.*

**Reach-for vs Pattern C (AggregatorListener)** — these two patterns look similar but differ on whether the data is load-bearing for compliance:

| Pattern | Reach for when | Failure mode if you skip it |
|---|---|---|
| Pattern C (AggregatorListener) | Collect run data for offline analysis (KPI dashboards, internal reports). Non-load-bearing — losing a few events is annoying but not material. | Reports have gaps; nothing else breaks. |
| Pattern D (Compliance / audit) | Regulated environment demands tamper-evident, append-only event capture. Load-bearing — losing or modifying events is a compliance violation. | Audit fails; legal/regulatory exposure. |

**Core pattern**:

- Subscribe to `end_test` / `end_suite` / `end_keyword` (V3 — same hooks Pattern A–C use).
- Serialize each event as JSON, including `tcid:`/`defect:`/`req:` tags (per `tags.md` conventions) so the audit chain links back to tracker artifacts, not just pass/fail.
- Append to a write-only sink. **Per-worker isolation under pabot**: one sink (or one chain) per worker, named by PID or worker index. **Never one global chain across pabot workers** — serializing the chain destroys parallelism.

**Sinks** (on-prem and cloud):

- **On-prem** (regulated environments often can't egress): rsyslog forwarder, Loki, WORM/object-lock storage (MinIO with object-lock, NetApp SnapLock).
- **Cloud**: AWS Kinesis, Azure Event Hubs.

**Optional signed-event chain** (tamper-evidence — SHA-256 chain over the event sequence):

<!-- excerpt-source: examples/compliance/compliance_listener.py -->
```python
import hashlib
import json
GENESIS = b"\x00" * 32
class ComplianceListener:
    ROBOT_LISTENER_API_VERSION = 3
        self.prev_hash = GENESIS
    def _append(self, event):
        payload = json.dumps(event, sort_keys=True).encode()
        h = hashlib.sha256(self.prev_hash + payload).digest()
        record = {"event": event, "hash": h.hex(),
                  "prev": self.prev_hash.hex(), "worker": self.worker_id}
        self.sink.write(json.dumps(record, sort_keys=True) + "\n")
        self.prev_hash = h
```

Algorithm: SHA-256 (regulated-environment standard). Hashed: canonical JSON payload concatenated with previous hash. Key management: **out of scope for this pattern** (cross-ref `compliance-stub.md` for key-management context — reciprocal cross-ref as of v0.1.11 (compliance-stub.md §Listener-based evidence capture points back here), and the runnable reference at [`examples/compliance/`](../../../examples/compliance/)).

**How to verify your implementation** (audit posture):

- **Chain replay**: a 5-line Python script walks the log line-by-line and recomputes hashes — any mismatch surfaces tampering.
- **Append-only enforcement**: filesystem permissions (Linux: `chattr +a`; on WORM storage: object-lock policy) OR sink-side enforcement (Kinesis: stream is naturally append-only; Loki: ingester config).
- **Per-worker ordering under pabot**: N workers writing to N partitions; merge-verify by walking each chain independently then time-correlating via event timestamps. Don't rely on a global ordering — there isn't one.

**No off-the-shelf package**: as of 2026-05-24, PyPI has no RF-specific compliance/audit listener. Author your own per the recipe above. A production reference implementation ships at [`examples/compliance/`](../../../examples/compliance/) (listener + `verify_chain.py` + tests).

## Pattern E — notification listener (Slack / Teams)

Ping a chat channel when a run (or the first test in it) fails. Hooks on `end_suite`, optionally `end_test` for the first-failure ping.

**Reach-for framing — notification ≠ audit.** A Slack/Teams ping is a *convenience* signal, not a record. Losing one is not a compliance event; nobody fails an audit because a webhook timed out. Map this onto the Pattern C-vs-D distinction in the [Pattern D load-bearing table](#pattern-d--compliance--audit-trail-listener-pattern): notifications are **non-load-bearing** — same posture as Pattern C (lose a few events → annoying, not material), *not* Pattern D (lose an event → audit violation). So this listener is built to **fail open**: best-effort delivery, never blocking, never raising into the run. If you find yourself wanting delivery guarantees, you want Pattern C/D writing to a real sink, with the notification derived downstream — not a webhook in the test process.

**Sketch** (illustrative — not an `examples/` excerpt):

```python
import os
import urllib.request

class NotifyListener:
    ROBOT_LISTENER_API_VERSION = 3

    def __init__(self):
        self._url = os.environ.get("SLACK_WEBHOOK_URL")  # env-sourced; never committed
        self._notified_failure = False

    def _post(self, text):
        if not self._url:
            return  # not configured → no-op, don't break the run
        body = ('{"text": %s}' % _json_str(text)).encode()
        for attempt in range(2):  # bounded retry: at most 2 tries
            try:
                req = urllib.request.Request(self._url, data=body,
                                             headers={"Content-Type": "application/json"})
                urllib.request.urlopen(req, timeout=3).close()  # short timeout
                return
            except Exception:  # noqa: BLE001 — best-effort; swallow on exhaustion
                if attempt == 1:
                    print("NotifyListener: webhook delivery failed; skipping (non-fatal)")

    def end_test(self, data, result):
        if result.failed and not self._notified_failure:
            self._notified_failure = True  # first failure only — throttle
            self._post(f":x: First failure: {result.name} — {result.message[:200]}")

    def end_suite(self, data, result):
        if data.parent is None:  # top suite only
            self._post(f"Run finished: {result.status} ({result.statistics.total} tests)")
```

(`_json_str` is any JSON-string encoder, e.g. `json.dumps`. For Teams, swap the webhook URL and the `{"text": ...}` envelope for the Teams card schema; the listener shape is identical.)

**Throttle rule.** Post on **suite-end** and at most **once on first failure** — never per keyword, never per test. A per-keyword or per-test ping turns a red run into a channel flood and a wall of HTTP calls; see §Anti-patterns (per-keyword network chatter / overhead).

**Perf note.** Listeners run **in-process, per worker**. A blocking webhook call with retries stalls *that worker's* execution for the duration — a 3 s timeout × 2 tries is up to 6 s of dead air on the critical path, and listener overhead already runs ~5–15% (see the "Listener + perf measurement" entry in §Anti-patterns). Keep it best-effort and non-blocking: short timeout, ≤2 tries, swallow-and-log on exhaustion. If notification latency ever matters, hand the message to an out-of-process sink (a queue, or a CI step after `rebot`) instead of blocking the worker.

**Pabot dedup — post from the merge step, not from a worker.** There is **no "rank" concept** in pabot. Each pabot worker is a separate subprocess; under `--testlevelsplit` pabot spawns one subprocess per *test slice*, so an `end_suite` listener running inside any single worker only sees **that slice's** events — never the whole run. Attaching `NotifyListener` to the workers therefore yields one ping *per slice* (a flood), and no single worker can report the run-level pass/fail. The correct run-level notification is posted from the **merge step**: the parent process that runs `rebot` to merge the per-worker `output.xml` files owns the merged result, so send the "Run finished" ping there (a CI step after `pabot`, reading the merged `output.xml` / rebot exit code) — not from a listener inside a worker.

The pabot env var is `PABOTQUEUEINDEX` (set per worker subprocess). Use it **only** as a within-worker guard — e.g. "only worker `PABOTQUEUEINDEX=0` may emit a per-worker debug line" — never as a run-level "this is the last/primary process" primitive. It identifies a worker slice; it does not make any worker the owner of the merged run, and `PABOTQUEUEINDEX` is unset in a non-pabot (plain `robot`) run.

**Off-the-shelf.** No maintained RF-specific Slack/Teams notification *listener* package on PyPI as of 2026-06-10 (`pip index versions robotframework-slack` / `robotframework-teams` → "No matching distribution found"; same honesty posture as Pattern D's "no off-the-shelf package"). General-purpose webhook/notify steps in CI (a `curl` after the run, or your CI's native Slack action) cover most needs without an in-process listener at all — prefer those for the merge-step ping. Author the listener above only when you specifically want an in-run first-failure ping.

## Off-the-shelf listeners

**Manual-QA triage flow** (which listener/tool for the journey, not which-tool-for-which-question — see [`dashboard.md` "Decision matrix framed as questions"](dashboard.md#when-dashboard-vs-allure-vs-reportportal-vs-raw-rebot)): red CI run → **robotdashboard** for the trend (is this flake new or chronic?) → **ReportPortal** for per-run forensics + defect linkage → local repro with failure screenshots (Pattern B above for per-keyword failure screenshots — Pattern A if assertion-scoped — or Allure if already wired).

*Catalog of third-party listener integrations. Reach-for-and-configure; not authoring patterns (see §Pattern A–D above).*

### `robotdashboardlistener.py`

- **Shape**: V3 file-path listener; invocation `--listener 'robotdashboardlistener.py:host=...:port=...:...'` (NOT module-import). User copies the file from upstream GitHub at the version-pinned tag.
- **Install**: copy `robotdashboardlistener.py` from upstream into project root (or anywhere on `PYTHONPATH`):

  ```bash
  curl -fsSL https://raw.githubusercontent.com/marketsquare/robotframework-dashboard/v1.9.0/example/listener/robotdashboardlistener.py \
    > robotdashboardlistener.py
  # verified against robotframework-dashboard v1.9.0 @ 2026-05-24
  ```

  Server side: `pip install 'robotframework-dashboard[server]==1.9.0'` + run `robotdashboard --server`.

- **Arg-key table** (path:key=value:key=value form, `:`-separated):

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

- **Client-identity / mTLS posture**: the listener connects over HTTP **or** HTTPS (`protocol=http|https`) and verifies the server certificate (`sslverify=true|false|<ca-bundle>` — see the arg table above). What it does **not** do is present a client certificate: there is no `cert=` param, so it cannot supply a client identity for **mTLS** (client-cert-authenticated) servers. For an mTLS-required ingest endpoint, terminate/originate the client cert at a sidecar or reverse proxy — the listener stays plaintext-or-server-verify on a trusted segment (e.g. pod-local), and the proxy presents the client identity upstream. See `dashboard.md §Server-mode posture` for the server-side TLS/mTLS picture.

- **CI snippet (GitHub Actions)**:

  > **Build the image first** (one-time): clone this repo and `docker build -t local/rfdash:1.9.0 examples/container/`. The canonical Dockerfile + docker-compose recipe lives at [`examples/container/`](../../../examples/container/); see `dashboard.md §Server-mode posture → ### Container deployment` for the full deployment recipe.

  ```yaml
  jobs:
    rf-tests:
      runs-on: ubuntu-latest
      services:
        rfdash:
          image: local/rfdash:1.9.0   # built via examples/container/Dockerfile
          ports: ["8543:8543"]
          options: --health-cmd "curl -fsS http://127.0.0.1:8543/" --health-interval 5s
      steps:
        - uses: actions/checkout@v4
        - run: pip install 'robotframework-dashboard[server]==1.9.0' robotframework 'robotframework-pabot==2.20.0'
        - run: |
            until curl -fsS http://rfdash:8543/ >/dev/null; do sleep 0.5; done
            pabot --testlevelsplit \
              --listener "robotdashboardlistener.py:host=rfdash:port=8543:tags=ci:version=${{ github.sha }}:output=merged.xml" \
              --exclude kind:perf -o merged.xml tests/
  ```

- **Network-topology trap** (DevOps lens): `127.0.0.1` only works when workers + server share a network namespace (same container, same host with `--network=host`). For pod-with-sidecars use the service DNS / pod IP; for docker-compose use the service name; for k8s cross-pod use the Service. The GHA snippet above uses the service hostname `rfdash`, not `127.0.0.1`.
- **Pabot integration**: HTTP POST per `end_suite` decouples from SQLite single-writer constraint — fully pabot-compatible.
- **Granularity + overhead**: suite-finalization boundaries (`end_suite` + `output_file`); no per-test streaming. Overhead is qualitatively low for non-perf suites (one HTTP POST per `end_suite`); a full multi-pin × multi-listener × multi-Python overhead grid is D4 (open — carried to v0.1.12).
- **Trade-offs**: real-time-ish trend dashboard vs single ingest endpoint as failure domain. Mutually exclusive with perf measurement *for the same run's perf-critical keywords* (see §Anti-patterns "Listener + perf measurement"). Escape valve is the separate-DB perf-trend workflow documented in `dashboard.md §Common workflows`.
- **Server-side container recipe**: see `dashboard.md §Server-mode posture → Container deployment` + `examples/container/` (shipped v0.1.9).
- **Cross-ref**: `references/dashboard.md` §Server-mode posture for server/auth/TLS detail.

### `robotframework-reportportal`

- **Shape**: **V2 listener** (`ROBOT_LISTENER_API_VERSION = 2` per agent 5.7.0 source — verified 2026-05-24). Module-path invocation: `--listener robotframework_reportportal.listener`. Posts per-keyword (and per-test, per-suite) — significantly higher event volume than robotdashboard's per-suite.
- **Install**:

  ```bash
  pip install robotframework-reportportal==5.7.0
  # verified against robotframework-reportportal 5.7.0 @ 2026-05-24
  ```

  Service side: a running ReportPortal instance — out of scope for this skill. Upstream install: `https://reportportal.io/docs/installation-steps  # verified against ReportPortal docs @ 2026-05-24`.

- **Secret handling** (load-bearing): the agent authenticates with a project-level UUID `RP_API_KEY`. **Pull from env var or vault-backed `--variablefile`** — never commit it to `reportportal.cfg` / a `.robot` argument file. See [`project-setup.md` §Secrets handling](project-setup.md). The §Anti-patterns entry "Committing the RP token to a config file" reinforces this.

- **Required env vars** (minimum to enable the listener — without these it self-disables with `RuntimeWarning`):

  | Env var | Purpose |
  |---|---|
  | `RP_API_KEY` | Project-level auth token (project UUID). |
  | `RP_ENDPOINT` | ReportPortal server URL. |
  | `RP_PROJECT` | RP project name. |
  | `RP_LAUNCH` | Launch name (auto-creates per RF run unless `RP_LAUNCH_UUID` set). |

- **Pabot launch-correlation** (load-bearing — `RP_LAUNCH_UUID` env var):

  Pattern: parent process creates the launch via RP API → exports `RP_LAUNCH_UUID` → workers inherit and JOIN the existing launch (instead of each opening their own).

  ```bash
  # Parent: create launch, capture UUID
  LAUNCH_UUID=$(curl -fsS -X POST \
    -H "Authorization: Bearer $RP_API_KEY" \
    -H "Content-Type: application/json" \
    -d '{"name":"'"$RP_LAUNCH"'","startTime":'$(date +%s%3N)'}' \
    "$RP_ENDPOINT/api/v2/$RP_PROJECT/launch" | jq -r .id)
  export RP_LAUNCH_UUID="$LAUNCH_UUID"

  # Workers (pabot subprocesses): each reads RP_LAUNCH_UUID from env and joins
  pabot --testlevelsplit \
    --listener robotframework_reportportal.listener \
    tests/

  # Parent: finish the launch
  curl -fsS -X PUT \
    -H "Authorization: Bearer $RP_API_KEY" \
    -H "Content-Type: application/json" \
    -d '{"endTime":'$(date +%s%3N)'}' \
    "$RP_ENDPOINT/api/v2/$RP_PROJECT/launch/$LAUNCH_UUID/finish"
  ```
_Verified against robotframework-reportportal 5.7.0 @ 2026-05-30: launch start/finish on `/api/v2/`; `start_launch` returns `{"id":…}` so `jq -r .id` is correct._

  See upstream agent docs for the canonical wrapper-script pattern: `https://github.com/reportportal/agent-Python-RobotFramework  # verified against agent 5.7.0 @ 2026-05-24`.

- **Other env vars**: `RP_LAUNCH_ATTRIBUTES` (space-separated tags), `RP_RERUN` / `RP_RERUN_OF` (rerun support), `RP_LAUNCH_UUID_PRINT` (parent prints UUID for piping to workers in some CI shapes).

- **What manual QA gets** (manual-QA-facing features — relevant when triaging red runs): auto-analysis classifies failures into `To Investigate` / `Product Bug` / `Automation Bug` / `System Issue`; defect history per test; tracker integration (Jira / Azure DevOps). Manual-QA triage flow downstream of a red CI run typically goes: robotdashboard for trend → ReportPortal for individual-run forensics + defect classification → local repro for screenshot. See the manual-QA triage flow under §Off-the-shelf listeners (added v0.1.11).

- **Loaded-not-silent**: when env vars are missing, the listener emits a `RuntimeWarning` ("ReportPortal listener will be disabled. Please check agent documentation.") rather than silently no-opping. Grep CI stderr for this string if you suspect the listener isn't connecting.

- **Reach-for ReportPortal vs robotdashboard**:
  - Multi-language test mix (Java/Python/JS — ReportPortal is language-agnostic; robotdashboard is RF-only).
  - Need defect-management workflow (analysis, history, tracker links).
  - Enterprise environment with a TMS already in play.
  - Need per-test or per-keyword visibility (RP posts at that granularity; rfdash posts per-suite).

- **Reach-for robotdashboard vs ReportPortal**:
  - RF-only stack with simple trend-over-time as the primary need.
  - You don't want to run a TMS (lighter operational footprint).
  - Audit / regulated-environment posture is needed at the dashboard layer (rfdash is simpler to compliance-review).
  - Per-suite granularity is sufficient (lower overhead).

- **Granularity + overhead**: per-keyword posts on RF 7.4 + agent 5.7.0. Per-keyword volume on a 50-test suite easily reaches thousands of events — budget HTTP-roundtrip cost in CI. Full grid D4 (open — carried to v0.1.12). mock-RP smoke shipped v0.1.9; live-RP is D17-revisited (open — carried to v0.1.12); chatter-grep smoke confirms the listener LOADS (not silent-no-op).

### Allure (`robotframework-allure`)

- **Install**: `pip install robotframework-allure` (no T1-pinned version — adoption pointer only).
- **Listener form**: `--listener allure_robotframework` (module path).
- **Manual-QA angle**: Allure is the only one of the three catalog entries that surfaces screenshot / video attachments per failure. Reach for it when manual QA needs visual artifacts for defect reproduction.
- **Upstream**: `https://github.com/allure-framework/allure-python at next maintenance pass — not venv-verified in v0.1.8`.

Depth deferred per spec §13 non-goals (no field feedback signals deeper need).

### TMS-bridge listeners (TestRail / Xray for Jira / Zephyr Scale)

Enterprise RF shops typically push results to a TMS in addition to (or instead of) a trend dashboard. Discoverability pointers only — depth D7 (open — carried to v0.1.12):

- **TestRail**: `robotframework-testrail-listener` — upstream: `https://github.com/robotframework-thailand/robotframework-testrail-listener at next maintenance pass`.
- **Xray for Jira**: typically integrated via the Xray Jenkins plugin / Xray REST API rather than a Robot listener directly; check upstream docs: `https://docs.getxray.app/display/XRAY/Robot+Framework at next maintenance pass`.
- **Zephyr Scale**: integration via REST API: `https://support.smartbear.com/zephyr-scale-cloud/docs/test-automation/robot-framework.html at next maintenance pass`.

Brief pointers, no recipes.

## `BuiltIn()` escape hatch — three primitives

The `BuiltIn` Python class (from `robot.libraries.BuiltIn`) exposes RF internals to Python code. Three primitives carry most of the load.

**`BuiltIn().get_library_instance("X")`** — return the live instance of a loaded library. Used from listeners and from cooperating libraries to call methods on each other. Raises `RuntimeError` if the library isn't loaded — wrap in `try/except` for graceful degradation.

    browser = BuiltIn().get_library_instance("Browser")
    browser.take_screenshot()

**`BuiltIn().replace_variables("...")`** — resolve `${var}` references at runtime. Useful when a listener receives a string that may contain unresolved variables.

    resolved = BuiltIn().replace_variables(failed_locator)

**`BuiltIn().set_local_variable("${x}", value)`** — inject a value into the running keyword's local scope. Preserves the `${x}=` assignment when wrapping a keyword's behavior from a listener or a base-class wrapper.

    BuiltIn().set_local_variable("${order_id}", "ORD-42")

## Anti-patterns

- **Module-level state in custom listeners.** Races under Pabot; the same listener module is imported once per worker but mutable globals are shared via copy-on-write fork semantics that bite on first write. Keep state in `self` (instance attributes) with `ROBOT_LIBRARY_SCOPE = "GLOBAL"` or `"SUITE"` as appropriate.
- **Listener auto-registration via library import** (`ROBOT_LIBRARY_LISTENER = self`). Surprises consumers who imported the library for its keywords. Require `--listener` registration unless the listener and library are documented as inseparable.
- **Mixing V2 and V3 method signatures in one class.** RF dispatches by `ROBOT_LISTENER_API_VERSION`; mismatched methods silently no-op. Set the flag, use the matching signatures.
- **Calling `BuiltIn().get_library_instance(...)` from `__init__`.** The library may not be loaded yet. Defer to the first hook call.
- **Listener with no running server** — `robotdashboardlistener.py` POSTs to a server; without one, the listener silently no-ops or errors per-suite. SYMPTOM: empty dashboard despite ostensibly-successful test runs. FIX: confirm server is bound (`curl -fsSI http://<host>:<port>/` returns any HTTP response) before each pabot batch.
- **Listener mode for one-shot CI** — listener-mode is for *persistent* trend dashboards. One-shot CI that destroys the host after publishing artifacts should use Pattern 1 (post-rebot batch ingest), not listener-mode. FIX: choose the post-rebot ingest path when the dashboard server isn't long-lived.
- **`--listener robotdashboardlistener` (module form)** — it's a file-path listener, not a module-import. Use `--listener 'robotdashboardlistener.py:key=value:...'`. The wrong form silently no-ops (no error from RF — it just doesn't load). FIX: always quote the full `--listener` arg and pass the file path.
- **Listener + perf measurement** — mutually exclusive **for the same run's perf-critical keywords**. Listener overhead skews perf numbers by ~5–15% (carried from earlier `dashboard.md` measurement). FIX: ingest the run via the post-rebot batch path into a *separate perf-dedicated dashboard DB*; or use the split-harness escape valve (keyword-level perf via `output.xml` only, no listener, paired with a suite-level listener for run metadata only). See `dashboard.md` perf-trend workflow.
- **Stacking multiple network-listeners without overhead budgeting** — running `robotdashboardlistener.py` + `robotframework-reportportal` simultaneously is legal but each adds per-event HTTP overhead; ReportPortal posts per-keyword, so cumulative serialization can dominate pabot wall-clock. FIX: measure the overhead grid (per D4 (open — carried to v0.1.12)) before stacking; consider one listener for trend + one for forensics rather than two redundant listeners. A buildable safe starting point — both listeners stacked on one pabot worker with this overhead warning attached — ships at `examples/container-stacked/`.
- **Committing the RP token to a config file** — `RP_API_KEY` belongs in env / vault, not `reportportal.cfg` or a `.robot` argument file. The RP listener self-disables (RuntimeWarning) when the env var is missing — better to surface the missing-secret signal in CI than to ship a committed token. FIX: cross-ref §Off-the-shelf listeners → `robotframework-reportportal` for the secret-handling pattern and `project-setup.md §Secrets handling`.
- **Listener reading env vars from the wrong pabot worker** — under `pabot`, each worker is a separate process; a listener that reads a mutable env var set by another worker (or the parent post-fork) sees stale/wrong values. SYMPTOM: per-worker results tagged with another worker's run id / launch. CAUSE: env mutated after fork, or shared across workers. FIX: pass per-worker identity via `--variable` on the worker command line (read with `BuiltIn().get_variable_value`), not via a mutated process env.
- **Listener log-file collision under parallel workers** — a listener that writes to a fixed path (e.g. `audit.log`) from every pabot worker interleaves or truncates across processes. SYMPTOM: corrupt/partial listener output, lost events. CAUSE: shared fixed output path with no per-worker disambiguation. FIX: include the worker id / PID in the listener's output filename, or write to a per-worker dir under the pabot output structure and aggregate at rebot time.
- **Per-keyword / per-worker notification spam** — a notification listener (Slack/Teams) that pings on every keyword or every test floods the channel and the HTTP path; running it inside pabot workers also fires one "run finished" ping *per test slice* under `--testlevelsplit` (no worker sees the whole run), and a blocking webhook retry stalls that worker (listener overhead ~5–15%, see "Listener + perf measurement" above). SYMPTOM: channel flood, slow workers, N duplicate "run finished" pings. CAUSE: wrong throttle granularity and/or attaching the notifier to workers instead of the merge step. FIX: throttle to suite-end + first-failure, keep delivery best-effort/non-blocking, and post the run-level ping from the **merge step** (post-`rebot` parent that owns the merged `output.xml`), not from a worker. `PABOTQUEUEINDEX` is a within-worker guard only — pabot has no primary-worker / "elect one worker to speak for the run" concept. See [§Pattern E — notification listener](#pattern-e--notification-listener-slack--teams).

## Cross-references

- Parallel-safe listener patterns (worker-scoped state, per-worker artifact paths) → `parallel-and-flake.md`.
- Evidence-capture observability pipelines (`output.xml` consumers, Allure, ReportPortal, retention budgets) → `project-setup.md`.
- Base-class library wrapping that complements listener-based capture → `library-design.md`.
