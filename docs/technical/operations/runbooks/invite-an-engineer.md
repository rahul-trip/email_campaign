---
type: how-to
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-03 (phase-6/job-seekers)
applies_to: Phase 6j
---

# Invite an engineer (job-seeker customer)

1. **Create and invite.** Admin console → Customers → *Invite a customer*: kind *Job seeker*, their name and email address. The invitation is sent at once, and the kind cannot be changed later.
2. **Credits and access.** A company costs 4 AI credits when researched and 6 more when it gets a note or a LinkedIn message; profile drafts and rewrites cost none. The free plan's 100 credits reach about 10 companies; grant more for a real trial. Free access ends after 30 days: set a later access date now.
3. **They set up.** They set a password, add at least two of résumé, website, LinkedIn and GitHub, check the profile, say what they want, and start the first search.
4. **Mailbox.** They connect their own (Google, Microsoft 365, or an app password). Google allows 100 users until the app is verified.
5. **Check.** Customer → Getting started shows how far they are. Country rules are off unless you switch them on.

**If something is wrong**

| You see | Do |
|---|---|
| Notes have no page | `APP_BASE_URL` must be an https address; or nothing in the profile was strong enough: ask for GitHub, a website or achievements |
| A page must come down now | The person: company → *Take it down*. Staff: customer → More → *Take down a public page*, with its link (in the audit log). They can publish a new one; to stop that, suspend the customer: every page then answers `404`, and **comes back when the customer is made active again** |
| GitHub accounts fail to read | Without `GITHUB_TOKEN` about 30 accounts an hour can be read across everyone: set it in Doppler (production) and restart |
| No open roles shown | The company has no Ashby, Greenhouse or Lever link we found; this is normal |
