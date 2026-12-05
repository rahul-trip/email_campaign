/**
 * Jobs: a job seeker's open roles across every company found, the ones closest to what they look
 * for first. Each title opens the posting; each company opens its page here. Sellers have no such
 * page and are shown "not found".
 */
import { keepPreviousData, useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { Briefcase, X } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { NotFound } from "../app/NotFound";
import { about, RoleLink, YcJobsLink } from "../components/OpenRoles";
import { cx } from "../lib/cx";
import { shortDay } from "../lib/format";
import { SEEKER_JOBS, useKind } from "../lib/words";
import type { JobsSearch } from "../router";
import { Button, buttonClass, Card, Chip, Empty, PageHeader, Problem, Skeleton } from "../ui/core";
import { FilterBar, FilterChip, SearchBox, useDebounced } from "../ui/filters";
import { LeadIcon } from "../ui/lead";

type Role = Schemas["OpenRoleItemOut"];
type Closeness = Role["closeness"];

const PAGE = 50;
const CHIP: Record<Closeness, { label: string; tone: "good" | "primary" }> = {
  close: { label: "Close match", tone: "good" },
  related: { label: "Related", tone: "primary" },
};

export function JobsPage() {
  return useKind() === "job_seeker" ? <Jobs /> : <NotFound />;
}

/** "12 close · 30 related · at 18 companies · checked 3 Dec" */
function countsLine(data: { close: number; related: number; companies: number; read_at?: string | null }): string {
  const parts = [`${data.close} close`, `${data.related} related`, `at ${data.companies} ${data.companies === 1 ? "company" : "companies"}`];
  if (data.read_at) parts.push(`checked ${shortDay(data.read_at)}`);
  return parts.join(" · ");
}

function Jobs() {
  const search = useSearch({ from: "/jobs" });
  const navigate = useNavigate({ from: "/jobs" });
  const set = (change: Partial<JobsSearch>) => void navigate({ search: (prev) => ({ ...prev, ...change }), replace: true });
  const [typed, setTyped] = useState(search.q ?? "");
  const settled = useDebounced(typed);
  useEffect(() => setTyped(search.q ?? ""), [search.q]);
  useEffect(() => {
    if ((settled.trim() || undefined) !== search.q) set({ q: settled.trim() || undefined });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [settled]);

  const closeness = search.closeness ?? "all";
  // The header counts the whole list, whatever the search says.
  const summary = useQuery({ queryKey: ["roles", "summary"], queryFn: () => ok(client.GET("/api/roles", { params: { query: { limit: 1 } } })) });
  const list = useInfiniteQuery({
    queryKey: ["roles", "list", closeness, search.q ?? ""],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => ok(client.GET("/api/roles", { params: { query: { closeness, q: search.q, limit: PAGE, offset: pageParam } } })),
    getNextPageParam: (last, pages) => {
      const loaded = pages.reduce((n, p) => n + p.items.length, 0);
      return last.items.length > 0 && loaded < last.total ? loaded : undefined;
    },
    placeholderData: keepPreviousData,
  });

  const pages = list.data?.pages ?? [];
  const rows = pages.flatMap((p) => p.items);
  const first = pages[0];
  const total = first?.total ?? 0;
  const filtered = Boolean(search.q || search.closeness);
  const nothingYet = summary.data !== undefined && summary.data.close + summary.data.related === 0;

  return (
    <>
      <PageHeader title={SEEKER_JOBS} subtitle="Open roles at the companies we found, the ones closest to what you look for first." />
      <p data-testid="jobs-counts" className="tnum -mt-2 mb-4 text-small text-muted seeker:mt-0" aria-live="polite">
        {summary.data ? (nothingYet ? "" : countsLine(summary.data)) : summary.isPending ? "Counting…" : ""}
      </p>

      <Card className="overflow-hidden">
        <div className={cx("border-b border-line", nothingYet && !filtered && "hidden")}>
          <FilterBar
            search={<SearchBox value={typed} onChange={setTyped} label="Search by role or company" placeholder="Search by role or company" />}
            active={search.closeness ? 1 : 0}
            controls={
              <div role="group" aria-label="How close" className="flex flex-wrap items-center gap-2">
                <FilterChip active={closeness === "all"} onClick={() => set({ closeness: undefined })} count={first ? first.close + first.related : undefined}>
                  All
                </FilterChip>
                <FilterChip active={closeness === "close"} onClick={() => set({ closeness: "close" })} count={first?.close}>
                  Close
                </FilterChip>
                <FilterChip active={closeness === "related"} onClick={() => set({ closeness: "related" })} count={first?.related}>
                  Related
                </FilterChip>
              </div>
            }
            trailing={
              filtered && (
                <Button variant="ghost" size="sm" onClick={() => void navigate({ search: {}, replace: true })}>
                  <X className="size-3.5" aria-hidden /> Clear
                </Button>
              )
            }
          />
        </div>

        {list.isError ? (
          <div className="p-4">
            <Problem error={list.error} />
            <Button variant="secondary" className="mt-3" busy={list.isFetching} onClick={() => void list.refetch()}>
              Try again
            </Button>
          </div>
        ) : list.isPending ? (
          <div className="p-5">
            <Skeleton rows={8} shape="table" />
          </div>
        ) : rows.length === 0 ? (
          filtered && !nothingYet ? (
            <Empty
              title={search.q ? `No role or company matches “${search.q}”` : closeness === "close" ? "No close matches" : "No related roles"}
              action={
                <Button variant="secondary" onClick={() => void navigate({ search: {}, replace: true })}>
                  Show all roles
                </Button>
              }
            >
              {search.q ? "Try another word, or clear the search." : "Try the other filter, or show all roles."}
            </Empty>
          ) : summary.data?.read_at ? (
            <Empty
              art={<Briefcase className="size-8 text-faint" aria-hidden />}
              title="No open role is close to what you look for yet"
              action={
                <Link to="/settings" search={{ tab: "profile" }} className={buttonClass("secondary")}>
                  Check the roles in your profile
                </Link>
              }
            >
              Roles are read from each company's job board or careers page. We list the ones that match the roles your profile says you want.
            </Empty>
          ) : (
            <Empty
              art={<Briefcase className="size-8 text-faint" aria-hidden />}
              title="No open roles read yet"
              action={
                <div className="flex flex-wrap justify-center gap-2">
                  <Link to="/leads" className={buttonClass("secondary")}>
                    See your companies
                  </Link>
                  <Link to="/campaigns" className={buttonClass("ghost")}>
                    Your job search
                  </Link>
                </div>
              }
            >
              Roles appear as companies are researched.
            </Empty>
          )
        ) : (
          <>
            <div className="relative overflow-x-auto">
              <table className="w-full text-left">
                <caption className="sr-only">Open roles, closest first</caption>
                <thead className="text-label font-semibold tracking-wide text-faint uppercase">
                  <tr className="border-b border-line">
                    <th className="px-4 py-3">Role</th>
                    <th className="hidden px-3 py-3 md:table-cell">Company</th>
                    <th className="hidden px-4 py-3 text-right sm:table-cell">Match</th>
                  </tr>
                </thead>
                <tbody data-testid="jobs-list" className={cx("divide-y divide-line", list.isFetching && list.isPlaceholderData && "opacity-60")}>
                  {rows.map((role) => (
                    <JobRow key={`${role.company_id ?? role.company_name}|${role.title}|${role.place}|${role.url}`} role={role} />
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-3 text-small text-muted">
              <span className="tnum">
                Showing {rows.length} of {total}
              </span>
              {list.hasNextPage && (
                <Button variant="secondary" size="sm" busy={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>
                  {list.isFetchingNextPage ? "Loading…" : `Show ${Math.min(PAGE, total - rows.length)} more`}
                </Button>
              )}
            </div>
          </>
        )}
      </Card>
      {summary.data?.yc_jobs?.length ? <YcJobs companies={summary.data.yc_jobs} /> : null}
    </>
  );
}

/** Y Combinator companies list their roles on YC's own jobs board, which we may not read (YC's
 * terms forbid it). We link each company's page there for the person to open. */
function YcJobs({ companies }: { companies: Schemas["YcJobsOut"][] }) {
  return (
    <Card as="section" aria-labelledby="yc-jobs" data-testid="yc-jobs" className="mt-5 p-4">
      <h2 id="yc-jobs" className="text-heading font-semibold text-ink">
        More roles on Work at a Startup
      </h2>
      <p className="mt-1 text-body text-muted">These companies came from the Y Combinator directory and list their roles on YC's jobs board. Open a company's page there to see them.</p>
      <ul className="mt-3 divide-y divide-line border-t border-line">
        {companies.map((c) => (
          <li key={c.company_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5">
            <span className="flex min-w-0 flex-1 items-center gap-2.5">
              <LeadIcon domain={c.domain} name={c.company_name} />
              <Link to="/leads/$companyId" params={{ companyId: c.company_id }} className="min-w-0 truncate font-semibold text-ink hover:text-primary hover:underline">
                {c.company_name}
              </Link>
            </span>
            <YcJobsLink url={c.url} company={c.company_name} />
          </li>
        ))}
      </ul>
    </Card>
  );
}

function JobRow({ role }: { role: Role }) {
  const chip = CHIP[role.closeness];
  const where = about(role);
  const company = (
    <span className="flex min-w-0 items-center gap-2.5">
      <LeadIcon domain={role.domain} name={role.company_name || role.domain} />
      {role.company_id ? (
        <Link to="/leads/$companyId" params={{ companyId: role.company_id }} className="min-w-0 truncate font-semibold text-ink hover:text-primary hover:underline">
          {role.company_name || role.domain}
        </Link>
      ) : (
        <span className="min-w-0 truncate font-semibold text-ink">{role.company_name || role.domain}</span>
      )}
    </span>
  );
  // Nobody to write to yet: the posting itself is the way in.
  const contact =
    role.contact === "none" ? (
      <p data-testid="no-contact" className="mt-1 flex flex-wrap items-center gap-2 text-small text-muted">
        No contact yet — apply on their page
        {role.url && (
          <a href={role.url} target="_blank" rel="noopener noreferrer" className={buttonClass("secondary", "sm")}>
            Apply <span className="sr-only">for {role.title} (opens in a new tab)</span>
          </a>
        )}
      </p>
    ) : role.contact === "searching" ? (
      <p className="mt-1 text-small text-faint">Looking for someone to write to</p>
    ) : null;
  return (
    <tr className="align-top transition-colors hover:bg-surface-2">
      <td className="px-4 py-3.5">
        <div className="min-w-0 text-body">
          <RoleLink title={role.title} url={role.url} />
          {where && <p className="text-small text-muted">{where}</p>}
          {role.why && <p className="text-small text-faint">{role.why}</p>}
          {role.source === "page" && <p className="text-small text-faint">From their careers page</p>}
          {contact}
          <div className="mt-2 flex flex-wrap items-center gap-2 md:hidden">
            {company}
            <span className="sm:hidden">
              <Chip tone={chip.tone}>{chip.label}</Chip>
            </span>
          </div>
        </div>
      </td>
      <td className="hidden px-3 py-3.5 md:table-cell">{company}</td>
      <td className="hidden px-4 py-3.5 text-right sm:table-cell">
        <Chip tone={chip.tone}>{chip.label}</Chip>
      </td>
    </tr>
  );
}
