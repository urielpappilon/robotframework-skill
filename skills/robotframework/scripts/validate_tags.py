#!/usr/bin/env python3
"""Validate Robot Framework tag taxonomy compliance.

Validates per skills/robotframework/references/tags.md:
  1. id:<value> uniqueness across all input files
  2. state: enum membership — only {active, draft, obsolete, blocked}
  3. state:draft REQUIRES an automation: tag on the same test
  4. pattern:carrier constraints:
       - <=1 per file
       - has defect:<id> or jira:<id> linkage on the same test
       - has owner:<handle> on the same test

Parses .robot and .resource files via simple line-based regex. Tracks
[Tags] blocks per test case and Test Tags / Force Tags from *** Settings ***
(suite-level tags propagate to every test in the suite). Skips comment
lines and tolerates ${...} variable expressions inside tag values.

Usage:
    validate_tags.py [path ...]

Exits 0 on pass, 1 on any violation. Output is grep-friendly:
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
TEST_NAME_RE = re.compile(r"^(\S.*?)\s*$")  # non-indented line in Test Cases
TAGS_RE = re.compile(r"^\s+\[Tags\]\s+(.*?)\s*$", re.IGNORECASE)
SUITE_TAGS_RE = re.compile(r"^(?:Test Tags|Force Tags)\s+(.*?)\s*$", re.IGNORECASE)
SEP_RE = re.compile(r"  +|\t+")  # RF separator: 2+ spaces or tab


@dataclass
class Test:
    path: Path
    line: int
    name: str
    tags: list[str] = field(default_factory=list)


def split_tags(value: str) -> list[str]:
    """Split an RF tag-line value on the RF separator (2+ spaces / tab)."""
    return [t.strip() for t in SEP_RE.split(value.strip()) if t.strip()]


def normalize_section(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def parse_robot_file(path: Path) -> list[Test]:
    """Parse a .robot / .resource file; return Test objects with merged tags.

    Suite-level Test Tags / Force Tags from *** Settings *** propagate to
    every test. Per-test [Tags] line adds to the suite set. A leading '-'
    on a tag opts that tag out of inheritance (RF native semantics).
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []

    suite_tags: list[str] = []
    tests: list[Test] = []
    section = ""
    current: Test | None = None

    for lineno, raw in enumerate(lines, start=1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        sec = SECTION_RE.match(raw)
        if sec:
            section = normalize_section(sec.group(1))
            current = None
            continue

        if section == "settings":
            m = SUITE_TAGS_RE.match(raw)
            if m:
                suite_tags.extend(split_tags(m.group(1)))
            continue

        if section in ("test cases", "tasks"):
            # Non-indented, non-section line in Test Cases = a test name.
            if raw and not raw[0].isspace():
                name = raw.strip()
                current = Test(
                    path=path, line=lineno, name=name, tags=list(suite_tags)
                )
                tests.append(current)
                continue
            if current is not None:
                m = TAGS_RE.match(raw)
                if m:
                    for tag in split_tags(m.group(1)):
                        if tag.startswith("-"):
                            drop = tag[1:]
                            current.tags = [t for t in current.tags if t != drop]
                        else:
                            current.tags.append(tag)
    return tests


def has_prefix(tags: list[str], prefix: str) -> bool:
    return any(t.lower().startswith(prefix.lower()) for t in tags)


def get_values(tags: list[str], prefix: str) -> list[str]:
    plen = len(prefix)
    return [t[plen:] for t in tags if t.lower().startswith(prefix.lower())]


def validate(tests: list[Test]) -> list[str]:
    """Return list of grep-friendly violation messages."""
    violations: list[str] = []

    # 1. id:<value> uniqueness across all input files
    id_locations: dict[str, list[Test]] = defaultdict(list)
    for t in tests:
        for value in get_values(t.tags, "id:"):
            id_locations[value].append(t)
    for value, locs in id_locations.items():
        if len(locs) > 1:
            joined = "; ".join(f"{t.path}:{t.line} ({t.name})" for t in locs)
            for t in locs:
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: duplicate id:{value} — also at {joined}"
                )

    # 2. state: enum membership
    for t in tests:
        for value in get_values(t.tags, "state:"):
            if value not in STATE_VALUES:
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: invalid state:{value} "
                    f"(allowed: {sorted(STATE_VALUES)})"
                )

    # 3. state:draft REQUIRES automation:
    for t in tests:
        states = get_values(t.tags, "state:")
        if "draft" in states and not has_prefix(t.tags, "automation:"):
            violations.append(
                f"{t.path}:{t.line}: VIOLATION: state:draft requires an "
                f"automation: tag (test: {t.name})"
            )

    # 4. pattern:carrier constraints
    carriers_per_file: dict[Path, list[Test]] = defaultdict(list)
    for t in tests:
        if "pattern:carrier" in [tag.lower() for tag in t.tags]:
            carriers_per_file[t.path].append(t)
            has_link = has_prefix(t.tags, "defect:") or has_prefix(t.tags, "jira:")
            if not has_link:
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: pattern:carrier requires "
                    f"defect:<id> or jira:<id> linkage (test: {t.name})"
                )
            if not has_prefix(t.tags, "owner:"):
                violations.append(
                    f"{t.path}:{t.line}: VIOLATION: pattern:carrier requires "
                    f"owner:<handle> (test: {t.name})"
                )
    for path, carriers in carriers_per_file.items():
        if len(carriers) > 1:
            joined = "; ".join(f"line {t.line} ({t.name})" for t in carriers)
            violations.append(
                f"{path}:{carriers[0].line}: VIOLATION: >1 pattern:carrier "
                f"in file (found {len(carriers)}: {joined})"
            )

    return violations


def collect_paths(argv: list[str]) -> list[Path]:
    if argv:
        return [Path(a) for a in argv]
    return [p for p in Path("tests").rglob("*") if p.suffix in {".robot", ".resource"}]


def main(argv: list[str]) -> int:
    paths = collect_paths(argv[1:])
    all_tests: list[Test] = []
    for p in paths:
        if p.suffix not in {".robot", ".resource"}:
            continue
        if not p.is_file():
            continue
        all_tests.extend(parse_robot_file(p))
    violations = validate(all_tests)
    for v in violations:
        print(v, file=sys.stderr)
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
