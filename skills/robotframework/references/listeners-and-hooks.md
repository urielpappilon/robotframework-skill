# Listeners and hooks — ListenerV3 + `BuiltIn()` escape-hatch primitives

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-10. See ../../../CHANGELOG.md for revision history.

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

## Cross-references

- Parallel-safe listener patterns (worker-scoped state, per-worker artifact paths) → `parallel-and-flake.md`.
- Evidence-capture observability pipelines (`output.xml` consumers, Allure, ReportPortal, retention budgets) → `project-setup.md`.
- Base-class library wrapping that complements listener-based capture → `library-design.md`.
