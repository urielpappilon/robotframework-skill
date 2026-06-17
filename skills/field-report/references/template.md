# Field report — template

> Load when drafting a report. Copy the skeleton below; fill only the sections that
> apply. See ../SKILL.md for when to write one, and sanitizing.md for the scrub gate
> you must run before the report is done.

---

## 1. How the skill was used

<!-- What goes here: consumption mode(s) and what was delegated vs. layered on top. -->

- **Skill loaded:** `<skill-name>` — full / partial / on-demand sections
- **Consumption mode:** interactive | headless agent | budgeted agent
- **What was delegated to the skill:** (e.g. tag taxonomy, listener wiring, project setup)
- **What was layered on top / overridden locally:** (e.g. custom tag prefixes, project-specific conventions)

---

## 2. What held up

<!-- What goes here: rules or guidance that matched real needs without modification; cite the section if possible. -->

- `<section-name>` — one line on why it worked in practice. <!-- or: "none confirmed this cycle." -->
- Add one bullet per rule that held up.

---

## 3. Friction & collisions

<!-- What goes here: one H3 block per collision; state the generic rule, the real convention it hit, and one concrete suggestion. -->

### 3.1 `<short label for collision>`

- **Rule (as written):** quote or paraphrase the skill guidance; cite file:line if known.
- **Convention it hit:** describe the real-world practice that conflicted — generic, no project names.
- **Suggestion:** one actionable change to the skill (add / soften / reword / scope).

### 3.2 `<next collision, if any>`

- **Rule (as written):**
- **Convention it hit:**
- **Suggestion:**

<!-- Repeat 3.x blocks as needed. Remove unused blocks. If no collisions: "No collisions this cycle." -->

---

## 4. Agentic-consumption / meta-lessons

<!-- What goes here: how a headless or budgeted agent consumed the skill — loading behavior, skipping, sequencing, token pressure, unexpected ordering. If consumed only interactively, keep the heading and replace the bullets with the N/A line below. -->

- **Token pressure / section skipping:** which sections were skipped or truncated under budget?
- **Load order:** did the agent load references out of order, or fail to load them at all?
- **Sequencing surprises:** steps run in unexpected order; any implicit dependency the skill doesn't state?
- **Transferable lesson:** one rule or structural change that would improve agentic consumption.

<!-- If interactive only, delete the four bullets above and keep this line: -->
<!-- N/A — consumed interactively only. -->

---

## 5. Prioritized suggestions

<!-- What goes here: blocking / annoying / nice-to-have list (matches SKILL.md §5 severity); each item cites the section that motivates it. -->

**blocking** (causes incorrect output or stops work)

- [ ] `<suggestion>` — motivated by § 3.x / § 4

**annoying** (extra work, or risks silent error)

- [ ] `<suggestion>` — motivated by § 3.x

**nice-to-have** (polish)

- [ ] `<suggestion>` — motivated by § 2 / § 3.x

---

## 6. Provenance

<!-- What goes here: skill version, tool matrix, how counts were measured. No project names or team identifiers. -->

- **Skill version reviewed:** `v<x.y.z>`
- **Date range of usage:** YYYY-MM-DD – YYYY-MM-DD
- **Sessions:** `<n>` real sessions (interactive) / `<n>` agent runs (headless)
- **Tool matrix:** e.g. Robot Framework 7.x, Browser Library 18.x, relevant plugins
- **How counts were measured:** (e.g. log inspection, manual tally, harness output)

---

## What makes a good finding

A finding must have:

1. **A measured signal** — not a vibe; reference a specific outcome (test result, log line, token count, repeated workaround).
2. **A citation** — point at the rule or section in the skill or suite (e.g. `SKILL.md` Rule 14, or a specific `references/*.md` section); a precise `file:line` is fine for a one-time report.
3. **One concrete suggestion** — exactly one; broad "improve the docs" is not a suggestion.

If the finding can only be expressed by naming a project, client, or team: drop it entirely. A hinted or partial finding is not sanitized — it is just incomplete.
