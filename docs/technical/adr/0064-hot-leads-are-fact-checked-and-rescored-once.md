# 0064. Hot leads are fact-checked and rescored once

Status: Accepted, 2026-12-11 (decision 108). Amends [decision 107](../../PLAN.md): "fit is never rescored".

## Context

A lead scoring 75 or more has up to five more of its own pages read (`stages/research/graph.py::deep_node`), but only for the writer's hooks. Those pages often settle criteria the first, thinner read left unknown, so the score a person sees (and that decides hot, cold auto-approval and Review order) ignored the best evidence.

## Decision

After the deep read, `recheck` asks the existing qualify prompt once more over every page read, the deep pages first so the length cap keeps them. `domain/qualification.py::merge_rechecked` accepts a new answer only if it is met or not met, has evidence, and its source (after `linked`) is a page read. Unknown or unsupported answers never replace the first; a rule-out found this way scores 0, as `qualify` already does. The score is worked out again in code and stored as the fit score. `qualification.recheck` records `pages`, `score_before`, `changed`; the fit card shows it. No prompt text changed. Evidence goes through `source_words_in`, so no vendor is named.

## Consequences

- One more model call per lead with fit of 75 or more; a rerun is all cache hits.
- No loop: the new score never triggers a second deep read or re-check.
- A score can cross 75 either way, so a lead may become hot or stop being hot. A model may upgrade a criterion on thin evidence; the page-read guard limits that but does not remove it.
