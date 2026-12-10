/** The full-screen frame both flows share: top bar, a five-step strip, the step, and one forward button. */
import { useIsMutating } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { AlertTriangle, ArrowLeft, Check, CloudCheck, X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { cx } from "../../lib/cx";
import { ModeBadge, StatusBadge } from "../../ui/badges";
import { Button, buttonClass } from "../../ui/core";
import { Field } from "../../ui/form";
import { useCurrent } from "../../app/session";
import { useSavedStamp, useSkip } from "./store";
import { useSetup } from "../../lib/setup";
import { Tooltip } from "../../ui/Tooltip";

export type StepDef = { id: number; name: string; hint?: string; /** One line for the Welcome screen. */ about?: string };

const clock = (d: Date) => d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });

export function OnboardingFrame({ steps, step, reach, onGoto, children, rail }: { steps: StepDef[]; step: number; /** The furthest step a person may open: the first not done. */ reach: number; onGoto: (step: number) => void; children: ReactNode; rail?: ReactNode }) {
  const saved = useSavedStamp();
  const heading = useRef<HTMLDivElement>(null);
  // A new step starts at its top, with the keyboard on its name.
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, [step]);
  // While a save is on its way, leaving the page asks first.
  const saving = useIsMutating() > 0;
  useEffect(() => {
    if (!saving) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [saving]);
  const current = steps.find((s) => s.id === step);
  return (
    <div className="min-h-screen bg-bg text-ink">
      <header className="sticky top-0 z-20 border-t-[3px] border-t-accent-mode border-b border-line bg-surface">
        <TopBarRow saved={saved} />
        <nav aria-label="Setup steps" className="mx-auto max-w-6xl px-4 pb-3">
          <ol className="flex items-center gap-2 sm:grid sm:grid-cols-5 sm:gap-4">
            {steps.map((s) => {
              const here = s.id === step;
              const done = s.id < reach;
              const open = s.id <= reach || here;
              return (
                <li key={s.id} className={cx("min-w-0", here ? "flex-1" : "shrink-0 sm:shrink")}>
                  <button
                    type="button"
                    disabled={!open}
                    aria-current={here ? "step" : undefined}
                    onClick={() => onGoto(s.id)}
                    className={cx("group block min-h-8 w-full text-left disabled:cursor-not-allowed pointer-coarse:min-h-11")}
                  >
                    <span className="flex items-center gap-2">
                      <span
                        className={cx(
                          "tnum inline-flex size-7 shrink-0 items-center justify-center rounded-full text-label font-semibold",
                          here ? "bg-primary text-primary-ink" : done ? "bg-good-soft text-good" : "bg-surface-3 text-ink-2",
                        )}
                      >
                        {done && !here ? <Check className="size-4" aria-hidden /> : s.id}
                      </span>
                      <span className={cx("min-w-0 truncate text-small font-semibold", here ? "text-ink" : open ? "text-ink-2 group-hover:text-ink" : "text-faint", !here && "hidden sm:inline")}>
                        {s.name}
                        {s.hint && <span className="sr-only">{s.hint}</span>}
                      </span>
                      <span className="sr-only">{here ? "(current step)" : done ? "(done)" : open ? "" : "(not open yet)"}</span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>
      </header>
      <main className={cx("mx-auto grid max-w-6xl gap-6 px-4 py-6 pb-40 sm:pb-28", rail ? "lg:grid-cols-[minmax(0,1fr)_20rem]" : "")}>
        <div className="min-w-0">
          <div ref={heading} tabIndex={-1} className="mb-1 text-label font-semibold text-muted outline-none">
            Step {step} of {steps.length}
          </div>
          <span className="sr-only">{current?.name}</span>
          {children}
        </div>
        {rail && <aside aria-label="Guidance" className="min-w-0 lg:sticky lg:top-32 lg:self-start">{rail}</aside>}
      </main>
    </div>
  );
}

/** Logo, mode, workspace; then, on the right, the saved stamp (steps only) and "Finish later" (never on the last screen). */
function TopBarRow({ saved, finishLater = true }: { saved?: Date | null | false; finishLater?: boolean }) {
  const { workspace } = useCurrent();
  // A repeated setup leads every page here, so "Finish later" would only come back: it ends the repeat.
  const reopened = useSetup().data?.reopened === true;
  const { skip, busy } = useSkip();
  return (
    <div className="mx-auto flex min-h-14 max-w-6xl flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2">
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" className="size-7" />
        <span className="hidden text-heading font-semibold sm:inline">Outbound</span>
        <ModeBadge />
        <span aria-hidden className="mx-1 hidden h-5 w-px bg-line-strong sm:inline-block" />
        <span className="hidden text-body text-ink-2 sm:inline">
          Workspace: <span className="font-semibold text-ink">{workspace.name}</span>
        </span>
      </div>
      {saved !== false && (
        <span className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-surface-2 px-2 py-1 text-small text-muted sm:px-3" role="status" aria-live="polite">
          <CloudCheck className="size-4 text-good" aria-hidden />
          <span className="sr-only sm:not-sr-only">Saved automatically{saved ? ` · ${clock(saved)}` : ""}</span>
        </span>
      )}
      {finishLater && (reopened ? (
        <Button variant="tertiary" size="sm" busy={busy} onClick={skip} className={cx("pointer-coarse:min-h-11", saved === false && "ml-auto")}>
          Skip setup
        </Button>
      ) : (
        <Link to="/" className={buttonClass("tertiary", "sm", cx("pointer-coarse:min-h-11", saved === false && "ml-auto"))}>
          Finish later
        </Link>
      ))}
    </div>
  );
}

/** The bare top bar for the screens before step 1 and after the last step: no step strip. */
export function OnboardingTopBar({ finishLater }: { finishLater: boolean }) {
  return (
    <header className="border-t-[3px] border-t-accent-mode border-b border-line bg-surface">
      <TopBarRow saved={false} finishLater={finishLater} />
    </header>
  );
}

/** A step's title and the one plain sentence under it. */
export function StepTitle({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-5">
      <h1 className="text-title font-semibold text-ink">{title}</h1>
      {children && <p className="mt-1 max-w-2xl text-body text-muted">{children}</p>}
    </div>
  );
}

/** A quiet word on the draft: everything typed is kept on this device the moment it is entered. */
function SaveStatus() {
  const saved = useSavedStamp();
  return (
    <span role="status" aria-label="Draft" aria-live="polite" className="text-small text-muted">
      {saved ? "Saved" : ""}
    </span>
  );
}

/** Back, quietly, and the step's one forward button. */
export function StepFooter({ onBack, children, note, stack }: { onBack?: () => void; children?: ReactNode; note?: ReactNode; stack?: boolean }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-10 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-3 px-4 py-3">
        {onBack ? (
          <Button variant="tertiary" onClick={onBack}>
            <ArrowLeft className="size-4" aria-hidden /> Back
          </Button>
        ) : (
          <span />
        )}
        {note && <span className="order-last min-w-0 basis-full text-small text-muted sm:order-none sm:flex-1 sm:basis-auto">{note}</span>}
        <SaveStatus />
        <div className={cx("flex items-center gap-2", !note && "ml-auto", stack && "max-sm:w-full max-sm:flex-col-reverse max-sm:items-stretch")}>{children}</div>
      </div>
    </div>
  );
}

/** The amber box and the words that say why a field needs a look (or where a good value came from). */
const checkBox = (check: boolean) => cx("rounded-xl border p-3", check ? "border-attention-dot/50 bg-attention-soft" : "border-line bg-surface");
const why = (check: boolean, source?: string, reason = "Not found. Add it here.") =>
  check ? (
    <span className="inline-flex items-center gap-1.5 text-attention">
      <StatusBadge kind="check" /> {reason}
    </span>
  ) : (
    source
  );

/**
 * A text box the reading was unsure of or left empty: amber "Needs check" and the box to fix it right
 * there. A box the reading filled shows where the value came from.
 */
export function CheckField({ label, check, source, reason, error, children, className }: { label: string; check: boolean; source?: string; reason?: string; error?: string | null; children: Parameters<typeof Field>[0]["children"]; className?: string }) {
  return (
    <div className={cx(checkBox(check), className)}>
      <Field label={label} hint={why(check, source, reason)} error={error}>
        {children}
      </Field>
    </div>
  );
}

/** The same for a group of chips (a list of values), which has no single box to label. */
export function CheckBlock({ label, check, source, reason, children }: { label: string; check: boolean; source?: string; reason?: string; children: ReactNode }) {
  return (
    <div className={checkBox(check)}>
      <div className="mb-1.5 text-small font-semibold text-ink-2">{label}</div>
      {children}
      {(check || source) && <p className="mt-1.5 text-small text-muted">{why(check, source, reason)}</p>}
    </div>
  );
}

/** Move the keyboard to the first field that says it is wrong, after the error is on screen. */
export function focusFirstInvalid(root: HTMLElement | null) {
  window.setTimeout(() => root?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
}

/** A plain-words alert for a failed save. The inputs keep what was typed. */
export function SaveError({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <p role="alert" className="mt-3 flex items-start gap-2 rounded-xl border border-error/30 bg-error-soft px-4 py-3 text-small text-error">
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      {message}
    </p>
  );
}

/** A modal the page owns (the shared ConfirmDialog only asks yes or no). Escape closes it. */
export function Dialog({ open, title, onClose, children, footer }: { open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      aria-label={title}
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      {open && (
        <div className="space-y-4 p-6">
          <div className="flex items-start justify-between gap-3">
            <h2 className="text-heading font-semibold">{title}</h2>
            <Tooltip text="Close"><button type="button" onClick={onClose} aria-label="Close" className="inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-ink pointer-coarse:size-11">
              <X className="size-4" aria-hidden />
            </button></Tooltip>
          </div>
          {children}
          {footer && <div className="flex flex-wrap justify-end gap-2 pt-1">{footer}</div>}
        </div>
      )}
    </dialog>
  );
}
