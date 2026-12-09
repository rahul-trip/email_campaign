---
type: how-to
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-09
applies_to: Phase 6
---

# A model reply is cut off

| | |
|---|---|
| **Severity** | SEV-3 |
| **Impact** | The call is asked a second time, so that step takes twice as long and costs twice as much. If the second reply is cut off too, the lead fails that step. |
| **Signals** | Admin home, **Notice board**: "<model> (<step>) ran out of room and its reply was cut off", with a count and first and last time |
| **Related** | `outbound/providers/llm_json.py::_ask`, `outbound/domain/platform_issues.py`, migration 0056 |

1. Read the notice: which model, which step, how often, and the token limit it ran into.
2. Vendors, AI models: raise **Max tokens** for that model (a reasoning model spends tokens thinking before it answers), or choose another model for the step (default, writing, research or draft).
3. Setup profile drafts only: pick a **Draft model** that answers briefly, or the default.
4. **Dismiss** the notice. If it happens again it returns with a count from one.

A "wrong shape" notice means the model answered with something that was not the JSON asked for. Try another model for that step.

The record holds names and numbers only (model, step, limit, workspace id), never a prompt or a reply.
