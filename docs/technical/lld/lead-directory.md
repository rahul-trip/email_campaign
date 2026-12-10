---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-27 (5f6dee4)
applies_to: Phase 6g
---

# The verified lead directory

**Code:** `outbound/domain/directory.py`, `outbound/services/directory.py`, `outbound/stages/email/directory.py`, `outbound/db/repositories/directory.py`, `outbound/db/models.py` (`DirectorySuppressionRow` and the directory tables) · **Layer:** domain → db → stages/services → api · **Tests:** `tests/domain/test_directory.py`, `tests/services/test_directory.py`, `tests/stages/test_directory_finder.py`

> **Customers do not see the directory (ADR 0057).** The lead page's directory routes (`GET .../directory`, `POST .../directory/report`, `PUT .../directory/skip`) answer 404 unless the request is platform staff's (`outbound/api/routers/leads.py::_staff_only`); no web page or chat answer says an address came from it. The directory's own logic is unchanged.

## Purpose

Every customer's waterfall independently pays to find and verify the same address when two customers happen to target the same company's same decision-maker. The directory is a platform-level, cross-workspace cache of verified facts: a fact one customer's run confirmed can save another customer a paid lookup, with the contributing customer never identified to the one who benefits.

## Responsibilities

- Answer as the free first link of the email waterfall ([stage-email](stage-email.md)): a hit saves the cost of the first paid finder; a miss costs nothing and simply falls through to the normal chain.
- Fold what a run observes (a verified address) into the shared directory, and let a customer dispute a fact that's wrong for them.
- Decide what may be served (`servable`), what is worth contributing (`CONTRIBUTABLE`), and how two customers' spellings of the same person match (`person_key`) — all with no I/O, in `outbound/domain/directory.py`.
- Give an admin a per-customer switch (`directory_bypass`, an [entitlement](plans-credits-and-admin.md) feature) to skip the directory entirely and go straight to the vendors.

**Not its job:** the vendor waterfall itself, which the directory sits in front of as just another `find()`-shaped source ([stage-email](stage-email.md)); entitlements and billing, which only grant or deny the *ability* to bypass it ([plans, credits and admin](plans-credits-and-admin.md)).

## Public interface

| Symbol | Kind | What it does |
|---|---|---|
| `directory.py::person_key(first_name, last_name)` | function | Case/whitespace-normalised key two customers' spellings of one person meet on |
| `directory.py::servable(status, verified_at, now)` | function | `True` only if `VERIFIED` and within `RETENTION` (730 days) |
| `directory.py::CONTRIBUTABLE` | constant | Only `VALID`/`CATCH_ALL_RESOLVED` addresses are worth sharing |
| `directory.py::month(when)` | function | The only date ever shown to a customer: the month a fact was verified, never the day — a day would let one customer infer when another's run happened |
| `directory.py::DirectoryHit` | dataclass | `email`, `source`, `verified_month` — nothing about who contributed it |
| `stages/email/directory.py::DirectoryFinder` | stage component | Answers the `find()` shape the waterfall expects; `billed=False` always |
| `services/directory.py::LeadDirectory` | service | A workspace's own view: `badge(company_id)`, `report(company_id, field, reason)`, `skip(company_id, skip)` |
| `services/directory.py::DirectoryService` | service | The platform's side: folding runs' findings into served facts, deciding reports, retention sweeps, figures |

## How it works

### A free first link that still gets re-verified

```mermaid
flowchart LR
    Start["Waterfall starts for a contact"] --> Dir["DirectoryFinder.find()<br/>(free, no vendor call)"]
    Dir -->|hit| Verify["Verifier (paid, as normal)"]
    Dir -->|miss| Chain["First paid finder in the chain"]
    Verify --> Done["Email ready"]
    Chain --> Verify
```

`DirectoryFinder` implements the same `find(person, domain) -> FinderResult` shape as every other finder (`outbound/providers/ports.py::EmailFinder`), so the waterfall ([stage-email](stage-email.md)) treats it identically to Hunter or ZeroBounce — just always first, and `billed=False` so it never touches the meter or the budget guard. A hit still goes through the normal verifier before being used: the directory entry could be months old, and re-verifying it costs far less than a finder lookup would have, so the small re-check is cheap insurance rather than a reason to trust it blindly.

### What gets contributed, and what gets served

A workspace's own run result folds into the directory only when the found address ended at `VALID` or `CATCH_ALL_RESOLVED` (`CONTRIBUTABLE`) — a found-but-unverified or invalid address teaches the directory nothing worth sharing. `servable()` then gates what any workspace can retrieve: `DirectoryStatus.VERIFIED` and not older than `RETENTION` (730 days). A fact that ages out is deleted outright, not just hidden, by the retention sweep (`DirectoryService`) — nothing quietly keeps serving a stale address past its window.

### Disputes: `report()` affects both sides at once

```mermaid
sequenceDiagram
    participant Customer
    participant LeadDirectory
    participant Directory as directory tables (platform)
    participant Emails as this workspace's emails
    Customer->>LeadDirectory: report(company_id, "email", "bounced")
    LeadDirectory->>Directory: holds(address)?
    Directory-->>LeadDirectory: yes
    LeadDirectory->>Directory: report(EMAIL, address, "email", "bounced")
    Note right of Directory: status -> DISPUTED; stops being served<br/>to anyone, until staff decide
    LeadDirectory->>Emails: this workspace's own email row -> INVALID
    Note right of Emails: this workspace stops using it immediately,<br/>independent of the platform's review
```

Reporting one of `REPORT_FIELDS` (`email`, `still_works`, `title`, `linkedin`, `company_name`, `country`) does two things in the same transaction: it moves the shared fact to `DISPUTED` (so it stops being served to *any* customer until a platform admin decides it), and — for the two fields that mean "this address is wrong" — it moves this workspace's own `EmailRow` for that address to `INVALID` immediately, independent of whatever the platform later decides. The customer who reported a bad address never has to wait on a review to stop using it themselves.

### The bypass ability

`directory_bypass` is a `Plan`/`Override` feature flag ([plans, credits and admin](plans-credits-and-admin.md)): a customer with it set may call `skip(company_id, skip=True)`, which sets `companies.skip_directory` and makes the waterfall go straight to the first paid finder for that lead. Without the feature, `skip()` raises `InvalidInput` — this is a deliberate commercial lever, not a technical limitation, since skipping it only costs the customer money and never anyone else anything.

### Privacy by construction, not by filtering

Every value this module can return to a customer — `DirectoryHit`, `DirectoryBadge`, `verified_month` — is built from fields that structurally cannot identify a contributor: `month()` discards the day, and nothing in `DirectoryHit`/`DirectoryBadge` carries a workspace id, a run id or a contributor reference at all. There is no "hide the contributor" filter applied at serving time to redact something that was stored with it — the contributing workspace is simply never written into the shared fact's row in the first place.

### People first from the directory (decision 65)

Research's persona node asks in this order: the people the company's own site names, then the directory (`DirectoryRepository.people_at(domain, now)`: a VERIFIED person, not LEFT, with at least one VERIFIED, unblocked address within `RETENTION`; name, title and LinkedIn only), then the paid people search. When a directory person is a decision-maker for this workspace (`ranking.is_decision_maker`: a target title, founder or C-level for a seller; a hirer or recruiter for a job seeker) and the site named none, the search is skipped and the research event says so ("people from the shared directory; people search not needed"). Directory people are saved as `ContactSource.DATABASE` candidates and get no paid LinkedIn lookup; the email waterfall then serves their address by name at no cost. *Find more people* asks the directory first too. `company.skip_directory` turns all of it off for one company. `DirectoryRepository.company_facts(domain)` gives a known name, country, job board and careers page, used only where research found none.

### Learning from every step, and after (decision 65)

Contributions go through observations folded later (`outbound/stages/contribute.py`: `share_person`, `share_company`); the contributor is never written into a shared fact.

| When | What the directory learns |
|---|---|
| An address is verified (email stage, *Find email again*) | the address, the person's full name, title, LinkedIn and employment (CURRENT when research placed them) |
| Research reads a company (unless its own site ruled it out) | the site's name, country, job board and careers page (`directory_companies.details`); `manual_fields` are not shared |
| A verifier answers for an address at a domain (email stage) | whether the domain accepts every address (`details.catch_all` = `{value, at}`; `catch_all` for any catch-all answer, `false` for a proven or refused mailbox; newest wins). Read only when true and younger than `CATCH_ALL_TTL` (90 days): the waterfall then skips the verifier and the guessed formats and sends the address straight to the resolver (`Target.known_catch_all`); no person or address is part of the fact |
| A LinkedIn profile is found, or the operator corrects a title or LinkedIn | the person's LinkedIn / title (only for a proven primary address) |
| The person replies to our email (inbox, the sender is the address used) | the address re-verified and employment CURRENT |
| Research or *Find more people* saves people, or a LinkedIn lookup finds a profile | every person placed at the company (not set aside) with a LinkedIn profile: name, title, profile, employment, with no proven address needed (`share_profiles`, a `person` observation; ADR 0056) |
| Research reads a company, or a discovery source names one (fit or not) | `COMPANY_FACTS`: description, sector, products, tech, tags, founded, size, stage, legal entity type, source pages (never hooks, fit or answers) |
| Any paid call (not model calls, the code host or the employer-group lookup) | the vendor's whole answer in `directory_answers`, with no workspace and no request, and the hash of every address and profile it names (`archive`) |
| Staff ask for a sync (console card *Sync to the directory* on the Directory page or a customer's Overview; `outbound directory sync [--workspace ID] [--full]`) | everything the workspaces (or one) hold, changed since each one's last sync, or all with *full*: `DirectoryRepository.sync` shares proven addresses, LinkedIn profiles, each company's name, country, board, research facts and email pattern, every discovered company, and the ledger's stored vendor answers (archived with `mapped: true`, not `PRIVATE_OPERATIONS`). `DirectoryService.request_sync` queues it in the `directory_sync` settings row (with an audit entry); the worker's directory pass (`run`) runs it one workspace per transaction through the platform role, records each workspace's `through` time and the last result, then folds |
| A lead is deleted, a customer purged, or staff empty a workspace's leads | every proven address and every profile it still held (`DirectoryRepository.backfill(None, company_id=...)`; emptying runs the whole `DirectoryRepository.sync(None)` first, in the same transaction); not on forget, opt-out or removing a person matched by mistake |
| A hard bounce | the held address flagged (`email`), so it is not served until staff decide |
| An opt-out or a forget | the address and the LinkedIn profile hashed (`remove_person(email, linkedin_url)`); the next pass deletes the whole person (every address and the profile, whose hash is blocked too) and every vendor answer naming either |

Folding takes title, LinkedIn and employment from the newest observation (an older one, such as a share before a delete, never overwrites them); "unknown" never overwrites, and LEFT stands until a newer CURRENT. People with no verified address are kept when a LinkedIn profile names them (owner decision, 2026-12-10); `people_at` serves them after the people with a proven address.

## Invariants

- A served address is always `VERIFIED` and within `RETENTION`; nothing serves `DISPUTED` or `INVALID` facts, or anything older than the window.
- A `DirectoryHit`/`DirectoryBadge` never carries a contributor's workspace id, run id, or any other attribution.
- Disputing an address updates the shared fact *and* this workspace's own email row in the same transaction — a customer is never left using an address they just reported as wrong.
- `skip()` succeeds only for a workspace whose entitlements include `directory_bypass`.

## Errors and failure behaviour

| Situation | Behaviour |
|---|---|
| `report()` on a field not in `REPORT_FIELDS` | `InvalidInput` naming the valid choices |
| `report()` on an address the directory holds nothing about | `InvalidInput` — there is nothing to dispute |
| `skip(True)` without `directory_bypass` | `InvalidInput`: "your plan does not include skipping the directory" |
| `DirectoryFinder.find()` with no match | A normal `miss` `FinderResult`, not an error — the waterfall proceeds exactly as if the directory did not exist |

## Transactions and concurrency

`LeadDirectory.report()` holds one short transaction across both writes (the shared fact and the workspace's own email row), consistent with the "no transaction across a network call" rule — both are local database writes, no vendor or LLM call happens inside it. `DirectoryService`'s fold-in-from-runs and retention sweep run as periodic worker jobs ([runner-and-worker](runner-and-worker.md)), reading across workspaces through `PlatformUnitOfWork` ([tenancy and isolation](tenancy-and-isolation.md)).

## Configuration

No dedicated settings; priced implicitly via `finder_price()` (`services/directory.py`), which reports what the *first* configured finder in `FINDER_CHAIN` would have cost, as the figure for "savings from directory hits" shown to platform staff.

## Observability

`directory_reported` log event (`company_id`, `field`); the `DirectoryService` figures (`DirectoryFigures`) feed a platform-only dashboard of hit rate and estimated savings — never broken down in a way that would reveal which workspace contributed or benefited from a specific fact.

## Security and privacy

This is the one place in the system where data deliberately crosses workspace boundaries by design, which makes it the sharpest privacy edge in the product — see the [threat model](../security/threat-model.md#lead-directory) and [privacy and data processing](../security/privacy-data-processing.md#lead-directory) for the full data-sharing rationale, the legal basis (the shared fact is a verified business email, not personal correspondence), and why attribution is structurally absent rather than merely access-controlled.

## Tests

| File | Proves |
|---|---|
| `tests/domain/test_directory.py` | `person_key` normalisation, `servable` status/retention boundary, `CONTRIBUTABLE` set |
| `tests/services/test_directory.py` | `report()`'s two-sided write; `skip()` entitlement gating; retention sweep deletes expired facts outright |
| `tests/stages/test_directory_finder.py` | `DirectoryFinder` returns an unbilled hit/miss shaped like any other finder; the waterfall still re-verifies a hit |

## Known limitations

- A disputed fact sits in `DISPUTED` until a platform admin reviews it; there is no SLA on that review yet, so a wrong address can stay un-served (not wrongly re-served, but unavailable to anyone) for an unbounded time.
- The directory's "savings" figure is an estimate (`finder_price()` of the first chain finder), not a measured counterfactual — it does not account for a hit that would have fallen through to a *later*, cheaper finder anyway.

## Planned

A review queue UI for disputed facts, and per-field (not just per-address) dispute granularity, are tracked in the [tech-debt register](../tech-debt-and-risks.md).

## How to refresh this page

```bash
cat outbound/domain/directory.py
sed -n '1,120p' outbound/services/directory.py
cat outbound/stages/email/directory.py
uv run pytest tests/domain/test_directory.py tests/services/test_directory.py tests/stages/test_directory_finder.py -q
```
