import { cx } from "../lib/cx";

/** The Outbound mark: a loop that closes into an O and an arrow that leaves it. Colours are tokens. */
export function LogoMark({ size = 32, className }: { size?: number; className?: string }) {
  const stroke = size >= 40 ? 7 : 8;
  const common = { strokeWidth: stroke, strokeLinecap: "round", strokeLinejoin: "round" } as const;
  return (
    <svg viewBox="0 0 88 88" width={size} height={size} fill="none" aria-hidden className={cx("shrink-0", className)}>
      <path d={size >= 40 ? "M42 74C25 74 14 62 14 46C14 30 25 18 42 18C52 18 58 22 62 28" : "M42 74C25 74 14 62 14 46C14 30 25 18 42 18"} stroke="var(--primary)" {...common} />
      <path d="M36 52L68 20" stroke="var(--teal)" {...common} />
      <path d="M48 20H68V40" stroke="var(--teal)" {...common} />
    </svg>
  );
}
