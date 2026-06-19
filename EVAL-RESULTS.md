# Eval results

Scores are mean rubric scores (0–1) from an automated LLM-judge harness that grades
the skill against a fixed set of good/bad Robot Framework exemplars, across two agent
drivers. Higher is better; **auto-fails** count exemplars that violated a hard rule.

The grading harness (exemplars, rubric, judge) lives in a separate repository,
released under AGPL-3.0 (open-sourcing planned). The per-run JSON under `eval-results/`
carries scores only — no prompts, judge reasoning, or agent transcripts.

| version | claude | codex | auto-fails |
|---|---|---|---|
| v0.1.0 | — | 0.813 | 0 |
| v0.1.1 | — | 0.839 | 0 |
| v0.1.2 | — | 0.877 | 0 |
| v0.1.3 | — | 0.842 | 0 |
| v0.1.4 | — | 0.893 | 0 |
| v0.1.5 | — | 0.877 | 0 |
| v0.1.6 | 0.919 | 0.897 | 0 |
| v0.1.7 | 0.875 | 0.843 | 0 |
| v0.1.8 | 0.932 | 0.889 | 0 |
| v0.1.9 | 0.904 | 0.891 | 0 |
| v0.1.10 | 0.912 | 0.830 | 0 |
| v0.1.11 | 0.900 | 0.871 | 0 |
| v0.1.12 | 0.912 | 0.825 | 0 |
| v0.1.14 | 0.903 | 0.871 | 0 |
