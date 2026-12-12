# LLD: the job seeker's search report (PDF)

Decision 121, [ADR 0066](../adr/0066-server-made-pdf-job-search-report.md). Code only: no model, no AI credit.

## Parts

| Part | Where | Does |
|---|---|---|
| Rules | `outbound/domain/seeker_report.py` | `rank_roles` and `place_rank` (strength, then place, then newest), `email_verdict` (Ready or Check first, reasons in plain words), `profile_gaps`, `week_steps`, `status_words`. Pure, mypy strict. |
| Data | `outbound/services/seeker_report.py::SeekerReport.build` | Reads the workspace in short transactions (companies, roles, people, drafted LinkedIn notes, screened-out candidates) and the review queue through `ReviewService.queue`, then returns `ReportData`. Raises `NotFound` unless the workspace is a job seeker's. Archived leads are left out. |
| Drawing | `outbound/services/seeker_report_pdf.py` | `report_html` builds the page (every value escaped; only http(s) links), `render_pdf` draws it with WeasyPrint, with a URL fetcher that refuses everything. Colours: `theme_tokens.REPORT`, from `theme/theme.toml` `[report]`. |
| Routes | `outbound/api/routers/seeker_report.py`, `outbound/api/routers/admin.py::job_search_report`, `outbound/api/report_pdf.py` | The person's route (`reports.read`) and staff's (`admin.read`, read-only, audit row and activity event). Errors are plain sentences. |
| Web | `web4/src/ui/ReportDownload.tsx` | The button, its loading state and its error line. |

## How roles are chosen

Each stored open role is scored again with `role_match(title, Wish.from_profile(profile, resume), team)`; the stored `match` flag is ignored (R-114). Strength 0 is dropped. The order is strength, then `place_rank` (0 a city or country the brief or profile names, 1 remote in their country, 2 elsewhere in their country, 3 abroad), then the newest date. The top eight become cards with the best person found at that company.

## Email badges

"Check first" lists each reason: a corporate-track seeker's recipient is not in HR, people or talent; any flag Review already raises on the draft (`lint_report` issues: too short, written before the profile changed, privacy and the rest); the proof page it links was taken down; a check the person skipped. A draft proof page is not a problem (approving publishes it).

## Failure and limits

If WeasyPrint cannot draw, the route logs `report_pdf_failed` with `log.exception` and answers 500 `report_failed` in plain words. The role table stops at 400 rows. Drawing runs in the request's worker thread after every transaction has closed.
