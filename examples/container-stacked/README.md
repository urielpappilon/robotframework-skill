# examples/container-stacked — dashboard + ReportPortal on one worker

A buildable, **safe** way to stack two network-listeners on a single pabot worker:
`robotdashboardlistener.py` (trend dashboard) **plus** `robotframework_reportportal.listener`
(per-keyword forensics) on the same run. This is the sibling of `examples/container/`
(dashboard-listener-only); it exists to give the "Stacking multiple network-listeners"
anti-pattern a concrete starting point — **with the overhead warning baked in**.

## Who needs this

Teams that already publish a `robotdashboard --server` trend dashboard and *also* push
the same runs to a ReportPortal instance for per-keyword forensics, and want both fed
from one CI worker rather than running the suite twice.

## Overhead budgeting — read before you stack

> **Each listener adds per-event HTTP overhead, and it is cumulative.** The dashboard
> listener POSTs once per `end_suite`; ReportPortal posts **per-keyword** (much higher
> event volume). Run them together and the worker can spend more time serializing
> listener HTTP than running tests — cumulative listener latency can dominate pabot
> wall-clock. Before stacking, budget the overhead and ask whether you need two network
> listeners or one-for-trend + one-for-forensics. See
> [`../../skills/robotframework/references/listeners-and-hooks.md#anti-patterns`](../../skills/robotframework/references/listeners-and-hooks.md#anti-patterns)
> → "Stacking multiple network-listeners without overhead budgeting".

## How stacking works here

Stack listeners by repeating `--listener` — the two are passed as
`--listener <dashboard> --listener <reportportal>` on the pabot command line:

<!-- excerpt-source: examples/container-stacked/docker-compose.yml -->
```yaml
      - "--listener"
      - "/opt/listener/robotdashboardlistener.py:host=rfdash-server:port=8543:tags=ci:output=/output/merged.xml"
      - "--listener"
      - "robotframework_reportportal.listener"
```

Order is **not** significant here: the two listeners hold no shared state and emit
independent POSTs (dashboard fires per `end_suite`; ReportPortal fires per-keyword/test/suite),
so neither depends on the other having run first. The dashboard listener's `output=`, pabot's
`-o`, and `--outputdir` all reference the same `/output/merged.xml` (path-consistency rule);
the ReportPortal listener needs no `output=`.

## Secrets — `.env`, never committed

The ReportPortal endpoint and key are env-driven with **no committed default**. Create a
`.env` file next to `docker-compose.yml` (it is not part of this example and must not be
committed):

```bash
# .env — DO NOT COMMIT
RP_ENDPOINT=https://reportportal.example.com    # the RP server URL
RP_API_KEY=<your-project-uuid>                  # the secret project token
RP_PROJECT=my_project                           # non-secret; optional, has a default
RP_LAUNCH=stacked-ci                            # non-secret; optional, has a default
```

`RP_ENDPOINT` is a URL; `RP_API_KEY` is the secret. If either is unset, the ReportPortal
listener self-disables with a `RuntimeWarning` and the run still produces the dashboard
data — so a missing secret surfaces as a CI signal, not a committed token.

## Health gate covers the dashboard only

`depends_on: rfdash-server: condition: service_healthy` gates the worker on the **dashboard
server's** `:8543` healthcheck only. ReportPortal is an external service and is
**fire-and-forget** from the worker's side — there is no health gate on it; if it is
unreachable the RP listener logs and the run continues.

## Build

```bash
docker build -t local/rfdash-stacked:1.9.0 .
```

Podman users:

```bash
podman build -t local/rfdash-stacked:1.9.0 .
```

(Podman's OCI default build format drops the baked-in `HEALTHCHECK`; use
`podman build --format docker` or add a compose-level `healthcheck:` block —
see `../container/README.md §Podman HEALTHCHECK caveat`.)

## One-shot CI run

```bash
docker compose up --abort-on-container-exit --exit-code-from rf-worker
```

The dashboard listener feeds `http://localhost:8543/`; the ReportPortal listener pushes to
your `RP_ENDPOINT`. The dashboard-only `tests/smoke.robot` needs no ReportPortal access, so
it works even with `RP_ENDPOINT`/`RP_API_KEY` unset (the RP listener simply self-disables).

## Interactive iteration

```bash
docker compose up -d rfdash-server
docker compose run --rm rf-worker
```

## If Docker is unavailable

This image is **verified by a contributor running the documented `docker build`** above.
Where Docker/Podman is not available in an automated environment, this example is validated
by static checks (pin present, no committed secret, guards clean) plus the contributor build;
the build command is the source of truth.

## Verified against

- robotframework-dashboard 1.9.0 (listener.py baked from upstream `v1.9.0` tag)
- robotframework-reportportal 5.7.0 (V2 module-form listener)
- robotframework 7.4.2
- robotframework-pabot 2.20.0
- Python 3.12.7-slim-bookworm (base image)

## Cross-refs

- `../container/` — the dashboard-listener-only base this mirrors.
- `../../skills/robotframework/references/listeners-and-hooks.md#anti-patterns` — the
  "Stacking multiple network-listeners without overhead budgeting" entry (reciprocal cross-ref).
- `../../skills/robotframework/references/listeners-and-hooks.md` §`robotframework-reportportal` —
  the listener catalog entry (env vars, secret handling, pabot launch-correlation).
