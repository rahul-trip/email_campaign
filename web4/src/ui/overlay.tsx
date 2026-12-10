import { AlertCircle, Check, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { cx } from "../lib/cx";
import { Button } from "./core";
import { Tooltip } from "./Tooltip";

// ------------------------------------------------------------------ toasts

type ToastIn = {
  message: string;
  /** Makes it an undo toast: the button runs this, and the toast waits `UNDO_MS` before it goes. */
  undo?: () => void;
  tone?: "good" | "error";
};
type ToastItem = ToastIn & { id: number };

const UNDO_MS = 8000;
const PLAIN_MS = 4000;

const ToastContext = createContext<((toast: ToastIn) => void) | null>(null);

/** `toast({ message })`, or `toast({ message, undo })` after a dismissal, archive or reset. */
export const useToast = () => {
  const push = useContext(ToastContext);
  if (!push) throw new Error("useToast outside ToastProvider");
  return push;
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const next = useRef(0);
  const drop = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), []);
  const push = useCallback((toast: ToastIn) => setItems((all) => [...all.slice(-2), { ...toast, id: ++next.current }]), []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-4 left-1/2 z-50 flex w-[min(26rem,calc(100vw-2rem))] -translate-x-1/2 flex-col gap-2" role="status" aria-live="polite">
        {items.map((t) => (
          <Toast key={t.id} toast={t} onDone={() => drop(t.id)} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

function Toast({ toast, onDone }: { toast: ToastItem; onDone: () => void }) {
  const ms = toast.undo ? UNDO_MS : PLAIN_MS;
  useEffect(() => {
    // A refusal must be readable at the person's own pace: an error stays until dismissed.
    if (toast.tone === "error" && !toast.undo) return;
    const timer = window.setTimeout(onDone, ms);
    return () => window.clearTimeout(timer);
  }, [ms, onDone, toast.tone, toast.undo]);
  const Icon = toast.tone === "error" ? AlertCircle : Check;
  return (
    <div className={cx("pointer-events-auto relative overflow-hidden rounded-xl border px-4 py-3 shadow-2", toast.tone === "error" ? "border-error/40 bg-error-soft" : "border-line-strong bg-surface")}>
      <div className="flex items-center gap-3">
        <Icon className={cx("size-4 shrink-0", toast.tone === "error" ? "text-error" : "text-good")} aria-hidden />
        <span className="line-clamp-2 min-w-0 flex-1 break-words text-small text-ink">{toast.message}</span>
        {toast.undo && (
          <Button
            variant="tertiary"
            size="sm"
            onClick={() => {
              toast.undo?.();
              onDone();
            }}
          >
            Undo
          </Button>
        )}
        <Tooltip text="Dismiss"><button type="button" onClick={onDone} aria-label="Dismiss" className="inline-flex size-6 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-ink">
          <X className="size-4" aria-hidden />
        </button></Tooltip>
      </div>
      {toast.undo && <span aria-hidden className="absolute inset-x-0 bottom-0 h-0.5 origin-left bg-primary" style={{ animation: `countdown ${ms}ms linear forwards` }} />}
    </div>
  );
}

// ------------------------------------------------------------------ confirm

/**
 * A question before something that cannot be undone. The same dialog for every delete, remove and
 * role change, so a person learns one pattern; harmless actions never ask.
 */
export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  danger,
  busy,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  children?: ReactNode;
  confirmLabel: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const ref = useMemo(() => ({ current: null as HTMLDialogElement | null }), []);
  const titleId = useId();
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
        onCancel();
      }}
      aria-labelledby={titleId}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      <div className="space-y-3 p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] sm:p-6">
        <h2 id={titleId} className="text-heading font-semibold">
          {title}
        </h2>
        {children && <div className="text-body text-ink-2">{children}</div>}
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" autoFocus onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button variant={danger ? "danger" : "primary"} onClick={onConfirm} busy={busy}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </dialog>
  );
}

// ------------------------------------------------------------------ info

/** A plain explanation opened from a control: a title, some words and one Close button. Nothing to confirm. */
export function InfoDialog({ open, title, children, onClose }: { open: boolean; title: string; children: ReactNode; onClose: () => void }) {
  const ref = useMemo(() => ({ current: null as HTMLDialogElement | null }), []);
  const titleId = useId();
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
      onClick={(e) => e.target === e.currentTarget && onClose()}
      aria-labelledby={titleId}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[min(32rem,calc(100vw-1.5rem))] overflow-y-auto overscroll-contain rounded-card border border-line-strong bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      <div className="space-y-3 p-6">
        <h2 id={titleId} className="text-heading font-semibold">
          {title}
        </h2>
        <div className="space-y-3 text-body-lg text-ink">{children}</div>
        <div className="sticky bottom-0 -mx-5 -mb-5 flex justify-end bg-surface px-5 pt-2 pb-5 sm:static sm:m-0 sm:p-0 sm:pt-2">
          <Button variant="primary" className="w-full pointer-coarse:min-h-11 sm:w-auto" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </dialog>
  );
}
