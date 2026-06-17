---
name: field-report
description: Produce a structured, sanitized field report after using a skill (default: robotframework) on a real project, to feed back to the skill's maintainer. Use when real-project usage surfaced friction, a rule that collided with a team convention, a confirmed-good rule, or an agent-consumption lesson worth reporting. Strips project-identifying detail before the report leaves the machine.
---

## When to write one

- After using the skill on a real project and a rule caused friction or conflicted with a team convention.
- After a rule held up well and you want the maintainer to know it works in production.
- After the skill was consumed by a headless or budgeted agent and the consumption pattern revealed something — token pressure, skipped sections, unexpected sequencing.
- After discovering the skill is silent on a topic that mattered in practice.
- After a local workaround stabilized; the workaround itself is the finding.
- Do not write one for hypothetical scenarios, toy projects, or speculation — only for things that actually happened.

## The report, in six sections

See `references/template.md` for the full template. Each report must contain:

1. **How the skill was used** — which skill, how it was loaded (full / partial / on-demand), and the consumption mode (interactive or headless agent).
2. **What held up** — rules or guidance that worked; cite the section if possible.
3. **Friction & collisions** — rules that caused friction, collided with team convention, or were silently skipped; one finding per item.
4. **Agentic-consumption / meta-lessons** — observations about how a headless or budgeted agent consumed the skill (loading, skipping, sequencing, token pressure).
5. **Prioritized suggestions** — ordered list: what to fix, add, or drop; include severity (blocking / annoying / nice-to-have).
6. **Provenance** — skill version, date range of usage, number of real sessions; no project names or team identifiers.

## Sanitize before it leaves

**Hard rule:** run the sanitization gate in `references/sanitizing.md` before a report is done.

- **Stranger test** — could a reader name the project, employer, or product from this? If yes, it is not done.
- Generalize the finding, or drop it.
- A finding that cannot be expressed without identifying the source is dropped entirely — never shipped in partial or hinted form.

## Output

Emit one sanitized report file; hand it to the user to review; do NOT transmit it anywhere. The user chooses how to submit it (issue tracker, paste, email — out-of-band). The agent's job ends at delivery to the user.

## References

| file | load when |
|------|-----------|
| `references/template.md` | load when drafting the report |
| `references/sanitizing.md` | load before the report is done |
| `references/robotframework.md` | load only when the report is about the robotframework skill |
