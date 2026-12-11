import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Ban, Compass, CornerDownLeft, List, MessageSquareText, PanelLeftClose, PanelLeftOpen, Plus, Search, SunMoon, type LucideIcon } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { client, ok } from "../api/client";
import { cx } from "../lib/cx";
import { describe, leadStatus } from "../lib/status";
import { useTheme } from "../lib/theme";
import { useMode } from "../mode/ModeContext";
import { LeadIcon } from "../ui/LeadIcon";
import { useNav } from "./nav";
import { useSidebar } from "./sidebar";
import { isViewing, useCurrent } from "./session";
import { openFeedback } from "../feedback/Feedback";
import { startTour } from "../tour/start";
import { Tooltip } from "../ui/Tooltip";

/** Whether a key press happened while the person was typing, where letters are text, not shortcuts. */
export const typing = (target: EventTarget | null) => {
  const el = target as HTMLElement | null;
  return Boolean(el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName)));
};

const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);
/** The palette's actions run on Option (Alt) and their letter, so a letter typed into the search stays text. */
const ALT = MAC ? "⌥" : "Alt+";
export const MOD = MAC ? "⌘" : "Ctrl+";

/** A dialog on the scrim, opened as a modal so focus stays inside and Escape closes it. */
function Modal({ open, onClose, label, className, children }: { open: boolean; onClose: () => void; label: string; className: string; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-label={label}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onMouseDown={(e) => {
        // A click on the scrim (the dialog element itself, outside its box) closes it.
        if (e.target === e.currentTarget) onClose();
      }}
      className={cx("mx-auto rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim", className)}
    >
      {open && children}
    </dialog>
  );
}

const Kbd = ({ children }: { children: ReactNode }) => (
  <kbd className="inline-flex min-h-6 min-w-6 items-center justify-center gap-1 rounded-md border border-line-strong bg-surface px-1.5 font-sans text-label font-semibold text-ink-2">{children}</kbd>
);

type Row = { id: string; group: "pages" | "records" | "actions"; label: string; detail?: string; domain?: string; icon?: LucideIcon; key?: string; run: () => void };

/**
 * ⌘K: every page, the workspace's records by name or website, and a few actions, all from the keyboard.
 * Enter with nothing chosen searches the records list for what was typed.
 */
export function Palette({ open, onClose, onShortcuts }: { open: boolean; onClose: () => void; onShortcuts: () => void }) {
  return (
    <Modal open={open} onClose={onClose} label="Command palette" className="mt-[12dvh] w-[min(640px,calc(100vw-2rem))]">
      <PaletteBody onClose={onClose} onShortcuts={onShortcuts} />
    </Modal>
  );
}

function PaletteBody({ onClose, onShortcuts }: { onClose: () => void; onShortcuts: () => void }) {
  const { words } = useMode();
  const { workspace, me } = useCurrent();
  const sidebar = useSidebar(me.user.id);
  const navigate = useNavigate();
  const nav = useNav();
  const [, setTheme] = useTheme();
  const [query, setQuery] = useState("");
  const [term, setTerm] = useState("");
  const [active, setActive] = useState(0);
  const listId = useId();
  const q = query.trim().toLowerCase();

  // Ask the server only after a short pause in typing.
  useEffect(() => {
    const timer = window.setTimeout(() => setTerm(query.trim()), 150);
    return () => window.clearTimeout(timer);
  }, [query]);
  const found = useQuery({
    queryKey: ["palette", term],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { q: term, limit: 5 } } })),
    enabled: term.length >= 2,
    staleTime: 10_000,
  });

  const go = (to: string, search?: Record<string, unknown>) => {
    onClose();
    void navigate({ to, search: search as never });
  };
  const switchTheme = () => {
    const dark = document.documentElement.dataset.theme === "dark" || (!document.documentElement.dataset.theme && window.matchMedia("(prefers-color-scheme: dark)").matches);
    setTheme(dark ? "light" : "dark");
    onClose();
  };

  const rows = useMemo<Row[]>(() => {
    const match = (label: string) => !q || label.toLowerCase().includes(q);
    const pages = [...nav, { to: "/compliance", label: "Do not contact", icon: Ban }].filter((p) => match(p.label)).map<Row>((p) => ({ id: `page:${p.to}`, group: "pages", label: p.label, icon: p.icon, run: () => go(p.to) }));
    const records = term.length >= 2 && term === query.trim()
      ? (found.data?.items ?? []).map<Row>((c) => ({
          id: `record:${c.id}`,
          group: "records",
          label: c.name || c.domain,
          domain: c.domain,
          detail: [c.country_code, c.fit_score != null ? `score ${c.fit_score}` : null, describe(leadStatus, c.status, workspace.kind).label].filter(Boolean).join(" · "),
          run: () => go(`/leads/${c.id}`),
        }))
      : [];
    if (query.trim())
      records.push({ id: "records:all", group: "records", label: `Show every ${words.record.toLowerCase()} matching “${query.trim()}”`, icon: List, run: () => go("/leads", { q: query.trim() }) });
    const actions: Row[] = ([
      { id: "action:add", group: "actions", label: `Add ${words.record === "Account" ? "an" : "a"} ${words.record.toLowerCase()}`, icon: Plus, key: "A", run: () => go("/targets") },
      { id: "action:search", group: "actions", label: "Start a search", icon: Search, key: "S", run: () => go("/runs") },
      { id: "action:theme", group: "actions", label: "Switch theme", icon: SunMoon, key: "T", run: switchTheme },
      {
        id: "action:sidebar",
        group: "actions",
        label: sidebar.collapsed ? "Expand sidebar" : "Collapse sidebar",
        icon: sidebar.collapsed ? PanelLeftOpen : PanelLeftClose,
        run: () => {
          onClose();
          sidebar.toggle();
        },
      },
      {
        id: "action:tour",
        group: "actions",
        label: "Take the tour",
        icon: Compass,
        run: () => {
          onClose();
          startTour();
        },
      },
      ...(isViewing(workspace)
        ? []
        : [
            {
              id: "action:feedback",
              group: "actions",
              label: "Send feedback",
              icon: MessageSquareText,
              run: () => {
                onClose();
                openFeedback();
              },
            } satisfies Row,
          ]),
    ] satisfies Row[]).filter((a) => match(a.label));
    return [...pages, ...records, ...actions];
    // `go` and `switchTheme` only close over stable values.
  }, [q, nav, found.data, term, query, words.record, workspace, sidebar.collapsed]);

  // When records come back for what was typed, the best one is chosen, so Enter opens it.
  const ids = rows.map((r) => r.id).join("|");
  useEffect(() => {
    const first = ids.split("|").findIndex((id) => id.startsWith("record:"));
    setActive(first >= 0 && q ? first : 0);
  }, [ids, q]);

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!rows.length) return;
      setActive((i) => (i + (e.key === "ArrowDown" ? 1 : rows.length - 1)) % rows.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      const row = rows[active];
      if (row) row.run();
      else if (query.trim()) go("/leads", { q: query.trim() });
    } else if (e.altKey && /^Key[AST]$/.test(e.code)) {
      e.preventDefault();
      // The actions run on their keys even when what was typed hides their rows.
      if (e.code === "KeyA") go("/targets");
      else if (e.code === "KeyS") go("/runs");
      else switchTheme();
    } else if (e.key === "?" && !query) {
      e.preventDefault();
      onShortcuts();
    }
  };

  useEffect(() => {
    document.getElementById(`${listId}-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [active, listId]);

  const groups: { id: Row["group"]; label: string }[] = [
    { id: "pages", label: "Pages" },
    { id: "records", label: words.records },
    { id: "actions", label: "Actions" },
  ];
  const searching = term.length >= 2 && (found.isFetching || term !== query.trim());

  return (
    <div onKeyDown={onKey}>
      <div className="flex items-center gap-3 border-b border-line px-5">
        <Search className="size-5 shrink-0 text-muted" aria-hidden />
        <input
          autoFocus
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          role="combobox"
          aria-expanded
          aria-controls={listId}
          aria-activedescendant={rows.length ? `${listId}-${active}` : undefined}
          aria-label={`Search pages, ${words.records.toLowerCase()} and actions`}
          placeholder={`Search pages, ${words.records.toLowerCase()} and actions`}
          className="min-h-16 flex-1 bg-transparent text-body-lg text-ink outline-none placeholder:text-faint"
        />
        <Tooltip text="Close"><button type="button" onClick={onClose} aria-label="Close" className="rounded-md">
          <Kbd>Esc</Kbd>
        </button></Tooltip>
      </div>
      <div id={listId} role="listbox" aria-label="Results" className="max-h-[min(28rem,60dvh)] overflow-y-auto py-2">
        {groups.map((g) => {
          const list = rows.map((r, i) => ({ r, i })).filter(({ r }) => r.group === g.id);
          if (g.id === "records" && !list.length) {
            if (searching) return <p key={g.id} role="status" className="px-5 py-3 text-small text-muted">Looking for {words.records.toLowerCase()}…</p>;
            if (found.isError && term.length >= 2) return <p key={g.id} role="alert" className="px-5 py-3 text-small text-error">We couldn't search {words.records.toLowerCase()} just now.</p>;
            if (term.length >= 2 && found.isSuccess)
              return <p key={g.id} className="px-5 py-3 text-small text-muted">No {words.records.toLowerCase()} match “{term}”. Press ↵ to search the full list.</p>;
            return null;
          }
          if (!list.length) return null;
          return (
            <div key={g.id} role="group" aria-label={g.label}>
              <div className="px-5 pt-3 pb-1.5 text-label font-semibold tracking-wide text-muted uppercase">{g.label}</div>
              {list.map(({ r, i }) => {
                const on = i === active;
                const Icon = r.icon;
                return (
                  <div
                    key={r.id}
                    id={`${listId}-${i}`}
                    role="option"
                    aria-selected={on}
                    onMouseMove={() => setActive(i)}
                    onClick={r.run}
                    className={cx("relative flex cursor-pointer items-center gap-3 px-5", r.detail ? "min-h-16 py-2" : "min-h-11", on && "bg-surface-2")}
                  >
                    {on && <span aria-hidden className="absolute inset-y-0 left-0 w-[3px] bg-accent-mode" />}
                    {r.domain && <LeadIcon domain={r.domain} name={r.label} />}
                    {Icon && <Icon className="size-4.5 shrink-0 text-ink-2" aria-hidden />}
                    <span className="min-w-0 flex-1">
                      <span className={cx("block truncate text-body text-ink", r.group === "records" && "font-semibold")}>{r.label}</span>
                      {r.detail && <span className="block truncate text-small text-ink-2">{r.detail}</span>}
                    </span>
                    {on ? (
                      <Kbd>
                        <CornerDownLeft className="size-3" aria-hidden />
                        Open
                      </Kbd>
                    ) : r.key ? (
                      <Kbd>
                        {ALT}
                        {r.key}
                      </Kbd>
                    ) : null}
                  </div>
                );
              })}
            </div>
          );
        })}
        {!rows.length && !searching && !(term.length >= 2) && <p className="px-5 py-6 text-center text-small text-muted">Nothing matches. Press ↵ to search {words.records.toLowerCase()}.</p>}
      </div>
      <div className="flex flex-wrap items-center gap-x-1.5 border-t border-line bg-surface-2 px-5 py-3 text-small text-ink-2">
        <span>↑↓ to move</span>·<span>↵ to open</span>·<span>Esc to close</span>·
        <button type="button" onClick={onShortcuts} className="rounded-sm hover:text-ink hover:underline">
          ? for all shortcuts
        </button>
      </div>
    </div>
  );
}

const SHORTCUTS: { keys: string[]; what: string }[] = [
  { keys: [`${MOD}K`], what: "Open the command palette" },
  { keys: ["J", "K"], what: "Next and previous draft (Approve, Network)" },
  { keys: ["A"], what: "Approve the open draft (Approve)" },
  { keys: [`${MOD}Enter`], what: "Approve while you edit the draft" },
  { keys: [`${ALT}A`, `${ALT}S`, `${ALT}T`], what: "In the palette: add, start a search, switch theme" },
  { keys: ["["], what: "Collapse or expand the sidebar (desktop)" },
  { keys: ["?"], what: "Show this list" },
];

/** Every keyboard shortcut the app has, opened with "?". */
export function Shortcuts({ open, onClose }: { open: boolean; onClose: () => void }) {
  const titleId = useId();
  return (
    <Modal open={open} onClose={onClose} label="Keyboard shortcuts" className="m-auto w-[min(28rem,calc(100vw-2rem))]">
      <div className="p-6">
        <div className="mb-4 flex items-center justify-between">
          <h2 id={titleId} className="text-heading font-semibold text-ink">
            Keyboard shortcuts
          </h2>
          <Tooltip text="Close"><button type="button" onClick={onClose} aria-label="Close" className="rounded-md">
            <Kbd>Esc</Kbd>
          </button></Tooltip>
        </div>
        <dl className="divide-y divide-line">
          {SHORTCUTS.map((s) => (
            <div key={s.what} className="flex items-center justify-between gap-4 py-2.5">
              <dt className="text-body text-ink-2">{s.what}</dt>
              <dd className="flex shrink-0 gap-1">
                {s.keys.map((k) => (
                  <Kbd key={k}>{k}</Kbd>
                ))}
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </Modal>
  );
}
