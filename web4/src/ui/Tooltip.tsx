import { cloneElement, useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ReactElement } from "react";
import { createPortal } from "react-dom";

const GAP = 8;
const SHOW_DELAY = 400;
const TOUCH_HOLD = 500;
const TOUCH_SHOW = 3000;

/**
 * A short hint on hover, keyboard focus or a long press (touch). Escape closes it. It is drawn in a
 * portal, fixed to the page, so no sidebar or sheet clips it, and it sits below the control unless
 * there is no room. The control keeps its own accessible name; the hint only describes it
 * (aria-describedby while shown). Words come from `src/lib/hints.ts`.
 */
export function Tooltip({ text, children, side = "bottom", disabled }: { text: string; children: ReactElement<{ "aria-describedby"?: string }>; side?: "top" | "bottom" | "right"; /** Never show (a menu the control opened covers the same ground). */ disabled?: boolean }) {
  const id = useId();
  const anchor = useRef<HTMLSpanElement>(null);
  const tip = useRef<HTMLSpanElement>(null);
  const timer = useRef<number>(0);
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);

  const clear = () => window.clearTimeout(timer.current);
  const show = (delay: number, hideAfter?: number) => {
    clear();
    timer.current = window.setTimeout(() => {
      setOpen(true);
      if (hideAfter) timer.current = window.setTimeout(() => setOpen(false), hideAfter);
    }, delay);
  };
  const hide = useCallback(() => {
    window.clearTimeout(timer.current);
    setOpen(false);
    setPos(null);
  }, []);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  useEffect(() => {
    if (!open) return;
    const key = (e: KeyboardEvent) => e.key === "Escape" && hide();
    window.addEventListener("keydown", key);
    window.addEventListener("scroll", hide, true);
    window.addEventListener("resize", hide);
    return () => {
      window.removeEventListener("keydown", key);
      window.removeEventListener("scroll", hide, true);
      window.removeEventListener("resize", hide);
    };
  }, [open, hide]);

  useLayoutEffect(() => {
    if (!open || !tip.current) return;
    const el = anchor.current?.firstElementChild ?? anchor.current;
    if (!el) return;
    const a = el.getBoundingClientRect();
    const t = tip.current.getBoundingClientRect();
    const vw = document.documentElement.clientWidth;
    if (side === "right") {
      const top = Math.max(8, Math.min(a.top + a.height / 2 - t.height / 2, window.innerHeight - t.height - 8));
      setPos({ left: Math.min(a.right + GAP, vw - t.width - 8), top });
      return;
    }
    const below = a.bottom + GAP + t.height <= window.innerHeight;
    const above = a.top - GAP - t.height >= 0;
    const placeBelow = side === "bottom" ? below || !above : !above && below;
    const top = placeBelow ? a.bottom + GAP : a.top - GAP - t.height;
    const left = Math.max(8, Math.min(a.left + a.width / 2 - t.width / 2, vw - t.width - 8));
    setPos({ left, top });
  }, [open, side, text]);

  // aria-describedby is added to the control only while the hint exists.
  const shown = open && !disabled;
  const child = cloneElement(children, shown ? { "aria-describedby": id } : {});
  return (
    <span
      ref={anchor}
      className="contents"
      onMouseEnter={() => show(SHOW_DELAY)}
      onMouseLeave={hide}
      onFocus={() => show(0)}
      onBlur={hide}
      onTouchStart={() => show(TOUCH_HOLD, TOUCH_SHOW)}
      onTouchEnd={() => window.clearTimeout(timer.current)}
      onTouchMove={hide}
    >
      {child}
      {shown &&
        createPortal(
          <span
            ref={tip}
            id={id}
            role="tooltip"
            data-testid="tooltip"
            style={{ position: "fixed", left: pos?.left ?? 0, top: pos?.top ?? 0, visibility: pos ? "visible" : "hidden" }}
            className="pointer-events-none z-[100] max-w-64 rounded-lg border border-line bg-surface px-2.5 py-1.5 text-small font-medium text-ink shadow-2"
          >
            {text}
          </span>,
          document.body,
        )}
    </span>
  );
}
