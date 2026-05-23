# Library design — 4-layer architecture, custom Python libs, DynamicCore, base classes, Remote

> Verified against:
>   Robot Framework 7.4 · robotidy 4.x · robocop 5.x · Browser 18.x · SeleniumLibrary 6.x · Pabot 2.x
> Last reviewed: 2026-05-11. See ../../../CHANGELOG.md for revision history.

This file is the **canonical source of truth** for the 4-layer RF library architecture and for designing custom Python libraries. `../SKILL.md` Rule 7 (and its "Library architecture (summary)" section) is a derived summary — the layer numbering, adoption phases, and discipline caveats here override anything terser elsewhere. ListenerV3 mechanics live in `listeners-and-hooks.md`; this file mentions them only as wiring.

## Canonical 4-layer hierarchy

Tests do not talk to base libraries directly; resource files do not own logic. Each layer has one responsibility and one set of callers.

| Layer | Name | Owns | Concrete example |
|---|---|---|---|
| 1 | Base library | Community primitives that talk to the SUT — DOM, HTTP, mobile driver, DB, SSH | Browser, SeleniumLibrary, RESTinstance, RequestsLibrary, AppiumLibrary, DatabaseLibrary |
| 2 | Extension library (project) | Low-level SUT-specific manipulation on top of Base — custom JS, weird-widget handling, retry helpers, SUT auth shims, **wrappers around third-party vendor clients** | `LatticeBrowserExt` with `Click Tricky Dropdown` that does a `Browser.Evaluate JavaScript` against a non-standard combobox; OR `FoobarLibrary` wrapping `pyfoobar.Client(host, token)` to expose `Connect To Foobar` / `Place Order` keywords |
| 3 | Product library (project) | Business-action keywords that tests call directly — verbs in the SUT's domain language | `LatticeOrders` with `Place Order`, `Approve Refund`, `Cancel Subscription` |
| 4 | Resource files | Occasional aggregators composing multiple Layer-3 actions into one named flow | `order_flows.resource` with `Place Order And Confirm Receipt` (calls `LatticeOrders.Place Order` then `LatticeOrders.Confirm Receipt`) |

**Test data is not a fifth layer.** Tests, CSV/JSON fixtures, DataDriver inputs, `--variablefile` arguments are the consumers/orchestrators driving through Layers 1–4. They populate inputs; they do not host keywords.

**Layer 1 vs Layer 2 — a common boundary case.** A wrapper you write around a third-party vendor SDK (`FoobarLibrary` around `pyfoobar.Client`; `BankApiLibrary` around `bankapi.connect()`) is **Layer 2**, not Layer 1. Layer 1 is reserved for the *community-maintained* RF primitives — Browser library, SeleniumLibrary, RequestsLibrary, AppiumLibrary, DatabaseLibrary, RESTinstance, SSHLibrary, etc. The moment you write project-specific Python that exposes `@keyword` methods — even if it's mostly delegating to a vendor SDK — you are at Layer 2 (or higher). The test of "is it Layer 1?": is this library installable from PyPI by anyone for any RF project, with no project-specific knowledge baked in? If no, it is not Layer 1.

**Remote library is not part of the stack.** It is a side track for cases where keyword execution must run somewhere other than the test runner host. See "Remote library" below.

## Incremental adoption path

Do not build all 4 layers on day 1. Almost every project starts and stays at Phase 0 or Phase 1. Phase 3 is rare and requires discipline most teams do not have.

| Phase | Trigger | What to add | Notes |
|---|---|---|---|
| **Phase 0** | New project, < ~20 tests | 1 Base library (Browser / Requests / etc.) + flat `.resource` keywords | Most projects stay here. Resist premature abstraction. |
| **Phase 1** | ~20 tests, business actions repeat across files | Extract a Layer-3 Product library (Python) | `Place Order` appearing in 3+ test files = extract |
| **Phase 2** | 3+ Product keywords need the same low-level SUT manipulation (custom JS, weird-widget retry) | Introduce a Layer-2 Extension library | Pull the SUT-specific glue out of the Product library so the Product layer stays domain-prose |
| **Phase 3** | ≥10 page-objects emerge + a real cross-cutting concern (auto-capture, role-based selector wrapping) | Add a base class with `__init_subclass__` keyword wrapping | Only when wrapping discipline can be enforced (see caveat below). Do NOT add this for cosmetic uniformity. |

## Custom Python library writing

Static (a Python class whose methods are keywords) is the default. Dynamic and hybrid exist for runtime-defined keywords (data-driven, plugin systems).

**The `@keyword` decorator** (from `robot.api.deco`). Preferred over implicit method exposure: lets you set a custom keyword name, tags, types, and argument metadata. `@not_keyword` excludes a method.

    from robot.api.deco import keyword, not_keyword

    class LatticeOrders:
        ROBOT_LIBRARY_SCOPE = "GLOBAL"

        @keyword(name="Place Order", tags=["orders", "checkout"])
        def place_order(self, sku: str, qty: int = 1) -> str:
            ...
            return order_id

        @not_keyword
        def _internal_helper(self):
            ...

**Library scope** (class attribute `ROBOT_LIBRARY_SCOPE`):

| Value | Lifecycle | Use when |
|---|---|---|
| `GLOBAL` | One instance shared across the whole run | Library holds shared connection / state intentional across suites; listener-coupled libraries |
| `SUITE` | One instance per suite | Per-suite state with cross-test sharing — DB session pinned per suite |
| `TEST` | One instance per test (default if not set) | Maximum isolation — no leaked state between tests |

`TEST` is the safest default. `GLOBAL` is required when a listener calls `BuiltIn().get_library_instance(...)` to talk to the library — they must share an instance.

**Library types:**

- **Static** — class with methods (decorated or implicit). Default choice.
- **Dynamic** — implement `get_keyword_names`, `run_keyword`, optionally `get_keyword_arguments`, `get_keyword_documentation`, `get_keyword_types`. Use when keywords are defined at runtime (e.g. driven by a schema file).
- **Hybrid** — `get_keyword_names` + actual methods on the class. Static convenience + dynamic discoverability.

**Type conversion** — RF converts argument strings to Python types when annotated. Inline form in user keywords: `${arg: int}`, `${arg: bool}`. Supported: `int`, `float`, `Decimal`, `bool`, `str`, `bytes`, `datetime`, `date`, `timedelta`, `Path`, `Enum`, `Literal`, `None`, `list`, `tuple`, `dict`, `set`, `frozenset`, `Any`, `Union[...]`. `Literal` is useful for enum-of-strings; `Path` resolves to `pathlib.Path`.

**Argument shapes:** positional; named (`kw=value`); default values (`${x}=value`); free positional `@{varargs}`; free named `&{kwargs}`; embedded args via keyword name (`User "${name}" Should Exist`). Embedded args are powerful but make grep harder — use sparingly.

### Credentials and secrets in keyword arguments — anti-pattern

RF logs every keyword call's arguments to `output.xml` / `log.html` by default. A signature like `Connect To Foobar    ${host}    ${token}` will write `${token}`'s resolved value into the log unless you actively suppress it. This is a silent data-leak path that survives every CI run, every artifact upload, every audit log.

**Required mitigations** (any one — pick what fits the surface):

- **Mark sensitive args HIDDEN via `${...:HIDDEN}` placeholder in keyword docs / `[Arguments]`** — RF redacts the value in the log when the argument name carries the convention.
- **Set log level around the sensitive call**: `Set Log Level    NONE    /    Connect To Foobar    ${host}    ${token}    /    Set Log Level    INFO`. Brittle; use only when the keyword is a one-shot.
- **Don't take the secret as an argument** — read it inside the library from env var (`%{FOOBAR_TOKEN}`), vault adapter, or `BuiltIn().get_variable_value("${FOOBAR_TOKEN}")` so the value never appears in the call site.
- **Sanitizing listener** (cross-ref `listeners-and-hooks.md`) — `log_message` hook scrubs known-sensitive patterns out of `output.xml` post-run.

**Cross-ref**: SKILL.md anti-pattern list mentions credentials-in-args; `references/project-setup.md` secrets section covers the env-var / vault adapter side.

## DynamicCore composition

`DynamicCore` (`robotlibcore.DynamicCore`) lets you split one library across many cooperating Python classes while RF sees a single library. Use when a Product library grows past ~20 keywords or when keywords cluster naturally by SUT area (orders, refunds, accounts, admin).

    from robotlibcore import DynamicCore
    from .orders import Orders
    from .refunds import Refunds
    from .accounts import Accounts

    class Lattice(DynamicCore):
        ROBOT_LIBRARY_SCOPE = "GLOBAL"
        def __init__(self):
            super().__init__([Orders(self), Refunds(self), Accounts(self)])

Each cooperating class defines `@keyword`-decorated methods; `DynamicCore` aggregates them into one library namespace. `ROBOT_LIBRARY_SCOPE = "GLOBAL"` is the standard choice — listener-driven evidence capture (see `listeners-and-hooks.md`) needs the shared instance.

**Modern import syntax:** `Library    lattice_lib    AS    Lattice`. `WITH NAME` is deprecated (see `migration.md`). Tests call `Lattice.Place Order`, `Lattice.Approve Refund` regardless of which class implements the keyword.

## Base-class libraries

The `LatticePage`-style pattern: a base class whose `__init_subclass__` (or metaclass) walks subclass `@keyword`-decorated methods and wraps them with cross-cutting behavior — screenshot on action, aria-tree dump, evidence capture.

**Phase 3 only.** Do not extract this until ≥10 page-objects exist and a real cross-cutting concern justifies it. Premature extraction encodes a discipline you do not have yet.

### Discipline caveat (load-bearing)

The wrap fires only for keywords that go **through the wrapped surface**. A test that bypasses the page-object and calls BuiltIn `Should Be Equal` directly skips the wrap — no screenshot, no evidence. The same applies to listener-based wrapping (`Run Keyword On Failure`, listener hooks): the wrap covers only what RF routes through it.

Two paths, pick one explicitly:

1. **Lint-enforce.** Forbid BuiltIn `Should Be Equal`, `Should Contain`, etc. in test files at robocop / pre-commit level. Require library-side wrappers (`Web Element Should Be Equal`, `Order Should Have Status`) that go through the captured surface. Bullet-proof but verbose — every assertion needs a library equivalent.
2. **Accept the coverage gap.** Document that some assertion paths bypass evidence capture. Cheaper, but on failure analysis you will sometimes have no screenshot for a `Should Be Equal` mismatch.

Either is defensible. Adding the wrapper and assuming uniform coverage is the failure mode.

### `_ROBOTLIBCORE_KEYWORD_ATTRS` footgun

When wrapping a `@keyword`-decorated method, you **must** copy `_ROBOTLIBCORE_KEYWORD_ATTRS` from the original to the wrapper. This attribute carries `robot_name`, `robot_tags`, `robot_args`, `robot_types` — the metadata robotlibcore reads at keyword discovery. Without it, robotlibcore silently drops the wrapped method and the keyword disappears.

    def _wrap(method):
        def wrapper(self, *args, **kwargs):
            capture_before(self)
            try:
                return method(self, *args, **kwargs)
            finally:
                capture_after(self)
        # Load-bearing: preserve robotlibcore metadata.
        if hasattr(method, "_ROBOTLIBCORE_KEYWORD_ATTRS"):
            wrapper._ROBOTLIBCORE_KEYWORD_ATTRS = method._ROBOTLIBCORE_KEYWORD_ATTRS
        wrapper.__name__ = method.__name__
        wrapper.__doc__ = method.__doc__
        return wrapper

`functools.wraps` does **not** copy `_ROBOTLIBCORE_KEYWORD_ATTRS` — only the standard dunders. Hand-copy or use a `WRAPPER_ASSIGNMENTS` override.

## Remote library

Use when keyword execution must run somewhere other than the test runner host. The Remote library is built into RF and speaks the RF Remote protocol (XML-RPC) to a remote process exposing keywords.

**Use cases:**

- Drive in-process SUT state (test runner can't import SUT internals; SUT-side library can)
- Exercise hardware attached to the SUT machine (serial port, GPIO, instrument bus)
- Talk to a mainframe or embedded device only the SUT host can reach
- Cross-language: server-side library in Java / Ruby / .NET / Go exposing keywords to RF

**Test-side import:** `Library    Remote    http://sut-host:8270/`. The remote endpoint runs a small server (`robotremoteserver` Python helper, or language-specific servers). Test code is unaware whether a keyword is local or remote.

Remote is a side track, not a layer. A Remote library can still play any Layer 1–3 role for its consumers; it just runs out of process.

**Cross-language libraries via the remote interface** — the XML-RPC protocol that `Remote` speaks is language-agnostic. A library can be authored in any language that can host an XML-RPC server: **Java, C#, Node.js, Go, Perl, Lua**, anything that implements the standard library-API methods (`get_keyword_names`, `run_keyword`, `get_keyword_arguments`, `get_keyword_documentation`). The `robot` runner calls them transparently as if they were local Python libraries.

This matters for the post-processing toolchain: regardless of where keywords execute, `output.xml`'s shape is identical. `rebot`, `robotframework-dashboard`, Allure, ReportPortal — all downstream tooling is **language-agnostic**. If `Remote` is the right choice for SUT-access reasons (mainframe access, in-process JVM hooks, hardware drivers, .NET COM/Office automation, mobile-platform-specific tooling), the post-processing toolchain just works without modification.

See `parallel-and-flake.md` for module-level state caveats that apply equally to remote libs running in their own processes.

## Resource vs library decision matrix

| Need | Choose | Why |
|---|---|---|
| Any Python logic, branching, computation | Library (Python) | RF syntax for control flow is verbose; Python is the right tool |
| External SDK / library call (boto3, requests, an internal client) | Library | SDK objects don't survive RF variable round-tripping cleanly |
| Stateful object held across keywords (DB connection, browser session, parser) | Library with `SUITE` or `GLOBAL` scope | Python instance attributes are the natural home |
| Type conversion needed (int / Decimal / Path / Literal) | Library | RF type hints work on Python signatures, not on `.resource` keywords |
| Complex data manipulation (transform, filter, aggregate) | Library | Don't write list comprehensions in `.resource` |
| ≥5 keywords composing the same domain | Library | Coheres into a Product or Extension library |
| One-line composition of existing keywords, no logic | Resource (`.resource`) | Pure glue; library overhead not worth it |
| Project-glue keywords with no business logic | Resource | `.resource` aggregates Layer-3 keywords into Layer-4 flows |
| **When in doubt** | **Library** | Python is more refactorable than RF resource syntax; pyright / mypy / pytest apply |

## Boundary

ListenerV3 hook surface, `BuiltIn()` escape hatches, and listener registration via `--listener` live in `listeners-and-hooks.md`. This file mentions listeners only as wiring for base-class evidence capture; consult that reference for hook signatures and registration.

Cross-refs: `../SKILL.md` Rule 7 (logic in libraries), `libraries.md` (which library for which task), `migration.md` (`AS` vs `WITH NAME`).
