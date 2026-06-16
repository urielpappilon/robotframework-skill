#!/usr/bin/env python3
"""Rewrite internal-only references in an export tree.

Preserves the claim, drops the dangling pointer, consumes the connective.
Markdown-aware: fenced ```code``` blocks are left untouched. URL-swaps run
before generic citation strips.
"""
import argparse
import re
import sys
from pathlib import Path

SELFHEAL_URL = "https://github.com/MarketSquare/robotframework-selfhealing-agents"

SKILL_RULES = [
    (re.compile(r"`(?:\.\./)+external-references/robotframework-selfhealing-agents/?`"),
     f"<{SELFHEAL_URL}>"),
    (re.compile(r"\s*[;(]?\s*(?:\b(?:see|in|[Ss]ource table in|[Ss]ource aggregated list:))?\s*"
                r"`(?:\.\./)*docs/(?:superpowers|research)/[^`]+`(?:\s*§?\d+)?\)?"),
     ""),
    (re.compile(r"\(the `tlsi/aqa` pattern\)"), "(the assertion-evidence pattern)"),
    (re.compile(r"\(pattern lifted from `tlsi/aqa` `verify_state\.py`\)"),
     "(pattern adapted from a prior project's validation script)"),
    (re.compile(r"`tlsi/aqa`"), "an internal"),
    (re.compile(r"\s*and gating tests"), ""),
    (re.compile(r"The gating test lives at `scripts/tests/test_verify_chain\.py`"),
     "A gating test ships in the development repo"),
    (re.compile(r"\s*#?\s*verify pin[^\n]*?(?:not venv-verified[^\n]*)?", re.I), ""),
]

EVAL_RULES = [
    # URL-swap the vendored self-healing reference (backtick form) before any
    # path scrub turns it into a dangling pointer. Mirrors the skill rule.
    (re.compile(r"`(?:\.\./)+external-references/robotframework-selfhealing-agents/?`"),
     f"<{SELFHEAL_URL}>"),
    # Captured model output occasionally cites the internal validation script by
    # its private project slug; neutralize the prose (mirrors the skill rule).
    (re.compile(r"\(pattern lifted from `tlsi/aqa` `verify_state\.py`\)"),
     "(pattern adapted from a prior project's validation script)"),
    (re.compile(r"`tlsi/aqa`"), "an internal"),
    # Author auto-memory tree (in captured CLI `init` stream fixtures). Scrub the
    # whole .claude-personal subpath — it embeds the dash-form home + repo name —
    # before the generic /Users rewrite would leave `.claude-personal` exposed.
    (re.compile(r"/Users/Yan_Habis/\.claude-personal/[^\s\"'`]*"), "$HOME/<config>"),
    (re.compile(r"/Users/Yan_Habis/workspace/personal/robotframework-skills"), "$HOME/<repo>"),
    (re.compile(r"/Users/Yan_Habis"), "$HOME"),
    (re.compile(r"\brobotframework-skills\b"), "robotframework-skill-eval"),
    (re.compile(r"\s*[;(]?\s*(?:\b(?:see|in))?\s*`(?:\.\./)*docs/(?:superpowers|research)/[^`]+`\)?"), ""),
    # Bare internal filesystem paths surfaced by transcript ls/find output and by
    # `Spec:` headers in eval modules. Drop the internal subtree pointer; the
    # backtick-citation rule above only catches the markdown-link form.
    (re.compile(r"/external-references[^\s\"'`)]*"), ""),
    # Bare `external-references` directory name on its own in transcript ls output.
    (re.compile(r"\bexternal-references\b"), "<vendored-refs>"),
    (re.compile(r"(?<![\w/])docs/(?:superpowers|research)[^\s\"'`)]*"), "<internal-doc>"),
    (re.compile(r"/docs/(?:superpowers|research)[^\s\"'`)]*"), ""),
    # `.claude-plugin` directory surfaced in transcript ls output; collapse to a
    # neutral marker (the dir name itself is the leak, not its contents).
    (re.compile(r"/\.claude-plugin\b"), "/<plugin>"),
    # Home CLI-config file named in the v2 README's reproducibility notes.
    (re.compile(r"~/\.claude/CLAUDE\.md"), "the CLI personal-config file"),
]

_FENCE = re.compile(r"(```.*?```|~~~.*?~~~)", re.S)


def reconcile_text(text: str, mode: str) -> str:
    rules = SKILL_RULES if mode == "skill" else EVAL_RULES
    parts = _FENCE.split(text)
    for i, seg in enumerate(parts):
        if i % 2 == 1:
            continue
        for rx, repl in rules:
            seg = rx.sub(repl, seg)
        parts[i] = seg
    return "".join(parts)


TEXT_SUFFIXES = {".md", ".py", ".txt", ".robot", ".resource", ".yml", ".yaml",
                 ".toml", ".cfg", ".json", ".jsonl", ".sh"}


def reconcile_tree(root: Path, mode: str) -> int:
    changed = 0
    for p in sorted(root.rglob("*")):
        if ".git" in p.parts or not p.is_file() or p.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            before = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        after = reconcile_text(before, mode)
        if after != before:
            p.write_text(after, encoding="utf-8")
            changed += 1
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--mode", choices=["skill", "eval"], required=True)
    args = ap.parse_args(argv)
    n = reconcile_tree(Path(args.root).resolve(), args.mode)
    print(f"reconcile_links({args.mode}): rewrote {n} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
