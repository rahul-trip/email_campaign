/**
 * Pieces every page outside a workspace shares: the logo, a calm centred frame, a password field
 * with a show button, and the plain-words reading of a refused request.
 */
import { Check, Eye, EyeOff, Minus } from "lucide-react";
import { useEffect, useId, useState, type ComponentProps, type ReactNode, type Ref } from "react";
import { ApiProblem } from "../../api/client";
import { cx } from "../../lib/cx";
import { inputClass } from "../../ui/form";

/**
 * The password rule. ONE place on this side; outbound/domain/passwords.py is the other (a test keeps
 * the two limits equal). Existing accounts are never checked against it, only new passwords.
 */
export const MIN_PASSWORD = 8;
export const MAX_PASSWORD = 128;

export type PasswordCheck = { key: string; label: string; met: boolean };

export function passwordChecks(password: string): PasswordCheck[] {
  return [
    { key: "length", label: `${MIN_PASSWORD} to ${MAX_PASSWORD} characters`, met: password.length >= MIN_PASSWORD && password.length <= MAX_PASSWORD },
    { key: "upper", label: "An uppercase letter", met: /\p{Lu}/u.test(password) },
    { key: "lower", label: "A lowercase letter", met: /\p{Ll}/u.test(password) },
    { key: "digit", label: "A number", met: /\p{Nd}/u.test(password) },
    { key: "special", label: "A special character (a space inside counts)", met: /[^\p{L}\p{N}\p{M}]/u.test(password) },
  ];
}

export const passwordMeetsRule = (password: string): boolean => passwordChecks(password).every((c) => c.met);

/** A plain sentence for the polite live region. */
function passwordSummary(checks: PasswordCheck[]): string {
  const left = checks.filter((c) => !c.met);
  return left.length === 0 ? "This password meets every rule." : `Still needed: ${left.map((c) => c.label.toLowerCase()).join(", ")}.`;
}

/** Each rule with a tick or a dash and its words (never colour alone). Unmet rules stay calm until `showProblems`. */
export function PasswordChecklist({ password, showProblems }: { password: string; showProblems: boolean }) {
  const checks = passwordChecks(password);
  return (
    <div className="mt-2">
      <ul className="space-y-0.5 text-small" aria-label="Password rules">
        {checks.map((c) => (
          <li key={c.key} className={cx("flex items-center gap-1.5", c.met ? "text-ink-2" : showProblems ? "text-error" : "text-muted")}>
            {c.met ? <Check className="size-3.5 shrink-0" aria-hidden /> : <Minus className="size-3.5 shrink-0" aria-hidden />}
            <span>
              {c.label}
              <span className="sr-only">{c.met ? " (done)" : " (not yet)"}</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="sr-only" aria-live="polite">
        {password ? passwordSummary(checks) : ""}
      </p>
    </div>
  );
}

/** Where a person asks for an invitation while accounts are by invitation only (the link web3's sign-in shows). */
export const ASK_FOR_INVITATION = "https://thehumanfriend.com/#contact";

/** Set the tab's title while a page is shown. */
export function usePageTitle(title: string) {
  useEffect(() => {
    const before = document.title;
    document.title = `${title} - Outbound`;
    return () => {
      document.title = before;
    };
  }, [title]);
}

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

export const Wordmark = ({ size = 32 }: { size?: number }) => (
  <span className="inline-flex items-center gap-2.5">
    <LogoMark size={size} />
    <span className="text-heading font-bold tracking-tight text-ink">Outbound</span>
  </span>
);

/** A centred card for one task: a form, a confirmation, an explanation. */
export function PublicFrame({ title, subtitle, wide, children }: { title: string; subtitle?: ReactNode; wide?: boolean; children: ReactNode }) {
  usePageTitle(title);
  return (
    <div className="min-h-screen bg-bg-tint">
      <header className="mx-auto flex max-w-3xl items-center px-4 py-5">
        <a href="/" className="inline-flex min-h-11 items-center rounded-lg" aria-label="Outbound, home">
          <Wordmark />
        </a>
      </header>
      <main className={cx("mx-auto px-4 pb-16", wide ? "max-w-3xl" : "max-w-[460px]")}>
        <div className="card animate-rise space-y-5 p-6 motion-reduce:animate-none">
          <div>
            <h1 className="text-title font-semibold text-ink">{title}</h1>
            {subtitle && <p className="mt-1 text-body text-muted">{subtitle}</p>}
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}

/** What a loading page looks like: the shape of the card, never a line of text alone. */
export function FrameLoading({ title }: { title: string }) {
  usePageTitle(title);
  return (
    <div className="min-h-screen bg-bg-tint" role="status" aria-label={title}>
      <div className="mx-auto max-w-3xl px-4 py-5">
        <Wordmark />
      </div>
      <div aria-hidden className="mx-auto max-w-[460px] px-4">
        <div className="card space-y-4 p-6">
          <div className="shimmer h-7 w-2/3 rounded-lg" />
          <div className="shimmer h-10 rounded-lg" />
          <div className="shimmer h-10 rounded-lg" />
        </div>
      </div>
    </div>
  );
}

/** A text link styled as the quiet action under a form. */
export const QuietLink = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} className="inline-flex min-h-8 items-center text-small font-semibold text-primary underline-offset-2 hover:underline pointer-coarse:min-h-11">
    {children}
  </a>
);

/** A password with a show/hide button. The button is not part of the field's name. */
export function PasswordField({
  label,
  value,
  onChange,
  autoComplete,
  hint,
  error,
  inputRef,
  autoFocus,
  rules,
  showProblems,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
  hint?: ReactNode;
  error?: string | null;
  inputRef?: Ref<HTMLInputElement>;
  autoFocus?: boolean;
  /** Show the live checklist for a NEW password; unmet rules turn red after leaving the field or on `showProblems`. */
  rules?: boolean;
  showProblems?: boolean;
}) {
  const id = useId();
  const [left, setLeft] = useState(false);
  const [shown, setShown] = useState(false);
  const note = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-small font-semibold text-ink-2">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          ref={inputRef}
          type={shown ? "text" : "password"}
          autoFocus={autoFocus}
          autoComplete={autoComplete}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onBlur={() => value && setLeft(true)}
          aria-invalid={error ? true : undefined}
          aria-describedby={note}
          className={cx(inputClass, "pr-11")}
        />
        <button
          type="button"
          aria-label={shown ? "Hide password" : "Show password"}
          aria-pressed={shown}
          onClick={() => setShown(!shown)}
          className="absolute top-0 right-0 inline-flex size-10 items-center justify-center rounded-control text-muted hover:text-ink active:bg-surface-3 pointer-coarse:size-11"
        >
          {shown ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
        </button>
      </div>
      {error ? (
        <p id={`${id}-error`} role="alert" className="mt-1 text-small text-error">
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="mt-1 text-small text-muted">
          {hint}
        </p>
      ) : null}
      {rules && <PasswordChecklist password={value} showProblems={left || !!showProblems} />}
    </div>
  );
}

/** A refused request in plain words: the server's own sentence, or what to do for the common cases. */
export function problemMessage(error: unknown): string {
  if (error instanceof ApiProblem) {
    if (error.status === 429) return "Too many tries. Wait a minute, then try again.";
    if (error.status >= 500) return "Something went wrong on our side. Nothing was changed. Try again in a moment.";
    return error.message;
  }
  return "We could not reach the server. Check your connection and try again.";
}

/** The fix for a link that no longer works, in words. */
export const isDeadLink = (error: unknown): boolean => error instanceof ApiProblem && (error.code === "link_invalid" || error.status === 404 || error.status === 410);

/** The ordinary text input, taking a ref so a page can focus the field at fault. */
export const TextInput = ({ className, ...props }: ComponentProps<"input">) => <input className={cx(inputClass, className)} {...props} />;
