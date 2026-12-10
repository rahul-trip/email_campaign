import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ThinkingDots } from "../../ui/Thinking";

const EVERY = 5_000;
const GIVE_UP = 5 * 60_000;

/**
 * A note being written again, kept in the list in place. It asks the queue every five seconds
 * for up to five minutes; the new note (or, when the rewrite fails, the earlier note flagged
 * "The rewrite did not finish") replaces it as soon as the queue has it.
 */
export function RewritingNote({ name, onCancel }: { name: string; onCancel?: () => void }) {
  const queryClient = useQueryClient();
  const [late, setLate] = useState(false);
  useEffect(() => {
    const started = Date.now();
    const timer = window.setInterval(() => {
      if (Date.now() - started > GIVE_UP) {
        setLate(true);
        window.clearInterval(timer);
        return;
      }
      void queryClient.invalidateQueries({ queryKey: ["review"] });
    }, EVERY);
    return () => window.clearInterval(timer);
  }, [queryClient]);
  return (
    <div role="status" data-testid="rewriting" className="rounded-card border border-line bg-surface p-5">
      <p className="flex items-center gap-2 text-body font-semibold text-ink">
        {!late && <ThinkingDots />} Rewriting this note. This takes about two minutes.
      </p>
      <p className="mt-1 text-small text-muted">
        {late
          ? `${name}: this is taking longer than usual. Your earlier note comes back on its own if the rewrite does not finish.`
          : `${name}: the new note appears here when it is written. If it cannot be written, your earlier note comes back.`}
      </p>
      {onCancel && (
        <button type="button" onClick={onCancel} className="mt-3 min-h-9 rounded-control border border-line-strong bg-surface px-3 text-small font-semibold text-ink hover:bg-surface-2">
          Stop waiting
        </button>
      )}
    </div>
  );
}
