/**
 * web4's building blocks. Every colour is a token (theme.generated.css), so each piece works in
 * light and dark. Every interactive piece has its states: default, hover, focus, active, loading,
 * disabled, and (for lists) empty and error. Motion is 150-250 ms and stops with "reduce motion".
 */
import { AlertCircle, Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { cx } from "../lib/cx";
import { ThinkingDots } from "./Thinking";

type Variant = "primary" | "secondary" | "tertiary" | "danger";
type Size = "sm" | "md";

const VARIANT: Record<Variant, string> = {
  primary: "bg-primary text-primary-ink hover:bg-primary-hover active:bg-primary-hover",
  secondary: "border border-line-strong bg-surface text-ink hover:bg-surface-2 active:bg-surface-3",
  tertiary: "text-ink-2 hover:bg-surface-2 hover:text-ink active:bg-surface-3",
  danger: "border border-transparent bg-error text-bg hover:opacity-90 active:opacity-80",
};
const SIZE: Record<Size, string> = {
  sm: "min-h-8 gap-1.5 rounded-lg px-3 text-small",
  md: "min-h-10 gap-2 rounded-control px-4 text-body pointer-coarse:min-h-11",
};

/** One primary button per view: everything else is secondary (outlined) or tertiary (text). */
export const buttonClass = (variant: Variant = "secondary", size: Size = "md", className?: string) =>
  cx(
    "inline-flex shrink-0 items-center justify-center font-semibold transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50",
    VARIANT[variant],
    SIZE[size],
    className,
  );

export function Button({
  variant = "secondary",
  size = "md",
  busy,
  ai,
  className,
  children,
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size; busy?: boolean; ai?: boolean }) {
  return (
    <button type={type} className={buttonClass(variant, size, className)} {...props} disabled={busy || props.disabled} aria-busy={busy || undefined}>
      {busy && ai && <ThinkingDots className="mr-2" />}
      {busy && !ai && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Card({ children, className, as: As = "div", ...rest }: { children: ReactNode; className?: string; as?: "div" | "section" | "article" } & Record<string, unknown>) {
  return (
    <As className={cx("card", className)} {...rest}>
      {children}
    </As>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-page font-semibold text-ink">{title}</h1>
        {subtitle && <p className="mt-1 text-body text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export const SectionTitle = ({ children, aside }: { children: ReactNode; aside?: ReactNode }) => (
  <div className="mb-3 flex items-baseline justify-between gap-3">
    <h2 className="text-heading font-semibold text-ink">{children}</h2>
    {aside && <div className="text-small text-muted">{aside}</div>}
  </div>
);

/** A grey block the shape of what will arrive, so the page does not jump when it loads. */
export const Block = ({ className }: { className?: string }) => <div aria-hidden className={cx("shimmer rounded-lg", className)} />;

/** Nothing to show is never a dead end: say why, and offer the way on. */
export function Empty({ title, children, action, level }: { title: string; children?: ReactNode; action?: ReactNode; level?: "h1" | "h2" }) {
  // On a page of its own the message is the page's heading (`level="h1"`); inside a page it is a plain title.
  const Title = level ?? "div";
  return (
    <div className="card flex flex-col items-start gap-2 p-6">
      <Title className="text-heading font-semibold text-ink">{title}</Title>
      {children && <p className="text-body text-muted">{children}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

/** A failed read: what happened in plain words and one way to try again. */
export function ErrorState({ title = "We couldn't load this", onRetry }: { title?: string; onRetry: () => void }) {
  return (
    <div role="alert" className="card flex items-start gap-3 border-error/30 bg-error-soft p-5">
      <AlertCircle className="mt-0.5 size-5 shrink-0 text-error" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="text-body font-semibold text-error">{title}</div>
        <p className="text-small text-ink-2">Nothing was lost. Try again in a moment.</p>
      </div>
      <Button variant="secondary" size="sm" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}
