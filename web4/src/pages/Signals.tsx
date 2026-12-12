import { useInfiniteQuery } from "@tanstack/react-query";
import { Link, Navigate, useNavigate, useSearch } from "@tanstack/react-router";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok } from "../api/client";
import { useMode } from "../mode/ModeContext";
import { Block, Button, buttonClass, Card, Empty, ErrorState, PageHeader, ZeroResults } from "../ui/core";
import { Input } from "../ui/form";
import { FilterMenu, type FilterGroup } from "../ui/FilterMenu";
import { ActiveChips, PhoneControls } from "../ui/phone";
import { usePhone } from "../ui/usePhone";
import { SignalsFilterSheet } from "./signals/PhoneSheet";
import { KIND_LABEL, SignalRow, type Signal } from "./signals/SignalRow";

const PAGE = 25;
const KINDS = Object.keys(KIND_LABEL) as Signal["kind"][];
const AGES = ["7", "30", "90"] as const;
const GROUPS: readonly FilterGroup[] = [
  { key: "kind", label: "Kind", options: KINDS.map((k) => ({ value: k, label: KIND_LABEL[k] })) },
  { key: "since", label: "Newest", options: AGES.map((d) => ({ value: d, label: `Last ${d} days` })) },
];
const pickOf = <T extends string>(allowed: readonly T[], v: unknown): T | undefined => allowed.find((x) => x === String(v));

/**
 * Buying signals across every account: news, triggers, hiring and technology that research noted,
 * newest first. Kind, age and the search live in the address. Only a seller's workspace has this page.
 */
export function SignalsPage() {
  const { mode, words } = useMode();
  const navigate = useNavigate();
  const phone = usePhone();
  const [sheet, setSheet] = useState(false);
  const search = useSearch({ strict: false }) as { kind?: string; since?: string; q?: string };
  const kind = pickOf(KINDS, search.kind);
  const since = pickOf(AGES, search.since);
  const filters = [kind, since].filter(Boolean).length;
  const [q, setQ] = useState(search.q ?? "");
  useEffect(() => {
    const t = window.setTimeout(() => void navigate({ to: ".", search: (s: Record<string, unknown>) => ({ ...s, q: q.trim() || undefined }) as never, replace: true }), 300);
    return () => window.clearTimeout(t);
  }, [q, navigate]);
  const signals = useInfiniteQuery({
    queryKey: ["signals", kind, since, search.q ?? ""],
    queryFn: ({ pageParam }) =>
      ok(client.GET("/api/signals", { params: { query: { kind, since_days: since ? Number(since) : undefined, q: search.q || undefined, limit: PAGE, offset: pageParam } } })),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => {
      const shown = pages.reduce((n, p) => n + p.items.length, 0);
      return shown < last.total ? shown : undefined;
    },
    enabled: mode === "customer",
  });
  if (mode !== "customer") return <Navigate to="/jobs" replace />;

  const first = signals.data?.pages[0];
  const items = signals.data?.pages.flatMap((p) => p.items) ?? [];
  const total = signals.data?.pages.at(-1)?.total ?? 0;
  const setFilters = (change: Record<string, string | undefined>) => void navigate({ to: ".", search: (s: Record<string, unknown>) => ({ ...s, ...change }) as never, replace: true });
  const clearAll = () => {
    setQ("");
    setFilters({ kind: undefined, since: undefined, q: undefined });
  };
  const values = { kind, since };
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
                <Search className="pointer-events-none absolute top-3.5 left-3 size-4 text-faint" aria-hidden />
                <input type="search" aria-label="Search signals or accounts" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search signals" className="min-h-11 w-full rounded-control border border-line-strong bg-surface pr-3 pl-9 text-body text-ink placeholder:text-faint hover:border-ink-2 focus-visible:border-primary" />
              </div>
            }
          />
          <ActiveChips
            chips={GROUPS.flatMap((g) => {
              const v = values[g.key as "kind" | "since"];
              const label = g.options.find((o) => o.value === v)?.label;
              return v && label ? [{ key: g.key, label: `${g.label}: ${label}`, onRemove: () => setFilters({ [g.key]: undefined }) }] : [];
            })}
          />
          <SignalsFilterSheet open={sheet} onClose={() => setSheet(false)} groups={GROUPS} values={values} onChange={setFilters} onClear={() => setFilters({ kind: undefined, since: undefined })} total={first ? total : undefined} />
        </div>
      ) : (
        <>
          <PageHeader title={words.jobs} subtitle="News, triggers, hiring and technology research found at accounts that fit your Ideal Customer Profile (ICP), newest first." />
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <FilterMenu groups={GROUPS} values={values} onApply={setFilters} />
            {filters > 0 && (
              <Button variant="tertiary" size="sm" onClick={clearAll}>
                {filters} {filters === 1 ? "filter" : "filters"} · Clear all
              </Button>
            )}
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search signals or accounts" aria-label="Search signals or accounts" className="w-full sm:ml-auto sm:max-w-64" />
          </div>
        </>
      )}
      {signals.isError ? (
        <ErrorState onRetry={() => void signals.refetch()} />
      ) : !first ? (
        <div className="space-y-2">{[0, 1, 2, 3, 4].map((i) => <Block key={i} className="h-20" />)}</div>
      ) : items.length === 0 ? (
        search.q || filters > 0 ? (
          <ZeroResults
            title="No signals match."
            hint={`${search.q ? `Nothing matches "${search.q}"` : "Nothing"}${filters > 0 ? " with the filters on." : "."}`}
            ways={[{ label: "Show all signals", go: clearAll }]}
          />
        ) : (
          <Empty title="No buying signals yet" action={<Link to="/runs" className={buttonClass("primary")}>Open {words.searches}</Link>}>
            Signals appear here as accounts are researched, such as a funding round, a hire or a tool they adopt.
          </Empty>
        )
      ) : (
        <>
          <Card className="overflow-hidden">
            <ul className="divide-y divide-line">
              {items.map((s, i) => <SignalRow key={`${s.company_id}|${s.kind}|${s.headline}|${i}`} signal={s} />)}
            </ul>
          </Card>
          <div className="mt-4 flex flex-wrap items-center gap-4">
            {signals.hasNextPage && <Button busy={signals.isFetchingNextPage} onClick={() => void signals.fetchNextPage()}>Show more</Button>}
            <span className="tnum text-small text-ink-2">
              Showing {items.length} of {total}
              {first.companies > 0 && ` at ${first.companies} ${first.companies === 1 ? "company" : "companies"}`}
            </span>
          </div>
        </>
      )}
    </>
  );
}
