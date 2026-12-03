---
type: how-to
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-03 (phase-6/job-seekers)
applies_to: Phase 6j
---

# Invite an engineer (job-seeker customer)

1. **Create and invite.** Admin console → Customers → *Invite a customer*: kind *Job seeker*, their name and email address. The invitation is sent at once, and the kind cannot be changed later.
2. **Credits.** Open the customer and grant AI credits: a lead costs up to 10, and profile drafts, searches and rewrites use the plan too. 200 is enough to try about 15 companies.
3. **They set up.** They set a password, add at least two of résumé, website, LinkedIn and GitHub, check the profile, say what they want, and start the first search.
4. **Mailbox.** They connect their own (Google, Microsoft 365, or an app password). Google allows 100 users until the app is verified.
5. **Check.** Customer → Getting started shows how far they are. Country rules are off unless you switch them on.

**If something is wrong**

| You see | Do |
|---|---|
| Notes have no page | `APP_BASE_URL` must be an https address; or nothing in the profile was strong enough: ask for GitHub, a website or achievements |
| A page must come down now | The person: company → *Take it down*. Staff: suspend the workspace; every page then answers `404` |
| GitHub accounts fail to read | GitHub's hourly limit: wait, or set `GITHUB_TOKEN` |
| No open roles shown | The company has no Ashby, Greenhouse or Lever link we found; this is normal |
