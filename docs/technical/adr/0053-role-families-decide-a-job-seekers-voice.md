# 0053 · Role families decide a job seeker's voice, contacts and sources

- **Status:** accepted, 2026-12-08; being built (phase [6l](../../phases/phase-6l-corporate-job-seekers.md))
- **Context:** job-seeker workspaces work only for software engineers: the prompts, role families, role matching, job-board sources and web defaults assume one. A corporate employee (HR, Total Rewards, operations, training) needs other wording, other people to write to and other places to look.
- **Decision:**
  1. **No third workspace kind.** A job seeker's profile JSON keeps `track` (`engineering` or `corporate`) and `family`. The server sets them on save from the roles sought, else the headline and the résumé's jobs. Job titles decide, never skills. Unclear is engineering. Staff correct one in the JSON and set `track_locked`.
  2. **Role families are data, per track:** titles, matching, ranking and who hires (a hirer list per family, with people never to target).
  3. **Parallel prompts, no refactor.** Corporate prompts sit beside the engineer ones, which stay byte-identical and get a golden test. A note's voice follows the family of the lead's best-matching open role, else the profile's.
  4. **Sources follow the track,** and only where permitted. No Workday or SmartRecruiters adapter is built (see the phase document).
  5. **The hidden job search is protected:** the employer's group is proposed as do-not-contact; private employer terms are kept out of prompts and outputs.
  6. **LinkedIn first on catch-all domains** for the corporate track; resolving the address is on demand.
- **Consequences:**
  - **Good:** engineers and sellers are unaffected by construction; no migration.
  - **Bad:** two sets of prompts to keep up; every rule that reads a title must be passed the track, and a missed caller silently behaves as engineering.
  - **Bad:** a person between the two lines of work gets one track.
- **Alternatives rejected:** a third workspace kind (ADR 0047); working the track out on every call (most callers have no résumé); one prompt with branches (it would move engineer output).
- **Evidence:** `outbound/domain/enums.py::Track`, `outbound/domain/track.py::assign_track`, `outbound/domain/role_families.py::families_of`, `outbound/domain/role_families.py::HIRERS`, `outbound/domain/private_terms.py::parse_terms`, `outbound/providers/corporate_groups.py::group_for`; `tests/domain/test_corporate_track.py`, `tests/stages/test_engineer_prompt_golden.py`.
