import { keepPreviousData, useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { ArrowDown, ArrowDownUp, ArrowUp, ChevronLeft, ChevronRight, FilterX, Play, Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { a } from "../mode/dictionary";
import { useMode } from "../mode/ModeContext";
import { ModeBadge } from "../ui/badges";
import { Block, Button, buttonClass, Empty, ErrorState } from "../ui/core";
import { ActiveChips, PhoneControls, ScrollTabs, SortSheet } from "../ui/phone";
import { usePhone } from "../ui/usePhone";
import { Select } from "../ui/form";
import { Tabs } from "../ui/nav";
import { useToast } from "../ui/overlay";
import { useArchive } from "./records/archive";
import { TAB_BUCKET, TAB_LABEL, TAB_ORDER, useRefreshAll, type SearchBag, type TabKey } from "./records/data";
import { FilterBar, useActiveFilters, type ActiveFilter } from "./records/FilterBar";
import { CLEAR, filterCounts, listQuery, PAGE_SIZE, sortOf, directionOf, tabOf, type FilterKey } from "./records/query";
import { FindPeopleDialog, MAX_FIND } from "./records/FindPeople";
import { defaultDirection, PHONE_SORTS, PhoneCard, PhoneFilterSheet } from "./records/Phone";
import { RecordTable } from "./records/Table";
import { ViewMenu } from "./records/ViewMenu";

const SORTS = [
  ["newest", "Newest"],
  ["fit", "Best fit first"],
  ["updated", "Last changed"],
  ["name", "Name A to Z"],
  ["status", "Status"],
  ["country", "Country"],
  ["source", "Source"],
  ["priority", "Priority"],
] as const;

/** Every filter out of the link. */
const NO_FILTERS: SearchBag = Object.assign({}, ...Object.values(CLEAR));

/** Records: every account (Customer Search) or company (Job Search), in one status model. */
export function RecordsPage() {
  const { mode, words } = useMode();
  const job = mode === "job";
  const search = useSearch({ strict: false }) as SearchBag;
  const navigate = useNavigate();
  const toast = useToast();
  const refresh = useRefreshAll();
  const readOnly = isViewing(useCurrent().workspace);
  const phone = usePhone();
  const [sheet, setSheet] = useState<"filters" | "sort" | null>(null);
  const archive = useArchive();
  const set = (change: SearchBag) => void navigate({ to: ".", search: ((prev: SearchBag) => ({ ...prev, page: undefined, ...change })) as never, replace: true });

  const tab = tabOf(search);
  const sort = sortOf(search);
  const direction = directionOf(search);
  const page = Math.max(1, Number(search.page) || 1);
  const [typed, setTyped] = useState(typeof search.q === "string" ? search.q : "");
  useEffect(() => setTyped(typeof search.q === "string" ? search.q : ""), [search.q]);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      if ((typed.trim() || undefined) !== (search.q || undefined)) set({ q: typed.trim() || undefined });
    }, 300);
    return () => window.clearTimeout(timer);
  });

  const query = listQuery(search);
  const list = useQuery({
    queryKey: ["companies", "records", search],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { ...query, sort, direction, include: "summary", limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE } } })),
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });
  const inArchive = tab === "archived";
  const counts = useQuery({ queryKey: ["companies", "counts", query], queryFn: () => filterCounts(query), placeholderData: keepPreviousData, refetchInterval: 15_000 });
  // A tab keeps the other filters, so its number is counted with them.
  const liveQuery = { ...listQuery(search, "tab"), archived: undefined };
  const archivedQuery = { ...liveQuery, archived: true as const };
  const live = useQuery({ queryKey: ["companies", "counts", liveQuery], queryFn: () => filterCounts(liveQuery), placeholderData: keepPreviousData, refetchInterval: 20_000 });
  const archivedHere = useQuery({ queryKey: ["companies", "counts", archivedQuery], queryFn: () => filterCounts(archivedQuery), placeholderData: keepPreviousData, refetchInterval: 20_000 });
  const tabCount = (t: TabKey) => (t === "archived" ? archivedHere.data?.total : t === "all" ? live.data?.total : live.data?.buckets[TAB_BUCKET[t] as Schemas["Bucket"]]);

  // Selecting rows (bulk)
  const [picked, setPicked] = useState<string[]>([]);
  useEffect(() => setPicked([]), [search]);
  const [finding, setFinding] = useState(false);
  const items = list.data?.items ?? [];
  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const bulk = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/retry", { body: { company_ids: picked } })),
    onSuccess: (r) => {
      setPicked([]);
      refresh();
      toast({ message: `${r.retried} started again${r.skipped ? `, ${r.skipped} had already moved on` : ""}.` });
    },
    onError: () => toast({ tone: "error", message: "We couldn't start them again. Nothing changed." }),
  });

  // Archiving or restoring can empty the last page: step back to the one that is now last.
  const pastEnd = !!list.data && !list.isPlaceholderData && !list.data.items.length && page > 1;
  useEffect(() => {
    if (pastEnd) set({ page: pages > 1 ? pages : undefined });
  }, [pastEnd]);

  const active = useActiveFilters(search);
  const tabbed = tab !== "all" && !inArchive;
  const filterCount = active.length + (search.q ? 1 : 0) + (tabbed ? 1 : 0);
  const filtered = filterCount > 0;

  const pager = (
    <div className="flex flex-wrap items-center justify-between gap-3 text-small text-muted">
      <span className="tnum">
        Showing {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, total)} of {total.toLocaleString()}
      </span>
      {total > PAGE_SIZE && (
        <div className="flex items-center gap-2">
          <Button size="sm" disabled={page <= 1} onClick={() => void navigate({ to: ".", search: ((p: SearchBag) => ({ ...p, page: page - 1 > 1 ? page - 1 : undefined })) as never })}>
            <ChevronLeft className="size-4" aria-hidden /> Previous
          </Button>
          <span className="tnum">
            {page} / {pages}
          </span>
          <Button size="sm" disabled={page >= pages} onClick={() => void navigate({ to: ".", search: ((p: SearchBag) => ({ ...p, page: page + 1 })) as never })}>
            Next <ChevronRight className="size-4" aria-hidden />
          </Button>
        </div>
      )}
    </div>
  );

  return (
    <>
      {phone && (
        <header className="mb-4 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-page font-semibold text-ink">{words.leads}</h1>
            <div className="mt-1 flex items-center gap-2">
              <span className="tnum text-small text-muted">
                {total.toLocaleString()} {(total === 1 ? words.record : words.records).toLowerCase()}
              </span>
              <ModeBadge />
            </div>
          </div>
          {!readOnly && (
            <Link to="/targets" aria-label={job ? "Add a company" : `Add ${words.records.toLowerCase()}`} className={buttonClass("primary", "md", "shrink-0")}>
              <Plus className="size-4" aria-hidden /> Add
            </Link>
          )}
        </header>
      )}
      {!phone && (
      <header className="relative mb-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-page font-semibold text-ink">{words.leads}</h1>
          {/* A view replaces the filters; the order stays. */}
          <ViewMenu search={search} onPick={(v) => void navigate({ to: ".", search: { sort: search.sort, ...v.search } as never, replace: true })} />
        </div>
        {/* Do not offer Run search / Add action links to a read-only viewer. */}
        {!readOnly && (
          <div className="flex flex-wrap items-center gap-2">
            {/* Job Search: a search is where most companies come from. It opens Searches, where a search is started. */}
            {job && (
              <Link to="/runs" className={buttonClass("secondary")}>
                <Play className="size-4" aria-hidden /> Run search
              </Link>
            )}
            <Link to="/targets" className={buttonClass("primary")}>
              <Plus className="size-4" aria-hidden /> {job ? "Add a company" : `Add ${words.records.toLowerCase()}`}
            </Link>
          </div>
        )}
      </header>
      )}

      {phone ? (
        <div className="space-y-0.5">
          <PhoneControls
            filterCount={active.length}
            sortLabel={
              PHONE_SORTS.find((k) => k.value === sort)?.label ?? "Newest"
            }
            onFilters={() => setSheet("filters")}
            onSort={() => setSheet("sort")}
            search={
              <div className="relative">
                <Search
                  className="pointer-events-none absolute top-3.5 left-3 size-4 text-faint"
                  aria-hidden
                />
                <input
                  type="search"
                  aria-label={`Search ${words.records.toLowerCase()} by name or website`}
                  value={typed}
                  onChange={(e) => setTyped(e.target.value)}
                  placeholder={`Search ${words.records.toLowerCase()}`}
                  className="min-h-11 w-full rounded-control border border-line-strong bg-surface pr-3 pl-9 text-body text-ink placeholder:text-faint hover:border-ink-2 focus-visible:border-primary"
                />
              </div>
            }
          />
          <ScrollTabs
            label="Status"
            value={tab}
            always={["all"]}
            onChange={(t) =>
              set({ ...CLEAR.tab, tab: t === "all" ? undefined : t })
            }
            tabs={TAB_ORDER.map((t) => ({
              value: t,
              label: TAB_LABEL[t],
              count: tabCount(t) ?? (live.data && archivedHere.data ? 0 : undefined),
            }))}
          />
          <ActiveChips
            chips={active.map((f) => ({
              key: f.key,
              label: f.label,
              onRemove: () => set(f.off),
            }))}
          />
          <PhoneFilterSheet
            open={sheet === "filters"}
            onClose={() => setSheet(null)}
            search={search}
            active={active}
            total={counts.data?.total}
            set={set}
          />
          <SortSheet
            open={sheet === "sort"}
            onClose={() => setSheet(null)}
            keys={PHONE_SORTS}
            sort={sort}
            direction={
              (direction ?? defaultDirection(sort)) === defaultDirection(sort)
                ? "first"
                : "second"
            }
            onSort={(k) =>
              set({ sort: k === "newest" ? undefined : k, dir: undefined })
            }
            onDirection={(d) =>
              set({
                dir:
                  d === "first"
                    ? undefined
                    : defaultDirection(sort) === "asc"
                      ? "desc"
                      : "asc",
              })
            }
          />
        </div>
      ) : (
        <>
      <Tabs label="Status" value={tab} onChange={(t) => set({ ...CLEAR.tab, tab: t === "all" ? undefined : t })} tabs={TAB_ORDER.map((t) => ({ value: t, label: TAB_LABEL[t], count: tabCount(t) }))} />

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute top-3 left-3 size-4 text-faint" aria-hidden />
          <input
            aria-label={`Search ${words.records.toLowerCase()} by name or website`}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder="Search by name or website"
            className="min-h-10 w-full rounded-control border border-line-strong bg-surface pr-3 pl-9 text-body text-ink placeholder:text-faint hover:border-ink-2 focus-visible:border-primary pointer-coarse:min-h-11"
          />
        </div>
        <div className="w-52 shrink-0">
        <Select aria-label="Sort by" value={sort} onChange={(e) => set({ sort: e.target.value === "newest" ? undefined : e.target.value })}>
          {SORTS.map(([v, l]) => (
            <option key={v} value={v}>
              Sort: {l}
            </option>
          ))}
        </Select>
        </div>
        <Button
          variant="secondary"
          aria-label={`Order: ${direction === "asc" ? "ascending" : direction === "desc" ? "descending" : "usual"}. Change it`}
          title={direction === "asc" ? "Ascending" : direction === "desc" ? "Descending" : "Usual order"}
          onClick={() => set({ dir: direction === "asc" ? "desc" : direction === "desc" ? undefined : "asc" })}
        >
          {direction === "asc" ? <ArrowUp className="size-4" aria-hidden /> : direction === "desc" ? <ArrowDown className="size-4" aria-hidden /> : <ArrowDownUp className="size-4" aria-hidden />}
        </Button>
      </div>
      <FilterBar search={search} active={active} counts={counts.data} set={set}>
        {filtered && (
          <Button
            variant="tertiary"
            size="sm"
            className="ml-auto"
            onClick={() => {
              const before = search;
              void navigate({ to: ".", search: (inArchive ? { tab: "archived" } : {}) as never, replace: true });
              toast({ message: "Filters cleared", undo: () => void navigate({ to: ".", search: before as never, replace: true }) });
            }}
          >
            Clear filters
          </Button>
        )}
      </FilterBar>
        </>
      )}

      {inArchive && <p className="mt-4 text-small text-muted">Archived {words.records.toLowerCase()} are left alone until you restore them. Drafts already in your mailbox and published pages stay.</p>}

      {picked.length > 0 && (
        <div className="card mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2" role="region" aria-label="Selected">
          <span className="tnum text-body font-semibold text-ink">{picked.length} selected</span>
          {!readOnly && (
            <>
              <span aria-hidden className="text-faint">·</span>
              <Button size="sm" variant="tertiary" className="text-primary" busy={archive.busy.length > 0} onClick={() => void archive.run(picked, !inArchive).then((done) => done && setPicked([]))}>
                {inArchive ? "Restore" : "Archive"}
              </Button>
              <span className="text-small text-muted">Undo available</span>
              {!inArchive && (
                <>
                  <span aria-hidden className="text-faint">·</span>
                  <Button size="sm" variant="tertiary" busy={bulk.isPending} onClick={() => bulk.mutate()}>
                    Try again
                  </Button>
                  <span aria-hidden className="text-faint">·</span>
                  <Button size="sm" variant="tertiary" onClick={() => setFinding(true)} title={picked.length > MAX_FIND ? `Searches the first ${MAX_FIND} selected` : undefined}>
                    Find more people{picked.length > MAX_FIND ? ` (first ${MAX_FIND})` : ""}
                  </Button>
                </>
              )}
            </>
          )}
          <Button size="sm" variant="tertiary" className="ml-auto" onClick={() => setPicked([])}>
            Clear
          </Button>
        </div>
      )}

      {finding && (
        <FindPeopleDialog
          targets={picked.slice(0, MAX_FIND).map((id) => {
            const row = items.find((r) => r.id === id);
            return { id, name: row?.name ?? row?.domain ?? id };
          })}
          onClose={() => setFinding(false)}
        />
      )}

      <div className="mt-4" aria-live="polite">
        {list.isError ? (
          <ErrorState onRetry={() => void list.refetch()} />
        ) : list.isPending ? (
          <div className="space-y-3">
            {Array.from({ length: 6 }, (_, i) => (
              <Block key={i} className="h-24" />
            ))}
          </div>
        ) : items.length === 0 ? (
          filtered ? (
            phone ? <PhoneZero search={search} active={active} set={set} /> : <Blockers search={search} tab={tab} active={active} set={set} />
          ) : inArchive ? (
            <Empty title="Nothing archived" action={<Button onClick={() => set({ tab: undefined })}>Back to all {words.records.toLowerCase()}</Button>}>
              Archive {a(words.record.toLowerCase())} to set it aside. It waits here until you restore it.
            </Empty>
          ) : archivedHere.data?.total ? (
            <Empty title={`All your ${words.records.toLowerCase()} are archived`} action={<Button onClick={() => set({ tab: "archived" })}>See archived</Button>}>
              Restore one, or add new ones.
            </Empty>
          ) : (
            <Empty
              title={`No ${words.records.toLowerCase()} yet`}
              action={
                // Hide the empty-state Add link for read-only viewers.
                !readOnly && (
                  <Link to="/targets" className={buttonClass("primary")}>
                    Add {words.records.toLowerCase()}
                  </Link>
                )
              }
            >
              Add one by website or name, or let a search find some.
            </Empty>
          )
        ) : (
          <>
            <p className="tnum mb-3 text-small text-muted max-sm:hidden">
              {filtered && `${filterCount} ${filterCount === 1 ? "filter" : "filters"} · `}
              {`${total.toLocaleString()} ${inArchive ? "archived " : ""}${(total === 1 ? words.record : words.records).toLowerCase()}`}
            </p>
            {phone ? (
              <>
                <ul className="space-y-2">
                  {items.map((row) => (
                    <PhoneCard key={row.id} row={row} />
                  ))}
                </ul>
                <div className="mt-4">{pager}</div>
              </>
            ) : (
            <RecordTable
              rows={items}
              dimmed={list.isPlaceholderData}
              footer={pager}
              rowProps={(row) => ({
                readOnly,
                busy: archive.busy.includes(row.id),
                onArchive: () => void archive.run([row.id], !row.archived_at, row.name ?? row.domain).then((done) => done && setPicked((p) => p.filter((x) => x !== row.id))),
                selected: picked.includes(row.id),
                onSelect: (on) => setPicked((p) => (on ? [...p, row.id] : p.filter((x) => x !== row.id))),
              })}
            />
            )}
          </>
        )}
      </div>

    </>
  );
}

/**
 * Zero matches: each filter that blocks with the real number removing it would show, the other
 * statuses that do have matches, and whether the ones looked for are archived.
 */
function Blockers({ search, tab, active, set }: { search: SearchBag; tab: TabKey; active: ActiveFilter[]; set: (c: SearchBag) => void }) {
  const inArchive = tab === "archived";
  const parts: ActiveFilter[] = [
    ...(search.q ? [{ key: "q" as FilterKey, label: String(search.q), off: CLEAR.q }] : []),
    ...(tab !== "all" && !inArchive ? [{ key: "tab" as FilterKey, label: TAB_LABEL[tab], off: CLEAR.tab }] : []),
    ...active,
  ];
  const { words } = useMode();
  const query = listQuery(search);
  const without = useQueries({ queries: parts.map((p) => ({ queryKey: ["companies", "counts", listQuery(search, p.key)], queryFn: () => filterCounts(listQuery(search, p.key)) })) });
  const here = useQuery({ queryKey: ["companies", "counts", query], queryFn: () => filterCounts(query) });
  const archived = useQuery({ queryKey: ["companies", "counts", { ...query, bucket: undefined, archived: true }], queryFn: () => filterCounts({ ...query, bucket: undefined, archived: true }), enabled: !inArchive });
  if (without.some((c) => c.isPending) || here.isPending) return <Block className="h-24" />;

  const ways: { label: string; matches: number; go: () => void }[] = [
    ...parts.map((p, i) => ({ label: `Remove \u2018${p.label}\u2019`, matches: without[i]?.data?.total ?? 0, go: () => set(p.off) })),
    ...(inArchive ? [] : TAB_ORDER.filter((t) => t !== tab && t !== "all" && t !== "archived")).map((t) => ({
      label: `Switch to \u2018${TAB_LABEL[t]}\u2019`,
      matches: tab === "all" ? 0 : (here.data?.buckets[TAB_BUCKET[t] as Schemas["Bucket"]] ?? 0),
      go: () => set({ ...CLEAR.tab, tab: t }),
    })),
    ...(inArchive ? [] : [{ label: "Look in Archived", matches: archived.data?.total ?? 0, go: () => set({ tab: "archived" }) }]),
  ].filter((w) => w.matches > 0);
  const n = parts.length;
  return (
    <div className="card flex flex-wrap items-start gap-x-8 gap-y-4 p-6">
      <div className="min-w-64 flex-1">
        <div className="flex items-center gap-2 text-heading font-semibold text-ink">
          <FilterX className="size-5" aria-hidden /> No {inArchive ? "archived " : ""}
          {words.records.toLowerCase()} match {n === 1 ? "this filter" : `all ${n} filters`}.
        </div>
        <p className="mt-1 text-body text-muted">{ways.length ? "Change one thing to see matches." : "Removing one filter is not enough. Clear them, or try another search."}</p>
      </div>
      <div className="flex min-w-64 flex-1 flex-col items-start gap-2">
        {ways.map((w, i) => (
          <button key={w.label} type="button" onClick={w.go} className={i === 0 ? "min-h-10 rounded-control border border-line-strong bg-surface px-4 text-body font-semibold text-ink hover:bg-surface-2" : "min-h-8 rounded-control px-2 text-body font-semibold text-ink-2 hover:bg-surface-2"}>
            {w.label} to see <span className="tnum">{w.matches}</span> {w.matches === 1 ? "match" : "matches"}
          </button>
        ))}
        {!ways.length && <Button onClick={() => set({ ...NO_FILTERS, tab: inArchive ? "archived" : undefined })}>Clear filters</Button>}
        <Link to="/campaigns" className="inline-flex min-h-8 items-center px-2 text-body font-semibold text-primary hover:underline">
          Widen {words.criteria}
        </Link>
      </div>
    </div>
  );
}

/** Zero matches on a phone: one sentence, Clear filters, and the one filter that was set last to take off. */
function PhoneZero({
  search,
  active,
  set,
}: {
  search: SearchBag;
  active: ActiveFilter[];
  set: (c: SearchBag) => void;
}) {
  const first =
    active[0] ??
    (search.q
      ? { key: "q" as FilterKey, label: String(search.q), off: CLEAR.q }
      : undefined);
  return (
    <div className="card flex flex-col items-center gap-3 p-6 text-center">
      <FilterX className="size-6 text-muted" aria-hidden />
      <h2 className="text-heading font-semibold text-ink">
        Nothing matches these filters
      </h2>
      <p className="text-body text-muted">Take a filter off, or start again.</p>
      <div className="flex w-full flex-col gap-2">
        <Button
          variant="primary"
          onClick={() => set({ ...NO_FILTERS, tab: undefined })}
        >
          Clear filters
        </Button>
        {first && (
          <Button variant="secondary" onClick={() => set(first.off)}>
            Remove {"\u2018"}
            {first.label}
            {"\u2019"}
          </Button>
        )}
      </div>
    </div>
  );
}
