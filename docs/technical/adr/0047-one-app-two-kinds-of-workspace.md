# 0047 · One app, two kinds of workspace: seller and job seeker

- **Status:** accepted, 2026-12-03 (phase [6j](../../phases/phase-6j-job-seekers.md))
- **Context:** the owner wants a second kind of customer: an engineer looking for a job, who uses the same pipeline (find companies, judge fit, find the right person's address, write a short note, approve, draft in the mailbox). Every workspace was a company selling to companies, and that assumption was written into the prompts, the profile, the setup list, the footer and the screens. The existing product must not change.
- **Decision:**
  1. **One column decides.** `workspaces.kind` is `seller` or `job_seeker` (`WorkspaceKind`, migration 0044), chosen when the workspace is made and never changed. The column keeps its server default, so code from before it still inserts rows during a deploy or after a rollback.
  2. **The same stages, different words.** The kind is a plain value passed from the workspace already in hand. Job-seeker prompts live beside the seller's (`outbound/prompts/seeker.py`, `proof.py`); no seller prompt was edited to make room. Scoring, the email waterfall, review, delivery, suppression and credits are shared.
  3. **The same profile JSON.** A job seeker's profile reuses the sender profile's fields where the meaning fits and adds `years`, `notice_period`, `overlap_hours`, `roles_sought` and `location`, which a seller may not send.
  4. **At least two of four sources** (résumé, website, LinkedIn, GitHub) before the profile can be confirmed (`candidate_sources`, migration 0045). A file is read as hostile and only its text is kept. The person's own LinkedIn profile is never opened.
  5. **Seller prompts are guarded by stored fingerprints** (`tests/stages/test_seller_prompt_golden.py`).
- **Consequences:**
  - **Good:** one deployment, one sign-in, one place to fix a bug; a seller's behaviour is proved unchanged rather than assumed.
  - **Bad:** every customer-facing text now has to ask "for which kind?". A new text written only for sellers reaches job seekers too.
  - **Bad:** the discovery screen keeps one set of reply words, so a possible employer is answered as `buyer` inside the model's reply (never shown to a person).
  - **Accepted risks:** LinkedIn links of people at companies are still found by web search, as for sellers; country rules stay off by default for job seekers too (owner, 2026-12-03).
- **Alternatives rejected:** a separate deployment (every fix shipped twice, the shared directory split); a second pipeline (duplicate code for the same steps); a plugin layer for "verticals" (nothing asks for a third kind).
- **Evidence:** `outbound/domain/enums.py::WorkspaceKind`, `outbound/services/workspaces.py::create_workspace`, `outbound/services/candidate.py::CandidateProfile`, `outbound/prompts/seeker.py`; `tests/db/test_workspace_kind.py`, `tests/api/test_workspace_kind.py`, `tests/db/test_seeker_engine.py`.
