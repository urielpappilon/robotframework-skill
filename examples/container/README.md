# examples/container — robotdashboard --server containerized recipe

Containerized deployment of `robotdashboard --server` with a paired pabot worker. Canonical recipe documented at `skills/robotframework/references/dashboard.md §Server-mode posture → ### Container deployment`.

## Scope

Dashboard-listener-only worker image (no `robotframework-reportportal` in this image). For stacking multiple listeners, see v0.1.10 candidate "worker image with stacked listeners" row D24.

## Build

```bash
docker build -t local/rfdash:1.9.0 .
```

Podman users:

```bash
podman build -t local/rfdash:1.9.0 .
```

## One-shot CI run

```bash
docker compose up --abort-on-container-exit --exit-code-from rf-worker
```

Without these flags, the `rf-worker` exits after pabot completes but `rfdash-server` keeps running — `docker compose up` won't return non-zero on worker failure and will look like a healthy hung server.

## Interactive iteration

```bash
docker compose up -d rfdash-server
docker compose run --rm rf-worker
```

Server runs in background; iterate the worker by re-running.

## Browse

`http://localhost:8543/`

## Output XML artifact (for CI archival)

After `docker compose up` exits, host directory `./output/` contains the merged XML. Upload via `actions/upload-artifact` or equivalent.

## Cross-refs

- `skills/robotframework/references/dashboard.md §Server-mode posture → ### Container deployment` — the canonical recipe.
- `skills/robotframework/references/listeners-and-hooks.md §Off-the-shelf listeners → robotdashboardlistener.py` — the listener catalog entry.
- — design rationale.

## Anti-patterns this recipe closes

1. **"Listener with no running server"** — compose uses `depends_on: rfdash-server: condition: service_healthy` so the worker waits for the server's `:8543` healthcheck to pass.
2. **127.0.0.1 network-topology trap** — compose worker uses `host=rfdash-server` (the docker-compose service name), not `host=127.0.0.1` (loopback inside the worker container does not reach the server).
3. **pabot+listener output coordination** — listener `output=`, pabot `-o`, and `--outputdir` all reference the same absolute path under the shared `/output` volume.

## Verified against

- robotframework-dashboard 1.9.0 (listener.py baked from upstream `v1.9.0` tag)
- robotframework 7.4.2
- robotframework-pabot 2.20.0
- Python 3.12.7-slim-bookworm (base image)
- Docker compose v2.x (Podman compose v1.x also tested)

Bump the pins when the upstream `dashboard.md Verified against:` header updates.

## Podman HEALTHCHECK caveat

Podman's OCI default build format **drops the image `HEALTHCHECK`** — only Docker honors a baked-in HEALTHCHECK. This matters because `docker-compose.yml` gates `rf-worker` start on `rfdash-server` `condition: service_healthy` (the documented fix for the "Listener with no running server" anti-pattern); under Podman that gate has no health to wait on. To keep the guarantee under Podman, either:

- build with `podman build --format docker` (preserves the image HEALTHCHECK), or
- add a compose-level `healthcheck:` block on the `rfdash-server` service (honored regardless of image format).

The image still ships a `HEALTHCHECK` for Docker users (GitHub Actions `ubuntu-24.04` runners use Docker).

## Airgap note

The Dockerfile uses `ADD https://raw.githubusercontent.com/...` to bake the listener at build time. This requires outbound HTTPS during `docker build`. For corporate firewalls that block outbound, see v0.1.10 candidate "airgap container variant" in the v0.1.10 seed plan (row D27).
