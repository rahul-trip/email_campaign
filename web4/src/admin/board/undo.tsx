/**
 * Undo on the notice board: an action takes its rows off the list at once and shows a toast for five
 * seconds. The call is sent only when the toast ends; Undo cancels it and nothing was sent. A second
 * action, leaving the page or closing the tab sends the waiting one at once.
 */
import { Check } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiProblem } from "../../api/client";
import { Button } from "../../ui/core";
import { useToast } from "../../ui/overlay";

export const UNDO_MS = 5000;

export type Deferred = { message: string; ids: string[]; run: () => Promise<unknown> };
type Pending = Deferred & { key: number };

const refused = (error: unknown): string =>
  error instanceof ApiProblem && error.status < 500 && error.message ? error.message : "That did not go through. Try again; nothing was changed.";

/** `queue` an action; `hidden` holds the ids it took off the list until the server has answered. */
export function useUndo(onSent: () => Promise<unknown> | void) {
  const toast = useToast();
  const [pending, setPending] = useState<Pending | null>(null);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const current = useRef<Pending | null>(null);
  const counter = useRef(0);
  const sentRef = useRef(onSent);
  sentRef.current = onSent;

  const unhide = (ids: string[]) =>
    setHidden((all) => {
      const next = new Set(all);
      for (const id of ids) next.delete(id);
      return next;
    });

  const send = useCallback(async (p: Pending) => {
    try {
      await p.run();
    } catch (error) {
      toast({ message: refused(error), tone: "error" });
      unhide(p.ids);
      return;
    }
    try {
      await sentRef.current();
    } finally {
      unhide(p.ids);
    }
  }, [toast]);

  const flush = useCallback(() => {
    const p = current.current;
    if (!p) return;
    current.current = null;
    setPending(null);
    void send(p);
  }, [send]);

  const queue = useCallback(
    (d: Deferred) => {
      flush();
      const p = { ...d, key: ++counter.current };
      current.current = p;
      setHidden((all) => new Set([...all, ...d.ids]));
      setPending(p);
    },
    [flush],
  );

  const undo = useCallback(() => {
    const p = current.current;
    if (!p) return;
    current.current = null;
    setPending(null);
    unhide(p.ids);
  }, []);

  useEffect(() => {
    if (!pending) return;
    const timer = window.setTimeout(flush, UNDO_MS);
    return () => window.clearTimeout(timer);
  }, [pending, flush]);

  // Leaving the page (another console page, or closing the tab) sends what is waiting at once.
  useEffect(() => {
    window.addEventListener("pagehide", flush);
    return () => {
      window.removeEventListener("pagehide", flush);
      const p = current.current;
      current.current = null;
      if (p) void send(p);
    };
  }, [flush, send]);

  return { queue, undo, pending, hidden };
}

/** The toast itself: what was done, Undo, and a bar that runs down the five seconds. */
export function UndoToast({ pending, onUndo }: { pending: Pending | null; onUndo: () => void }) {
  if (!pending) return null;
  return (
    <div className="pointer-events-none fixed bottom-4 left-1/2 z-50 w-[min(28rem,calc(100vw-2rem))] -translate-x-1/2" role="status" aria-live="polite">
      <div key={pending.key} className="pointer-events-auto relative overflow-hidden rounded-xl border border-line-strong bg-surface px-4 py-3 shadow-2">
        <div className="flex items-center gap-3">
          <Check className="size-4 shrink-0 text-good" aria-hidden />
          <span className="min-w-0 flex-1 text-small text-ink">{pending.message}</span>
          <Button variant="tertiary" size="sm" onClick={onUndo}>
            Undo
          </Button>
        </div>
        <span aria-hidden className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-primary" style={{ animation: `countdown ${UNDO_MS}ms linear forwards` }} />
      </div>
    </div>
  );
}
