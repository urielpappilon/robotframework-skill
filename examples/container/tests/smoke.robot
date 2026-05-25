*** Settings ***
Documentation    Trivial fixture for local docker-compose verification of D1.
...              Real test suites go in the user's own tests/ directory; this
...              is just for the local docker compose up sanity check.

*** Test Cases ***
Container Smoke
    Log    rf-worker is running inside the container

Container Smoke 2
    Log    second-test for testlevelsplit verification
