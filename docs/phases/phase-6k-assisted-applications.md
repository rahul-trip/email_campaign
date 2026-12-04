# Phase 6k: assisted job applications (planned, not started)

**Status:** a plan for later, written 2026-12-04. Nothing is built. Pick it up from here.

**Goal:** a premium feature for job-seeker workspaces. The engine fills in a job's application form for the candidate, and every application ends in a known, correct state.

**Evidence:** [research of 2026-12-04](research/6k-applications-research-2026-12-04.md). It covers each system's forms, bot checks and terms, existing products, the technical options, consent and the live sample. Read its section 5 first.

## Decisions already made

| Decision | Choice | By, when |
|---|---|---|
| Who presses Submit | **The candidate approves the exact answers before anything is sent.** Steps only a person can do (a bot check, an emailed code, a sign-in) are handed to them | Owner, 2026-12-04 |
| What "works every time" means | Every application ends **sent and confirmed**, or **handed back with exactly what is left to do**. Never a silent failure, never a wrong answer sent | Owner, 2026-12-04 |
| Tier | Premium (plans and payment are [6e](phase-6e-billing.md); until then, a staff switch per workspace) | Owner, 2026-12-04 |

## Decision still open

**Where the filling runs.** The research recommends the hybrid below: answers are prepared on our server, the candidate approves them, and a browser extension fills and sends in the candidate's own browser. Confirm this before building. Phase 1 also needs a Chrome Web Store listing under the owner's account.

## Why not a robot on our server

- **No outside submission API.** Greenhouse, Lever, Ashby, Workable, SmartRecruiters and Keka all accept applications through an API, but each needs the employer's own key.
- **Applications sent from a data centre look like fraud.** Greenhouse's fraud detection lists "the IP address being linked to a data center" as a high-risk signal. An application sent from our VM can be accepted and still be shown to the recruiter as likely fraud.
- **Server browsers get blocked.** SmartRecruiters returned 403 through DataDome in 11 of 11 tries, Workday showed a Cloudflare challenge in 14 of 14, and Workable throttles.
- **Captcha tokens expire in about two minutes,** so a person has to be present at the moment of Submit.
- **Getting round these is evasion.** Proxies, captcha solvers and fingerprint spoofing are out, in every phase.

## Design (recommended)

1. **Read the form definition** on our server, with no browser:
   - Greenhouse: public JSON (`?questions=true`).
   - Ashby: the read query the apply page itself uses.
   - Workable: `GET /api/v1/jobs/{shortcode}/form`.
   - Lever and Keka: the static apply page HTML.
2. **Prepare every answer.**
   - A model may match a question to a confirmed profile fact, choose a select option, or draft free text.
   - Anything that can't be grounded is marked **Needs you**.
   - The following come only from facts the candidate confirmed and are never invented: right to work, sponsorship, salary, notice, experience, location and relocation, and every equal-opportunity answer.
3. **Review page.** It shows every question and answer exactly as they will be sent. The candidate edits, answers the Needs you items and approves; new answers are kept for the next application. Declarations a tool can't truthfully make are always ticked by the candidate. Examples: "I personally completed this application", AI-use attestations, "everything here is true".
4. **The extension fills** from the approved answers only. It then **reads every field back and compares it with what was approved; any difference blocks the send.**
5. **Submit** in the candidate's browser, or point the candidate to the Submit button, as their setting says. If a bot check, an emailed code or a sign-in appears, stop, say exactly what's needed, and resume afterwards.
6. **Verify and record.**
   - It counts as sent only on the system's own confirmation (a confirmation view or URL with no validation errors). The employer's confirmation email, matched in the connected mailbox, confirms it later.
   - With no confirmation, the application is handed back as "could not confirm". It is **never re-submitted on its own**, because duplicates are a fraud signal.
   - Keep an unchangeable record:
     - the form definition as read;
     - the approved answers;
     - the values read back before Submit;
     - the résumé's hash;
     - who approved it and when;
     - the confirmation evidence.

Each system gets its own fixed filler, mapping each field's id to the form element. A model browser agent is only for the long tail (custom career sites, Workday), in fill-only mode, and never presses Submit.

**States of one application:** prepared → needs you → approved → filling → **submitted and confirmed**, or **handed back** with a named reason and what is left. There is no "unknown" end state.

## By system (live sample of 2026-12-04; the shares are estimates to measure, not promises)

| System | Form readable before a browser | Bot check seen | Always goes to the candidate | Sent without touching the form (estimate) |
|---|---|---|---|---|
| Greenhouse | Yes, public JSON (13 of 13) | Invisible reCAPTCHA Enterprise | Approval; declarations (5 of 13 forms); equal-opportunity choices the first time | 85–95% |
| Ashby | Yes (12 of 12) | Invisible reCAPTCHA | Approval; essays (9 of 12 forms); "personally completed" certifications | 80–90% |
| Workable | Yes, public form API | Cloudflare Turnstile; marks some applications "AI-assisted" | Approval; truth confirmation | 85–95% |
| Lever | From the page HTML | hCaptcha (12 of 12) | Approval; the hCaptcha puzzle when shown | 70–90% |
| Keka (India) | From the page HTML | Its own typed image check on **every** form | Approval; the image check | 0% untouched; about 95% with one typed check |
| SmartRecruiters | No, read live | DataDome | Approval; challenges; consents | 60–80% |
| Workday | No (only after sign-in) | Cloudflare; an account per employer | Sign-in and email check per employer | Filling only; the candidate submits |
| LinkedIn Easy Apply | — | — | — | **Never:** LinkedIn's terms ban automation, and accounts get restricted |

Forms ask 5 to 22 questions. Right to work comes up in 12 of 13 Greenhouse forms and 6 of 12 Ashby forms. Keka always asks for current and expected salary, notice and experience.

## Steps

The gate for each step is **200 real applications per system, with zero wrong answers sent and zero unknown outcomes.**

| Step | Delivers | Measure |
|---|---|---|
| A0 | **Prepare only:** the review page with every answer prepared for Greenhouse, Ashby, Workable and Lever; the candidate applies by hand with copy buttons. No extension, nothing for the terms to object to | Questions answered from the profile with no edit; edits and Needs you per application; differences between the definition and the live form |
| A1 | **Extension fills** Greenhouse and Ashby; the candidate presses Submit | Read-back mismatches (none sent wrong); handover reasons; confirmations seen; time per application |
| A2 | **Sent after approval** when the read-back is clean; add Workable and Lever; match confirmation emails in the connected mailbox | Submitted and confirmed rate, handovers by reason, captcha puzzle rate, unknown outcomes (must be 0), duplicates (must be 0) |
| A3 | Keka (the candidate types the check), SmartRecruiters (read live), Workday filling only; custom sites with a model in fill-only mode | As A2, per system |
| A4 (optional) | A browser on our server with a live view, for phone users. Only where A2's data show no penalty, and never with proxies or solvers | Fraud flags and outcomes compared with the extension |

## What the premium promise may say

> We fill in every field for you and show you exactly what will be sent. Nothing goes until you approve it. Every application ends one of two ways: sent and confirmed, or handed back to you with exactly what is left to do. We never guess an answer about your right to work, pay, notice or identity.

**It must not promise:**
- that the candidate never has to act;
- phone support (until A4);
- LinkedIn;
- that the employer won't see the application was tool-assisted;
- that forms never change. Fillers will break, and when they do they must hand over, not fail silently.

Add a daily cap per candidate: mass-applying is a pattern recruiters and the job-board systems now screen out.

## Consent, privacy and terms

This is not legal advice; counsel confirms before launch.

- **Consent:** a recorded mandate once for the feature and once per application (the approval of the exact answers).
- **GDPR:**
  - The legal basis for applications is the contract with the candidate.
  - Equal-opportunity answers (ethnicity, health) are special-category data: store them only with explicit consent, or ask each time.
  - Résumés and answers are encrypted at rest (`SECRETS_KEYS`) and scoped to the workspace.
  - Export and erasure cover them.
  - A DPIA is advised.
- **India's DPDP Act:** specific, informed consent with a notice; withdrawal as easy as giving it; erasure when the purpose ends. Check the commencement dates of the DPDP Rules with counsel.
- **Never:**
  - automate LinkedIn;
  - drive My Greenhouse or Workday candidate accounts from our servers;
  - store anyone's job-board passwords;
  - use captcha solvers or proxy rotation.

## Built on what exists

- Confirmed candidate profile: `services/candidate.py`, `domain/candidate.py`.
- Open roles and boards: `domain/job_boards.py`, `services/open_roles.py`.
- Connected mailboxes, for matching confirmation emails: `stages/mailboxes.py`.
- Encryption: `db/crypto.py`.
- Approval patterns: `services/review.py`.
- Per-workspace switches: `platform_settings`, `workspaces`.

## Not verified yet (do first in A0 and A1)

- What appears only on Submit: Greenhouse's emailed code, captcha puzzles, and confirmation-page markers.
- How often a real browser, rather than a plain HTTP client, gets a visible challenge.
- Keka beyond one company, and the content of Workday forms.
- The completion shares above (estimates).
- Remote-browser prices (taken from third-party summaries).
