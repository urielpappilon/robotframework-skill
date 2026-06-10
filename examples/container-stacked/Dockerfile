FROM python:3.12.7-slim-bookworm
# Pinned per skill/v0.1.8 §6 convention. CHANGELOG documents the exact patch.

ARG LISTENER_TAG=v1.9.0
# robotdashboardlistener.py is a V3 file-path listener (per v0.1.8 catalog).
# Bake at build time pinned to upstream tag — immutable, airgap-mostly-friendly.
ADD https://raw.githubusercontent.com/marketsquare/robotframework-dashboard/${LISTENER_TAG}/example/listener/robotdashboardlistener.py /opt/listener/robotdashboardlistener.py
# verified against robotframework-dashboard v1.9.0 @ 2026-05-25

# Need curl for HEALTHCHECK. Slim image doesn't include it.
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Exact-pin per skill/v0.1.8 §6 convention and T1 verification baseline. This is
# the STACKED variant of examples/container/ — it adds the ReportPortal listener
# (robotframework-reportportal==5.7.0, verified @ 2026-05-24 — see
# skills/robotframework/references/listeners-and-hooks.md §robotframework-reportportal)
# on top of the dashboard listener. Read the README overhead-budgeting warning
# before stacking: RP posts per-keyword, so two network listeners can serialize
# the run on cumulative HTTP latency.
RUN pip install --no-cache-dir 'robotframework-dashboard[server]==1.9.0' \
                                'robotframework==7.4.2' \
                                'robotframework-pabot==2.20.0' \
                                'robotframework-reportportal==5.7.0'

# Non-root user
RUN useradd -m -u 1000 rfdash
USER rfdash
WORKDIR /home/rfdash

# Server runs on 8543 by default
EXPOSE 8543

# Healthcheck — GET / returns 200 when server is bound (HEAD / returns 405;
# server only allows GET on /. The v0.1.8 listeners-and-hooks.md GHA snippet
# uses the same GET probe.) This gates only the dashboard server; ReportPortal
# is an external service and is fire-and-forget from the worker's side.
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=5 \
    CMD curl -fsS -o /dev/null http://127.0.0.1:8543/ || exit 1

# Default command runs the dashboard server bound to 0.0.0.0:8543 (NOT default
# which binds 127.0.0.1:8543 — the dashboard's default is loopback-only,
# unreachable from outside the container). The host's `-p 8543:8543` published
# port maps to the container's 0.0.0.0 interface, so the server must bind there.
CMD ["robotdashboard", "--server", "0.0.0.0:8543"]
