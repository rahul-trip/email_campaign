# 0063 · A workspace's last use is stamped on the request path, at most once an hour

- **Status:** accepted, 2026-12-11 (owner principle: never spend on automated work nobody will see)
- **Context:** automatic discovery queued a search about four times a day for every workspace, used or not, and spent on research, email finding and writing. The worker has no way to tell an abandoned workspace. Tenant services may not import `PlatformUnitOfWork`, so the fact has to live on the workspace row the services already read.
- **Decision:**
  1. `workspaces.last_used_at` (migration 0063; existing rows set to the migration time) is written by `api/last_used.py::note_use`, called where the API resolves a request's workspace (`api/deps.py::tenant`) and where an MCP tool opens one (`api/mcp/access.py::Access.open`). Staff in a read-only superadmin view do not count.
  2. The write is one conditional `UPDATE ... WHERE last_used_at <= now - 1 hour` (`OwnWorkspaceRepository.touch_used`), after a per-process throttle, so a busy workspace costs about one short write an hour. It never fails a request (logged `last_used_not_stamped`) and holds no transaction across a network call.
  3. `AutoDiscovery.state` reports `idle` when the stamp is 6 days old (`IDLE_DAYS`), after `off` and `engine_stopped`. Only automatic discovery pauses.
- **Consequences:** an abandoned workspace stops spending on new leads within 6 days and resumes at the next tick after a person returns. A person opening the page is use, so the Runs page rarely shows `idle`; it matters to the worker. Resolution is an hour, enough for a six-day rule.
- **Alternatives rejected:** a platform-table lookup in the worker (breaks the layering); reading `sessions` (not workspace-scoped, and MCP tokens are not sessions); stamping on every request (a write per request); an events-table scan (grows, and is not a use signal).
- **Evidence:** `outbound/api/last_used.py::note_use`, `outbound/db/repositories/workspaces.py::OwnWorkspaceRepository.touch_used`, `outbound/services/autodiscovery.py::is_idle`; tests in `tests/db/test_idle_pause.py` and `tests/api/test_mcp.py`.
