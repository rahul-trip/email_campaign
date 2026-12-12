# 0066. A server-made PDF job search report, drawn by WeasyPrint from the workspace's own data

Status: Accepted, 2026-12-12 (decision 121).

## Context

A job seeker works through many companies, roles, emails and LinkedIn notes. The owner made one person's report by hand (a page with a visual summary on top and every detail below) and wants every job seeker to be able to download one. It must be a file the person can keep and share, must never cost AI credits, and staff must be able to open the same file for support.

## Decision

- The report is **a PDF made on the server** by [WeasyPrint](https://weasyprint.org) (pure Python on top of the system's pango), from an HTML page built in `outbound/services/seeker_report_pdf.py`. No browser is needed and nothing is fetched while drawing: no remote image or font (a company's mark is its first letter) and a URL fetcher that refuses everything.
- The content is **made by code only**: no model call, no AI credit, the same data always gives the same report. Rules live in `outbound/domain/seeker_report.py` (role order, "Ready" or "Check first" for an email, profile gaps, the week's steps); `outbound/services/seeker_report.py::SeekerReport` reads the rows into a plain `ReportData` in short transactions that close before drawing (rule 5).
- Every stored role is **scored again at read time** with `role_match` and the person's `Wish`, because the stored `match` flag can be out of date (R-114). Order: strongest match, then place (where the brief or profile says they want to be, remote in their country, the rest of the country, abroad), then newest.
- Colours come from `theme/theme.toml` (`[report]`) through `scripts/theme.py` into `outbound/domain/theme_tokens.py::REPORT`; the stylesheet writes no colour of its own.
- Routes: `GET /api/report/job-search.pdf` (`reports.read`; job-seeker workspaces only, a seller gets a plain 404) and `GET /api/admin/workspaces/{id}/report/job-search.pdf` (`admin.read`, read-only). A staff download writes an `audit_log` row (`job_search_report_downloaded_by_staff`: who and which workspace, no content); both write a best-effort `user_activity` event with no personal data.
- Customers see no vendors, sources' internals, directory or contributor information, or costs in it. Archived leads are left out.
- The image gains `libpango-1.0-0`, `libpangoft2-1.0-0` and `fonts-dejavu-core` (a few MB); CI's Python test jobs install the same three packages. Locally on a Mac, `brew install pango` (set `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` if the library is not found).

## Alternatives

A headless browser (Playwright) draws anything but adds hundreds of MB to the image and a process to supervise. A pure-Python PDF writer (ReportLab, fpdf2) needs no system library but each layout is drawn by hand, so the visual summary would be costly to build and change. Letting a model write the report would cost credits and could state what the data does not say.

## Consequences

A job seeker and staff get the same file. A change to the report is a code change with a test, not a prompt. The report is only as true as the data: it says that facts come from public pages. Sellers have no report yet; the route answers 404 for them until a design exists.
