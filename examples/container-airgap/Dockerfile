FROM python:3.12.7-slim-bookworm
# Pinned per skill/v0.1.8 §6 convention. CHANGELOG documents the exact patch.

# AIRGAP VARIANT of examples/container/. The base image fetches the listener at
# build time over HTTPS from raw.githubusercontent.com, which requires outbound
# egress during `docker build`. Here the listener is VENDORED into the build
# context and copied in — no network fetch during build. See README.md and
# PROVENANCE.txt for the vendored file's source, pinned tag, and sha256.
# robotdashboardlistener.py is a V3 file-path listener (per v0.1.8 catalog).
COPY robotdashboardlistener.py /opt/listener/robotdashboardlistener.py
# verified against robotframework-dashboard v1.9.0 (pristine upstream, see PROVENANCE.txt)

# Need curl for HEALTHCHECK. Slim image doesn't include it.
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Exact-pin per skill/v0.1.8 §6 convention and T1 verification baseline. Image is
# dashboard-listener-only by design (no robotframework-reportportal); for the
# stacked variant see ../container-stacked/.
#
# NOTE ON PIP POSTURE: this still installs from PyPI for reproducibility, so the
# build is NOT hermetic — `pip` reaches out to PyPI. COPY above removes only the
# listener-download egress, not pip's. For a TRUE airgap build, mirror these
# wheels into a local wheelhouse and install offline, e.g.:
#   COPY wheelhouse /wheelhouse
#   RUN pip install --no-cache-dir --no-index --find-links /wheelhouse \
#                                   'robotframework-dashboard[server]==1.9.0' \
#                                   'robotframework==7.4.2' \
#                                   'robotframework-pabot==2.20.0'
# (`--no-index` forbids PyPI; `--find-links /wheelhouse` resolves from the mirror.)
RUN pip install --no-cache-dir 'robotframework-dashboard[server]==1.9.0' \
                                'robotframework==7.4.2' \
                                'robotframework-pabot==2.20.0'

# Non-root user
RUN useradd -m -u 1000 rfdash
USER rfdash
WORKDIR /home/rfdash

# Server runs on 8543 by default
EXPOSE 8543

# Healthcheck — GET / returns 200 when server is bound (HEAD / returns 405;
# server only allows GET on /. The v0.1.8 listeners-and-hooks.md GHA snippet
# uses the same GET probe.)
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
    CMD curl -fsS -o /dev/null http://127.0.0.1:8543/ || exit 1

# Default command runs the server bound to 0.0.0.0:8543 (NOT default which binds
# 127.0.0.1:8543 — the dashboard's default is loopback-only, unreachable from
# outside the container). The host's `-p 8543:8543` published port maps to the
# container's 0.0.0.0 interface, so the server must bind there.
CMD ["robotdashboard", "--server", "0.0.0.0:8543"]
