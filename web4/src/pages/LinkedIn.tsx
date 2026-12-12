import { keepPreviousData, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ArrowDown, ArrowUp, MessageSquare, SlidersHorizontal, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { client, ok } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { NETWORK_HINT_KEY, recordNudge, useChatAppsNudge } from "../lib/chatApps";
import { cx } from "../lib/cx";
import { useMode } from "../mode/ModeContext";
import { Button, buttonClass, Empty, ErrorState, PageHeader, ZeroResults } from "../ui/core";
import { Segmented, Select } from "../ui/form";
import { FilterPill } from "../ui/nav";
import { ActiveChips, PhoneControls, ScrollTabs, SortSheet } from "../ui/phone";
import { usePhone } from "../ui/usePhone";
import { ListRail, ListToggle, useListShown } from "../ui/ListToggle";
import { LINKEDIN_SORTS, LinkedInFilterSheet } from "./linkedin/Phone";
import { countryLabel, groupByCompany, PAGE, STATES, type State } from "./linkedin/data";
import { flag, ResetFilters, SCORE_MIN, SearchField, str, useUrlState, type Bag } from "./linkedin/filters";
import { GRID, Queue, RAIL_GRID, Skeleton } from "./linkedin/Queue";
import { Reader } from "./linkedin/Reader";
import { useWide } from "./review/local";
import { poll } from "../lib/poll";

type Sort = "fit" | "newest" | "company";
const SORTS: { value: Sort; label: string }[] = [
  { value: "fit", label: "Best score" },
  { value: "newest", label: "Newest" },
  { value: "company", label: "Name A to Z" },
];
const FITS = [60, SCORE_MIN, 80, 90];
const COUNTRY_PILLS = 3; // the busiest countries get a pill; the rest are in "More filters"
const TAB_LABEL: Record<State, string> = { drafted: "Drafted", sent: "Sent", skipped: "Skipped" };
type FilterKey = "q" | "hot" | "fit" | "noemail" | "country";

/** The list route's query for the link's filters; `omit` leaves one out (to count what removing it would show). */
const filtersOf = (s: Bag, omit?: FilterKey) => ({
  q: omit === "q" ? undefined : str(s.q),
  hot: omit !== "hot" && flag(s.hot) ? true : undefined,
  min_fit: omit !== "fit" && FITS.includes(Number(s.fit)) ? Number(s.fit) : undefined,
  no_email: omit === "noemail" ? undefined : flag(s.noemail) ? true : s.noemail === false || s.noemail === "false" ? false : undefined,
  country: omit !== "country" && str(s.country)?.length === 2 ? str(s.country)!.toUpperCase() : undefined,
});
const countOf = (state: State, f: ReturnType<typeof filtersOf>) => ok(client.GET("/api/linkedin", { params: { query: { state, ...f, limit: 1 } } })).then((r) => r.total);

/**
 * LinkedIn messages. On the left everyone written to, grouped by company; on the right the chosen
 * person's message. Nothing is sent from here: a person pastes it into LinkedIn. The state, filters
 * and the chosen message are all in the link (`?company=` from a record opens its first person, `?person=` that person).
 */
export function LinkedInPage() {
  const { mode, words } = useMode();
  const { workspace } = useCurrent();
  const queryClient = useQueryClient();
  const wide = useWide();
  const phone = usePhone();
  const listPref = useListShown("linkedin");
  const listShown = !wide || listPref.shown; // hiding the list is for wide screens only
  const [sheet, setSheet] = useState<"filters" | "sort" | null>(null);
  const { search, set } = useUrlState();
  const [limit, setLimit] = useState(PAGE);
  const state: State = STATES.includes(search.state as State) ? (search.state as State) : "drafted";
  const sort: Sort = SORTS.some((o) => o.value === search.sort) ? (search.sort as Sort) : "fit";
  const usual = sort === "company" ? "asc" : "desc";
  const direction = search.dir === "asc" || search.dir === "desc" ? search.dir : usual;
  const f = filtersOf(search);
  const hotWord = mode === "job" ? "Best matches" : "Hot";

  const list = useQuery({
    queryKey: ["linkedin", "page", state, f, sort, direction, limit],
    queryFn: () => ok(client.GET("/api/linkedin", { params: { query: { state, ...f, sort, direction, limit } } })),
    placeholderData: keepPreviousData,
    ...poll.lists,
  });
  // A tab counts every message in its state, never what the filters leave: the menu's badge counts the same.
  const tabCounts = useQueries({ queries: STATES.map((s) => ({ queryKey: ["linkedin", "count", s], queryFn: () => countOf(s, filtersOf({})), staleTime: 15_000 })) });
  const pillOf = (extra: Partial<ReturnType<typeof filtersOf>>) => ({ queryKey: ["linkedin", "pill", state, f, extra], queryFn: () => countOf(state, { ...f, ...extra }), staleTime: 15_000 });
  const [hotCount, fitCount, noEmailCount, hasEmailCount] = useQueries({ queries: [pillOf({ hot: true }), pillOf({ min_fit: f.min_fit ?? SCORE_MIN }), pillOf({ no_email: true }), pillOf({ no_email: false })] });

  // Which countries are in this list, and how many each: read without the country filter.
  const noCountry = filtersOf(search, "country");
  const facet = useQuery({ queryKey: ["linkedin", "facet", state, noCountry], queryFn: () => ok(client.GET("/api/linkedin", { params: { query: { state, ...noCountry, limit: PAGE } } })), staleTime: 15_000, placeholderData: keepPreviousData });
  const found = new Map<string, number>();
  for (const row of facet.data?.items ?? []) {
    const code = row.country_code?.toUpperCase();
    if (code?.length === 2) found.set(code, (found.get(code) ?? 0) + 1);
  }
  if (f.country && !found.has(f.country)) found.set(f.country, 0);
  const codes = [...found.keys()].sort((x, y) => found.get(y)! - found.get(x)!);
  const partial = (facet.data?.total ?? 0) > PAGE; // too many to count from one read: ask for each
  const exact = useQueries({ queries: codes.map((code) => ({ queryKey: ["linkedin", "pill", state, noCountry, code], queryFn: () => countOf(state, { ...noCountry, country: code }), enabled: partial, staleTime: 15_000 })) });
  const countries = codes.map((code, i) => ({ code, count: (partial ? exact[i]?.data : undefined) ?? found.get(code)! }));
  const shownCountries = countries.filter((c, i) => i < COUNTRY_PILLS || c.code === f.country);
  const otherCountries = countries.filter((c) => !shownCountries.includes(c));

  const rows = list.data?.items ?? [];
  const total = list.data?.total ?? 0;
  const groups = groupByCompany(rows);
  const ordered = groups.flatMap((g) => g.rows);
  const picked = str(search.draft);
  const company = str(search.company);
  const person = str(search.person); // from another page: that person's message
  const at = ordered.findIndex((r) => (picked ? r.item.id === picked : person ? r.item.contact_id === person : r.item.company_id === company));
  // A row that left the list (skipped, sent) hands its place to the one that moved up into it.
  const last = useRef(0);
  const index = at >= 0 ? at : picked ? Math.min(last.current, Math.max(0, ordered.length - 1)) : 0;
  const current = ordered[index];
  useEffect(() => {
    if (at >= 0) last.current = at;
  }, [at]);
  const filtered = Boolean(f.q || f.hot || f.min_fit || f.no_email !== undefined || f.country);
  const readOnly = isViewing(workspace);

  const detail = useRef<HTMLDivElement>(null);
  const pick = useCallback((id: string) => set({ draft: id, company: undefined, person: undefined }), []); // eslint-disable-line react-hooks/exhaustive-deps
  const open = (id: string) => {
    pick(id);
    // Stacked on a narrow screen: bring the message into view.
    if (!wide) detail.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  };
  const step = useCallback(
    (by: number) => {
      if (ordered.length) pick(ordered[(index + by + ordered.length) % ordered.length]!.item.id);
    },
    [ordered, index, pick],
  );
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || (e.target as HTMLElement).closest("input, textarea, select, [contenteditable], dialog")) return;
      if (e.key === "j") step(1);
      if (e.key === "k") step(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step]);

  const refresh = () => {
    for (const key of ["linkedin", "companies", "status", "lead", "review", "triage", "connections"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };

  type Pill = { key: FilterKey; label: string; on: boolean; patch: Bag; off: Bag; count: number | undefined; reason: string };
  const hotPill: Pill = { key: "hot", label: `${hotWord} only`, on: Boolean(f.hot), patch: { hot: true }, off: { hot: undefined }, count: hotCount?.data, reason: "None is a strong match right now" };
  const morePills: Pill[] = [
    { key: "fit", label: `Score ${f.min_fit ?? SCORE_MIN}+`, on: Boolean(f.min_fit), patch: { fit: SCORE_MIN }, off: { fit: undefined }, count: fitCount?.data, reason: `None scores ${SCORE_MIN} or more here` },
    { key: "noemail", label: mode === "job" ? "No address" : "No email", on: f.no_email === true, patch: { noemail: true }, off: { noemail: undefined }, count: noEmailCount?.data, reason: "Every one has an address" },
    { key: "noemail", label: mode === "job" ? "Has address" : "Has email", on: f.no_email === false, patch: { noemail: false }, off: { noemail: undefined }, count: hasEmailCount?.data, reason: "None has an address" },
  ];
  const countryPill = (code: string, count: number): Pill => ({ key: "country", label: countryLabel(code), on: f.country === code, patch: { country: code }, off: { country: undefined }, count, reason: "None there right now" });
  const pillButton = (p: Pill) => (
    <FilterPill key={p.label} label={p.label} selected={p.on} count={p.on ? total : (p.count ?? 0)} onToggle={() => set({ ...(p.on ? p.off : p.patch), draft: undefined, company: undefined, person: undefined })} disabledReason={p.reason} />
  );
  const [moreOpen, setMoreOpen] = useState(false);
  const moreUsed = Boolean(f.q || f.min_fit || f.no_email !== undefined || str(search.sort) || str(search.dir));
  const more = moreOpen || moreUsed;
  const active = [
    ...(f.q ? [{ key: "q" as FilterKey, label: `“${f.q}”`, off: { q: undefined } as Bag }] : []),
    ...[hotPill, ...morePills, ...(f.country ? [countryPill(f.country, 0)] : [])].filter((p) => p.on),
  ];
  const blockerCounts = useQueries({ queries: active.map((a) => ({ queryKey: ["linkedin", "without", state, f, a.key], queryFn: () => countOf(state, filtersOf(search, a.key)), enabled: list.isSuccess && total === 0 })) });

  // Skipped has no place on the screen until there is something in it.
  const states = STATES.map((s, i) => ({ value: s, count: tabCounts[i]?.data })).filter((s) => s.value !== "skipped" || state === "skipped" || (s.count ?? 0) > 0);

  const reset = { draft: undefined, company: undefined, person: undefined };
  const phoneTop = (
    <div className="space-y-0.5" data-tour="linkedin-filter">
      <header className="mb-3">
        <h1 className="text-page font-semibold text-ink">{words.linkedin}</h1>
      </header>
      <PhoneControls
        filterCount={active.filter((x) => x.key !== "q").length}
        sortLabel={LINKEDIN_SORTS.find((k) => k.value === sort)?.label ?? "Best score"}
        onFilters={() => setSheet("filters")}
        onSort={() => setSheet("sort")}
        search={<SearchField phone label={`Search ${words.records.toLowerCase()} or people`} placeholder={`Search ${words.records.toLowerCase()}`} />}
      />
      <ScrollTabs
        label="State"
        value={state}
        always={["drafted", "sent"]}
        onChange={(v) => set({ state: v === "drafted" ? undefined : v, ...reset, sort: undefined, dir: undefined })}
        tabs={states.map((s) => ({ value: s.value, label: TAB_LABEL[s.value], count: s.count }))}
      />
      <ActiveChips chips={active.map((x, i) => ({ key: `${x.key}${i}`, label: x.label, onRemove: () => set({ ...x.off, ...reset }) }))} />
    </div>
  );
  const phoneSheets = (
    <>
      <LinkedInFilterSheet
        open={sheet === "filters"}
        onClose={() => setSheet(null)}
        hotWord={hotWord}
        emailWord={mode === "job" ? "address" : "email"}
        fits={FITS}
        countries={countries}
        values={{ hot: Boolean(f.hot), fit: f.min_fit, noEmail: f.no_email, country: f.country }}
        total={list.data ? total : undefined}
        onChange={(change) => set({ ...change, ...reset })}
        onClear={() => set({ hot: undefined, fit: undefined, noemail: undefined, country: undefined, ...reset })}
      />
      <SortSheet
        open={sheet === "sort"}
        onClose={() => setSheet(null)}
        keys={LINKEDIN_SORTS}
        sort={sort}
        direction={direction === usual ? "first" : "second"}
        onSort={(key) => set({ sort: key, dir: undefined, ...reset })}
        onDirection={(d) => set({ dir: d === "first" ? undefined : usual === "asc" ? "desc" : "asc", ...reset })}
      />
    </>
  );

  return (
    <>
      {phone && phoneSheets}
      {phone && phoneTop}
      {!phone && <PageHeader title={words.linkedin} subtitle={mode === "job" ? "Connect with the right people on LinkedIn to grow your network. Copy the note, send it on LinkedIn yourself, then mark it sent." : "Copy the message, send it on LinkedIn yourself, then mark it sent."} />}
      {!phone && <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Segmented
          label="State"
          value={state}
          onChange={(v) => set({ state: v === "drafted" ? undefined : v, draft: undefined, company: undefined, person: undefined, sort: undefined, dir: undefined })}
          options={states.map((s) => ({ value: s.value, label: s.count === undefined ? TAB_LABEL[s.value] : `${TAB_LABEL[s.value]} ${s.count}` }))}
        />
        {!(list.isSuccess && total === 0 && !filtered) && <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filters" data-tour="linkedin-filter">
          {pillButton(hotPill)}
          {shownCountries.map((c) => pillButton(countryPill(c.code, c.count)))}
          <Button variant="tertiary" size="sm" aria-expanded={more} aria-controls="linkedin-more" disabled={moreUsed} onClick={() => setMoreOpen(!moreOpen)}>
            <SlidersHorizontal className="size-4" aria-hidden /> More filters
          </Button>
          {filtered && <ResetFilters keep={["state", "sort", "dir"]} />}
        </div>}
      </div>}
      {!phone && more && (
        <div id="linkedin-more" className="mb-4 flex flex-wrap items-center gap-2">
          <SearchField label={`Search ${words.records.toLowerCase()} or people`} placeholder={`Search ${words.records.toLowerCase()} or people`} />
          <div className="w-48">
            <Select aria-label="Sort by" value={sort} onChange={(e) => set({ sort: e.target.value, draft: undefined, company: undefined, person: undefined })}>
              {SORTS.map((o) => (
                <option key={o.value} value={o.value}>
                  Sort: {o.label}
                </option>
              ))}
            </Select>
          </div>
          <Button
            variant="secondary"
            aria-label={`Order: ${direction === "asc" ? "ascending" : "descending"}. Change it`}
            title={direction === "asc" ? "Ascending" : "Descending"}
            onClick={() => set({ dir: direction === usual ? (usual === "asc" ? "desc" : "asc") : undefined, draft: undefined, company: undefined, person: undefined })}
          >
            {direction === "asc" ? <ArrowUp className="size-4" aria-hidden /> : <ArrowDown className="size-4" aria-hidden />}
          </Button>
          <div className="w-40">
            <Select aria-label="Lowest score" value={f.min_fit === undefined ? "" : String(f.min_fit)} onChange={(e) => set({ fit: e.target.value ? Number(e.target.value) : undefined, draft: undefined, company: undefined, person: undefined })}>
              <option value="">Score: Any</option>
              {FITS.map((n) => (
                <option key={n} value={n}>
                  Score {n}+
                </option>
              ))}
            </Select>
          </div>
          {morePills.map(pillButton)}
          {otherCountries.length > 0 && (
            <div className="w-52">
              <Select aria-label="Other countries" value="" onChange={(e) => set({ country: e.target.value, draft: undefined, company: undefined, person: undefined })}>
                <option value="">Other countries</option>
                {otherCountries.map((c) => (
                  <option key={c.code} value={c.code}>
                    {countryLabel(c.code)} · {c.count}
                  </option>
                ))}
              </Select>
            </div>
          )}
        </div>
      )}

      {list.isError ? (
        <ErrorState onRetry={() => void list.refetch()} />
      ) : !list.data ? (
        <Skeleton />
      ) : groups.length === 0 ? (
        filtered ? (
          <ZeroResults
            title={`No messages match ${active.length === 1 ? "this filter" : `all ${active.length} filters`}.`}
            hint="Take one away to see what is left."
            noun={["message", "messages"]}
            ways={active.map((a, k) => ({ label: `Remove ${a.label}`, matches: blockerCounts[k]?.data ?? undefined, go: () => set({ ...a.off, draft: undefined, company: undefined, person: undefined }) }))}
          />
        ) : state === "drafted" ? (
          <Empty
            title={mode === "job" ? "No one to connect with yet" : "No LinkedIn messages yet"}
            action={
              <Link to="/runs" className={buttonClass("secondary")}>
                See {words.searches.toLowerCase()}
              </Link>
            }
          >
            {mode === "job" ? "Notes appear when research finds a hiring manager on LinkedIn. You send them yourself." : "Messages appear when research finds a contact with a LinkedIn profile. You send them yourself."}
          </Empty>
        ) : (
          <Empty title={state === "sent" ? "Nothing marked as sent yet" : "Nothing skipped"}>{state === "sent" ? "When you paste a message into LinkedIn and mark it as sent, it is listed here." : "A message you skip is kept here, and you can use it again."}</Empty>
        )
      ) : (
        <>
          {state === "drafted" && <ChatAppsHint />}
          <div className={cx(listShown ? GRID : RAIL_GRID, list.isPlaceholderData && "opacity-60")}>
            {!listShown && (
              <ListRail count={groups.length}>
                <ListToggle shown={false} onToggle={listPref.toggle} focusRef={listPref.focusRef} noun={words.records.toLowerCase()} />
              </ListRail>
            )}
            {listShown && <div className="min-w-0">
              <Queue groups={groups} current={current?.item.id} onPick={open} hideButton={wide ? <ListToggle shown onToggle={listPref.toggle} focusRef={listPref.focusRef} controls="linkedin-queue" noun={words.records.toLowerCase()} /> : undefined} />
              {total > rows.length && (
                <div className="mt-3 flex justify-center">
                  <Button variant="secondary" busy={list.isFetching} onClick={() => setLimit(limit + PAGE)}>
                    Show more ({total - rows.length} messages left)
                  </Button>
                </div>
              )}
            </div>}
            <div ref={detail} className="min-w-0 scroll-mt-20">
              {current && <Reader row={current} people={rows.filter((r) => r.item.company_id === current.item.company_id).length} readOnly={readOnly} onChanged={refresh} onRestored={pick} at={index} of={ordered.length} onStep={step} />}
            </div>
          </div>
        </>
      )}
    </>
  );
}

/**
 * One muted line above the messages: the same question asked from a chat app. Only for workspace
 * admins while no chat app or token is connected, only beside messages (never on an empty or error
 * state), and gone for good once dismissed in this browser.
 */
function ChatAppsHint() {
  const { mode } = useMode();
  const { show, dismiss } = useChatAppsNudge(NETWORK_HINT_KEY);
  if (!show) return null;
  const question = mode === "job" ? "Which companies should I reach out to today?" : "Which hot leads should I message today?";
  return (
    <p data-testid="network-chat-hint" className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 text-small text-muted">
      <MessageSquare className="size-4 shrink-0" aria-hidden />
      <span>Ask Claude: “{question}”</span>
      <Link to="/settings" search={{ tab: "chat" } as never} onClick={() => recordNudge("network_hint")} className="inline-flex min-h-8 items-center rounded-md font-semibold text-primary-on-soft hover:underline">
        Connect a chat app
      </Link>
      <button type="button" aria-label="Dismiss the chat app suggestion" onClick={dismiss} className="inline-flex size-8 items-center justify-center rounded-md hover:bg-surface-2 hover:text-ink">
        <X className="size-4" aria-hidden />
      </button>
    </p>
  );
}
