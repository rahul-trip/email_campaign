import { Briefcase, ChevronDown, ExternalLink } from "lucide-react";
import { useEffect, useMemo, type ReactNode } from "react";
import { cx } from "../../lib/cx";
import { Button } from "../../ui/core";

/** A section that folds. Native `details`, so the keyboard and screen readers work without extra code. */
export function Fold({ title, summary, defaultOpen, children, className }: { title: string; summary?: ReactNode; defaultOpen?: boolean; children: ReactNode; className?: string }) {
  return (
    <details open={defaultOpen} className={cx("group card", className)}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 rounded-card px-4 py-2 hover:bg-surface-2 [&::-webkit-details-marker]:hidden">
        <span className="text-heading font-semibold text-ink">{title}</span>
        <span className="flex items-center gap-2 text-small text-muted">
          {summary}
          <ChevronDown className="size-4 transition-transform duration-150 group-open:rotate-180" aria-hidden />
        </span>
      </summary>
      <div className="border-t border-line px-4 py-4">{children}</div>
    </details>
  );
}

export const Kbd = ({ children }: { children: ReactNode }) => <kbd className="rounded border border-line-strong bg-surface-2 px-1.5 text-label font-semibold text-ink-2">{children}</kbd>;

/** A modal dialog with a title, a body and a footer. Escape and the backdrop-less Cancel close it. */
export function Modal({ open, title, onClose, children, footer, wide }: { open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useMemo(() => ({ current: null as HTMLDialogElement | null }), []);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open, ref]);
  return (
    <dialog
      ref={(el) => {
        ref.current = el;
      }}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      aria-label={title}
      className={cx("m-auto max-h-[90vh] w-[min(var(--w),calc(100vw-2rem))] overflow-y-auto rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim", wide ? "[--w:44rem]" : "[--w:28rem]")}
    >
      <div className="space-y-4 p-6">
        <h2 className="text-heading font-semibold">{title}</h2>
        {children}
        <div className="flex flex-wrap justify-end gap-2 pt-2">
          {footer ?? (
            <Button variant="secondary" onClick={onClose}>
              Close
            </Button>
          )}
        </div>
      </div>
    </dialog>
  );
}

/** The open role a note is about: its title, linked to the posting (new tab), and where it is. */
export function RoleLine({ role, className }: { role: { title: string; place: string; url: string }; className?: string }) {
  return (
    <span className={cx("inline-flex min-w-0 items-start gap-1.5", className)}>
      <Briefcase className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />
      <span className="min-w-0">
        {role.url ? (
          <a href={role.url} target="_blank" rel="noreferrer" className="rounded font-semibold text-primary hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
            {role.title}
            <ExternalLink className="ml-1 inline size-3.5 align-baseline" aria-hidden />
            <span className="sr-only"> (opens the posting in a new tab)</span>
          </a>
        ) : (
          <span className="font-semibold text-ink">{role.title}</span>
        )}
        <span className="text-muted"> · {role.place || "Place not known"}</span>
      </span>
    </span>
  );
}
