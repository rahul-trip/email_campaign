import { Flame } from "lucide-react";
import { cx } from "../lib/cx";
import { useSay } from "../lib/words";

/** The fit score as the engine sees it: above 75 a hot lead, with a flame; otherwise cold. */
export function FitBadge({ score, hot, className }: { score: number | null | undefined; hot: boolean; className?: string }) {
  const say = useSay();
  if (score == null) return null;
  return (
    <span
      title={hot ? say("Hot lead: a fit score above 75. Its email always waits for you in Review.", "Best match: a fit score above 75. Its note always waits for you in Notes ready.") : say("Cold lead: a fit score of 75 or lower.", "A fit score of 75 or lower.")}
      className={cx(
        "inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-label font-semibold",
        hot ? "bg-attention-soft text-attention" : "bg-surface-3 text-muted",
        className,
      )}
    >
      {hot && <Flame className="size-3" aria-label={say("Hot", "Best match")} />}
      {score}
      {!hot && say(<span className="sr-only"> (cold)</span>, null)}
    </span>
  );
}
