---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-08 (075f5123)
applies_to: Phase 6l
---

# GLEIF

| | |
|---|---|
| **Role** | Other companies of a job seeker's current employer's legal group, proposed as **Don't contact** |
| **Port** | `outbound/providers/ports.py::GroupRegistry` |
| **Adapter** | `outbound/providers/adapters/gleif.py::GleifGroups` |
| **Registry** | `outbound/providers/registry.py::build_group_registry`; wired for real web requests only (`outbound/api/app.py::create_app_from_container`) |
| **Settings** | None: no key. Data is CC0 1.0 |
| **Price** | `gleif:group` 0 |
| **Cache** | 30 days (`outbound/metering/metered.py::MeteredGroups`); the ledger row does not name the employer |
| **Limits** | 8 s, one attempt |
| **Status** | Tried with one name only |

## Rules

- Corporate track, current employers only, at most two (`outbound/services/setup_draft.py::_add_registered`).
- A group is given only when exactly one active, non-fund company's legal name matches (case, punctuation and legal suffixes aside), among at most 200 matches.
- The ultimate parent and ultimate children, at most 20 per employer.
- Proposals are unticked and have no website: GLEIF holds none.
- A failure adds nothing and setup goes on.

## Data sent out

Only the employer's name (commas and asterisks removed), then identifiers GLEIF itself returned. Docs: <https://api.gleif.org/docs>.
