import { useEffect, useState } from "react";
import { cx } from "../lib/cx";

/** True while the system asks for less motion. Read once and kept current; no timers. */
export function useReducedMotion(): boolean {
  const query = "(prefers-reduced-motion: reduce)";
  const [reduced, setReduced] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const m = window.matchMedia?.(query);
    if (!m) return;
    const on = () => setReduced(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  return reduced;
}

/** Becomes true once `active` has held for `ms`, so a wait under that long shows nothing. */
function useDelayed(active: boolean, ms: number): boolean {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (!active) {
      setShown(false);
      return;
    }
    const t = window.setTimeout(() => setShown(true), ms);
    return () => window.clearTimeout(t);
  }, [active, ms]);
  return active && shown;
}

/** Whole seconds since `active` became true. */
function useElapsed(active: boolean): number {
  const [s, setS] = useState(0);
  useEffect(() => {
    if (!active) return;
    setS(0);
    const t = window.setInterval(() => setS((n) => n + 1), 1000);
    return () => window.clearInterval(t);
  }, [active]);
  return s;
}

/** Three softly pulsing dots; static when motion is reduced. Decorative: the words beside it carry the meaning. */
export function ThinkingDots({ className }: { className?: string }) {
  const reduced = useReducedMotion();
  return (
    <span aria-hidden data-thinking-dots={reduced ? "still" : "moving"} className={cx("inline-flex items-center gap-1", className)}>
      {[0, 1, 2].map((i) => (
        <span key={i} className={cx("size-1.5 rounded-full bg-primary", reduced ? "opacity-70" : "animate-think-dot")} style={reduced ? undefined : { animationDelay: `${i * 0.18}s` }} />
      ))}
    </span>
  );
}

/**
 * The wait for a model or a long job. `steps` are short, specific lines (real phases when the caller
 * knows them): with `at` the line shown is steps[at]; without it they rotate every `every` ms and stop on the last.
 * Shows nothing until the wait passes `delayMs`, and keeps its height so nothing jumps.
 */
export function Thinking({
  active = true,
  steps,
  at,
  every = 4000,
  delayMs = 400,
  showElapsed = false,
  inline = false,
  className,
}: {
  active?: boolean;
  steps: string[];
  at?: number;
  every?: number;
  delayMs?: number;
  showElapsed?: boolean;
  inline?: boolean;
  className?: string;
}) {
  const shown = useDelayed(active, delayMs);
  const reduced = useReducedMotion();
  const elapsed = useElapsed(shown && showElapsed);
  const [i, setI] = useState(0);
  const rotating = shown && at === undefined && steps.length > 1 && !reduced;
  useEffect(() => {
    if (!rotating) return;
    setI(0);
    const t = window.setInterval(() => setI((n) => Math.min(n + 1, steps.length - 1)), every);
    return () => window.clearInterval(t);
  }, [rotating, steps.length, every]);
  const line = steps[Math.min(at ?? i, steps.length - 1)] ?? "";
  return (
    <div role="status" aria-live="polite" data-thinking={shown ? "on" : "off"} className={cx("min-h-6 text-small text-muted", inline ? "inline-flex items-center gap-2" : "flex items-center gap-2.5", className)}>
      {shown && (
        <>
          <ThinkingDots />
          <span>{line}{reduced ? "" : "…"}</span>
          {showElapsed && <span className="tnum text-label text-muted/80">{elapsed}s</span>}
        </>
      )}
    </div>
  );
}
