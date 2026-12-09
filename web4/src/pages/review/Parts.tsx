import { AlertTriangle, Briefcase, Check, ChevronDown, ExternalLink } from "lucide-react";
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
export function Modal({ open, title, onClose, children, footer, wide, page }: { open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean; /** Room for a whole page: wider, opens at its top, the buttons stay in reach. */ page?: boolean }) {
  const ref = useMemo(() => ({ current: null as HTMLDialogElement | null }), []);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
      // The browser focuses the first link, which may sit far down a long page: start at the top.
      if (page) {
        dialog.querySelector("h2")?.focus();
        dialog.scrollTop = 0;
      }
    }
    if (!open && dialog.open) dialog.close();
  }, [open, ref, page]);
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
      className={cx("m-auto max-h-[90vh] w-[min(var(--w),calc(100vw-2rem))] overflow-y-auto rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim", page ? "[--w:64rem]" : wide ? "[--w:44rem]" : "[--w:28rem]")}
    >
      <div className={cx("space-y-4", page ? "p-3 pb-0 sm:p-6 sm:pb-0" : "p-6")}>
        <h2 className="text-heading font-semibold" tabIndex={page ? -1 : undefined}>
          {title}
        </h2>
        {children}
        <div className={cx("flex flex-wrap justify-end gap-2", page ? "sticky bottom-0 border-t border-line bg-surface py-3" : "pt-2")}>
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

/**
 * What research found, beside the draft it fed: the summary, the talking points and the answers to
 * the workspace's research questions, all from the lead's own record.
 */
export function ResearchFold({ research, answers }: { research: Record<string, unknown> | null; answers: Record<string, unknown> | null }) {
  const said = (v: unknown): string => (typeof v === "string" ? v.trim() : "");
  const summary = said(research?.summary);
  const hooks = (Array.isArray(research?.hooks) ? research.hooks : []).map(said).filter(Boolean);
  const asked = Object.entries(answers ?? {}).map(([q, v]) => {
    const o = (v && typeof v === "object" ? v : {}) as Record<string, unknown>;
    return { q, answer: said(v) || said(o.answer) || said(o.text), source: said(o.source) || said(o.url) };
  });
  const counted = [hooks.length && `${hooks.length} talking ${hooks.length === 1 ? "point" : "points"}`, asked.length && `${asked.length} ${asked.length === 1 ? "answer" : "answers"}`].filter(Boolean).join(" · ");
  const head = "mb-1 text-label font-semibold text-muted uppercase";
  return (
    <Fold title="What research found" summary={<span className="tnum">{counted || (summary ? "Summary" : "Nothing notable")}</span>}>
      <div className="space-y-4 text-body text-ink-2 [overflow-wrap:anywhere]">
        {summary && <p className="whitespace-pre-line">{summary}</p>}
        {hooks.length > 0 && (
          <div>
            <h3 className={head}>Talking points</h3>
            <ul className="list-disc space-y-1 pl-5">
              {hooks.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          </div>
        )}
        {asked.length > 0 && (
          <div>
            <h3 className={head}>Your questions</h3>
            <dl className="space-y-2">
              {asked.map((a) => (
                <div key={a.q}>
                  <dt className="text-small text-muted">{a.q}</dt>
                  <dd className="text-ink">
                    {a.answer || "No answer found."}
                    {/^https?:\/\//.test(a.source) && (
                      <a href={a.source} target="_blank" rel="noreferrer" className="ml-2 text-small font-semibold text-primary hover:underline">
                        Source<span className="sr-only"> for: {a.q}</span>
                      </a>
                    )}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        )}
        {!summary && !hooks.length && !asked.length && <p className="text-small text-muted">Research found nothing worth opening with.</p>}
      </div>
    </Fold>
  );
}

/**
 * The checks every draft goes through, by the rule names the server reports (outbound/domain/
 * copy_lint.py and the copy stage's own checks). A rule is marked only when the server named it in
 * `lint_report.issues`; a draft with no report says it was not checked rather than "passed". What
 * each issue says is shown once, by the draft (the flag notice), not again here.
 */
const CHECKS: [rule: string, customer: string, job?: string][] = [
  ["length", "Length within your word limits"],
  ["subject", "Short subject line"],
  ["reading_level", "Easy to read: grade 8 or lower", "Easy to read: grade 9 or lower"],
  ["call_to_action", "Ends with one clear question"],
  ["bullets", "Paragraphs, no lists"],
  ["dashes", "At most one em dash"],
  ["links", "No links in the first email", "No links, except to your page"],
  ["address_in_body", "No email address in the body"],
  ["banned_phrase", "No stock phrases"],
  ["source", "The news it opens with is a real source"],
  ["opening", "Opens with recent news when there is some"],
  ["borrowed_opener", "Opens about them, not another company"],
  ["grounded", "Every fact is in the research or your facts", "Every fact is in the research or your profile"],
  ["sender_claim", "", "Says only what your profile backs"],
  ["human", "Reads like a person wrote it"],
  ["footer", "Required footer present", "Opt-out line present"],
];

export function ChecksFold({ job, lint, flagged, company, rulesOn }: { job: boolean; lint: { issues?: { rule: string; message: string }[] } | null; flagged: boolean; company: { country_code: string | null; legal_entity_type: string; policy_decision: Record<string, unknown> | null }; rulesOn: boolean }) {
  const issues = lint?.issues ?? [];
  const failing = new Set(issues.map((i) => i.rule));
  const list = CHECKS.map(([rule, c, j]) => [rule, job ? (j ?? c) : c] as const).filter(([, label]) => label);
  const decision = (company.policy_decision ?? {}) as { outcome?: string; rule?: string | null; policy_version?: number | null };
  const said = (v: string) => v.replaceAll("_", " ").replace(/^./, (x) => x.toUpperCase());
  const summary = !lint ? "Not checked" : failing.size ? `${failing.size} to look at` : `All ${list.length} pass`;
  return (
    <Fold title="Checks" summary={<span className={cx("tnum", (flagged || failing.size > 0) && "font-semibold text-attention")}>{flagged ? `Flagged · ${summary}` : summary}</span>}>
      <ul className="space-y-1.5 text-body">
        {list.map(([rule, label]) => {
          const bad = failing.has(rule);
          return (
            <li key={rule} className="flex items-start gap-2">
              {!lint ? <span aria-hidden className="mt-2 size-1.5 shrink-0 rounded-full bg-faint" /> : bad ? <AlertTriangle className="mt-0.5 size-4 shrink-0 text-attention-dot" aria-label="To look at" /> : <Check className="mt-0.5 size-4 shrink-0 text-good-dot" aria-label="Passed" />}
              <span className={bad ? "font-semibold text-ink" : "text-ink-2"}>{label}</span>
            </li>
          );
        })}
      </ul>
      {lint && issues.some((i) => !list.some(([rule]) => rule === i.rule)) && (
        <ul aria-label="Other things to look at" className="mt-2 list-disc space-y-0.5 pl-5 text-small text-ink-2">
          {issues
            .filter((i) => !list.some(([rule]) => rule === i.rule))
            .map((i) => (
              <li key={i.rule + i.message}>{i.message}</li>
            ))}
        </ul>
      )}
      <dl className="mt-3 space-y-1 border-t border-line pt-3 text-small">
        <div className="flex justify-between gap-2">
          <dt className="text-muted">Country</dt>
          <dd className="font-mono">{company.country_code ?? "Not known"}</dd>
        </div>
        {!job && (
          <div className="flex justify-between gap-2">
            <dt className="text-muted">Company type</dt>
            <dd>{said(company.legal_entity_type)}</dd>
          </div>
        )}
        {rulesOn && decision.outcome && (
          <div className="flex justify-between gap-2">
            <dt className="text-muted">Country rule</dt>
            <dd className="text-right">
              {said(decision.rule ?? decision.outcome)}
              {decision.policy_version != null && <span className="text-muted"> · v{decision.policy_version}</span>}
            </dd>
          </div>
        )}
      </dl>
    </Fold>
  );
}
