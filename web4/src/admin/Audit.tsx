import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ChevronDown, Download, Search, X } from "lucide-react";
import { useEffect, useMemo, useState, Fragment } from "react";
import { client, ok, type Schemas } from "../api/client";
import { cx } from "../lib/cx";
import { Button, buttonClass, Empty, PageHeader } from "../ui/core";
import { ChipToggle, Field, Input, Select } from "../ui/form";
import { Gate, Pill } from "./kit";
import { A, useParam } from "./nav";

type Row = Schemas["AuditOut"];
const PAGE = 50;
const PRESETS = [
  { key: "today", label: "Today", days: 0 },
  { key: "7", label: "7 days", days: 7 },
  { key: "30", label: "30 days", days: 30 },
  { key: "custom", label: "Custom", days: -1 },
] as const;

const dayKey = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
/** Where a workspace change came from (the web app or a chat app), when the entry says. */
const channelOf = (data: unknown): string => (data && typeof data === "object" ? String((data as Record<string, unknown>).channel ?? "") : "");
/** What an entry recorded, when it has no before/after table: each value in words, request ids left out. */
const recorded = (data: unknown): [string, string][] =>
  data && typeof data === "object"
    ? Object.entries(data as Record<string, unknown>)
        .filter(([k, v]) => !["request_id", "changes", "channel"].includes(k) && v !== null && v !== "")
        .map(([k, v]) => [k, typeof v === "object" ? JSON.stringify(v) : String(v)])
    : [];
const initials = (name: string) => name.trim().split(/\s+/).slice(0, 2).map((w) => w[0]?.toUpperCase() ?? "").join("") || "?";

function dayTitle(key: string): string {
  const today = new Date();
  const yesterday = new Date(today.getTime() - 86_400_000);
  if (key === dayKey(today)) return "Today";
  if (key === dayKey(yesterday)) return "Yesterday";
  return new Date(`${key}T12:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}

export function AuditPage() {
  const [q, setQ] = useParam("q");
  const [text, setText] = useState(q);
  const [category, setCategory] = useParam("category");
  const [actor, setActor] = useParam("actor");
  const [customer, setCustomer] = useParam("customer");
  const [range, setRange] = useParam("range");
  const [from, setFrom] = useParam("from");
  const [to, setTo] = useParam("to");
  // The search answers as you type; the address follows a moment later so a link keeps it.
  useEffect(() => setText(q), [q]);
  useEffect(() => {
    if (text === q) return;
    const t = window.setTimeout(() => setQ(text), 300);
    return () => window.clearTimeout(t);
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && (e.target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName));
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        document.querySelector<HTMLInputElement>("input[data-audit-search]")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // The window of time: a preset counts back from today; Custom uses From and To.
  const { since, until } = useMemo(() => {
    const preset = PRESETS.find((p) => p.key === range);
    if (preset && preset.days >= 0) {
      const start = new Date();
      start.setHours(0, 0, 0, 0);
      start.setDate(start.getDate() - preset.days);
      return { since: start.toISOString(), until: undefined };
    }
    return { since: from ? new Date(`${from}T00:00:00`).toISOString() : undefined, until: to || undefined };
  }, [range, from, to]);

  const facets = useQuery({ queryKey: ["admin", "audit", "facets"], queryFn: () => ok(client.GET("/api/admin/audit/facets")) });
  const filters = { q: q.trim() || undefined, category: category || undefined, actor: actor || undefined, workspace_id: customer || undefined, since, until };
  const list = useInfiniteQuery({
    queryKey: ["admin", "audit", "page", filters],
    initialPageParam: 0,
    queryFn: ({ pageParam }) => ok(client.GET("/api/admin/audit/page", { params: { query: { ...filters, offset: pageParam, limit: PAGE } } })),
    getNextPageParam: (last, all) => {
      const seen = all.reduce((n, p) => n + p.items.length, 0);
      return seen < last.total ? seen : undefined;
    },
  });
  const [open, setOpen] = useState<Record<string, boolean>>({});

  const filtered = Boolean(q || category || actor || customer || range || from || to);
  const clear = () => {
    setText("");
    [setQ, setCategory, setActor, setCustomer, setRange, setFrom, setTo].forEach((set) => set(""));
  };
  const csvQuery = new URLSearchParams(Object.entries(filters).filter(([, v]) => v).map(([k, v]) => [k, String(v)])).toString();
  const first = list.data?.pages[0];
  const counts = first?.counts ?? {};
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];
  const groups = rows.reduce<{ key: string; items: Row[] }[]>((acc, r) => {
    const key = dayKey(new Date(r.at));
    const last = acc[acc.length - 1];
    if (last?.key === key) last.items.push(r);
    else acc.push({ key, items: [r] });
    return acc;
  }, []);
  // A chip shows when it has entries or is picked, so the row stays short.
  const chips = (facets.data?.categories ?? []).filter(([key]) => (counts[key!] ?? 0) > 0 || category === key);
  const showing = first && `Showing ${rows.length} of ${first.total}`;

  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle="Every change an admin makes, and every time a superadmin opens a workspace."
        actions={
          <a href={`/api/admin/audit.csv${csvQuery ? `?${csvQuery}` : ""}`} className={buttonClass("secondary", "sm")}>
            <Download className="size-4" aria-hidden /> Export CSV
          </a>
        }
      />
      <div className="card mb-4 space-y-3 p-3">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Search the log" className="min-w-64 flex-1">
            {(p) => (
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
                <Input {...p} data-audit-search type="search" value={text} placeholder="Action, note, person or customer" title="Press / to search from anywhere on the page" className="pr-9 pl-9" onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setText("")} />
                <kbd aria-hidden className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 rounded border border-line bg-surface-2 px-1.5 font-mono text-label text-muted">/</kbd>
              </div>
            )}
          </Field>
          <Field label="Who" className="w-48">
            {(p) => (
              <Select {...p} value={actor} onChange={(e) => setActor(e.target.value)}>
                <option value="">Everyone</option>
                {facets.data?.actors.map((a) => <option key={a.id} value={a.id}>{a.name || a.email}</option>)}
              </Select>
            )}
          </Field>
          <Field label="Customer" className="w-48">
            {(p) => (
              <Select {...p} value={customer} onChange={(e) => setCustomer(e.target.value)}>
                <option value="">All customers</option>
                {facets.data?.customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>
            )}
          </Field>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-wrap items-center gap-2 pb-1" role="group" aria-label="Date range">
            {PRESETS.map((p) => (
              <ChipToggle key={p.key} picked={range === p.key} onToggle={() => setRange(range === p.key ? "" : p.key)}>{p.label}</ChipToggle>
            ))}
          </div>
          <Field label="From" className="w-40">{(p) => <Input {...p} type="date" value={from} onChange={(e) => { setRange("custom"); setFrom(e.target.value); }} />}</Field>
          <Field label="To" className="w-40">{(p) => <Input {...p} type="date" value={to} onChange={(e) => { setRange("custom"); setTo(e.target.value); }} />}</Field>
        </div>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Show only">
          {chips.map(([key, label]) => (
            <ChipToggle key={key} picked={category === key} onToggle={() => setCategory(category === key ? "" : key!)}>
              {label} <span className="tnum text-muted">{counts[key!] ?? 0}</span>
            </ChipToggle>
          ))}
          <span role="status" className="ml-auto text-small text-muted">{showing}</span>
          {filtered && (
            <Button variant="tertiary" size="sm" onClick={clear}><X className="size-4" aria-hidden /> Clear all</Button>
          )}
        </div>
      </div>
      <Gate query={list} rows={6}>
        {() =>
          rows.length === 0 ? (
            <Empty title={filtered ? "Nothing recorded for that" : "Nothing recorded yet"} action={filtered ? <Button variant="secondary" onClick={clear}>Clear all</Button> : undefined}>
              {filtered ? "Change or clear the filters." : "Admin changes will show here."}
            </Empty>
          ) : (
            <div className="card">
              {groups.map((g) => (
                <section key={g.key} aria-label={dayTitle(g.key)}>
                  <h2 className="sticky top-0 z-10 flex items-center gap-2 border-b border-line bg-surface-2 px-4 py-2 text-small font-semibold text-ink">
                    {dayTitle(g.key)} <span className="tnum font-normal text-muted">{g.items.length} {g.items.length === 1 ? "entry" : "entries"}</span>
                  </h2>
                  <ul>
                    {g.items.map((r) => (
                      <EntryRow key={r.id} r={r} open={Boolean(open[r.id])} onToggle={() => setOpen({ ...open, [r.id]: !open[r.id] })} />
                    ))}
                  </ul>
                </section>
              ))}
              <div className="flex items-center justify-between gap-3 px-4 py-3">
                <span className="text-small text-muted">{showing}</span>
                {list.hasNextPage && (
                  <Button variant="secondary" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>Show more</Button>
                )}
              </div>
            </div>
          )
        }
      </Gate>
    </>
  );
}

function EntryRow({ r, open, onToggle }: { r: Row; open: boolean; onToggle: () => void }) {
  const name = r.actor_name || r.actor || (r.actor_user_id ? "Deleted account" : "System");
  const at = new Date(r.at);
  const panel = `audit-${r.id}`;
  return (
    <li className="border-b border-line last:border-b-0">
      <div className="flex items-start gap-3 px-4 py-3 hover:bg-surface-2">
        <span aria-hidden className="grid size-8 shrink-0 place-items-center rounded-full bg-primary-soft text-small font-semibold text-primary-on-soft">{initials(name)}</span>
        <button type="button" aria-expanded={open} aria-controls={panel} onClick={onToggle} className="min-w-0 flex-1 rounded-lg text-left">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-semibold text-ink">{name}</span>
            <span className="text-ink">{r.summary}</span>
            {r.destructive && <Pill tone="error">Destructive</Pill>}
          </span>
          {r.note && <span className="mt-0.5 block truncate text-small text-muted">{r.note}</span>}
          <span className="mt-0.5 block truncate text-small text-muted sm:hidden">{r.workspace_id ? r.workspace : "Platform"}</span>
        </button>
        <span className="w-44 shrink-0 truncate text-small max-sm:hidden">
          {r.workspace_id ? (
            <A to="/customers/$id" params={{ id: r.workspace_id }} className="text-primary hover:underline">{r.workspace}</A>
          ) : (
            <span className="text-muted">Platform</span>
          )}
        </span>
        <time dateTime={r.at} className="tnum shrink-0 text-right text-small whitespace-nowrap text-muted">{at.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}</time>
        <button type="button" aria-label={open ? "Hide details" : "Show details"} aria-expanded={open} aria-controls={panel} onClick={onToggle} className="-my-1.5 -mr-2 grid size-9 shrink-0 place-items-center rounded-lg text-muted hover:text-ink">
          <ChevronDown className={cx("size-4 transition-transform duration-150", !open && "-rotate-90")} aria-hidden />
        </button>
      </div>
      {open && (
        <div id={panel} className="space-y-3 bg-surface-2 py-3 pr-4 pl-4 sm:pl-15">
          {(r.changes ?? []).length > 0 && (
            <div>
              <h3 className="mb-1 text-small font-semibold text-ink">What changed</h3>
              <table className="text-small">
                <tbody>
                  {(r.changes ?? []).map((c) => (
                    <tr key={c.field}>
                      <th scope="row" className="py-0.5 pr-4 text-left font-normal text-muted">{c.label}</th>
                      <td className="py-0.5">{c.before} <span aria-hidden>→</span><span className="sr-only">to</span> <span className="font-semibold">{c.after}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div>
            <h3 className="mb-1 text-small font-semibold text-ink">Details</h3>
            <dl className="grid grid-cols-[6rem_1fr] gap-y-0.5 text-small">
              {r.note && (<><dt className="text-muted">Note</dt><dd>{r.note}</dd></>)}
              <dt className="text-muted">Who</dt><dd>{r.actor ? `${r.actor_name ? `${r.actor_name}, ` : ""}${r.actor}` : r.actor_user_id ? "Deleted account" : "System"}</dd>
              {r.target_type && (<><dt className="text-muted">Target</dt><dd>{r.target_type} {r.target_id}</dd></>)}
              <dt className="text-muted">Time</dt><dd>{at.toISOString().replace("T", " ").slice(0, 19)} UTC</dd>
              <dt className="text-muted">Entry</dt><dd className="font-mono">{r.id.slice(-8)}</dd>
              {channelOf(r.data) && (<><dt className="text-muted">Channel</dt><dd>{channelOf(r.data) === "mcp" ? "Chat app" : "Web app"}</dd></>)}
              {(r.changes ?? []).length === 0 &&
                recorded(r.data).map(([k, v]) => (
                  <Fragment key={k}><dt className="text-muted">{k.replaceAll("_", " ")}</dt><dd className="break-words">{v}</dd></Fragment>
                ))}
            </dl>
            {r.workspace_id && (
              <A to="/customers/$id" params={{ id: r.workspace_id }} className="mt-2 inline-flex min-h-8 items-center font-semibold text-primary hover:underline">Open {r.workspace}</A>
            )}
          </div>
        </div>
      )}
    </li>
  );
}
