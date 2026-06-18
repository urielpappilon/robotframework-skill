# Robot Framework Skill

An opinionated Robot Framework best-practices skill: rules, anti-patterns, locator
strategy, a deprecation map, and a library-architecture model for writing and
maintaining real RF test suites. Packaged as a Claude Code skill (drop
`skills/robotframework/` into your skills directory), but the guidance and examples
are harness-agnostic.

Verified against Robot Framework 7.4.2.

## Use it

Copy `skills/robotframework/` into your agent's skills directory, or read
`skills/robotframework/SKILL.md` directly — it is the terse entry point (rules,
decision tables, pointers into `references/*.md`).

The repo also ships a companion `field-report` skill (`skills/field-report/`): after
you've used the robotframework skill on a real project, it helps you produce a
structured, sanitized feedback report for the maintainer.

## Install into Claude Code

**Plugin marketplace (recommended):**

```
/plugin marketplace add urielpappilon/robotframework-skill
/plugin install robotframework@robotframework-skill
```

**Manual:** clone the repo and copy the skill into your skills directory:

```
git clone https://github.com/urielpappilon/robotframework-skill
cp -r robotframework-skill/skills/robotframework ~/.claude/skills/   # personal
# or into a project's .claude/skills/ for team scope
```

## Examples

`examples/` contains runnable, self-contained patterns:
- `compliance/` — an audit-trail ListenerV3 (SHA-256 hash chain) + chain verifier.
- `container/`, `container-stacked/`, `container-airgap/` — containerized RF + reporting.

## Eval results

This skill is regression-tested by an automated LLM-judge harness. See
[`EVAL-RESULTS.md`](EVAL-RESULTS.md) for per-version scores. The harness itself is a
separate repository (AGPL-3.0, open-sourcing planned).

## License

MIT — see [`LICENSE`](LICENSE).
