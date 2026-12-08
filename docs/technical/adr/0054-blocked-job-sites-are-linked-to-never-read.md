# 0054 · Blocked job sites are linked to, never read

- **Status:** accepted, 2026-12-08; built (phase [6l](../../phases/phase-6l-corporate-job-seekers.md)), not released
- **Context:** large employers post on Workday, SmartRecruiters, Oracle, SuccessFactors, Darwinbox, Zoho Recruit and PeopleStrong. We may not, or are not sure we may, read them ([ADR 0053](0053-role-families-decide-a-job-seekers-voice.md) built no adapter). Without them a corporate job seeker sees few roles.
- **Decision:**
  1. For these sites we never request a page or an API of theirs, not even through the search vendor's extraction or after a redirect.
  2. On the corporate track only, web search is asked about them. A role is the search hit's own title, linked to the hit, marked `search_link` and worded as found by search, not confirmed.
  3. Only employers named in a list we keep (`providers/data/career_hosts.json`) count. Any other tenant is dropped.
  4. The engineering track drops hits on these hosts.
- **Consequences:**
  - **Good:** more openings for corporate seekers with no reading of these sites.
  - **Bad:** a role may be closed or its title wrong; there is no place or date unless the title has it.
  - **Bad:** the host list is kept by hand and checked only by the employer's DNS.
  - **Open:** the legal questions in R-84.
- **Alternatives rejected:** adapters for these sites (robots.txt and terms); reading pages through the search vendor (the same reading by another hand); accepting any tenant (the employer cannot be named reliably).
- **Evidence:** `outbound/domain/job_boards.py::link_only_host`, `outbound/providers/adapters/role_search.py::RoleSearch`, `outbound/providers/adapters/role_search.py::career_hosts`, `outbound/providers/adapters/jobboards.py::JobBoards`, `outbound/providers/adapters/tavily.py::TavilySearch`, `scripts/check_career_hosts.py`; `tests/providers/test_link_only_roles.py`.
