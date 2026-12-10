# 0058 · Vendor and source statistics live only in a staff analytics dashboard; each call records its key

- **Status:** accepted, 2026-12-11 (owner decision); API and columns built (branch `phase-6/admin-analytics`, migration 0062); the console screens wait for design approval
- **Context:** customer workspaces showed vendor, source and directory figures. They are the platform's own books and nothing a customer can act on. Staff had only a monthly cost per vendor, and the ledger could not say which of a vendor's keys made a call, so a weak or exhausted key could not be told from a good one.
- **Decision:**
  1. Staff get read-only analytics under `/api/admin/analytics/{vendors,waterfall,sources,models,keys}` (`ADMIN_READ`), across workspaces, with `days`, `workspace_id` and `kind` filters and daily series. Reads go through `PlatformUnitOfWork.analytics` (`outbound/db/analytics.py`) and `outbound/services/analytics.py`. Percentiles are worked out in Python so SQLite and PostgreSQL agree.
  2. `provider_calls` gains `key_slot` (the key that answered or failed last), `key_skipped` (slots a pool passed over as refused) and, for model calls, `model`, `tokens_in`, `tokens_out` (migration 0062). None holds personal data, so erasure is unaffected; older rows have NULL (the models view falls back to the `detail` words).
  3. A key's refusals are shown as a trend, never a count: per day `working`, `refusing` or `idle`, plus `refusing_since` and `working_since`.
  4. Customer pages stop showing these statistics (another branch); nothing is added to the tenant API.
- **Consequences:** a key's trend, latency, cost and last use can be read; calls before 0062 have no slot. The queries read ledger rows with a 300,000-row cap, enough for a year at today's volume; a rollup is the next step if not.
- **Alternatives rejected:** a per-key counter table (a second source of truth); a ledger row per skipped key (inflates call counts); showing the figures to customers.
- **Evidence:** `outbound/providers/keypool.py::capture_key`, `outbound/metering/metered.py::Meter.call`, `outbound/db/analytics.py::AnalyticsRepository`, `outbound/services/analytics.py::AnalyticsService`, `outbound/api/routers/analytics.py`; tests in `tests/api/test_admin_analytics.py`.
