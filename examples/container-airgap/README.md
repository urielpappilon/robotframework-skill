# examples/container-airgap — vendored listener, no build-time egress for the fetch

The airgap sibling of `examples/container/`. The base image fetches the listener at
build time with `ADD https://...robotdashboardlistener.py`, which requires outbound
HTTPS during `docker build`. This variant **vendors** the listener into the build
context and `COPY`s it in, so the build does not reach out to GitHub for the listener.

## Who needs this

Teams whose build environment has **no outbound egress during `docker build`** —
corporate firewalls, locked-down CI runners, sealed/airgapped build hosts — where an
`ADD https://` to `raw.githubusercontent.com` would simply fail.

## Honest scope — what this does and does NOT remove

`COPY robotdashboardlistener.py` removes **only the listener-download egress**. It does
**not** make the build hermetic:

- **pip is still non-hermetic.** This example's `pip install` still resolves from PyPI
  for reproducibility, so `docker build` reaches out to PyPI for the pinned wheels. If
  your environment blocks that too, you must mirror the dependencies into a local
  wheelhouse and install offline:

  ```dockerfile
  COPY wheelhouse /wheelhouse
  RUN pip install --no-cache-dir --no-index --find-links /wheelhouse \
                                  'robotframework-dashboard[server]==1.9.0' \
                                  'robotframework==7.4.2' \
                                  'robotframework-pabot==2.20.0'
  ```

  `--no-index` forbids PyPI; `--find-links /wheelhouse` resolves only from the mirror.
  The Dockerfile documents this posture inline; the shipped example keeps the PyPI
  install for reproducibility.

- **The base image** (`python:3.12.7-slim-bookworm`) and the `apt-get install curl`
  step also pull from their registries. A fully sealed build mirrors those too.

In short: this variant closes the *one* easy-to-miss egress (the listener fetch); the
remaining pip / base-image / apt egress is up to your mirror.

## Verifying the vendored listener offline

The vendored `robotdashboardlistener.py` is kept **byte-for-byte pristine** (no header
prepended), so its on-disk sha256 equals the hash recorded in `PROVENANCE.txt`
directly. Verify with no network access:

```bash
sha256sum robotdashboardlistener.py            # GNU coreutils
shasum -a 256 robotdashboardlistener.py        # macOS / BSD
```

The printed digest must equal the `sha256:` line in `PROVENANCE.txt`. If it differs,
the file has drifted from upstream `v1.9.0` and must be re-vendored from the source URL
in `PROVENANCE.txt`.

## Build

```bash
docker build -t local/rfdash-airgap:1.9.0 .
```

Podman users:

```bash
podman build -t local/rfdash-airgap:1.9.0 .
```

(Podman's OCI default build format drops the baked-in `HEALTHCHECK`; use
`podman build --format docker` or add a compose-level `healthcheck:` block —
see `../container/README.md` → "Podman HEALTHCHECK caveat".)

## One-shot CI run

```bash
docker compose up --abort-on-container-exit --exit-code-from rf-worker
```

Without these flags, `rf-worker` exits after pabot completes but `rfdash-server` keeps
running — `docker compose up` won't return non-zero on worker failure and will look
like a healthy hung server.

## Interactive iteration

```bash
docker compose up -d rfdash-server
docker compose run --rm rf-worker
```

## Browse

`http://localhost:8543/`

## Output XML artifact (for CI archival)

After `docker compose up` exits, host directory `./output/` contains the merged XML.
Upload via `actions/upload-artifact` or equivalent.

## If Docker is unavailable

This image is **verified by a contributor running the documented `docker build`** above.
Where Docker/Podman is not available in an automated environment, this example is
validated by static checks (vendored-file sha256 matches `PROVENANCE.txt`, `COPY` not
`ADD https`, guards clean) plus the contributor build.

## Verified against

- robotframework-dashboard 1.9.0 (listener.py vendored from upstream `v1.9.0` tag —
  see `PROVENANCE.txt`)
- robotframework 7.4.2
- robotframework-pabot 2.20.0
- Python 3.12.7-slim-bookworm (base image)

## Cross-refs

- `../container/` — the `ADD https://` base this mirrors (build-time egress required).
- `../container-stacked/` — the dashboard + ReportPortal stacked sibling.
- `PROVENANCE.txt` — source URL, pinned tag, retrieval date, and pristine sha256 of the
  vendored listener.
