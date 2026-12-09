import { Tooltip } from "./Tooltip";
import { hint } from "../lib/hints";
import { cx } from "../lib/cx";

/** A fit above this is hot (docs/PLAN.md decision 50); the server's rule, mirrored in the notices. */
export const HOT_ABOVE = 75;
/** The campaign's minimum fit when it names none. */
export const DEFAULT_MIN_FIT = 60;

export type FitBand = "hot" | "warm" | "cold" | "empty";

export function fitBand(
  score: number | null | undefined,
  minimum: number | null = null,
): FitBand {
  if (score == null) return "empty";
  if (score > HOT_ABOVE) return "hot";
  return score >= (minimum ?? DEFAULT_MIN_FIT) ? "warm" : "cold";
}

const STROKE = {
  hot: "var(--good-dot)",
  warm: "var(--attention-dot)",
  cold: "var(--stopped-dot)",
  empty: "var(--surface-3)",
} as const;
const SIZE = {
  sm: { px: 34, stroke: 4, text: "text-label" },
  lg: { px: 60, stroke: 6, text: "text-heading" },
} as const;

/**
 * The fit score as a ring: the share drawn is score/100, the number sits inside and the label names
 * the band, so colour is never the only signal.
 */
export function FitRing({
  score,
  minimum = null,
  size = "sm",
  className,
  focusable = false,
}: {
  score: number | null | undefined;
  minimum?: number | null;
  size?: "sm" | "lg";
  className?: string;
  focusable?: boolean;
}) {
  const band = fitBand(score, minimum);
  const { px, stroke, text } = SIZE[size];
  const r = (px - stroke) / 2;
  const c = 2 * Math.PI * r;
  const share = score == null ? 0 : Math.max(0, Math.min(1, score / 100));
  const label =
    score == null ? "Fit score: not scored" : `Fit score ${score}, ${band}`;
  return (
    <Tooltip text={hint("fit")}>
      <span
        role="img"
        aria-label={label}
      tabIndex={focusable ? 0 : undefined}
        data-fit-band={band}
        className={cx(
          "relative inline-flex shrink-0 items-center justify-center",
          className,
        )}
        style={{ width: px, height: px }}
      >
        <svg width={px} height={px} className="-rotate-90" aria-hidden>
          <circle
            cx={px / 2}
            cy={px / 2}
            r={r}
            fill="none"
            stroke="var(--surface-3)"
            strokeWidth={stroke}
          />
          {share > 0 && (
            <circle
              cx={px / 2}
              cy={px / 2}
              r={r}
              fill="none"
              stroke={STROKE[band]}
              strokeWidth={stroke}
              strokeLinecap="round"
              strokeDasharray={c}
              strokeDashoffset={c * (1 - share)}
              className="fit-ring-arc"
              style={{ ["--ring-len" as string]: c }}
            />
          )}
        </svg>
        <span
          aria-hidden
          className={cx(
            "tnum absolute leading-none font-semibold",
            text,
            score == null ? "text-muted" : "text-ink",
          )}
        >
          {score ?? "—"}
        </span>
      </span>
    </Tooltip>
  );
}
