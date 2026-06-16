#!/usr/bin/env python3
"""Leak guard for published exports.

Exit 1 (abort) if any internal/PII token (Tier 1, both modes) or attribution
token (Tier 2, skill mode only) survives in the export tree. This is the
backstop behind reconcile_links.py: a missed reconciliation fails loudly here
rather than leaking.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

# Tier 1 — internal / PII. Banned in BOTH skill and eval exports.
INTERNAL = [
    (re.compile(r"/Users/"), "home-absolute path (/Users/)"),
    # Author Linux home only — NOT generic /home/, which legitimately appears as
    # container service paths (e.g. /home/rfdash) in the Docker examples.
    (re.compile(r"/home/[Yy]an[_-]?[Hh]abis"), "author home path"),
    (re.compile(r"uriel\.pappilon@gmail\.com"), "author email"),
    (re.compile(r"robotframework-skills\b"), "internal repo name (plural)"),
    (re.compile(r"\.claude-personal\b"), ".claude-personal (author auto-memory)"),
    (re.compile(r"\b(?:tlsi|aqa|ptn)\b"), "internal project slug"),
    (re.compile(r"docs/superpowers\b"), "internal docs path"),
    (re.compile(r"docs/research\b"), "internal docs path"),
    (re.compile(r"external-references\b"), "internal vendored-refs path"),
    (re.compile(r"scripts/tests\b"), "internal scripts/tests path"),
    (re.compile(r"\bBACKLOG\.md\b"), "internal BACKLOG link"),
    (re.compile(r"(?:\.\./)+external-references/"), "internal vendored-refs citation form"),
    (re.compile(r"\btest_verify_chain\.py\b"), "internal gating-test filename"),
    (re.compile(r"#\s*verify pin", re.I), "internal review-note (verify pin)"),
]
# Skill-only Tier-1 extra: references to the private eval tree.
SKILL_INTERNAL_EXTRA = [
    (re.compile(r"\beval/v\d"), "internal eval tree path"),
]
# Tier 2 — attribution. Banned in SKILL only (EVAL legitimately names drivers).
ATTRIBUTION = [
    (re.compile(r"\b(?:claude|anthropic|opus|sonnet|haiku)\b", re.I), "AI model/attribution token"),
    (re.compile(r"co-authored-by", re.I), "co-author trailer"),
    (re.compile(r"generated with", re.I), "AI generation footer"),
    (re.compile(r"\U0001F916"), "robot emoji attribution"),
]
# co-author trailers are attribution regardless of mode.
TRAILER = ATTRIBUTION[1]

TEXT_SUFFIXES = {".md", ".py", ".txt", ".robot", ".resource", ".yml", ".yaml",
                 ".toml", ".cfg", ".json", ".jsonl", ".sh"}
TEXT_NAMES = {"Dockerfile", ".gitignore", ".gitattributes", ".pre-commit-config.yaml"}


# Infrastructure dirs the content guard must NOT scan: .git; tools/ (the guard +
# reconcile source legitimately contain the banned tokens as regex patterns — drift
# is policed separately by check_guard_drift); .github/ (CI config carries the
# allow-email and tool paths). Skipping them is "don't scan the scanner", not a hole.
SKIP_DIRS = {".git", "tools", ".github"}


def iter_text_files(root: Path):
    for p in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file() and (p.suffix.lower() in TEXT_SUFFIXES or p.name in TEXT_NAMES):
            yield p


def _is_eval_data(rel: Path) -> bool:
    return (rel.parts and rel.parts[0] == "eval-results") or rel.name == "EVAL-RESULTS.md"


def scan(root: Path, mode: str):
    root = Path(root)
    hits = []
    internal = INTERNAL + (SKILL_INTERNAL_EXTRA if mode == "skill" else [])
    for f in iter_text_files(root):
        rel = f.relative_to(root)
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        eval_data = _is_eval_data(rel)
        for lineno, line in enumerate(text.splitlines(), 1):
            for rx, label in internal:
                if rx.search(line):
                    hits.append((str(rel), lineno, label, line.strip()[:120]))
            if mode == "skill" and not eval_data:
                scan_line = line.replace("Claude Code", "").replace(".claude/", "")
                for rx, label in ATTRIBUTION:
                    if rx.search(scan_line):
                        hits.append((str(rel), lineno, label, line.strip()[:120]))
            elif mode == "eval":
                rx, label = TRAILER
                if rx.search(line):
                    hits.append((str(rel), lineno, label, line.strip()[:120]))
    return hits


def scan_metadata(repo, allow_emails):
    """Return a list of leak descriptions for any commit/committer/tagger email
    in `repo` not in `allow_emails`. The content guard cannot see git metadata;
    this is the identity guardrail (replaces the retired export-time metadata guard)."""
    repo = str(repo)
    allow = set(allow_emails)
    hits = []

    def ok(email):
        # GitHub's privacy/infra noreply addresses are never an author leak:
        # the PR-merge bot (noreply@github.com) and privacy-protected authors
        # (<id>@users.noreply.github.com). Allow them by default.
        return (email in allow
                or email == "noreply@github.com"
                or email.endswith("@users.noreply.github.com"))

    log = subprocess.run(["git", "-C", repo, "log", "--format=%ae%n%ce"],
                         capture_output=True, text=True)
    for email in {e for e in log.stdout.split() if e}:
        if not ok(email):
            hits.append(f"commit identity not in allow-list: {email}")
    tags = subprocess.run(
        ["git", "-C", repo, "for-each-ref", "--format=%(taggeremail)", "refs/tags"],
        capture_output=True, text=True)
    for raw in tags.stdout.splitlines():
        email = raw.strip().strip("<>")
        if email and not ok(email):
            hits.append(f"tagger identity not in allow-list: {email}")
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description="Leak guard for published exports.")
    ap.add_argument("root", nargs="?",
                    help="Export root directory (required for content-scan mode)")
    ap.add_argument("--mode", choices=["skill", "eval"],
                    help="Content-scan mode (required when root is given)")
    ap.add_argument("--metadata", metavar="REPO",
                    help="Git repo to scan for non-public commit/tag emails")
    ap.add_argument("--allow-email", dest="allow_emails", action="append", default=[],
                    metavar="EMAIL",
                    help="Email address allowed in git metadata (repeatable)")
    args = ap.parse_args(argv)

    if args.metadata:
        hits = scan_metadata(args.metadata, args.allow_emails)
        for h in hits:
            print(f"LEAK metadata: {h}")
        if hits:
            print(f"check_export(metadata): {len(hits)} leak(s) — ABORT", file=sys.stderr)
            return 1
        print("check_export(metadata): clean")
        return 0

    # Content-scan mode: root and --mode are both required.
    if not args.root:
        ap.error("root is required for content-scan mode")
    if not args.mode:
        ap.error("--mode is required for content-scan mode")
    hits = scan(Path(args.root).resolve(), args.mode)
    for rel, ln, label, snippet in hits:
        print(f"LEAK {rel}:{ln}: {label}: {snippet}")
    if hits:
        print(f"check_export({args.mode}): {len(hits)} leak(s) — ABORT", file=sys.stderr)
        return 1
    print(f"check_export({args.mode}): clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
