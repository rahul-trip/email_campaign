/**
 * The Events half of the staff Activity page: filters that live in the address, group chips with
 * counts, rows grouped by day that open to their properties and details. Figures:
 * GET /api/admin/activity/page and /facets.
 */
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { cx } from "../../lib/cx";
import { DICTIONARY } from "../../mode/dictionary";
import { Block, Button, Empty, ErrorState } from "../../ui/core";
import { Field, Input, inputClass, Segmented, Select } from "../../ui/form";
import { Pill } from "../kit";
import { A } from "../nav";
import { CHANNEL_WORDS, clock, dateText, initials, localDayKey, startOfDay, useUrl, utcStamp, weekdayDate } from "./helpers";

type Row = Schemas["ActivityRowOut"];
const PAGE = 50;
const PERIODS = [
  { value: "today", label: "Today" },
  { value: "7", label: "7 days" },
  { value: "30", label: "30 days" },
  { value: "custom", label: "Custom" },
] as const;
type Period = (typeof PERIODS)[number]["value"];

/** The events' window from the period control. Whole local days, so the query key stays steady. */
export function windowOf(period: Period, from: string, to: string): { since?: string; until?: string } {
  const today = startOfDay(new Date());
  const back = (n: number) => new Date(today.getFullYear(), today.getMonth(), today.getDate() - n).toISOString();
  if (period === "today") return { since: today.toISOString() };
  if (period === "7") return { since: back(6) };
  if (period === "30") return { since: back(29) };
  const day = (s: string, plus = 0) => {
    const [y, m, d] = s.split("-").map(Number);
    return new Date(y!, m! - 1, d! + plus).toISOString();
  };
  return { since: from ? day(from) : undefined, until: to ? day(to, 1) : undefined };
}

function dayTitle(key: string): string {
  const d = new Date(`${key}T12:00:00`);
  const diff = Math.round((startOfDay(new Date()).getTime() - startOfDay(d).getTime()) / 86400000);
  const prefix = diff === 0 ? "Today · " : diff === 1 ? "Yesterday · " : "";
  return `${prefix}${weekdayDate(d)}`.toUpperCase();
}

function EventRow({ row, open, toggle, onPerson }: { row: Row; open: boolean; toggle: () => void; onPerson: (id: string) => void }) {
  const person = row.user_name || row.user_email || "Deleted account";
  const panel = `event-${row.id}`;
  return (
    <li className="border-b border-line last:border-0">
      <button type="button" aria-expanded={open} aria-controls={panel} onClick={toggle} className="flex min-h-14 w-full items-center gap-3 px-2 py-2 text-left hover:bg-surface-2 max-sm:flex-wrap">
        <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-primary-soft text-label font-semibold text-primary-on-soft">{initials(person)}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-body text-ink"><span className="font-semibold">{person}</span> <span className="text-ink-2">{row.label}</span></span>
          <span className="block truncate text-small text-muted">{row.workspace_name ?? "No customer"}</span>
        </span>
        <Pill tone="muted">{CHANNEL_WORDS[row.channel] ?? row.channel}</Pill>
        <span className="tnum w-12 shrink-0 text-right text-small text-muted">{clock(row.occurred_at)}</span>
        <ChevronDown aria-hidden className={cx("size-4 shrink-0 text-muted transition-transform duration-150", open && "rotate-180")} />
      </button>
      {open && (
        <div id={panel} className="grid gap-4 bg-surface-2 px-4 py-3 text-small md:grid-cols-2">
          <div>
            <h4 className="mb-1.5 text-label font-semibold uppercase tracking-wide text-muted">Properties</h4>
            {row.properties_labelled.length === 0 ? <p className="text-muted">No extra details.</p> : (
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
                {row.properties_labelled.map((p) => (<div key={p.key} className="contents"><dt className="text-muted">{p.label}</dt><dd className="text-ink">{p.value}</dd></div>))}
              </dl>
            )}
          </div>
          <div>
            <h4 className="mb-1.5 text-label font-semibold uppercase tracking-wide text-muted">Details</h4>
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
              <dt className="text-muted">Person</dt><dd className="text-ink">{person}</dd>
              <dt className="text-muted">Customer</dt><dd className="text-ink">{row.workspace_name ?? "None"}</dd>
              <dt className="text-muted">Channel</dt><dd className="text-ink">{CHANNEL_WORDS[row.channel] ?? row.channel}</dd>
              <dt className="text-muted">Time</dt><dd className="text-ink">{utcStamp(row.occurred_at)}</dd>
              <dt className="text-muted">Event</dt><dd className="break-all text-ink">{row.event}</dd>
              <dt className="text-muted">Event id</dt><dd className="break-all text-ink">{row.id}</dd>
            </dl>
            <div className="mt-3 flex flex-wrap gap-4">
              {row.workspace_id && <A to="/customers/$id" params={{ id: row.workspace_id }} className="font-semibold text-primary hover:underline">Open {row.workspace_name} →</A>}
              {row.user_id && <button type="button" onClick={() => onPerson(row.user_id!)} className="font-semibold text-primary hover:underline">See everything {row.user_name || row.user_email} did →</button>}
            </div>
          </div>
        </div>
      )}
    </li>
  );
}

export default function EventsSection() {
  const [get, patch] = useUrl();
  const q = get("q");
  const who = get("who");
  const customer = get("customer");
  const wtype = get("wtype");
  const channel = get("channel");
  const group = get("group");
  const staff = get("staff") === "1";
  const period = get("edays", "7") as Period;
  const from = get("from");
  const to = get("to");
  const [typed, setTyped] = useState(q);
  const [openId, setOpenId] = useState<string | null>(null);
  const search = useRef<HTMLInputElement>(null);

  useEffect(() => setTyped(q), [q]);
  useEffect(() => {
    const id = window.setTimeout(() => typed !== q && patch({ q: typed }), 300);
    return () => window.clearTimeout(id);
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && t && !/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) && !t.isContentEditable) {
        e.preventDefault();
        search.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const facets = useQuery({ queryKey: ["admin", "activity-facets"], queryFn: () => ok(client.GET("/api/admin/activity/facets")), staleTime: 60_000 });
  const range = useMemo(() => windowOf(period, from, to), [period, from, to]);
  const filters = {
    q: q || undefined, user_id: who || undefined, workspace_id: customer || undefined,
    kind: (wtype || undefined) as Schemas["WorkspaceKind"] | undefined,
    channel: (channel || undefined) as Row["channel"] as never,
    include_staff: staff || undefined, ...range,
  };
  const events = useInfiniteQuery({
    queryKey: ["admin", "activity-page", filters, group],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => ok(client.GET("/api/admin/activity/page", { params: { query: { ...filters, group: group || undefined, offset: pageParam, limit: PAGE } } })),
    getNextPageParam: (last) => (last.offset + last.items.length < last.total ? last.offset + last.items.length : undefined),
  });
  const pages = events.data?.pages ?? [];
  const rows = pages.flatMap((p) => p.items);
  const total = pages[0]?.total ?? 0;
  const counts = pages[0]?.counts ?? {};
  const all = Object.values(counts).reduce((a, b) => a + b, 0);
  const groups = facets.data?.groups ?? [];
  const filtered = Boolean(q || who || customer || wtype || channel || group || staff);
  const byDay = useMemo(() => {
    const m = new Map<string, Row[]>();
    for (const r of rows) m.set(localDayKey(r.occurred_at), [...(m.get(localDayKey(r.occurred_at)) ?? []), r]);
    return [...m.entries()];
  }, [rows]);
  const clear = () => { setTyped(""); patch({ q: "", who: "", customer: "", wtype: "", channel: "", group: "", staff: "" }); };
  const person = (id: string) => { patch({ who: id }); search.current?.scrollIntoView({ block: "center" }); };

  return (
    <section aria-labelledby="events-h" role="region" className="card p-5">
      <h2 id="events-h" className="mb-4 text-heading font-semibold text-ink">Events</h2>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Field label="Search events" className="min-w-56 flex-1">
          {(p) => <input {...p} ref={search} className={inputClass} type="search" value={typed} onChange={(e) => setTyped(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { setTyped(""); patch({ q: "" }); } }} placeholder="Press / to search a person, customer or event" />}
        </Field>
        <Field label="Who">
          {(p) => <Select {...p} value={who} onChange={(e) => patch({ who: e.target.value })}><option value="">Anyone</option>{(facets.data?.people ?? []).map((u) => <option key={u.id} value={u.id}>{u.name || u.email}</option>)}</Select>}
        </Field>
        <Field label="Customer">
          {(p) => <Select {...p} value={customer} onChange={(e) => patch({ customer: e.target.value })}><option value="">All customers</option>{(facets.data?.customers ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select>}
        </Field>
        <Field label="Workspace type">
          {(p) => <Select {...p} value={wtype} onChange={(e) => patch({ wtype: e.target.value })}><option value="">Both</option><option value="seller">{DICTIONARY.customer.name}</option><option value="job_seeker">{DICTIONARY.job.name}</option></Select>}
        </Field>
        <Field label="Channel">
          {(p) => <Select {...p} value={channel} onChange={(e) => patch({ channel: e.target.value })}><option value="">All</option>{(facets.data?.channels ?? []).map((c) => <option key={c} value={c}>{CHANNEL_WORDS[c] ?? c}</option>)}</Select>}
        </Field>
      </div>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <Segmented label="Events period" value={period} onChange={(v) => patch({ edays: v === "7" ? "" : v })} options={PERIODS} />
        {period === "custom" && (
          <>
            <Field label="From">{(p) => <Input {...p} type="date" value={from} max={to || undefined} onChange={(e) => patch({ from: e.target.value })} />}</Field>
            <Field label="To">{(p) => <Input {...p} type="date" value={to} min={from || undefined} onChange={(e) => patch({ to: e.target.value })} />}</Field>
            <p className="min-h-10 content-center text-small text-muted" aria-live="polite">{from ? dateText(from) : "Any time"} to {to ? dateText(to) : "now"}</p>
          </>
        )}
        <label className="flex min-h-10 items-center gap-2 text-body text-ink">
          <input type="checkbox" className="size-4 accent-primary" checked={staff} onChange={(e) => patch({ staff: e.target.checked ? "1" : "" })} /> Include staff
        </label>
      </div>
      <div role="group" aria-label="Show only" className="mb-3 flex flex-wrap gap-2">
        {[["", "All", all] as const, ...groups.map(([key, label]) => [key!, label!, counts[key!] ?? 0] as const)].map(([key, label, n]) => (
          <button key={key || "all"} type="button" aria-pressed={group === key} onClick={() => patch({ group: key })} className={cx("min-h-8 rounded-full border px-3 text-small font-semibold", group === key ? "border-primary-line bg-primary-soft text-primary-on-soft" : "border-line bg-surface text-ink-2 hover:bg-surface-2")}>
            {label} <span className="tnum font-normal">{n.toLocaleString()}</span>
          </button>
        ))}
      </div>
      <div className="mb-2 flex items-center justify-between text-small text-muted" role="status">
        <span>{events.data ? `Showing ${rows.length.toLocaleString()} of ${total.toLocaleString()} events` : "Loading events"}</span>
        {filtered && <button type="button" onClick={clear} className="font-semibold text-primary hover:underline">Clear all</button>}
      </div>
      {events.isError ? (
        <ErrorState onRetry={() => void events.refetch()} />
      ) : !events.data ? (
        <div role="status" aria-label="Loading" className="space-y-2">{Array.from({ length: 5 }, (_, i) => <Block key={i} className="h-12 w-full" />)}</div>
      ) : rows.length === 0 ? (
        <Empty title="Nothing recorded for that">Change or clear the filters.</Empty>
      ) : (
        <>
          {byDay.map(([key, list]) => (
            <div key={key} className="mb-2">
              <h3 className="flex justify-between border-b border-line px-2 py-1.5 text-label font-semibold tracking-wide text-muted"><span>{dayTitle(key)}</span><span>{list.length} {list.length === 1 ? "event" : "events"}</span></h3>
              <ul>{list.map((r) => <EventRow key={r.id} row={r} open={openId === r.id} toggle={() => setOpenId(openId === r.id ? null : r.id)} onPerson={person} />)}</ul>
            </div>
          ))}
          <div className="mt-3 flex items-center justify-between text-small text-muted">
            <span>{events.hasNextPage ? `Showing the latest ${rows.length} events` : "That is everything"}</span>
            {events.hasNextPage && <Button variant="secondary" onClick={() => void events.fetchNextPage()} disabled={events.isFetchingNextPage}>Show {PAGE} more</Button>}
          </div>
        </>
      )}
    </section>
  );
}
