import { AlertCircle, AlertTriangle, CheckCircle2, Info } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../lib/cx";

type Tone = "info" | "warn" | "error" | "good";

const TONE = {
  info: { icon: Info, box: "border-line bg-surface-2", text: "text-ink" },
  warn: { icon: AlertTriangle, box: "border-attention-dot/40 bg-attention-soft", text: "text-attention" },
  error: { icon: AlertCircle, box: "border-error/30 bg-error-soft", text: "text-error" },
  good: { icon: CheckCircle2, box: "border-good-dot/40 bg-good-soft", text: "text-good" },
} as const;

/** One notice for one thing: an icon, a short title, the plain reason, and at most one action. */
export function Notice({ tone = "info", title, children, action, className }: { tone?: Tone; title: string; children?: ReactNode; action?: ReactNode; className?: string }) {
  const { icon: Icon, box, text } = TONE[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={cx("flex items-start gap-3 rounded-xl border px-4 py-3", box, className)}>
      <Icon className={cx("mt-0.5 size-5 shrink-0", text)} aria-hidden />
      <div className="min-w-0 flex-1">
        <div className={cx("text-body font-semibold", text)}>{title}</div>
        {children && <div className="text-small text-ink-2">{children}</div>}
      </div>
      {action && <div className="shrink-0 self-center">{action}</div>}
    </div>
  );
}
