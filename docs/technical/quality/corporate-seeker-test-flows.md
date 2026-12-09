# Corporate job seeker: test flows

Manual checks for phase 6l. Use invented people and companies only.

## Setup (fake vendors, no keys)

1. `cd web4 && npm run build`
2. From the repo root: `uv run python -m scripts.e2e_server` and open `http://127.0.0.1:8765`.
3. Sign in as `operator@e2e.example` / `E2e-password-1234567!`, then make a new **job search** workspace.
4. Upload a one-page PDF résumé. The fake model reads these lines: `Name:`, `Headline:`, `Location:`, `Years:`, `Skills:`, `Roles:`, `Achievement:`, `Employer: Examplecorp`, `Former: Sampleworks`, `Private: Project Falcon = a pay review programme`.

A website starting `catchall-` gives a catch-all address. The invented team page names engineers only, so add an HR person to a company by hand (Find more people) and press Try again.

`web4/e2e/corporate-seeker.spec.ts` automates the main path.

## Flows

| # | Do this | Expect |
|---|---|---|
| 1 | Setup step 1: upload the résumé | Examplecorp ticked and Sampleworks unticked under **Don't contact**; Project Falcon under **Keep private** |
| 2 | Continue with Examplecorp's website empty | You stay on step 1 and are told to add the website |
| 3 | Add the website; add a company and a private word by hand | Both appear in their lists |
| 4 | Step 2 | HR roles and people, Delhi NCR and Indian cities, **Working hours overlap**, no company stage |
| 5 | Step 3: confirm | The note preview does not say "what your team is building"; the search is saved |
| 6 | Settings → Your profile: change both lists, save, reload | Changes are still there |
| 7 | Open the job search gate on a new workspace with a corporate résumé | Corporate choices, no startup examples, no company stage |
| 8 | Add a ticked employer's website as a target or run a search | That company is not written to |
| 9 | Add a `catchall-` company with an HR person and a LinkedIn address | Lead is under **LinkedIn ready**, not failed; no address is looked up by itself |
| 10 | Press **Find address again** | The request is accepted; note what the screen shows when it finishes |
| 11 | Edit an email under **To approve** to include a private word | A warning shows; **Approve** still works |
| 12 | Edit a LinkedIn message to include a private word | A warning shows; saving and sending are not blocked |
| 13 | Preview and open a proof page | Headings read **At <company>** and **What I have done** |
| 14 | Put a private word on a proof page and publish | Publishing is refused and names the word |
| 15 | Download the profile, and read it through the MCP server | Neither list is included |

## Must not have changed

| # | Do this | Expect |
|---|---|---|
| 16 | Set up a job search with a software engineer's résumé | Engineering roles and people, **Timezone overlap**, company stage, the old proof page headings, no privacy lists |
| 17 | Walk a seller workspace: setup, campaign, review | Nothing new on any screen |

## Live check after a deploy (real keys, no mailbox)

Follow [live testing](live-testing.md) with the first user's résumé, handled outside the repo.

- At least 15 relevant leads across HR and Total Rewards, HR operations, process excellence and learning and development, in Delhi NCR or remote India.
- The current employer's group is proposed as do-not-contact, and no lead comes from it.
- No private word in any search, note or page.
- Contacts are HR or Total Rewards leaders.
- At least 8 of 10 notes are good enough to send.

Not yet checked anywhere: real model drafts, real résumé reading, dark mode, and setup steps 4 and 5 by eye.
