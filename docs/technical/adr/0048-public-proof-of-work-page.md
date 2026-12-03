# 0048 · A public proof-of-work page for each note, published only by a person

- **Status:** accepted, 2026-12-03 (phase [6j](../../phases/phase-6j-job-seekers.md))
- **Context:** a plain "AI writes to founders" note is easy to ignore. A note that links one short page grounded in the engineer's real work says more without making the email longer. It is also the first page this product shows to anyone without a sign-in, in a person's own name.
- **Decision:**
  1. **One page per company** (`proof_pages`, migration 0046), at `/p/{workspace_slug}/{token}` with a 24-byte random token. States `draft`, `published`, `withdrawn`; a withdrawn page that is written again gets a new token, so an old address stays dead.
  2. **A model writes only two parts:** one observation about what the company builds, and one to three things the person has done. A second call checks them against the profile, the sources and the research. **Code builds the facts and every link.** No page is made when nothing real supports one, and the note then has no link.
  3. **Only a person publishes.** Approving the note publishes the page in the same transaction. Automatic approval (`auto_approve_cold`) never applies to a job seeker, whatever the setting says.
  4. **It comes down on its own** when the note is rejected, or cancelled after approval, when the recipient opts out or is erased, when the company is suppressed, and with the lead or the workspace. The person can take it down at any time.
  5. **The route gives nothing away:** every address that is not a published page of an active job-seeker workspace gets the same 404. No script, image, cookie or form; a strict content security policy; `noindex`; no referrer. Views are one counter; no visitor detail is stored, and the token is kept out of the logs.
  6. **Nothing says "verified"** until a person can prove a GitHub account is theirs.
  7. **The page is rich, and each part is checked on its own** (same day): figures, what was noticed with where it was read, what the company builds beside each piece of work, how it was built, shared technology, a public record, matching open roles. Code builds what it can; a part the model wrote is kept only when one sentence of its source holds its number and its words, and a part that fails is dropped alone. When sources disagree on a number, the confirmed profile wins. Other documents are never used for the page.
  8. **The person may edit, add, remove and reorder** for that company, at any time; a live page changes at once. Their words are kept over a rewrite, and the engine's version can be brought back. Their own links are https to a public host; a statement the profile does not give is a warning, not a refusal, because the person knows it.
- **Consequences:**
  - **Good:** the note stays short and its one link is worth opening; the person controls what is public.
  - **Bad:** mail scanners open links, so views overstate interest. The screen says so.
  - **Bad:** two to four more model calls for each note.
  - **Bad:** pages need an https `APP_BASE_URL`; without one, notes have no link. Changing a workspace's slug would break its addresses; only `scripts/migrate_first_tenant.py` does that today.
- **Alternatives rejected:** a page in the web app's bundle (a heavier page, no server-made `noindex` header, link previews would not work); an attached PDF (worse for delivery, cannot be taken down); letting the model choose links (it could invent one).
- **Evidence:** `outbound/domain/proof_page.py`, `outbound/db/repositories/proof_pages.py::ProofPageRepository`, `outbound/services/public_pages.py::PublicProofPages`, `outbound/api/proof_html.py`, `outbound/services/review.py::ReviewService._publish_page`.
