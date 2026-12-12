---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-21 (6deda34)
applies_to: Phase 3b
---

# Stage: Research

**Code:** `outbound/stages/research/` (`stage.py`, `graph.py`, `facts.py`), `outbound/prompts/research.py`, `outbound/prompts/fence.py` · **Layer:** stages · **Tests:** `tests/stages/test_research_graph.py`, `tests/db/test_research_stage.py`

## Purpose

Research turns a bare domain into what the rest of the pipeline needs:

- the company's own name, a summary, products, news and hooks;
- its country and UK legal entity;
- answers to the campaign's questions;
- the people who might be written to;
- a fit score.

It is a small LangGraph, so that only the workers a lead needs run, and so the routing rules can be tested ([ADR 0004](../adr/0004-langgraph-only-in-research-and-copy.md)).

## Responsibilities

- Read up to five of the company's pages (one extract call), plus up to three more that the site's own links name as leadership, team, management, board, founders, people or about pages (a second extract call, only when there are such links). If the site cannot be read, fall back to search snippets.
- Ask the model for the company's own name and site facts.
- Infer the country, and for GB the incorporation, **in code**, with Companies House as a second source.
- Answer the campaign's research questions and collect hiring and tech signals.
- Find people: from team pages with the model; and, when none of them is a decision-maker, a public LinkedIn-title search (two searches of two job titles, ten results each), confirming each by employer.
- Score fit against the ideal customer.
- Return engine-written fields and new contacts for the runner to write.

**Not its job:**

- deciding whether the lead qualifies ([gate](stage-gate-and-contacts.md));
- finding addresses ([email](stage-email.md));
- deciding where a found name or country may overwrite an operator value ([persistence](persistence.md#operator-input-wins)).

## Public interface

| Symbol | Kind | What it does |
|---|---|---|
| `outbound/stages/research/stage.py::ResearchStage` | `Stage` | `name="research"`, input `new`, `guard_policy=False`, `spends=True` |
| `outbound/stages/research/graph.py::build_research_graph` | function | Compiles the graph over `ResearchDeps(search, llm, registry)` |
| `outbound/stages/research/graph.py::run_research` | function | Invokes the graph and folds its state into a `ResearchOutput` |
| `outbound/stages/research/graph.py::plan_workers` | function | Which workers run, deterministically |
| `outbound/stages/research/graph.py::after_site` | function | The supervisor: the planned workers, or only `fit` for a discovered lead the site rules out |
| `outbound/domain/qualification.py::qualify` | function | The fit score and reason from per-criterion answers (pure) |
| `outbound/stages/research/graph.py::search_people` | function | The LinkedIn-title search with employer confirmation |
| `outbound/stages/research/facts.py::infer_country`, `find_incorporation_markers`, `best_registry_match`, `classify_legal_entity` | functions | Code-only compliance facts |

## How it works

```mermaid
flowchart LR
    START --> pages
    pages --> site
    site --> sup{"supervisor<br/>(after_site)"}
    sup -->|"discovered and the site meets a disqualifier"| fit
    sup -->|"country unknown or GB"| legal
    sup -->|"campaign has questions"| signals
    sup -->|"no operator-added contact"| persona
    sup -->|"none of the above"| fit
    legal --> fit
    signals --> fit
    persona --> fit
    fit -->|"fit at least DEEP_READ_MIN_FIT (75)"| deep
    fit -->|"under 75"| END
    deep --> END
```

The workers chosen after `site` run in parallel, and each feeds `fit`. There is no checkpointer: the graph is a function of its input and the (metered) providers.

| Node | Does | Paid calls |
|---|---|---|
| `pages` | `extract` (with links) of `https://<domain>` plus `/about`, `/team`, `/news`, `/contact` (one Tavily extract for five URLs); then `team_links` picks up to three of the site's own links that say leadership, management, team, board, founders, people or about, read by a second extract. If nothing comes back, one `search` for `"<name> <domain>"`, and the state is marked `thin` | 1–2 extracts, or 1 extract + 1 search |
| `site` | Model reads the pages (up to 6,000 characters each, 18,000 in total) and returns `SiteFacts`: the company's own name, summary, products, news, hooks, and **the people on the team pages** (`people`). When the site was read (not `thin`), the operator added no contact and the team-like pages hold more than 100 characters, those pages go in their own *Team pages* block, with their own length cap, and are left out of *Pages*, so nothing is sent twice and no team page is cut short by the other pages | 1 model call |
| `deep` (only when fit is at least `DEEP_READ_MIN_FIT`, 75; `>=`, not the "hot" test of above 75) | `domain/site_pages.py::pick_pages` ranks the links `pages` already holds (`page_anchors`; same registrable domain, not read, no files, sign-in, legal or deep article paths) by `SELLER_LEAD_WORDS` (customers, case studies, clients, pricing, solutions, product, news, press) or, for a job seeker, `SEEKER_LEAD_WORDS` (careers, engineering, team, tech, blog, product), at most `DEEP_PAGES` (5). One more `extract` (no links asked, so no new vendor call or port method: the metered `extract` with its own cache entry) and one `DEEP_SYSTEM_PROMPT` / `DEEP_SEEKER_SYSTEM_PROMPT` model call on the research (extract) model return up to six `{fact, url}` facts; a fact whose URL is not one of the pages read is dropped. The facts are appended to `research.hooks` and listed in `research.deep_read` (`pages`, `facts`); the pages join `research.pages`. Then `recheck` asks the `qualify` call once more (same prompts, no new text) over every page read, the deep pages first, and `domain/qualification.py::merge_rechecked` lets a criterion change only on a met or not-met answer with evidence whose source is a page read; an unknown or unsupported answer keeps the first; `qualify` rescores in code, and the result replaces `fit_facts` and `qualification`, with `qualification.recheck` (`pages`, `score_before`, `changed`). Once per run: nothing leads back to `deep` ([ADR 0064](../adr/0064-hot-leads-are-fact-checked-and-rescored-once.md)). No links, an unreadable page or no facts leave the research as it was. A rerun repeats the same links, so the extract and the model call are cache hits and cost nothing | 1 Tavily credit, 2 LLM calls; none under 75 |
| `legal` (code) | Country: the operator's country if given; else `infer_country`. A strong signal (a stated registration in England, Scotland, Wales or Northern Ireland, or a country-code domain) sets it; a weak signal (phone prefix, UK postcode) is only a **suggestion** shown to the operator. For GB, including a suggested GB: `find_incorporation_markers` near the company's own name, plus `best_registry_match` from Companies House, then `classify_legal_entity`. The result is corporate subscriber only on positive evidence, else unknown | 0–1 registry lookup (free) |
| `signals` | Not a node of its own since 2026-11-17: when the campaign has questions, the `news` node also makes the search `"<name> <domain> careers hiring technology"`, and its one model call (`NEWS_SIGNALS_SYSTEM_PROMPT`) returns the news picks together with the answers and the hiring and tech signals (`NewsSignalFacts`) | 1 search, no call of its own |
| `persona` | Takes the people the `site` call read from the team pages (at least a first and last name); no model call of its own. `search_people` runs as well when none of those people is a decision-maker (or there are none) and the campaign has job titles that are jobs (`ranking.is_role`) | 0–2 searches for people; profile links for those without one, five names per search (`find_linkedin_many`: a profile is kept only when it names the same person, a one-letter spelling difference allowed by `similar_name`, and names this company by `names_the_company`: its employer is the company or its headline or snippet mentions it); 0–1 model call to settle unsure people (`judge_people`). Before that call, free rules in `outbound/domain/placement.py` (2026-12-02, R-58): a company page found as a person ("Matrix Security" for Matrix Security Group, `is_company_entry`) is skipped; a job title that is only the company's name ("Zep AI", "Hue") is dropped (`clean_title`), so it never makes someone look like the one to write to; when three or more different longer names share the company's word ("Maritime Transportation", "Atlas Maritime"... for a company called Maritime, `employer_named`, `common_word_employers`), each is another company and its people are placed elsewhere without asking the model (one "Volue Power Grid" is still left for the model). A lead keeps at most `MAX_NOT_HERE` (5) of the people placed elsewhere (`_fewer_elsewhere`), so lookalikes do not crowd its page. Also (2026-12-02, the right people): a namesake whose text repeats the company's word only as part of a name or a family ("Joe Rindler, Rindler family") is placed elsewhere unless the text says "at/for/of <company>" or "<company> founder…" (`place_by_rules`, `_works_at`); a two-part result title ("Jane Doe - Rindler") that gives no role takes the searched role only when the snippet itself says it for them at this company (`role_from_snippet`); a LinkedIn address is kept only when its slug shares a name word with the person and names no occupation their job title does not ("…journalist" for a co-founder, `profile_matches`), for site people, search people and `find_linkedin_many` alike (the person stays, without a link). A person found again that an earlier search could not place, and that is now placed as working here, becomes a candidate (`stage.py::_upgrade`, also `LeadService.check_people`), through the state machine and never for people the operator gave or set aside; a missing job title is filled. |
| `fit` | **With a brief that has criteria:** the model answers each numbered criterion (`M1`… must-haves, `S1`… buying signals, `D1`… disqualifiers) with `met`/`not_met`/`unknown`, evidence and source, plus `why_now` and `risks` (`QUALIFY_SYSTEM_PROMPT`, given the findings, the notes including where discovery found the company, the answers and the pages). `outbound/domain/qualification.py::qualify` scores it in code: a met disqualifier gives 0; must-haves give up to 80 by weight, an unknown counting half (60 with none); a brief with segments also gets a final must-have of weight 3, that the company is itself one of them (`segment_must_have`: buying from, supplying or serving such companies does not count, and "met" needs the company's own pages); each met signal adds 10, up to 20; a must-have that is not met or not known costs its share and no more, and a lead is hot above 75 (`HOT_ABOVE`, [ADR 0046](../adr/0046-open-must-haves-do-not-cap-the-score.md); migration 0043 worked out again the scores that 0043's cap had stopped at 80). The scale is set against the gate's default minimum of 60. When the site already ruled the lead out, no call is made. **Otherwise,** if there is an ideal-customer description, the model scores fit 0–100 with a reason | 0–1 model call |

So a lead costs 1–3 search or extract credits and 1–4 model calls. The model calls are not cached ([metering](metering.md#cache)).

**Ruling out early** (`after_site`): when the campaign has a brief, the site worker is also given its disqualifiers and returns any the pages clearly show as `ruled_out` (`D1` and the words). For a lead the operator did not choose (`OPERATOR_CHOSEN`), one valid id sends the graph straight to `fit`, which scores it 0 without another call: no news, legal, signals or people searches. An id the brief does not have is ignored. A lead the operator chose runs every planned worker, and the site's ruling is kept if the qualifier's reply leaves that disqualifier out.

**Which workers run** (`plan_workers`):

- `site` always;
- `legal` when the country is unknown or GB;
- `signals` when the campaign has research questions;
- `persona` when the operator has not added a contact.

**The name the workers search with** is `site_facts.company_name` when the site gave one, otherwise what was known (`display_name(name, domain)`). A discovered lead arrives without a name ([ADR 0023](../adr/0023-discovery-stores-websites-unconfirmed-people.md)).

### Finding people by search

`search_people` makes one query of the form `site:linkedin.com/in "<company>" ("<title 1>" OR … up to 4)`. Profiles are never fetched. For each hit:

1. Skip anything that is not a `linkedin.com/in/` URL.
2. Read the result title into name, title and employer (`read_profile_title`). Skip one-word names.
3. Decide:
   - **Confirmed:** the employer, or the part of the headline after its last comma, `employer_matches` the company (its whole name or its website's name).
   - **Unconfirmed:** there is no employer, but the title or snippet `mentions_company`.
   - **Dropped:** anyone else, because they work somewhere else.

People are de-duplicated by name, and at most 5 are kept.

### What the stage writes

`ResearchStage.handle` reads the lead's contacts and notes, runs the graph, and returns `StageResult(researched)` with:

| Field | Rule |
|---|---|
| `research` | `summary`, `products`, `news`, `hooks`, `hiring`, `tech`, `pages`, `site_emails` (addresses at the company's own domain found in the pages, at most 10), `thin`, `country_evidence`, `country_suggestion`, `legal_evidence`, `workers` (those that ran), and with a brief `qualification`: `score`, `reason`, `ruled_out`, `criteria` (`id`, `kind`, `criterion`, `weight`, `verdict`, `evidence`, `source`), `why_now`, `risks` |
| `research_answers` | The campaign questions' answers |
| `fit_score`, `fit_reason` | From `fit`, or empty |
| `name` | The site's own name when it differs. An operator-set name is protected by `manual_fields` |
| `country_code` | Only if the lead has none and the evidence was strong |
| `legal_entity_type` | Only when not unknown |
| Contacts (`write`) | `_save_people`: skips a person whose LinkedIn URL is already taken or who is the `same_person` as someone known; adds the rest after the existing ranks as `candidate` (confirmed) or `unconfirmed`, with source `site` or `search` |

**Evidence links (2026-12-11).** Each criterion's `source` is rewritten by `stages/research/graph.py::build_research_graph` (`linked`) with `domain/evidence.py::evidence_source` before `qualification.qualify`: the model's URL is kept only if research read that page (pages, news, triggers, open-role posting URLs; never board pages, discovery sources or the directory) and it is not the company's homepage; otherwise the page whose text holds the quoted words (`find_page`); otherwise empty. When the evidence came from the homepage, `from_site` is stored (`qualification.Assessed.from_site`) and the app says "their website". The careers search hits are kept in state (`careers_hits`) and given to the news/signals and fit prompts as `- title (url): snippet` (a *Search results about the company* block), and the fit prompts' `source` line asks for the exact page or search result the words come from, never the home page unless the words appear only there, empty if unsure (decision 95); those addresses count as read pages. The findings lines still carry no URLs. Hacker News addresses are never linked.

**Source names (decision 97).** The qualify and news/signals prompts forbid naming the site, board, directory or search tool a fact was found on. As a net, `graph.py::run_research` passes the saved research, its `qualification` and the answers through `domain/vendor_words.py::source_words_in` ("the Hacker News post" becomes "the public job post"), and the API does the same on a customer's read (`api/disclosure.py::company_out`; staff see the stored text). Email copy is not changed.

The ideal-customer text is the campaign's `icp_description`, else the sender profile's `narrative`.

### Job seekers (phase 6j)

<<<<<<< HEAD
Careers and jobs pages replace news and contact pages. `confirm_rule_outs` asks one more question before a rule-out counts, because the model has read it the wrong way round; a failed call confirms nothing. `open_roles_of` reads the company's job board ([job boards](../integrations/job-boards.md); a Workday board is searched for the profile's role titles, not paged whole) and the fit judges remote hiring from it. Commercial titles rank below founders and engineering leaders (`domain/ranking.py`). For both kinds, a search-found person whose name holds another found person's name is unconfirmed (`names.py::merges_another_name`).
=======
Careers and jobs pages replace news and contact pages. `confirm_rule_outs` asks one more question before a rule-out counts, because the model has read it the wrong way round; a failed call confirms nothing. `open_roles_of` reads the company's job board ([job boards](../integrations/job-boards.md)) and the fit judges remote hiring from it. `job_roles.py::build_roles` scores every posting before the cap of 50, so matches (strongest first) are never cut for non-matches; a role with no link of its own takes the page that listed it (`listed_on`, or the page a model read it on), and a role search's hit takes the same-title posting link of another hit at the company (R-118). Commercial titles rank below founders and engineering leaders (`domain/ranking.py`). For both kinds, a search-found person whose name holds another found person's name is unconfirmed (`names.py::merges_another_name`).
>>>>>>> 6c8df9d6 (Open roles: matches survive the cap, links fall back to the listing page (R-118))

**Corporate track (6l).** The research prompts come from `outbound/prompts/tracks.py::seeker_for`. `stages/research/stage.py::ResearchStage` scrubs private terms from the ideal-customer text, the questions and the brief.

## Invariants

- Country and legal entity are decided by code with stated evidence, never by the model alone.
- A weak country signal never sets the country.
- People from other sites' pages are never saved: when the site could not be read, only the search path runs.
- One shared word between an employer and the company is never a match.

## Errors and failure behaviour

| Failure | What happens |
|---|---|
| A vendor error after retries, or a model reply that does not fit its schema (`ask_json`) | The exception escapes the graph, and the runner fails the lead at `research`; the engine retries it by itself, after 15 minutes, then 30, 1 hour, 2 and 4 ([runner](runner-and-worker.md#retries)) |
| One of several side-by-side searches fails (`together_tolerant`) | That search is skipped, as it was when the searches were made in turn; the others' hits are used. A `BudgetExceeded` or any non-vendor error is still raised |
| `BudgetExceeded` | Same: the lead fails with the reason |
| The site cannot be read | Not an error: `thin` is set and search snippets stand in |
| No people found | Not an error here. The contacts stage fails the lead if nobody is workable |

## Transactions and concurrency

There is one read (contacts and notes), then the graph with no transaction open. The runner writes the result, checking `row_version`; if the operator edited the lead meanwhile, the result is dropped and the lead runs again later.

Inside one lead, calls that do not depend on each other are made side by side by `outbound/stages/together.py` (`together`, and `together_tolerant`, which hands back a vendor's `ProviderError` in place of that call's result):

- the `news` node's searches: the company's news, its market's news, and the careers search when the campaign has questions;
- `search_people`'s two searches (two titles each);
- `find_linkedin_many`'s profile searches, five names each. The hits are then read in the original order, so which name takes which profile is the same as asking one after another.

At most `MAX_TOGETHER` (4) calls of one lead are in flight, so the worker's lead concurrency (`WORKER_LEAD_CONCURRENCY`, 4) times this stays small ([ADR 0037](../adr/0037-one-worker-process-leads-in-parallel.md)). Each call runs in a copy of the caller's `contextvars` context, so its ledger row and log lines still carry the right run and lead. A lead's research takes about as long as its longest search, not the sum of them.

## Configuration

Via the providers: `TAVILY_API_KEY`, the `LLM_*` settings, and `COMPANIES_HOUSE_API_KEY` (optional; without it UK leads rely on site markers and usually stay "entity unknown"). Via the campaign: `icp_description`, `research_questions`, `target_titles`.

## Observability

The module creates a logger but emits no events of its own. Its calls appear as `provider_call` lines and ledger rows, and the runner logs `stage_done` or `stage_failed`.

## Security and privacy

- **Untrusted input.** Every page, snippet and vendor text is wrapped by `outbound/prompts/fence.py::untrusted_text` and the system prompts carry `UNTRUSTED_RULE`. The fence can be closed early ([R-08](../tech-debt-and-risks.md#r-08--p1--security-web-text-can-close-the-prompt-fence)). The model has no tools, and its outputs are validated against Pydantic models. Human approval of the eventual email is the control that holds.
- **Personal data.** Names, titles and LinkedIn URLs of people at the company. Searches send the company name and job titles to Tavily, and prompts send page text to the model provider ([privacy](../security/privacy-data-processing.md)).

## Tests

| File | Proves |
|---|---|
| `tests/stages/test_research_graph.py` | Worker planning; the site name used by later workers; employer confirmation (one shared word is not enough); unconfirmed people; no people from a thin site; profile-title parsing; the fit and signals workers with a scripted model; ruling a discovered lead out after the site (`after_site`), the site told the disqualifiers, criterion-by-criterion qualification with a brief |
| `tests/domain/test_hot_needs_every_must_have.py`, `tests/db/test_migration_0040.py` | A missing or unknown must-have caps the score at 80, all met stays hot, scores below the cap are unchanged; the data step |
| `tests/domain/test_qualification.py` | The criteria's ids, weighted must-haves, an unknown counting half, the signal cap, a met disqualifier giving 0, garbled answers as unknown, the stored JSON |
| `tests/db/test_research_stage.py` | What the stage writes; the operator's name and country kept; a phone number only suggests a country; no search when the operator gave a contact; a model failure fails the lead; unconfirmed people saved |

## Known limitations

- Pages are found by guessed paths, so `/about-us` or `/people` are missed (Phase 3b D2).
- Many team pages have names without titles (D1).
- One model for every task (D4).
- The prompt fence gap ([R-08](../tech-debt-and-risks.md#r-08--p1--security-web-text-can-close-the-prompt-fence)).

## Planned

- Phase 3b D1–D4 (better pages, titles, discovery filtering, a separate copy model): [phase-3b-hardening.md](../../phases/phase-3b-hardening.md).

## How to refresh this page

```bash
grep -n "DEEP_READ_MIN_FIT\|PAGE_PATHS\|MAX_PEOPLE\|MIN_TEAM_TEXT\|def plan_workers" -A6 outbound/stages/research/graph.py | head -40
grep -n "add_node\|add_edge\|add_conditional_edges" outbound/stages/research/graph.py
grep -n "strong=" outbound/stages/research/facts.py
uv run pytest tests/stages/test_research_graph.py tests/db/test_research_stage.py -q
```
