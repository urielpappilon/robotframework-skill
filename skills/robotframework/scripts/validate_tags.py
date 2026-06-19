#!/usr/bin/env python3
"""Validate Robot Framework tag taxonomy compliance.

Validates per skills/robotframework/references/tags.md:
  1. id:<value> — mandatory on every test; uniqueness across all input files;
     no Robot Framework variable expressions (${...}) allowed in the value
  2. state:<value> — mandatory; enum membership {active, draft, obsolete, blocked}
     (case-insensitive)
  3. state:draft REQUIRES an automation: tag on the same test
  4. pattern:carrier constraints:
       - <=1 per file
       - has defect:<id> or jira:<id> linkage with a non-empty value
       - has owner:<handle> with a non-empty value

Parses .robot and .resource files via line-based regex. Tracks [Tags] blocks
per test case and Test Tags / Force Tags from *** Settings ***
(suite-level tags propagate to every test). Skips '#' comment lines, strips
trailing inline ' # comment' from tag lines, and joins '...' continuation
lines into the preceding logical line.

Usage:
    validate_tags.py [path ...]
        path may be a file (.robot/.resource) or a directory (recursive).
        With no args, scans ./tests/ recursively.

Exit codes:
    0  — clean: at least one file scanned, no violations
    1  — violations found
    2  — scan error: no readable files matched, or a file failed to read

Output is grep-friendly and goes to stderr:
    <path>:<line>: VIOLATION: <description>

Standard library only. v1 stub; broader enum coverage deferred to v2.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

STATE_VALUES = {"active", "draft", "obsolete", "blocked"}
SECTION_RE = re.compile(r"^\*{3}\s*([^*]+?)\s*\*{3}\s*$")
TAGS_RE = re.compile(r"^\s+\[Tags\]\s+(.*?)\s*$", re.IGNORECASE)
SUITE_TAGS_RE = re.compile(r"^\s*(?:Test Tags|Force Tags)\s+(.*?)\s*$", re.IGNORECASE)
CONTINUATION_RE = re.compile(r"^\s+\.\.\.\s+(.*?)\s*$")
INLINE_COMMENT_RE = re.compile(r"\s+#.*$")  # ' # comment' onwards
SEP_RE = re.compile(r"  +|\t+")  # RF separator: 2+ spaces or tab
VARIABLE_RE = re.compile(r"\$\{[^}]*\}")


@dataclass
class Test:
    path: Path
    line: int
    name: str
    tags: list[str] = field(default_factory=list)


def strip_inline_comment(value: str) -> str:
    return INLINE_COMMENT_RE.sub("", value)


def split_tags(value: str) -> list[str]:
    """Split a tag-line value on the RF separator. Strips inline ' # comment'."""
    value = strip_inline_comment(value)
    return [t.strip() for t in SEP_RE.split(value.strip()) if t.strip()]


def normalize_section(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def parse_robot_file(path: Path) -> list[Test]:
    """Parse a .robot / .resource file; return Test objects with merged tags.

    Suite-level Test Tags / Force Tags propagate to every test; per-test [Tags]
    add to that set. A leading '-' on a tag opts that tag out of inheritance
    (RF native semantics). Handles '...' continuation lines for both
    Test Tags and [Tags].

    Raises OSError / UnicodeDecodeError on read failure (caller decides policy).
    """
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()

    suite_tags: list[str] = []
    tests: list[Test] = []
    section = ""
    current_test: Test | None = None
    last_target: str | None = None  # "suite" | "current" — for continuations

    def append_tags_to(target: str, values: list[str]) -> None:
        if target == "suite":
            for tag in values:
                if tag.startswith("-"):
                    drop = tag[1:]
                    suite_tags[:] = [t for t in suite_tags if t != drop]
                else:
                    suite_tags.append(tag)
        elif target == "current" and current_test is not None:
            for tag in values:
                if tag.startswith("-"):
                    drop = tag[1:]
                    current_test.tags = [t for t in current_test.tags if t != drop]
                else:
                    current_test.tags.append(tag)

    for lineno, raw in enumerate(lines, start=1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            last_target = None
            continue
        sec = SECTION_RE.match(raw)
        if sec:
            section = normalize_section(sec.group(1))
            current_test = None
            last_target = None
            continue

        # Continuation line — append to whatever the previous tag-line was.
        cont = CONTINUATION_RE.match(raw)
        if cont and last_target:
            append_tags_to(last_target, split_tags(cont.group(1)))
            continue

        if section == "settings":
            m = SUITE_TAGS_RE.match(raw)
            if m:
                append_tags_to("suite", split_tags(m.group(1)))
                last_target = "suite"
            else:
                last_target = None
            continue

        if section in ("test cases", "tasks"):
            # Non-indented, non-section line in Test Cases = a test name.
            if raw and not raw[0].isspace():
                name = raw.strip()
                current_test = Test(
                    path=path, line=lineno, name=name, tags=list(suite_tags)
                )
                tests.append(current_test)
                last_target = None
                continue
            if current_test is not None:
                m = TAGS_RE.match(raw)
                if m:
                    append_tags_to("current", split_tags(m.group(1)))
                    last_target = "current"
                else:
                    last_target = None
        else:
            last_target = None
    return tests


def has_prefix(tags: list[str], prefix: str) -> bool:
    return any(t.lower().startswith(prefix.lower()) for t in tags)


def get_values(tags: list[str], prefix: str) -> list[str]:
    plen = len(prefix)
    return [t[plen:] for t in tags if t.lower().startswith(prefix.lower())]


def validate(tests: list[Test]) -> list[str]:
    """Return list of grep-friendly violation messages."""
    violations: list[str] = []

    # 1. Mandatory id: presence + uniqueness + no ${...} expressions
    id_locations: dict[str, list[Test]] = defaultdict(list)
    for t in tests:
        ids = get_values(t.tags, "id:")
        if not ids:
            violations.append(
                f"{t.path}:{t.line}: VIOLATION: missing mandatory id: tag "
                f"(test: {t.name})"
            )
            continue
        for value in ids:
            if VARIABLE_RE.search(value):
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: id:{value} contains a "
                    f"${{variable}} expression — id: values must be literal "
                    f"(test: {t.name})"
                )
            id_locations[value].append(t)
    for value, locs in id_locations.items():
        if len(locs) > 1:
            joined = "; ".join(f"{t.path}:{t.line} ({t.name})" for t in locs)
            for t in locs:
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: duplicate id:{value} — "
                    f"also at {joined}"
                )

    # 2. Mandatory state: presence + enum membership (case-insensitive value)
    for t in tests:
        states = get_values(t.tags, "state:")
        if not states:
            violations.append(
                f"{t.path}:{t.line}: VIOLATION: missing mandatory state: tag "
                f"(test: {t.name})"
            )
        for value in states:
            if value.lower() not in STATE_VALUES:
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: invalid state:{value} "
                    f"(allowed: {sorted(STATE_VALUES)})"
                )

    # 3. state:draft REQUIRES automation:
    for t in tests:
        states = [v.lower() for v in get_values(t.tags, "state:")]
        if "draft" in states and not has_prefix(t.tags, "automation:"):
            violations.append(
                f"{t.path}:{t.line}: VIOLATION: state:draft requires an "
                f"automation: tag (test: {t.name})"
            )

    # 4. pattern:carrier constraints — linkage + owner + per-file count
    carriers_per_file: dict[Path, list[Test]] = defaultdict(list)
    for t in tests:
        if "pattern:carrier" in [tag.lower() for tag in t.tags]:
            carriers_per_file[t.path].append(t)
            defects = get_values(t.tags, "defect:")
            jiras = get_values(t.tags, "jira:")
            owners = get_values(t.tags, "owner:")
            has_link = any(v.strip() for v in defects + jiras)
            has_owner = any(v.strip() for v in owners)
            if not has_link:
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: pattern:carrier requires "
                    f"non-empty defect:<id> or jira:<id> linkage "
                    f"(test: {t.name})"
                )
            if not has_owner:
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: pattern:carrier requires "
                    f"non-empty owner:<handle> (test: {t.name})"
                )
    for path, carriers in carriers_per_file.items():
        if len(carriers) > 1:
            joined = "; ".join(f"line {t.line} ({t.name})" for t in carriers)
            violations.append(
                f"{path}:{carriers[0].line}: VIOLATION: >1 pattern:carrier "
                f"in file (found {len(carriers)}: {joined})"
            )

    # 5. expected:fail and flaky:true must not co-occur
    for t in tests:
        tag_lower = [tag.lower() for tag in t.tags]
        if "expected:fail" in tag_lower and "flaky:true" in tag_lower:
            violations.append(
                f"{t.path}:{t.line}: VIOLATION: expected:fail and flaky:true "
                f"must not co-occur — investigate (see tags.md §expected:fail)"
            )

    return violations


def expand_paths(paths: list[Path]) -> list[Path]:
    """Resolve paths: files pass through; directories expand to recursive glob."""
    out: list[Path] = []
    for p in paths:
        if p.is_dir():
            out.extend(
                child
                for child in p.rglob("*")
                if child.suffix in {".robot", ".resource"} and child.is_file()
            )
        elif p.suffix in {".robot", ".resource"}:
            out.append(p)
    return out


def collect_paths(argv: list[str]) -> tuple[list[Path], bool]:
    """Return (paths, args_provided). args_provided distinguishes 'user typed
    something' from 'fell back to tests/' for downstream exit-code policy."""
    if argv:
        return expand_paths([Path(a) for a in argv]), True
    tests_dir = Path("tests")
    if not tests_dir.is_dir():
        return [], False
    return expand_paths([tests_dir]), False


def main(argv: list[str]) -> int:
    paths, args_provided = collect_paths(argv[1:])
    all_tests: list[Test] = []
    scan_errors = 0
    for p in paths:
        try:
            all_tests.extend(parse_robot_file(p))
        except OSError as err:
            print(f"{p}: ERROR: cannot read ({err})", file=sys.stderr)
            scan_errors += 1
        except UnicodeDecodeError as err:
            print(f"{p}: ERROR: not UTF-8 ({err})", file=sys.stderr)
            scan_errors += 1

    if not paths:
        if args_provided:
            print(
                "validate_tags: no .robot/.resource files matched the given paths",
                file=sys.stderr,
            )
        else:
            print(
                "validate_tags: no ./tests/ directory found; provide explicit paths",
                file=sys.stderr,
            )
        return 2
    if scan_errors and not all_tests:
        return 2

    violations = validate(all_tests)
    for v in violations:
        print(v, file=sys.stderr)
    if scan_errors:
        return 2
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
