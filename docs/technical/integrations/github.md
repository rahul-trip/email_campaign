---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-03 (phase-6/job-seekers)
applies_to: Phase 6j
---

# GitHub public profiles

| | |
|---|---|
| **Role** | Public facts of a job seeker's own accounts: since when, public repositories, languages, recent activity |
| **Port** | `outbound/providers/ports.py::CodeHost` |
| **Adapter** | `outbound/providers/adapters/github.py::GitHub` |
| **Settings** | `GITHUB_TOKEN` (optional): 5,000 requests an hour instead of 60 |
| **Price** | 0 |
| **Status** | Checked live on 2026-12-03 |

Only accounts the person typed are read, up to five. Counts are never added up across accounts, except "N public repositories across 2 accounts" on the page. Nothing says the account is verified: ownership is not proven.

**When it fails:** the source shows the reason (no such user, or GitHub busy) and can be tried again; the other sources are not affected.
