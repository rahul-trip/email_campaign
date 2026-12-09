import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";
import { client, ok } from "../api/client";
import { useMode } from "../mode/ModeContext";
import {
  Block,
  Button,
  buttonClass,
  Card,
  Empty,
  ErrorState,
  PageHeader,
} from "../ui/core";
import { Input, Segmented } from "../ui/form";
import { FilterMenu, QuickChips, type FilterGroup } from "../ui/FilterMenu";
import { FilterPill } from "../ui/nav";
import { ActiveChips, PhoneControls, ScrollTabs } from "../ui/phone";
import { PhoneFilterSheet } from "./jobs/Phone";
import { usePhone } from "../ui/usePhone";
import { Search } from "lucide-react";
import { RoleRow } from "./jobs/RoleRow";
import { StartupCard } from "./jobs/StartupCard";

type Closeness = "close" | "related" | "all";
const PAGE = 25;
const REMOTES = ["yes", "no", "unknown"] as const;
const CONTACTS = ["ready", "searching", "none"] as const;
const POSTED = ["7", "14", "30"] as const;
const GROUPS: readonly FilterGroup[] = [
  {
    key: "remote",
    label: "Where",
    options: [
      { value: "yes", label: "Remote" },
      { value: "no", label: "On site" },
      { value: "unknown", label: "Not stated" },
    ],
  },
  {
    key: "posted",
    label: "Posted within",
    options: POSTED.map((d) => ({ value: d, label: `${d} days` })),
  },
  {
    key: "contact",
    label: "A person to write to",
    options: [
      { value: "ready", label: "Found" },
      { value: "searching", label: "Being looked for" },
      { value: "none", label: "Not found" },
    ],
  },
];
const pickOf = <T extends string>(
  allowed: readonly T[],
  v: unknown,
): T | undefined => allowed.find((x) => x === String(v));

/** "today 09:10", "yesterday 18:02", or "3 Dec 09:10". */
function checked(iso: string): string {
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return "";
  const time = at.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
  });
  const day = new Date(at).setHours(0, 0, 0, 0);
  const today = new Date().setHours(0, 0, 0, 0);
  if (day === today) return `today ${time}`;
  if (today - day === 86_400_000) return `yesterday ${time}`;
  return `${at.toLocaleDateString("en-GB", { day: "numeric", month: "short" })} ${time}`;
}

/**
 * Open roles at every company found, closest to the target profile first, read from the companies'
 * job boards and careers pages. Closeness and the search live in the address. Roles at YC companies
 * that list on Work at a Startup are linked below. Only a Job Search workspace has this page.
 */
export function JobsPage() {
  const { mode, words } = useMode();
  const navigate = useNavigate();
  const phone = usePhone();
  const [sheet, setSheet] = useState(false);
  const search = useSearch({ strict: false }) as {
    closeness?: Closeness;
    q?: string;
    remote?: string;
    posted?: string;
    contact?: string;
  };
  const closeness: Closeness =
    search.closeness === "close" || search.closeness === "related"
      ? search.closeness
      : "all";
  const remote = pickOf(REMOTES, search.remote);
  const posted = pickOf(POSTED, search.posted);
  const contact = pickOf(CONTACTS, search.contact);
  const filters = [remote, posted, contact].filter(Boolean).length;
  const [q, setQ] = useState(search.q ?? "");
  useEffect(() => {
    const t = window.setTimeout(
      () =>
        void navigate({
          to: ".",
          search: (s: Record<string, unknown>) =>
            ({ ...s, q: q.trim() || undefined }) as never,
          replace: true,
        }),
      300,
    );
    return () => window.clearTimeout(t);
  }, [q, navigate]);
  const roles = useInfiniteQuery({
    queryKey: ["roles", closeness, search.q ?? "", remote, posted, contact],
    queryFn: ({ pageParam }) =>
      ok(
        client.GET("/api/roles", {
          params: {
            query: {
              closeness,
              q: search.q || undefined,
              remote,
              posted_days: posted ? Number(posted) : undefined,
              contact,
              limit: PAGE,
              offset: pageParam,
            },
          },
        }),
      ),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, p) => n + p.items.length, 0);
      return shown < last.total ? shown : undefined;
    },
    enabled: mode === "job",
  });
  // A note waiting in To approve, by company: the row offers "Review note".
  const queue = useQuery({
    queryKey: ["review", "jobs"],
    queryFn: () =>
      ok(
        client.GET("/api/review", {
          params: { query: { limit: 100, slim: true } },
        }),
      ),
    enabled: mode === "job",
  });
  const drafts = useMemo(() => {
    const byCompany = new Map<string, string>();
    for (const i of queue.data ?? [])
      if (!byCompany.has(i.company.id))
        byCompany.set(i.company.id, i.message.id);
    return byCompany;
  }, [queue.data]);

  if (mode !== "job")
    return (
      <>
        <PageHeader title="Jobs" />
        <Empty title="Jobs belong to Job Search">
          This page lists open roles for a person looking for work. A{" "}
          {words.name} workspace does not have it.
        </Empty>
      </>
    );

  const first = roles.data?.pages[0];
  const items = roles.data?.pages.flatMap((p) => p.items) ?? [];
  const total = roles.data?.pages.at(-1)?.total ?? 0;
  const setCloseness = (c: Closeness) =>
    void navigate({
      to: ".",
      search: (s: Record<string, unknown>) =>
        ({ ...s, closeness: c === "all" ? undefined : c }) as never,
      replace: true,
    });
  const setFilters = (change: Record<string, string | undefined>) =>
    void navigate({
      to: ".",
      search: (s: Record<string, unknown>) => ({ ...s, ...change }) as never,
      replace: true,
    });
  const clearAll = () => {
    setQ("");
    setFilters({
      closeness: undefined,
      q: undefined,
      remote: undefined,
      posted: undefined,
      contact: undefined,
    });
  };
  const read = first?.read_at ? checked(first.read_at) : "";
  return (
    <>
      {phone ? (
        <div className="space-y-0.5">
          <header className="mb-3">
            <h1 className="text-page font-semibold text-ink">{words.jobs}</h1>
          </header>
          <PhoneControls
            filterCount={filters}
            onFilters={() => setSheet(true)}
            search={
              <div className="relative">
                <Search
                  className="pointer-events-none absolute top-3.5 left-3 size-4 text-faint"
                  aria-hidden
                />
                <input
                  type="search"
                  aria-label="Search roles or companies"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="Search roles"
                  className="min-h-11 w-full rounded-control border border-line-strong bg-surface pr-3 pl-9 text-body text-ink placeholder:text-faint hover:border-ink-2 focus-visible:border-primary"
                />
              </div>
            }
          />
          <ScrollTabs<Closeness>
            label="How close to your target"
            value={closeness}
            always={["all"]}
            onChange={setCloseness}
            tabs={[
              {
                value: "all",
                label: "All",
                count: first ? first.close + first.related : undefined,
              },
              { value: "close", label: "Close match", count: first?.close },
              { value: "related", label: "Related", count: first?.related },
            ]}
          />
          <ActiveChips
            chips={GROUPS.flatMap((g) => {
              const v = { remote, posted, contact }[
                g.key as "remote" | "posted" | "contact"
              ];
              const label = g.options.find((o) => o.value === v)?.label;
              return v && label
                ? [
                    {
                      key: g.key,
                      label: `${g.label}: ${label}`,
                      onRemove: () => setFilters({ [g.key]: undefined }),
                    },
                  ]
                : [];
            })}
          />
          <PhoneFilterSheet
            open={sheet}
            onClose={() => setSheet(false)}
            groups={GROUPS}
            values={{ remote, posted, contact }}
            onChange={setFilters}
            onClear={() =>
              setFilters({
                remote: undefined,
                posted: undefined,
                contact: undefined,
              })
            }
            total={first ? total : undefined}
          />
        </div>
      ) : (
        <>
          <PageHeader
            title={words.jobs}
            subtitle={`Open roles at your companies, read from their job boards and careers pages.${read ? ` Checked ${read}.` : ""}`}
          />
          <div className="mb-6 flex flex-wrap items-center gap-3">
            <Segmented
              label="How close to your target"
              value={closeness}
              onChange={setCloseness}
              options={[
                {
                  value: "close",
                  label: first ? `Close match · ${first.close}` : "Close match",
                },
                {
                  value: "related",
                  label: first ? `Related · ${first.related}` : "Related",
                },
                {
                  value: "all",
                  label: first ? `All · ${first.close + first.related}` : "All",
                },
              ]}
            />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search roles or companies"
              aria-label="Search roles or companies"
              className="w-full sm:ml-auto sm:max-w-64"
            />
          </div>
          <div className="mb-4 flex items-center gap-2">
            <QuickChips label="Quick filters" className="min-w-0 flex-1">
              <FilterPill
                label="Remote"
                selected={remote === "yes"}
                onToggle={() =>
                  setFilters({ remote: remote === "yes" ? undefined : "yes" })
                }
              />
              <FilterPill
                label="Posted this week"
                selected={posted === "7"}
                onToggle={() =>
                  setFilters({ posted: posted === "7" ? undefined : "7" })
                }
              />
              <FilterPill
                label="Posted this month"
                selected={posted === "30"}
                onToggle={() =>
                  setFilters({ posted: posted === "30" ? undefined : "30" })
                }
              />
              <FilterPill
                label="Someone to write to"
                selected={contact === "ready"}
                onToggle={() =>
                  setFilters({
                    contact: contact === "ready" ? undefined : "ready",
                  })
                }
              />
            </QuickChips>
            <FilterMenu
              groups={GROUPS}
              values={{ remote, posted, contact }}
              onApply={setFilters}
            />
            {filters > 0 && (
              <Button variant="tertiary" size="sm" onClick={clearAll}>
                {filters} {filters === 1 ? "filter" : "filters"} · Clear all
              </Button>
            )}
          </div>
        </>
      )}
      {roles.isError ? (
        <ErrorState onRetry={() => void roles.refetch()} />
      ) : !first ? (
        <div className="space-y-2">
          {[0, 1, 2, 3, 4].map((i) => (
            <Block key={i} className="h-20" />
          ))}
        </div>
      ) : items.length === 0 ? (
        search.q || closeness !== "all" || filters > 0 ? (
          <Empty
            title="No roles match"
            action={<Button onClick={clearAll}>Show all roles</Button>}
          >
            {search.q
              ? `Nothing matches "${search.q}"`
              : "Nothing in this group"}
            {filters > 0
              ? ` with the ${filters === 1 ? "filter" : "filters"} on (${[remote && "where", posted && "posted within", contact && "person to write to"].filter(Boolean).join(", ")}).`
              : search.q && closeness !== "all"
                ? " in this group."
                : "."}
          </Empty>
        ) : (
          <Empty
            title="No open roles found yet"
            action={
              <div className="flex flex-wrap justify-center gap-2">
                <Link to="/runs" className={buttonClass("secondary")}>
                  See {words.searches.toLowerCase()}
                </Link>
                <Link
                  to="/settings"
                  search={{ tab: "profile" } as never}
                  className={buttonClass("tertiary")}
                >
                  Check your profile
                </Link>
              </div>
            }
          >
            Roles appear here as companies are researched and their job boards
            are read.
          </Empty>
        )
      ) : (
        <>
          <Card className="overflow-hidden">
            <ul className="divide-y divide-line">
              {items.map((r) => (
                <RoleRow
                  key={`${r.company_id ?? r.company_name}|${r.url || r.title}`}
                  role={r}
                  draft={r.company_id ? drafts.get(r.company_id) : undefined}
                />
              ))}
            </ul>
          </Card>
          <div className="mt-4 flex flex-wrap items-center gap-4">
            {roles.hasNextPage && (
              <Button
                busy={roles.isFetchingNextPage}
                onClick={() => void roles.fetchNextPage()}
              >
                Show more
              </Button>
            )}
            <span className="tnum text-small text-ink-2">
              Showing {items.length} of {total}
              {first.companies > 0 &&
                ` at ${first.companies} ${first.companies === 1 ? "company" : "companies"}`}
            </span>
          </div>
        </>
      )}
      {first && <StartupCard items={first.yc_jobs ?? []} />}
    </>
  );
}
