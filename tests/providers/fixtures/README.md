# Provider fixtures

These JSON files are **hand-built from each vendor's public documentation**: the example
responses and field lists, not captures from a live account. They prove the adapters map the
documented shapes correctly. They do not prove the vendors behave exactly this way.

During the Phase 0 bake-off, run `uv run python -m scripts.bakeoff --record data/private/recorded`
with real keys. That saves every raw vendor response. Review the files, remove personal data,
and replace the matching fixture here. Until then, treat a passing adapter test as a statement
about the documentation only.

Scrubby is the weakest case: its public reference documents only the `pending` response, so its
`valid`, `invalid` and `catch-all` fixtures are guesses at the result shape.

Fixtures added in Phase 2, also hand-built from documentation:

- `llm/chat.json`: an OpenAI-compatible chat completion with token usage.
- `companies_house/search.json`: a Companies House company search.

The IMAP adapter has no fixtures: its tests use an in-memory IMAP server (`tests/providers/test_imap_mailbox.py`). Like Scrubby and Companies House, it needs one live check against the real mailbox.

Fixtures added on 2026-11-20, hand-built from documentation:

- `millionverifier/`: the `ok` and bad-key answers are the vendor's own replies to its public test key; the other results follow the documented result codes. The "no credits" wording is a guess.
- `bounceban/`: built from the field lists in the vendor's API docs, which give no full example answers.

Fixtures added on 2026-12-02, hand-built from documentation:

- `techeu/`: `rounds.json` and `rounds_last.json` (two pages of `/api/v1/rounds`, the second with `nextCursor: null`) and `company.json` (`/api/v1/companies/{id}`), built from the schemas in the Tech.eu Funding Explorer's OpenAPI spec (`https://funding.tech.eu/api/v1/openapi.json`), which gives field lists but no example answers. Company names, ids and websites are invented. Sector and country names are the Explorer's own (`/api/v1/aggregates/sectors`, `/countries`).

Fixtures added on 2026-12-03, hand-built from GitHub's REST documentation (`GET /users/{username}` and `GET /users/{username}/repos`):

- `github/user.json`: one user object, with the fields the adapter reads. The person is invented.
- `github/repos.json`: 35 repositories, five of them forks, in the order the listing returns them (most recently pushed first). Names and descriptions are invented.
