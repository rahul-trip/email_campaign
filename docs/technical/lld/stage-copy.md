---
type: reference
status: draft
owner: "@rahul-trip"
last_verified: 2026-10-21 (6deda34)
applies_to: Phase 3b
---

# Stage: Copy

**Code:** `outbound/stages/copy/` (`stage.py`, `graph.py`), `outbound/prompts/copy.py`, `outbound/domain/copy_lint.py`, `outbound/domain/footer.py` · **Layer:** stages · **Tests:** `tests/stages/test_copy_graph.py`, `tests/db/test_copy_stage.py`, `tests/domain/test_copy_lint.py`

## Purpose

The copy stage writes the first email for the chosen recipient. A model writes five short parts. Code assembles them and adds the legal footer, so length, structure and the footer never depend on the model. A linter and a critic send weak drafts back, at most twice. A draft that still fails goes to the operator **flagged**, rather than being hidden or forced through ([ADR 0004](../adr/0004-langgraph-only-in-research-and-copy.md)).

## Responsibilities

- Refuse to write until the sender profile is reviewed and has a real signature.
- Write to the primary sendable address of the first workable contact, and only if the policy allows that recipient.
- Choose the footer: the country's own, the short default, or none, by the `footer_enabled` setting.
- Run the actor → assemble → critic loop.
- Show the writer the operator's recent edits in the same campaign as examples.
- Save touch 1 as a `generated` message with its parts and lint report.

**Not its job:**

- approval and edits ([services: review](services.md));
- the linter rules themselves ([domain](domain.md#copy-linter));
- sending.

## Public interface

| Symbol | Kind | What it does |
|---|---|---|
| `outbound/stages/copy/stage.py::CopyStage` | `Stage` | `name="copy"`, input `email_ready`, `guard_policy=True`, `spends=True`. The constructor takes the metered LLM and an optional `examples` override |
| `outbound/stages/copy/graph.py::run_copy` | function | `(llm, CopyInput) → CopyOutput(subject, body, snippets, report, attempts)` |
| `outbound/stages/copy/graph.py::build_copy_graph` | function | The LangGraph: `actor`, `assemble`, `critic`, and `route` |
| `outbound/stages/copy/graph.py::assemble_email` | function | Greeting, three paragraphs, signature, then `--` and the footer |
| `outbound/stages/copy/graph.py::Snippets` | model | `hook`, `relevance`, `value`, `ask`, `subject`. The subject is forced onto one line, because a newline would break delivery or inject a header |
| `outbound/stages/copy/graph.py::MAX_REWRITES` | constant | 2 |
| `outbound/stages/copy/graph.py::STYLE_ATTEMPTS` | constant | 2. A job seeker's note only: from the second attempt the critic marks it `settled` (no more rewrites, judged by the model as a last attempt) when the rewrite did not cut the number of failing checks, or when only advisory (style) issues are left. A seller's email keeps `MAX_REWRITES` + `EXTRA_REWRITES` |

## How it works

### Preconditions (before any model call)

| Check | On failure |
|---|---|
| `sender_profile.reviewed_at` is set | `StageFailure`: "review and save your sender profile first…" (Phase 3b A1) |
| `signature_name` and `signature_title` are filled and not placeholders (`[…]`) | `StageFailure`: "the sender profile needs signature_name" |
| A workable contact has a primary address that `is_sendable` | `StageFailure`: "no contact has an address that is safe to send to" |
| `policy_decision_for(stage="copy", provenance, recipient_id)` is ALLOW | `held`, with the decision's reason (for example, the consent belongs to someone else) |
| The footer renders: every sender field its template needs is filled | `StageFailure` naming the missing fields |

**Footer choice:**

- `footer_enabled` off: no footer.
- On (the default): the policy decision's `footer_template` (the country's own, carried even when the rules are off or skipped), rendered by `render_footer` with the address provenance as `{data_source}`. A blank field it needs fails the lead (`MissingProfileField`) only while the rule is in force (`PolicyDecision.skipped` false).
- Otherwise (no country footer, or it has a gap while the rules are off or skipped): `domain/footer.py::default_footer`, the legal name (else the company name), the postal address only if given, and a plain opt-out line. It never fails a lead (decision 49, 2026-12-03).

### The loop

```mermaid
flowchart LR
    START --> actor["actor (model)<br/>Snippets JSON"]
    actor --> assemble["assemble (code)<br/>+ footer"]
    assemble --> critic{"critic"}
    critic -->|"lint flagged"| fb1["feedback = lint reasons"]
    critic -->|"lint passed"| spec{"model: is the hook<br/>specific to this company?"}
    spec -->|yes| done[END: passed]
    spec -->|no| fb2["feedback = the problem"]
    fb1 --> r{"attempt > 2?"}
    fb2 --> r
    r -->|no| actor
    r -->|yes| flagged[END: flagged]
```

- **The actor** sees:
  - the sender profile;
  - the recipient's first name and title;
  - the company name;
  - research, answers and the operator's notes;
  - up to `few_shot_examples` (default 5) recent operator edits in the same campaign, as before and after pairs (`MessageRepository.edited_examples`: final body set, edit distance above 0, newest first);
  - the feedback from the last round.
- **The critic** runs the deterministic `lint` first, measuring the body without the footer, then two source checks in code ([ADR 0042](../adr/0042-emails-open-with-the-companys-own-facts.md)):
  - `source_issues`: `based_on` must be one of the company's own `news_items` (industry background, `triggers`, is never a source), and when there is company news the email must open with it.
  - `opener_issues` (`check_opening`, with `domain/opener.py::borrowed_names`): the opening sentence must not name a company that only the industry background or another lead's corrected email mentions, and the lead's own research does not (rule `borrowed_opener`). It is not flagged when it plainly tells the lead's own news (`tells_own_news`: three or more words shared with one of the lead's texts, and more than with any outside one), so a shared word such as "German" does not count against it. An opening that names no company but retells an industry item (it shares three or more telling words with one, more than with anything of the lead's own, and speaks neither of the lead nor to them) is flagged by the same rule (`domain/opener.py::retells`); a company's own name in the possessive is its own.
  Only a draft that passes is shown to a model, for the two questions code cannot answer: is every fact supported, and does it read like a person wrote it. The critic is given the url the writer opened with and the lead's notes. A reply that does not answer both questions is not a pass. On the last attempt a draft that failed the cheap checks is judged by the model too (`_judge`), so no draft is saved unchecked.
- **What the writer may open with:** news about the company (`news_items`), else a fact from its own site. The research notes label `triggers` "Industry background (about their market, not about them; never open with it)", and the corrected emails from other leads are given as "copy the voice only, no company, news or number from them".
- **Cost:** a good first draft costs one writer call and one check. The worst case is 3 writer calls and 1 check on the last one (the model is not asked about a draft that will be rewritten). A failing lint costs no check call except on the last attempt. Model calls are not cached ([metering](metering.md#cache)).
- **A draft that never passes** is returned with its lint issues (plus a `grounded` or `human` issue if the critic objected). It becomes `copy_ready` flagged, so the reasons show on the Review screen. A flagged draft is never approved automatically (`services/autoapprove.py`), and a person approves it only after reading the flag (`ReviewService.approve`, `acknowledge_flag`), unless they edit it.
- **Emails already waiting** when the rule arrived are checked by `scripts/flag_borrowed_openers.py` (`recheck`, `MessageRepository.add_flag`): it adds the `borrowed_opener` issue and the flag, changes nothing else and spends no credits.

### What the stage writes

`StageResult(copy_ready, reason="written in N attempt(s)[, flagged: …]")`. The write creates one message with:

- `step = 0`, `state = generated`;
- the contact and the exact address;
- `subject`, `generated_body`, `snippets`, `lint_report`.

At most one live message per company, contact and step is enforced by `ux_messages_live_touch`.

### Job seekers (phase 6j)

The same loop with the prompts in `outbound/prompts/seeker.py`: 50 to 125 words, one link, and a last paragraph that says which role is wanted. Code also checks the note: `domain/sender_claims.py::claim_issues` (nothing about where the person lives, their languages or permits unless the profile says so), `job_roles.py::role_issues` (no open role outside the list) and `copy_lint.py` (`role_wanted`). After the note passes, the page node writes the proof-of-work page with `outbound/prompts/proof.py`; a part that fails its check is dropped, and without a real observation and one piece of work there is no page and no link ([ADR 0048](../adr/0048-public-proof-of-work-page.md)).

**Corporate track (6l).** The note, critic, revision, LinkedIn and page prompts come from `outbound/prompts/tracks.py`. `stages/copy/graph.py::_without_private` scrubs the input and the output is scrubbed again, as in `stages/linkedin.py::write_linkedin_many` ([domain](domain.md)). Publishing a page that says a private term is refused (`services/review.py::_refuse_private`).

## Invariants

- No model is called until the profile is reviewed and the footer can be rendered.
- The footer and the signature are added by code, never by the model.
- The email goes to the recipient the policy decision was made for.
- Every draft reaches the operator, flagged if it failed; none is dropped silently.

## Errors and failure behaviour

| Failure | Outcome |
|---|---|
| A precondition fails | `failed` at `copy` with the reason; the operator fixes the profile or the person, then retries |
| Policy refuses the recipient | `held` |
| The model reply does not fit `Snippets` | `ProviderError` from `ask_json`, so the lead fails at `copy` |
| `BudgetExceeded` | The lead fails at `copy` |

## Transactions and concurrency

There is one read: the chosen address, the policy, notes and examples. The model runs with no transaction open, then the runner writes with the lead's `row_version`.

## Configuration

`LLM_*` settings, and the workspace settings `few_shot_examples`, `footer_enabled` and `safe_to_send_only`. The sender profile comes from Settings. See the [configuration reference](../operations/configuration-reference.md).

## Observability

No events of its own. The run log shows `stage_done` with the reason "written in N attempt(s), flagged: …". The message's lint report is on the Review screen.

## Security and privacy

- **Untrusted text.** Research text, answers and notes are fenced (`untrusted_text`), and the system prompts carry `UNTRUSTED_RULE`. The fence gap is [R-08](../tech-debt-and-risks.md#r-08--p1--security-web-text-can-close-the-prompt-fence).
- **Model output.** It is parsed into a fixed schema, the subject is normalised to one line, and every draft is read by the operator before approval.
- **No invented proof.** Only facts from the sender profile are offered to the writer as proof points (`tests/stages/test_copy_graph.py::test_only_facts_from_the_sender_profile_are_offered_as_proof`).
- **Data sent to the model provider:** the recipient's first name and title, the company name, research, notes, and previous drafts and edits.

## Tests

| File | Proves |
|---|---|
| `tests/stages/test_copy_graph.py` | Assembly by code; one writer call and one check for a good draft; rewrites with reasons; stops after two and flags; a generic hook sent back; banned phrases caught without a model; edits shown as examples; unusable replies are provider errors |
| `tests/db/test_copy_stage.py` | Message saved with its working; country footer filled; a blank sender field fails with the field names; placeholder signature; unsafe address; flagged handover; examples from the same campaign; zero examples; the profile gate; a fresh email after a withdrawal; default footer when the rule is skipped; footers switched off |
| `tests/domain/test_copy_lint.py` | Every lint rule |

**Draft reuse and flags (2026-12-09).** `stages/copy/stage.py::writer_fingerprint` hashes everything that shapes the note (not the recent closing questions) with `WRITER_FINGERPRINT_VERSION`; a re-run with the same fingerprint and no proof page keeps the draft through `db/repositories/messages.py::Messages.reusable_draft` and `stages/copy/stage.py::_keep`, charging the lead as reached. Bump the version after a prompt change. A corporate seeker's snippets carry `profile_stamp` (`domain/profile_lists.py::profile_stamp`). In `stages/copy/graph.py`, a reading grade or opener that fails every try adds the issue `check_unmet`; employer sentences are cut and a privacy-flagged note is rewritten straight from the copy step. Voice follows the open role's family (`prompts/seeker_corporate.py`). See R-90 to R-92.

## LLM calls per note

Corporate job-seeker notes (`tests/stages/test_rewrite_cost.py` counts them with a fake model; each call is one `provider_calls` row, operation `llm`, with its tokens and `credits_milli`, see [metering](metering.md)). Writer = `seeker_actor` call, critic = `seeker_critic` call (the privacy rewrite and the bulk critic are not separate calls: private terms are scrubbed in code).

| Case | Writer | Critic | Before (2026-12-09) |
|---|---|---|---|
| Clean first try | 1 | 1 | 1 + 1 |
| One fault code can fix (award opener, stock triad, "my current employer", subject over the limit) | 1 | 1 | 5 + 0 (code cut only on try 5) |
| Fault code cannot fix (paragraph over 3 sentences) | 5 | 0 | 5 + 1 (`_judge` on the last try) |
| Same, bulk or stored-note path (`CopyInput.max_writes=2`) | 2 | 0 | 5 + 1 |
| Critic objects, rewrite passes | 2 | 2 | 2 + 2 |

How: `build_copy_graph::code_fixed` mends the code-fixable faults on every try before any model is asked, keeping a fix only if it leaves fewer failing checks, adds none, and keeps at least half the words. A corporate note that fails code checks is never shown to the critic (`_judge` is for sellers and engineers only). The checks run on the default model (`CopyStage(critic_llm=...)`, `run_copy(..., critic_llm)`), so the writer model only writes. `verdicts_for` judges up to five notes in one call; no caller holds several candidates yet. `max_writes` has no caller either: no bulk "rewrite all flagged" exists, so every rewrite today keeps the full limit.

A note that comes out too short is never shown as clean: `too_short` is a blocking flag, and a code cut must leave the note whole. Stored drafts are linted when read; `WRITER_FINGERPRINT_VERSION` flags older ones ([R-94](../tech-debt-and-risks.md)).

Provider prompt caching: not used. `outbound/providers/adapters/llm.py` sends plain OpenAI-compatible chat requests with no cache-control field, and DeepInfra's DeepSeek route does not take one; the system prompt plus profile block is already the stable start of each request, so a provider that caches by prefix will hit it without a change.

## Dead proof links

A note that carries the address of a taken-down proof page is flagged `proof_link_down` on Review (`services/review.py::_link_checked`), refused at approval, and held by the deliver stage (`domain/proof_page.py::dead_proof_link`). A draft page is not dead: approval publishes it.

## Known limitations

- Writer and critic use the same model as research (Phase 3b D4).
- Follow-ups (steps 1 and 2) are not written yet.

## Planned

- Phase 4 writes follow-ups just before they are due: [phase-4-close-the-loop.md](../../phases/phase-4-close-the-loop.md).

## How to refresh this page

```bash
grep -n "MAX_REWRITES\|def route\|add_node\|add_edge" outbound/stages/copy/graph.py
grep -n "StageFailure\|footer" outbound/stages/copy/stage.py
uv run pytest tests/stages/test_copy_graph.py tests/db/test_copy_stage.py -q
```
