import { useQuery } from "@tanstack/react-query";
import { Link, useRouterState } from "@tanstack/react-router";
import { Ellipsis, Hourglass, LoaderCircle, Pause, Plus, Search, TriangleAlert } from "lucide-react";
import { useCallback, useEffect, useState, type ReactElement, type ReactNode } from "react";
import { client, ok } from "../api/client";
import { cx } from "../lib/cx";
import { ago, shortDay } from "../lib/format";
import { useActiveRun, useEngine, nextSearchAt } from "../lib/engine";
import { useUsage } from "../lib/usage";
import { useMode } from "../mode/ModeContext";
import { AccountMenu } from "./AccountMenu";
import { Banner } from "./Banner";
import { Bell } from "./Bell";
import { CampaignGate } from "./gate/CampaignGate";
import { useGate } from "./gate/useGate";
import { initials, ModeTag, type MenuName } from "./menus";
import { badgeText, here, useNav, type NavItem, type NavName } from "./nav";
import { MOD, Palette, Shortcuts, typing } from "./Palette";
import { isViewing, useCurrent } from "./session";
import { useSetup } from "../lib/setup";
import { useMailboxState } from "../lib/mailboxState";
import { buttonClass } from "../ui/core";
import { Tooltip } from "../ui/Tooltip";
import { hint, navHint, type HintKey } from "../lib/hints";
import { Switcher } from "./Switcher";
import { LogoMark } from "../ui/Logo";
import { Tour } from "../tour/Tour";

/** The logo mark, bare, linking to the home page (Today). */
function HomeMark({ phone = false }: { phone?: boolean }) {
  return (
    <Link
      to="/"
      aria-label="Outbound home"
      data-testid={phone ? "logo-phone" : "logo-desktop"}
      className={cx("flex shrink-0 items-center justify-center rounded-md focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary", phone ? "-ml-2 size-11" : "size-9")}
    >
      <LogoMark size={28} />
    </Link>
  );
}

/**
 * One line, never wrapped: running with the next search's time, a search running, waiting its turn,
 * stuck (queued with nothing picking it up), or stopped. Opens Searches.
 */
function EngineChip({ compact = false }: { compact?: boolean }) {
  const engine = useEngine();
  const run = useActiveRun();
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")), refetchInterval: 60_000 });
  if (engine.loading) return compact ? null : <span aria-hidden className="shimmer h-9 w-52 rounded-full" />;
  const chip = "inline-flex min-h-9 items-center gap-2 rounded-full px-2.5 text-small font-medium whitespace-nowrap xl:px-3.5";
  const at = nextSearchAt(auto.data);
  const next = at ? new Date(at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : null;
  const since = run.active?.started_at ?? run.active?.created_at;
  const state: { text: string; look: string; icon: ReactNode } = !engine.running
    ? { text: "Engine stopped", look: "bg-surface-3 text-ink", icon: <Pause className="size-4 text-ink-2" aria-hidden /> }
    : run.stuck
      ? { text: "Engine stuck — needs attention", look: "bg-attention-soft text-attention", icon: <TriangleAlert className="size-4" aria-hidden /> }
      : run.running
        ? { text: `Search running${since ? ` · ${ago(since)}` : ""}`, look: "bg-working-soft text-working", icon: <LoaderCircle className="size-4 animate-spin motion-reduce:animate-none" aria-hidden /> }
        : run.queued
          ? { text: "Engine waiting its turn", look: "border border-line-strong bg-surface text-ink", icon: <Hourglass className="size-4 text-ink-2" aria-hidden /> }
          : { text: `Engine running${next ? ` · next search ${next}` : ""}`, look: "border border-line-strong bg-surface text-ink", icon: <span aria-hidden className="pulse-dot size-2 rounded-full bg-good-dot" /> };
  const tip: HintKey = !engine.running ? "engine.stopped" : run.stuck ? "engine.stuck" : run.running ? "engine.search" : run.queued ? "engine.waiting" : "engine.running";
  // On a phone the chip is its icon alone (its words are its name), and only when something is not normal.
  if (compact) {
    if (engine.running && !run.stuck && !run.running && !run.queued) return null;
    return (
      <Tooltip text={hint(tip)}>
        <Link to="/runs" aria-label={state.text} className={cx("flex size-10 items-center justify-center rounded-full", state.look)}>
          {state.icon}
        </Link>
      </Tooltip>
    );
  }
  return (
    <Tooltip text={hint(tip)}>
      <Link to="/runs" className="inline-flex min-h-6 items-center rounded-full hover:opacity-90">
        <span className={cx(chip, state.look)}>
          {state.icon}
          <span className="sr-only xl:not-sr-only">{state.text}</span>
        </span>
      </Link>
    </Tooltip>
  );
}

/** Shown on every page while no mailbox works: a calm tinted chip with a gently pulsing dot. */
function MailboxChip({ compact = false }: { compact?: boolean }) {
  const state = useMailboxState();
  if (!state || state === "ok") return null;
  const text = state === "none" ? "Mailbox not connected" : "Mailbox needs attention";
  return (
    <Tooltip text={hint("mailbox")}>
      <Link
        to="/settings"
        search={{ tab: "mailboxes" } as never}
        data-testid="mailbox-chip"
        aria-label={text}
        className="inline-flex min-h-9 items-center gap-2 rounded-full bg-attention-soft px-3 text-small font-medium whitespace-nowrap text-attention hover:opacity-90"
      >
        <span aria-hidden className="mailbox-dot size-2 shrink-0 rounded-full bg-attention-dot" />
        {compact ? "Mailbox" : <span>Mailbox<span className="sr-only xl:not-sr-only"> {text.slice(8)}</span></span>}
      </Link>
    </Tooltip>
  );
}

/** AI credits left, with when they renew; opens the plan. */
function Credits() {
  const usage = useUsage();
  const left = usage.data?.credits.remaining_milli;
  if (left == null) return null;
  const renew = usage.data?.period_end ? shortDay(usage.data.period_end) : null;
  return (
    <Tooltip text={hint("credits")}>
      <Link to="/settings" search={{ tab: "plan" } as never} className="tnum inline-flex min-h-9 items-center rounded-lg px-2 text-body whitespace-nowrap text-ink-2 hover:bg-surface-2 hover:text-ink">
        {Math.floor(left / 1000).toLocaleString()}<span className="sr-only xl:not-sr-only xl:ml-1">credits</span>
        {renew && <span className="ml-1 hidden text-small text-muted 2xl:inline">· renew {renew}</span>}
      </Link>
    </Tooltip>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  // Setup and the proof-page editor are full-screen flows of their own: no menu, no banner.
  if (/\/onboarding\/?$/.test(pathname) || /\/leads\/[^/]+\/page\/?$/.test(pathname)) return <>{children}</>;
  return <Frame>{children}</Frame>;
}

/** The top bar's search: opens the command palette, where Enter with nothing chosen searches the records list. */
/**
 * "Add accounts / companies" from any page, as the old top bar had it: opens the add page (one, or a
 * list). Not for read-only viewers, and not for a job seeker until their own setup (sources,
 * profile, search) is done, so their setup comes first.
 */
function AddButton() {
  const { workspace } = useCurrent();
  const { words, mode } = useMode();
  const items = useSetup().data?.items;
  if (isViewing(workspace)) return null;
  if (mode === "job" && (!items || items.some((i) => ["sources", "profile", "campaign"].includes(i.key) && i.status === "missing"))) return null;
  const label = `Add ${words.records.toLowerCase()}`;
  return (
    <Tooltip text={hint("add")}>
      <Link to="/targets" className={buttonClass("secondary", "sm")} aria-label={label}>
        <Plus className="size-4" aria-hidden />
        <span className="hidden lg:inline">{label}</span>
      </Link>
    </Tooltip>
  );
}

function TopSearch({ onOpen }: { onOpen: () => void }) {
  const { words } = useMode();
  return (
    <>
      <button
        type="button"
        onClick={onOpen}
        aria-haspopup="dialog"
        aria-keyshortcuts="Meta+K Control+K"
        className="mr-auto hidden min-h-10 min-w-0 w-full max-w-[420px] flex-1 shrink items-center gap-2.5 rounded-control border border-line-strong bg-surface px-3 text-left text-body text-faint hover:border-ink-2 md:flex"
      >
        <Search className="size-4.5 shrink-0 text-ink-2" aria-hidden />
        <span className="flex-1 truncate">Search {words.records.toLowerCase()} and pages…</span>
        <kbd className="rounded-md border border-line bg-surface-2 px-1.5 font-sans text-label font-semibold text-ink-2">{MOD}K</kbd>
      </button>
      <button
        type="button"
        onClick={onOpen}
        aria-label={`Search ${words.records.toLowerCase()} and pages`}
        className="flex size-10 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2 md:hidden"
      >
        <Search className="size-5" aria-hidden />
      </button>
    </>
  );
}

/** A pulsing dot with a tooltip (hover, keyboard focus; Escape closes). The link around it names it. */
function WarnDot({ text, side = "right" }: { text: string; side?: "right" | "top" }) {
  const [gone, setGone] = useState(false);
  useEffect(() => {
    const close = (e: KeyboardEvent) => e.key === "Escape" && setGone(true);
    const reopen = () => setGone(false);
    window.addEventListener("keydown", close);
    window.addEventListener("mouseover", reopen);
    window.addEventListener("focusin", reopen);
    return () => {
      window.removeEventListener("keydown", close);
      window.removeEventListener("mouseover", reopen);
      window.removeEventListener("focusin", reopen);
    };
  }, []);
  return (
    <span data-testid="nav-warn" className="relative inline-flex">
      <span aria-hidden className="mailbox-dot size-2 rounded-full bg-attention-dot" />
      <span className="sr-only">{text}</span>
      {!gone && (
        <span
          aria-hidden
          data-testid="nav-warn-tip"
          className={cx(
            "pointer-events-none absolute z-50 hidden w-48 whitespace-normal rounded-lg border border-line bg-surface px-2.5 py-1.5 text-small font-medium text-ink shadow-2 group-hover/nav:block group-focus-visible/nav:block",
            side === "right" ? "top-full -right-3 mt-3" : "bottom-full left-1/2 mb-3 -translate-x-1/2",
          )}
        >
          {text}
        </span>
      )}
    </span>
  );
}

function NavLink({ item, current }: { item: NavItem & NavName; current: boolean }) {
  const { mode } = useMode();
  const text = item.hint ?? navHint(mode, item.to);
  const wrap = (el: ReactElement<{ "aria-describedby"?: string }>) => (text && !item.warn ? <Tooltip text={text}>{el}</Tooltip> : el);
  return wrap(
    <Link
      to={item.to}
      aria-current={current ? "page" : undefined}
      data-tour={item.tour}
      className={cx(
        "group/nav relative flex min-h-10 shrink-0 items-center gap-3 rounded-lg px-3 text-body whitespace-nowrap transition-colors duration-150",
        current ? "bg-surface-2 font-semibold text-ink" : "font-medium text-ink-2 hover:bg-surface-2 hover:text-ink",
      )}
    >
      {current && <span aria-hidden className="absolute inset-y-1.5 -left-4 w-[3px] rounded-r-full bg-accent-mode" />}
      <item.icon className="size-4.5 shrink-0" aria-hidden />
      <span className="flex-1">{item.name ? <><span aria-hidden>{item.label}</span><span className="sr-only">{item.name}</span></> : item.label}</span>
      {item.warn && <WarnDot text={item.warn} />}
      {item.badge ? (
        <span
          className={cx(
            "tnum min-w-6 rounded-full px-1.5 text-center text-label leading-6 font-semibold",
            item.tone === "attention" ? "bg-attention-soft text-attention" : "bg-surface-3 text-ink-2",
          )}
        >
          <span aria-hidden>{badgeText(item.badge)}</span>
          <span className="sr-only">{item.badge} {item.waiting ?? "waiting"}</span>
        </span>
      ) : null}
    </Link>,
  );
}

function Frame({ children }: { children: ReactNode }) {
  const { workspace, me } = useCurrent();
  const { mode } = useMode();
  const places = useNav();
  const gate = useGate();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const base = `/w/${encodeURIComponent(workspace.slug)}`;
  // While the gate stands the menu counts nothing; Settings and the brief (and setup) stay open.
  const nav = gate ? places.map((item) => ({ ...item, badge: undefined })) : places;
  const gated = gate && !["/settings", "/campaigns", "/onboarding"].some((to) => here(pathname, base, to));
  // Only one menu open at a time: the switcher (sidebar or phone top bar), the account menu or the bell.
  const [menu, setMenu] = useState<MenuName | null>(null);
  const [palette, setPalette] = useState(false);
  const [shortcuts, setShortcuts] = useState(false);
  const opener = useCallback((name: MenuName) => (open: boolean) => setMenu((m) => (open ? name : m === name ? null : m)), []);
  const switcher = useCallback((open: boolean) => opener("switcher")(open), [opener]);
  // The phone's switcher sits in the top bar; it is a menu of its own so the hidden sidebar one never closes it.
  const phoneSwitcher = useCallback((open: boolean) => opener("phone-switcher")(open), [opener]);
  const account = useCallback((open: boolean) => opener("account")(open), [opener]);
  const bell = useCallback((open: boolean) => opener("bell")(open), [opener]);
  useEffect(() => setMenu(null), [pathname]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setMenu(null);
        setShortcuts(false);
        setPalette((p) => !p);
      } else if (e.key === "?" && !typing(e.target) && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        setPalette(false);
        setShortcuts(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const name = me.user.name || me.user.email;
  return (
    <div className="min-h-screen bg-bg">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60] focus:rounded-md focus:bg-surface focus:px-3 focus:py-2 focus:text-body focus:font-semibold focus:text-ink focus:shadow-2"
      >
        Skip to content
      </a>
      <div aria-hidden className="fixed inset-x-0 top-0 z-50 h-[3px] bg-accent-mode" />
      <div className="pt-[3px] lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
        <aside className="hidden border-r border-line bg-bg lg:sticky lg:top-[3px] lg:flex lg:h-[calc(100vh-3px)] lg:flex-col">
          <div className="border-b border-line px-4 pt-4 pb-4">
            <div className="flex items-center gap-2">
              <HomeMark />
              <div className="min-w-0 flex-1">
                <Switcher open={menu === "switcher"} onOpen={switcher} />
              </div>
            </div>
            <ModeTag mode={mode} className="mt-2" />
          </div>
          <nav aria-label="Main" className="flex flex-1 flex-col gap-1 overflow-y-auto p-4">
            {nav.map((item) => (
              <NavLink key={item.to} item={item} current={here(pathname, base, item.to)} />
            ))}
          </nav>
          <div className="flex items-center gap-3 border-t border-line p-4">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-small font-semibold text-primary-ink">{initials(name)}</span>
            <div className="min-w-0">
              <div className="truncate text-body font-semibold text-ink">{name}</div>
              <div className="truncate text-small text-ink-2">{me.user.email}</div>
            </div>
          </div>
        </aside>
        <div className="min-w-0">
          <header className="sticky top-[3px] z-30 flex h-16 items-center gap-3 border-b border-line bg-bg px-4 sm:px-6 lg:px-8">
            <div className="mr-auto flex min-w-0 items-center gap-1 lg:hidden">
              <HomeMark phone />
              <Switcher open={menu === "phone-switcher"} onOpen={phoneSwitcher} compact />
            </div>
            <TopSearch
              onOpen={() => {
                setMenu(null);
                setPalette(true);
              }}
            />
            {!gated && <AddButton />}
            <div className="hidden shrink-0 xl:block">
              <MailboxChip />
            </div>
            <div className="xl:hidden">
              <MailboxChip compact />
            </div>
            <div className="hidden shrink-0 xl:block">
              <EngineChip />
            </div>
            <div className="xl:hidden">
              <EngineChip compact />
            </div>
            <div className="hidden shrink-0 lg:block">
              <Credits />
            </div>
            <div className="shrink-0"><Bell open={menu === "bell"} onOpen={bell} /></div>
            <div className="shrink-0"><AccountMenu open={menu === "account"} onOpen={account} /></div>
          </header>
          <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1360px] focus:outline-none px-4 pt-6 pb-24 sm:px-6 lg:px-8 lg:pb-6">
            <Banner gated={Boolean(gated)} />
            {gated ? <CampaignGate data={gate} /> : children}
          </main>
        </div>
      </div>
      <TabBar items={nav} pathname={pathname} base={base} />
      <Palette
        open={palette}
        onClose={() => setPalette(false)}
        onShortcuts={() => {
          setPalette(false);
          setShortcuts(true);
        }}
      />
      <Shortcuts open={shortcuts} onClose={() => setShortcuts(false)} />
      <Tour blocked={Boolean(gate)} />
    </div>
  );
}

/**
 * On a phone the menu is a bar at the bottom: the four places people use every day, and More for the
 * rest. The badge counts are the same as the side menu's.
 */
function TabBar({ items, pathname, base }: { items: (NavItem & NavName)[]; pathname: string; base: string }) {
  const main = items.slice(0, 4);
  const more = items.slice(4);
  const inMore = more.some((i) => here(pathname, base, i.to));
  const tab = "relative flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-label font-semibold";
  return (
    <nav aria-label="Tabs" className="fixed inset-x-0 bottom-0 z-40 flex border-t border-line bg-surface lg:hidden">
      {main.map((item) => {
        const current = here(pathname, base, item.to);
        return (
          <Link key={item.to} to={item.to} aria-current={current ? "page" : undefined} data-tour={item.tour} className={cx(tab, current ? "text-ink" : "text-muted")}>
            {current && <span aria-hidden className="absolute inset-x-4 top-0 h-[3px] rounded-b-full bg-accent-mode" />}
            <span className="relative">
              <item.icon className="size-5" aria-hidden />
              {item.badge ? (
                <span
                  className={cx(
                    "tnum absolute -top-1.5 left-3 min-w-4 rounded-full px-1 text-center text-label leading-4",
                    item.tone === "attention" ? "bg-attention-soft text-attention" : "bg-surface-3 text-ink-2",
                  )}
                >
                  <span aria-hidden>{badgeText(item.badge)}</span>
                  <span className="sr-only">{item.badge} {item.waiting ?? "waiting"}</span>
                </span>
              ) : null}
            </span>
            {item.name ? <><span aria-hidden>{item.label}</span><span className="sr-only">{item.name}</span></> : item.label}
          </Link>
        );
      })}
      <details className="group relative flex flex-1">
        <summary data-tour="nav-more" className={cx(tab, "cursor-pointer list-none", inMore ? "text-ink" : "text-muted")}>
          <span className="relative">
            <Ellipsis className="size-5" aria-hidden />
            {items.some((i) => i.warn) && <span aria-hidden className="mailbox-dot absolute -top-1 -right-1.5 size-2 rounded-full bg-attention-dot" />}
          </span>
          More
          {items.some((i) => i.warn) && <span className="sr-only">: {items.find((i) => i.warn)?.warn}</span>}
        </summary>
        <div className="absolute right-2 bottom-full mb-2 w-48 rounded-xl border border-line bg-surface p-1 shadow-2">
          {more.map((item) => (
            <Link key={item.to} to={item.to} className="group/nav flex min-h-11 items-center gap-2.5 rounded-lg px-3 text-body font-medium text-ink-2 hover:bg-surface-2">
              <item.icon className="size-4.5" aria-hidden />
              {item.short ?? item.label}
              {item.warn && <WarnDot text={item.warn} side="top" />}
            </Link>
          ))}
        </div>
      </details>
    </nav>
  );
}
