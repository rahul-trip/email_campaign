/**
 * What each landing page says. One template (Landing.tsx) is fed by one of these objects. Every
 * line describes something the product does today (docs/PLAN.md, docs/USER_MANUAL.md); there are
 * no customer counts, quotes, savings figures or certifications, and every person and company in a
 * sample is invented. Accounts are by invitation in the alpha, and the calls to action say so.
 */
import { Ban, ClipboardCheck, FileText, Link2, ListChecks, Mail, MailCheck, Shield, ShieldCheck, Trash2, Wallet, type LucideIcon } from "lucide-react";
import { type ReactNode } from "react";
import type { Mode } from "../../mode/dictionary";
import { StatusBadge } from "../../ui/badges";
import { Button } from "../../ui/core";

export type Point = { icon: LucideIcon; title: string; text: string };
export type Step = { icon: LucideIcon; title: string; text: string };

export type LandingContent = {
  mode: Mode;
  headline: string;
  lead: string;
  /** The one primary action: ask for a place in the alpha (/request-invite). */
  cta: string;
  sample: string;
  /** The quiet link under the hero button that jumps to the preview. */
  sampleLink: string;
  /** The live product preview card. */
  preview: ReactNode;
  guardrailsTitle: string;
  guardrailsLead: string;
  guardrails: Point[];
  stepsLead: string;
  steps: Step[];
  /** The quiet "switch mode" link, in the header and the footer. */
  switchText: string;
  switchTo: string;
};

const Cite = ({ children }: { children: ReactNode }) => (
  <span className="mx-0.5 inline-flex items-center gap-1 rounded-full border border-line bg-accent-mode-soft px-2 py-0.5 align-baseline text-small font-semibold text-ink">
    <Link2 className="size-3.5 text-accent-mode" aria-hidden />
    {children}
  </span>
);

const Kicker = ({ children }: { children: ReactNode }) => <div className="text-label font-semibold tracking-wide text-muted uppercase">{children}</div>;

function JobPreview() {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Kicker>Reviewed intro note</Kicker>
          <div className="mt-1 text-heading font-semibold text-ink">To: Priya Raman, founder at Fennel Data</div>
        </div>
        <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2.5 text-label font-semibold text-ink-2">
          <Mail className="size-3.5" aria-hidden />
          Saved as draft, never auto-sent
        </span>
      </div>
      <div className="space-y-3 border-t border-line pt-4 text-body text-ink">
        <p>Hi Priya,</p>
        <p>
          I saw Fennel Data is growing its ingestion pipeline. I recently led a <Cite>Cited: ledger rewrite (GitHub)</Cite> that removed a class of race conditions, and wrote up the <Cite>Cited: latency write-up (my site)</Cite>.
        </p>
        <p>I would like to share how that maps to your current stack.</p>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-4">
        <div>
          <div className="text-label font-semibold text-muted">Fit score</div>
          <div className="tnum text-stat leading-none font-semibold text-ink">86</div>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge kind="pass" label="Remote-friendly: Pass" />
          <StatusBadge kind="pass" label="Go and Postgres: Pass" />
          <StatusBadge kind="pass" label="Early stage: Pass" />
        </div>
      </div>
    </div>
  );
}

const CHECKS: { label: string; kind: "pass" | "fail" | "unknown" }[] = [
  { label: "Mid-market logistics", kind: "pass" },
  { label: "Uses a transport management system", kind: "pass" },
  { label: "Hiring in revenue operations", kind: "pass" },
  { label: "Outside the EU", kind: "unknown" },
];
const QUEUE = [
  { title: "RevOps and TMS handoff", who: "Dana Okafor", words: 84 },
  { title: "A question about carrier onboarding", who: "Samira Patel", words: 76 },
];

function CustomerPreview() {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Kicker>Sample preview</Kicker>
          <div className="mt-1 text-heading font-semibold text-ink">Larkspur Freight · 120 to 250 staff · Series B</div>
        </div>
        <div className="flex items-center gap-2 rounded-lg bg-surface-2 px-3 py-1.5">
          <span className="text-small font-semibold text-ink-2">Qualification score</span>
          <span className="tnum text-heading font-semibold text-primary-on-soft">81</span>
        </div>
      </div>
      <div className="text-small font-semibold text-ink-2">ICP brief checklist</div>
      <ul className="-mt-2 space-y-1.5" aria-label="ICP brief checklist">
        {CHECKS.map((c) => (
          <li key={c.label} className="flex items-center justify-between gap-3 rounded-lg bg-surface-2 px-3 py-2 text-body text-ink">
            {c.label}
            <StatusBadge kind={c.kind} />
          </li>
        ))}
      </ul>
      <div className="flex items-center justify-between gap-3 rounded-lg border border-line px-3 py-2">
        <div className="min-w-0">
          <div className="text-body font-semibold text-ink">Dana Okafor, VP Operations</div>
          <div className="truncate text-small text-muted">dana@larkspur.example</div>
        </div>
        <StatusBadge kind="verified" />
      </div>
      <div>
        <div className="mb-1.5 flex items-baseline justify-between text-small">
          <span className="font-semibold text-ink-2">3 drafts waiting for approval</span>
          <span className="font-semibold text-muted">Preview only</span>
        </div>
        <ul className="space-y-1.5">
          {QUEUE.map((q) => (
            <li key={q.title} className="flex items-center justify-between gap-3 rounded-lg bg-surface-2 px-3 py-2">
              <div className="min-w-0">
                <div className="truncate text-body font-semibold text-ink">{q.title}</div>
                <div className="text-small text-muted">
                  To {q.who}, {q.words} words
                </div>
              </div>
              <Button size="sm" disabled aria-label={`Approve ${q.title} (preview only)`}>
                Approve
              </Button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

export const LANDING: Record<Mode, LandingContent> = {
  job: {
    mode: "job",
    headline: "Write to the founders who would actually hire you.",
    lead: "Outbound reads your résumé and public work, finds companies that fit, and drafts a short note that cites your real projects. You approve every word.",
    cta: "Request an invite",
    sample: "A sample. The people and companies are invented.",
    sampleLink: "See a sample note",
    preview: <JobPreview />,
    guardrailsTitle: "",
    guardrailsLead: "Safeguards for your authenticity and your reputation",
    guardrails: [
      { icon: ShieldCheck, title: "Only your real work", text: "Claims your profile cannot back are cut or flagged before you see them." },
      { icon: ClipboardCheck, title: "You approve every note", text: "Read, edit or discard any draft. Nothing reaches your mailbox until you approve it." },
      { icon: Mail, title: "Drafts only, never sent for you", text: "Approved notes land in your own Drafts folder. You press send. Automatic sending is not switched on." },
      { icon: Trash2, title: "Your data can leave with you", text: "Delete your account from the app at any time. Your mailboxes are disconnected." },
    ],
    stepsLead: "Three steps from your résumé to approved drafts in your mailbox.",
    steps: [
      { icon: FileText, title: "Add your résumé and public work", text: "Share your résumé and link work such as GitHub or a site. Outbound picks out projects it can point to." },
      { icon: ListChecks, title: "Review matched companies with reasons", text: "See why each company matches: every criterion is Pass, Fail or Unknown, with the evidence beside it." },
      { icon: MailCheck, title: "Approve notes into your drafts", text: "Check every cited line, then approve. The note is saved as a draft in your own mailbox." },
    ],
    switchText: "Finding B2B customers? Switch to Customer Search",
    switchTo: "/welcome/customer",
  },
  customer: {
    mode: "customer",
    headline: "Find accounts that fit, and reach the person who decides.",
    lead: "Outbound researches each company against your ideal-customer brief, verifies a decision-maker's email, and drafts a short email for your approval.",
    cta: "Request an invite",
    sample: "A sample. The people and companies are invented.",
    sampleLink: "See a sample account",
    preview: <CustomerPreview />,
    guardrailsTitle: "Built with guardrails from day one",
    guardrailsLead: "Every run respects your sending reputation, suppression lists and credit balance.",
    guardrails: [
      { icon: Shield, title: "Your domain stays safe", text: "Nothing sends by itself. Approved emails land in your own Drafts folder and you press send." },
      { icon: Ban, title: "No spam: opt-outs are honoured", text: "Suppression is checked again right before every draft, and opt-outs and hard bounces found in your inbox are suppressed automatically." },
      { icon: ShieldCheck, title: "Verified emails, or we say why", text: "Every address is checked before it is used. Catch-all and unverified addresses are held and labelled with the reason." },
      { icon: Wallet, title: "Spend you can see", text: "Your AI credit balance and what each run used are shown in the app." },
    ],
    stepsLead: "Three steps from your website to approved drafts in your mailbox.",
    steps: [
      { icon: Link2, title: "Paste your website", text: "Outbound reads your positioning and drafts an ICP brief you can edit, with clear criteria." },
      { icon: ListChecks, title: "Check qualified accounts with evidence", text: "Each account shows a Pass, Fail or Unknown checklist beside a verified decision-maker contact." },
      { icon: MailCheck, title: "Approve drafts into your mailbox", text: "Nothing is drafted into your mailbox without your approval. Edit or approve short, grounded emails." },
    ],
    switchText: "Looking for your next role? Switch to Job Search",
    switchTo: "/welcome/job",
  },
};
