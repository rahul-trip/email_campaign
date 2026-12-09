/**
 * The guided tour (Stitch screen 96): the page dimmed, one menu item spotlit with a ring, and a card
 * beside it with an arrow. It opens by itself once per person and mode on this browser, only on Today, after setup
 * and the campaign gate; it can be taken again from the command palette or the account menu.
 * Nothing is stored on the server (web3 did the same).
 */
import { useRouterState } from "@tanstack/react-router";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { cx } from "../lib/cx";
import { setupDone, useSetup } from "../lib/setup";
import { useMode } from "../mode/ModeContext";
import { MOD } from "../app/Palette";
import { here } from "../app/nav";
import { isViewing, useCurrent } from "../app/session";
import { Button } from "../ui/core";
import { TOUR_EVENT as EVENT } from "./start";
import { tourSteps, type TourStep } from "./steps";


const seenKey = (mode: string, userId: string) => `outbound.web4.tour.${mode}.${userId}`;
function seen(key: string): boolean {
  try {
    return localStorage.getItem(key) === "done";
  } catch {
    return true; // cannot remember, so never pop up on every visit
  }
}
function markSeen(key: string) {
  try {
    localStorage.setItem(key, "done");
  } catch {
    /* the tour can still be taken by hand */
  }
}


/** The first element with this name that is on screen (some exist twice: the sidebar and the phone bar). */
function visible(name: string): Element | null {
  for (const el of document.querySelectorAll(`[data-tour="${name}"]`)) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < window.innerHeight && r.left < window.innerWidth) return el;
  }
  return null;
}
const targetOf = (step: TourStep) => step.targets.map(visible).find(Boolean) ?? null;

type Rect = { top: number; left: number; width: number; height: number };
/** The ring sits 4px outside the element and is 2px wide. */
const RING = 6;
const GAP = 14;
const EDGE = 16;
const WIDTH = 360;

type Place = { side: "right" | "above" | "below"; top: number; left: number; width: number; arrow: number };

/** Beside the element if there is room, else above or below it; kept on screen, and off the page heading when it can be. */
function place(r: Rect, height: number): Place {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const width = Math.min(WIDTH, vw - EDGE * 2);
  const ring = { top: r.top - RING, left: r.left - RING, right: r.left + r.width + RING, bottom: r.top + r.height + RING };
  if (ring.right + GAP + width <= vw - EDGE) {
    const center = r.top + r.height / 2;
    const hi = center - 24; // the arrow at least 24px from the card's top
    let top = Math.max(center - 36, center - (height - 24));
    const heading = document.querySelector("main h1")?.getBoundingClientRect();
    if (heading && heading.height > 0) {
      // The heading's subtitle, if any, counts too.
      const sub = document.querySelector("main h1 + p")?.getBoundingClientRect();
      const below = Math.max(heading.bottom, sub?.bottom ?? 0) + 12;
      if (below <= hi) top = Math.max(top, below);
    }
    top = Math.min(Math.max(EDGE, top), vh - height - EDGE);
    return { side: "right", top, left: ring.right + GAP, width, arrow: Math.min(Math.max(16, center - top), height - 16) };
  }
  const center = r.left + r.width / 2;
  const left = Math.min(Math.max(EDGE, center - width / 2), vw - width - EDGE);
  const arrow = Math.min(Math.max(20, center - left), width - 20);
  if (ring.top - GAP - height >= EDGE || ring.top > vh / 2) return { side: "above", top: Math.max(EDGE, ring.top - GAP - height), left, width, arrow };
  return { side: "below", top: Math.min(ring.bottom + GAP, vh - height - EDGE), left, width, arrow };
}

/** The ring around the element, kept 2px inside the window (the phone's bar sits on its edges). */
function ringBox(r: Rect) {
  const top = Math.max(2, r.top - RING);
  const left = Math.max(2, r.left - RING);
  const bottom = Math.min(window.innerHeight - 2, r.top + r.height + RING);
  const right = Math.min(window.innerWidth - 2, r.left + r.width + RING);
  return { top, left, width: right - left, height: bottom - top };
}

const sameRect = (a: Rect | null, b: Rect | null) =>
  Boolean(a && b && Math.abs(a.top - b.top) < 1 && Math.abs(a.left - b.left) < 1 && Math.abs(a.width - b.width) < 1 && Math.abs(a.height - b.height) < 1);

/** Mounted once in the shell's frame. `blocked` while the campaign gate stands in for the pages. */
export function Tour({ blocked }: { blocked: boolean }) {
  const { me, workspace } = useCurrent();
  const { mode, words } = useMode();
  const setup = useSetup();
  const key = seenKey(mode, me.user.id);
  const all = useMemo(() => tourSteps(mode, words, MOD), [mode, words]);
  // The steps whose element is on screen, worked out when the tour starts (and again on resize).
  const [steps, setSteps] = useState<TourStep[] | null>(null);
  const [at, setAt] = useState(0);
  const [rect, setRect] = useState<Rect | null>(null);
  const [height, setHeight] = useState(240);
  const card = useRef<HTMLDivElement>(null);
  const before = useRef<HTMLElement | null>(null);
  const titleId = "tour-title";
  const bodyId = "tour-body";

  const open = steps !== null;
  const step = steps?.[at] ?? null;

  const start = useCallback(() => {
    const found = all.filter((s) => targetOf(s));
    if (!found.length) return;
    before.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setRect(null);
    setAt(0);
    setSteps(found);
  }, [all]);

  const end = useCallback(() => {
    markSeen(key);
    setSteps(null);
    setRect(null);
    // Back to where the person was; if that is gone (a closed menu or palette), to the account menu.
    const was = before.current;
    const back = was?.isConnected && was !== document.body ? was : document.querySelector<HTMLElement>('[data-tour="account-menu"]');
    window.setTimeout(() => back?.focus({ preventScroll: true }), 0);
  }, [key]);

  const next = useCallback(() => {
    if (!steps) return;
    if (at + 1 >= steps.length) end();
    else setAt(at + 1);
  }, [steps, at, end]);
  const back = useCallback(() => setAt((i) => Math.max(0, i - 1)), []);

  // By itself, once: setup done, no gate, not someone else's workspace read-only, not seen here before.
  // Only on Today, where the tour begins: a person who lands on another page is never covered.
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const onToday = here(pathname, `/w/${encodeURIComponent(workspace.slug)}`, "/");
  const ready = onToday && !blocked && !isViewing(workspace) && setupDone(workspace.kind, setup.data);
  useEffect(() => {
    if (!ready || seen(key)) return;
    // Let the menu draw first, so its items can be found.
    const timer = window.setTimeout(start, 600);
    return () => window.clearTimeout(timer);
  }, [ready, key, start]);

  useEffect(() => {
    window.addEventListener(EVENT, start);
    return () => window.removeEventListener(EVENT, start);
  }, [start]);

  // Follow the element: it may move (a banner appears, the window is resized). A step whose
  // element has gone is skipped; when none is left the tour ends.
  useEffect(() => {
    if (!open || !step) return;
    let scrolled = false;
    const measure = () => {
      const el = targetOf(step);
      if (!el) {
        const left = steps!.filter((s) => targetOf(s));
        if (!left.length) return end();
        setSteps(left);
        setAt((i) => Math.min(i, left.length - 1));
        return;
      }
      if (!scrolled) {
        el.scrollIntoView({ block: "nearest", behavior: "auto" });
        scrolled = true;
      }
      const r = el.getBoundingClientRect();
      const nextRect = { top: r.top, left: r.left, width: r.width, height: r.height };
      setRect((prev) => (sameRect(prev, nextRect) ? prev : nextRect));
    };
    measure();
    const timer = window.setInterval(measure, 250);
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    // The sidebar folding moves the page for a moment: measure again when it settles.
    window.addEventListener("transitionend", measure, true);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
      window.removeEventListener("transitionend", measure, true);
    };
  }, [open, step, steps, end]);

  useLayoutEffect(() => {
    const h = card.current?.offsetHeight;
    if (h && Math.abs(h - height) > 1) setHeight(h);
  });

  // Focus goes into the card when it opens and stays on its main button as the steps change.
  useEffect(() => {
    if (!open) return;
    const timer = window.setTimeout(() => card.current?.querySelector<HTMLElement>("[data-tour-next]")?.focus({ preventScroll: true }), 30);
    return () => window.clearTimeout(timer);
  }, [open, at]);

  // The keyboard belongs to the tour while it is open: the page's own shortcuts wait.
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      const inside = card.current?.contains(e.target as Node) ?? false;
      if (e.key === "Tab") {
        const items = [...(card.current?.querySelectorAll<HTMLElement>("button:not([disabled])") ?? [])];
        if (!items.length) return;
        const i = items.indexOf(document.activeElement as HTMLElement);
        if (!inside || (e.shiftKey && i <= 0) || (!e.shiftKey && i === items.length - 1)) {
          e.preventDefault();
          items[e.shiftKey ? items.length - 1 : 0]!.focus();
        }
        return;
      }
      e.stopPropagation();
      if (e.key === "Escape") {
        e.preventDefault();
        end();
      } else if (e.key === "ArrowRight" || e.key === "ArrowDown") {
        e.preventDefault();
        next();
      } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
        e.preventDefault();
        back();
      } else if (e.key === "Enter" && !(inside && (e.target as HTMLElement).closest("button"))) {
        // Enter on Back or Skip presses that button; anywhere else it goes on.
        e.preventDefault();
        next();
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [open, next, back, end]);

  if (!open || !step || !steps) return null;
  const last = at === steps.length - 1;
  const spot = rect ? place(rect, height) : null;

  return (
    <>
      {/* Clicks on the dimmed page do nothing while the tour is open. */}
      <div aria-hidden className="fixed inset-0 z-[60]" />
      <div
        aria-hidden
        className="pointer-events-none fixed z-[61] rounded-xl border-2 border-primary transition-all duration-200"
        style={
          rect
            ? { ...ringBox(rect), boxShadow: "0 0 0 9999px var(--spotlight)" }
            : { inset: 0, borderWidth: 0, borderRadius: 0, background: "var(--spotlight)" }
        }
      />
      <div
        ref={card}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={bodyId}
        className={cx("fixed z-[70] rounded-card border border-line bg-surface p-5 shadow-3", !spot && "invisible")}
        style={spot ? { top: spot.top, left: spot.left, width: spot.width } : { top: 0, left: 0, width: Math.min(WIDTH, window.innerWidth - EDGE * 2) }}
      >
        {spot && (
          <span
            aria-hidden
            className={cx(
              "absolute size-3 rotate-45 border-line bg-surface",
              spot.side === "right" && "-left-[7px] border-b border-l",
              spot.side === "above" && "-bottom-[7px] border-r border-b",
              spot.side === "below" && "-top-[7px] border-t border-l",
            )}
            style={spot.side === "right" ? { top: spot.arrow - 6 } : { left: spot.arrow - 6 }}
          />
        )}
        <div className="flex items-center justify-between gap-3">
          <span className="tnum text-small font-semibold text-ink-2">
            Step {at + 1} of {steps.length}
          </span>
          <span aria-hidden className="flex gap-1.5">
            {steps.map((s, i) => (
              <span key={s.id} className={cx("size-2 rounded-full", i === at ? "bg-primary" : "border border-line-strong")} />
            ))}
          </span>
        </div>
        <div aria-live="polite">
          <h2 id={titleId} className="mt-3 text-heading font-semibold text-ink">
            {step.title}
          </h2>
          <p id={bodyId} className="mt-1.5 text-body text-ink-2">
            {step.body}
          </p>
        </div>
        <div className="mt-5 flex items-center gap-2">
          <Button variant="tertiary" onClick={end} className="-ml-3 mr-auto">
            Skip tour
          </Button>
          {at > 0 && (
            <Button variant="secondary" onClick={back}>
              Back
            </Button>
          )}
          <Button variant="primary" data-tour-next onClick={next}>
            {last ? "Done" : "Next"}
          </Button>
        </div>
      </div>
    </>
  );
}
