# 0049 · An archived lead is hidden and left alone, not moved to a status

- **Status:** accepted, 2026-12-07
- **Context:** a person wants to set leads aside and be able to take that back. The company state machine has final states (`rejected`, `suppressed`) and nothing that returns a lead to exactly where it was.
- **Decision:**
  1. **A timestamp, not a status:** `companies.archived_at` (migration 0053). Archiving and restoring change nothing else; each writes an event (`archived`, `unarchived`) in the same transaction.
  2. **The repositories leave archived leads out** of every pick of work (`due`, `any_due`, `due_held`, `waiting_for_credits`, the discovery backlog and lookalike examples), every list and count (`search` unless asked, buckets, statuses, holds, fit bands, the review queue and its counts, LinkedIn messages, open roles).
  3. **Work already under way cannot land.** Archiving bumps `row_version`, so a stage's write fails and its outside effect (a saved draft) is undone. The runner and the catch-all poll also check the column after reading the lead.
  4. **Approval is refused** while archived, so nothing is queued or published for it.
  5. **Safety work still happens:** Sent sync, inbox sync (opt-outs, bounces), forget, suppression and delete treat the lead as any other. History reports (funnel, per day, cost, source record, outcomes) still count it. `by_domain` and `known_domains` still see it, so it is not added again.
- **Consequences:**
  - **Good:** restoring needs no reconstruction; no change to the state machines.
  - **Bad:** a new query that lists, counts or picks leads must remember the column. A draft already in the mailbox stays there. A person acting on an archived lead by id (retry, find people) still can; the engine does nothing with the result until it is restored. A rollback to code from before 0053 ignores the column.
- **Alternatives rejected:** an `archived` status (loses the status to return to, or needs a second column anyway); deleting (cannot be undone).
- **Evidence:** `outbound/db/repositories/companies.py::CompanyRepository.set_archived`, `outbound/runner/runner.py::Runner._process`, `outbound/services/review.py::ReviewService.approve`; tests `tests/db/test_archived_leads.py`, `tests/api/test_web4_leads.py`.
