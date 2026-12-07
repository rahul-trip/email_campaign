/** Small pieces the Settings, Reports and Do-not-contact pages share. */
import { Check, ChevronRight, Copy } from "lucide-react";
import { useState, type ReactNode } from "react";
import { useCurrent } from "../../app/session";
import { cx } from "../../lib/cx";
import { Notice } from "../../ui/Notice";
import { Button, Card } from "../../ui/core";

/** An admin of this workspace (a person looking in from staff, with no role, is not one). */
export const useAdmin = () => useCurrent().workspace.role === "admin";
/** Staff looking into a workspace they are not a member of: they read, they change nothing. */
export const useViewing = () => {
  const role = useCurrent().workspace.role;
  return role === null || role === undefined;
};

/** What went wrong in one sentence a person can read: the server's own refusal, else a general line. */
export const errorText = (error: unknown): string => (error instanceof Error && error.message ? error.message : "Something went wrong. Try again.");

export function Problem({ error, className }: { error: unknown; className?: string }) {
  if (!error) return null;
  return <Notice tone="error" title={errorText(error)} className={className} />;
}

/** A card with a heading, an optional line under it and actions beside it. */
export function Panel({ title, subtitle, actions, children, className }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <Card as="section" className={cx("p-5", className)}>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-title font-semibold text-ink">{title}</h2>
          {subtitle && <p className="mt-1 text-small text-muted">{subtitle}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children}
    </Card>
  );
}

/** One setting: its name and plain-words hint on the left, its control on the right. */
export function SettingRow({ title, hint, children }: { title: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-line py-3 first:border-t-0 first:pt-0 last:pb-0">
      <div className="min-w-0 flex-1 basis-64">
        <div className="text-body font-semibold text-ink">{title}</div>
        {hint && <p className="mt-0.5 text-small text-muted">{hint}</p>}
      </div>
      <div className="shrink-0">{children}</div>
    </div>
  );
}

/** Technical detail that is closed until asked for. */
export function Details({ summary, children, className }: { summary: string; children: ReactNode; className?: string }) {
  return (
    <details className={cx("group rounded-xl border border-line bg-surface", className)}>
      <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2 rounded-xl px-4 text-body font-semibold text-ink-2 hover:bg-surface-2 hover:text-ink pointer-coarse:min-h-11">
        <ChevronRight className="size-4 transition-transform duration-150 group-open:rotate-90" aria-hidden />
        {summary}
      </summary>
      <div className="space-y-3 border-t border-line p-4">{children}</div>
    </details>
  );
}

/** Text a person pastes into another system, with a one-click copy that says it worked. */
export function CopyBox({ text, label, block }: { text: string; label: string; block?: boolean }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    try {
      void navigator.clipboard?.writeText(text);
    } catch {
      // Clipboard access can be refused; the text stays selectable.
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  };
  return (
    <div className="flex items-start gap-2">
      {block ? (
        <pre aria-label={label} className="min-w-0 flex-1 overflow-x-auto rounded-lg border border-line bg-surface-2 p-3 font-mono text-small leading-relaxed text-ink">
          {text}
        </pre>
      ) : (
        <code aria-label={label} className="min-w-0 flex-1 rounded-lg border border-line bg-surface-2 px-3 py-2 font-mono text-small break-all text-ink">
          {text}
        </code>
      )}
      <Button variant="secondary" size="sm" onClick={copy} aria-label={`Copy: ${label}`} className="min-w-9 pointer-coarse:min-h-11">
        {copied ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
        <span className="sr-only">{copied ? "Copied" : "Copy"}</span>
      </Button>
    </div>
  );
}

/** A list of rows, each with a visible divider (never a table of one column). */
export const Rows = ({ children, className }: { children: ReactNode; className?: string }) => <ul className={cx("divide-y divide-line rounded-xl border border-line bg-surface", className)}>{children}</ul>;

/** Said once at the top of a page a person may read but not change: staff looking in, or a member. */
export function ReadOnly({ what }: { what: string }) {
  const viewing = useViewing();
  if (viewing)
    return (
      <Notice tone="info" title="Read-only access">
        You are looking into this workspace from Outbound. You can read everything here; nothing can be changed.
      </Notice>
    );
  return <AdminOnly what={what} />;
}

/** A person can only act in a workspace they belong to; this says so once, in place of dead buttons. */
export const AdminOnly = ({ what }: { what: string }) => (
  <Notice tone="info" title={`Only workspace admins ${what}`}>
    Ask one of the admins of this workspace.
  </Notice>
);
