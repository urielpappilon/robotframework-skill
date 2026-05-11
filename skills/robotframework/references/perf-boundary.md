# Performance boundary — RF's role + SLA-assertion idiom

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-11. See ../../../CHANGELOG.md for revision history.

Where Robot Framework belongs and doesn't belong in performance testing, the SLA-assertion idiom, named SLA categories, the retune playbook, perf-isolation tagging, and the perf-retry exclusion. Scope per design spec §7.9. Load when smoke-checking response times, orchestrating an external perf tool, or designing a perf-isolation strategy. Cross-refs: `tags.md` (`kind:perf` gating), `parallel-and-flake.md` (retry exclusion for perf), `libraries.md` (Process library usage).

## RF is not a load tool

Use **JMeter / k6 / Locust / Gatling** for load, stress, soak, and spike testing. Robot Framework is not a load generator: it runs tests serially per worker, its overhead per keyword is non-trivial, and its assertion model is per-test rather than per-aggregate. Pretending otherwise produces synthetic numbers no perf engineer will trust.

RF's legitimate role in perf:

- **Smoke-checking perf endpoints** — single-user response-time assertions on a representative request. Catches "the endpoint is 10x slower than yesterday" before load runs ever fire.
- **Orchestrating an external perf tool via `Process` library** — `Run Process    k6    run    script.js    stdout=k6.out    stderr=k6.err`; parse the JSON / CSV summary; assert on aggregate thresholds (p95, p99, error rate). The perf tool generates load; RF wraps it as a test.
- **Wrapping perf-tool exit codes and result files in test-level pass/fail signals** — non-zero exit from k6 / JMeter must fail the RF test. Capture the result file as an artifact via a listener (cross-ref `listeners-and-hooks.md`).

## SLA-assertion idiom

Capture start/end with `DateTime` library timing and assert on elapsed:

    *** Settings ***
    Library    DateTime

    *** Keywords ***
    Assert Elapsed Under SLA
        [Arguments]    ${sla_ms}
        ${start}=    Get Current Date    result_format=epoch
        My Keyword
        ${now}=      Get Current Date    result_format=epoch
        ${elapsed}=  Evaluate    ${now} - ${start}
        Should Be True    ${elapsed} < ${sla_ms} / 1000    Elapsed ${elapsed}s exceeds SLA ${sla_ms}ms

For finer-grained timing, libraries with native timers (Browser's `Wait For Response`, RequestsLibrary's elapsed) are preferred over wall-clock subtraction.

## Named SLA categories

Mirror the named-timeout pattern: thresholds live as variables, retunable centrally.

    *** Variables ***
    ${SLA.API_READ}        500ms
    ${SLA.API_WRITE}       1s
    ${SLA.UI_PAGE_LOAD}    2s

Tests reference categories, not raw numbers:

    Assert Elapsed Under SLA    ${SLA.API_READ}

A single category covers many tests. Changing the cap requires editing one variable, not greping the codebase.

## Retune playbook

Track p99 elapsed per SLA category in CI (the listener can emit one timing event per `Assert Elapsed Under SLA` invocation). **Raise the category default only when p99 sustains within 80% of the cap for 7+ consecutive days.** Lowering the cap is always permitted. Never bump the SLA to make a flaky test pass — that is laundering regression as policy change.

Document each retune in `CHANGELOG.md` with the p99 trend that justified it.

## Perf-isolation tag

Cross-ref `tags.md`. Tag every perf test:

    [Tags]    kind:perf    id:perf.api.read.1    state:active

`kind:perf` (or `pattern:perf`) **excludes perf tests from default CI runs** — the default invocation is `--exclude kind:perf`. Perf runs go through a dedicated job: `robot --include kind:perf ...` on isolated infra with stable baselines (consistent CPU, no noisy neighbors, no shared DB). Sharing perf infra with functional CI pollutes both: functional CI gets slow, perf gets flaky.

## Retry forbidden for perf tests

Cross-ref `parallel-and-flake.md`. Retry / rerun / merge **masks real degradation**. A perf test that flakes is either measuring the wrong thing or hitting a real regression — either way, retrying hides the answer.

Hard rules:

- `flaky:true` must NOT appear alongside `kind:perf`. A flaky perf test is broken; fix the test or fix the SUT.
- The `RetryFailed` listener must skip `kind:perf` tests. Configure the listener with an exclude filter, or scope it to a non-perf tag set.
- Pabot `--rerunfailed` runs must not include `kind:perf` either.

## Defer to v2

The following are deferred to v2 —:

- Full perf-tool-orchestration recipes (JMeter / k6 / Gatling `Process`-wrapper templates with summary-parsing keywords)
- Per-environment perf-baseline storage and regression-detection heuristics (delta-vs-baseline, sliding-window p99 trends)
- Soak / spike profile naming conventions and tag-driven profile selection
