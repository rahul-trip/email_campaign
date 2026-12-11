/**
 * The landing pages' "Chat apps" section, right after the hero: what asking Outbound from Claude or
 * ChatGPT looks like, worded per mode. The chat window is a generic, invented one (no vendor's UI),
 * and the card inside it is a static copy of the MCP server's briefing card (sellers) or hot-lead
 * triage card (job seekers), with invented companies and job titles, never people.
 *
 * Its one button ("See how it works", to /help/chat-apps) is secondary: the hero's call to action
 * stays the page's only primary button. Every claim matches outbound/api/mcp/ (admins only,
 * read-only tokens refused on changes, adding companies spends AI credits).
 */
import { ArrowRight, MessageSquare, MessagesSquare } from "lucide-react";
import type { ReactNode } from "react";
import type { Mode } from "../../mode/dictionary";
import { buttonClass } from "../../ui/core";

type Promo = { headline: string; body: string; questions: string[]; note: string; asked: string; reply: string; card: ReactNode; caption: string; chips: string[] };

/** A control drawn in the example: it looks like a button but is only a picture of one. */
const Fake = ({ children }: { children: ReactNode }) => (
  <span className="inline-flex min-h-7 shrink-0 items-center rounded-lg border border-line-strong bg-surface px-2.5 text-label font-semibold whitespace-nowrap text-ink">{children}</span>
);
const Pill = ({ tone, children }: { tone: string; children: ReactNode }) => (
  <span className={`inline-flex min-h-6 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-label font-semibold whitespace-nowrap ${tone}`}>{children}</span>
);
const Dot = ({ tone }: { tone: string }) => <span className={`size-1.5 rounded-full ${tone}`} aria-hidden />;

const STATS = [
  { value: "6", label: "to approve (2 hot)" },
  { value: "4", label: "LinkedIn to send" },
  { value: "3", label: "need a decision" },
  { value: "1,240", label: "AI credits left" },
];
const EMAILS = [
  { who: "Head of Operations · Acme Robotics", subject: "Freight quotes in minutes, not days", fit: 86, hot: true },
  { who: "VP Supply Chain · Northwind Freight", subject: "Your new Leeds depot", fit: 81, hot: false },
  { who: "COO · Fabrikam Labs", subject: "Lab scheduling after your Series A", fit: 78, hot: false },
];

function BriefingCard() {
  return (
    <div className="rounded-card border border-line bg-surface p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="text-heading font-semibold text-ink">your-workspace</div>
          <div className="text-small text-muted">Today's briefing</div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone="bg-good-soft text-good">
            <Dot tone="bg-good-dot" />
            Engine running
          </Pill>
          <Fake>Open in Outbound</Fake>
        </div>
      </div>
      <ul className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Today in numbers">
        {STATS.map((s) => (
          <li key={s.label} className="rounded-xl border border-line bg-bg px-3 py-2.5">
            <div className="tnum text-title font-semibold text-ink">{s.value}</div>
            <div className="text-small text-muted">{s.label}</div>
          </li>
        ))}
      </ul>
      <div className="mt-4 text-small font-semibold text-ink">Emails to approve (6)</div>
      <ul className="mt-1.5 divide-y divide-line rounded-xl border border-line">
        {EMAILS.map((e) => (
          <li key={e.who} className="flex items-center justify-between gap-3 px-3 py-2.5">
            <div className="min-w-0">
              <div className="text-body text-ink">{e.who}</div>
              <div className="text-small text-muted">{e.subject}</div>
            </div>
            {e.hot ? (
              <Pill tone="bg-attention-soft text-attention">
                <Dot tone="bg-attention-dot" />
                Hot · Fit {e.fit}
              </Pill>
            ) : (
              <Pill tone="bg-surface-2 text-ink-2">Fit {e.fit}</Pill>
            )}
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap gap-2">
        <Fake>See all 6</Fake>
        <Fake>Open in Outbound</Fake>
      </div>
      <div className="mt-4 text-small font-semibold text-ink">Need a decision (3)</div>
      <ul className="mt-1.5 divide-y divide-line rounded-xl border border-line text-small">
        <li className="px-3 py-2.5 text-ink">
          2 · No decision-maker found <span className="text-muted">· Next: add a person you know on the lead page.</span>
        </li>
        <li className="px-3 py-2.5 text-ink">1 · Waiting for AI credits</li>
      </ul>
    </div>
  );
}

const TRIAGE = [
  { rank: 1, company: "Acme Robotics", fit: 91, action: "Approve the email", badge: <Pill tone="bg-good-soft text-good">Email waiting</Pill>, lines: ["“Platform work at Acme” waits in Approve.", "Engineering Manager, Platform · email verified"] },
  { rank: 2, company: "Fabrikam Labs", fit: 84, action: "Send the LinkedIn message", badge: <Pill tone="bg-surface-2 text-ink-2">LinkedIn ready</Pill>, lines: ["A note to the Head of Data is ready to paste."] },
  { rank: 3, company: "Northwind Freight", fit: 79, action: "Add a person", badge: null, lines: ["Nobody right to write to could be found or confirmed at this company."] },
];

function TriageCard() {
  return (
    <div className="rounded-card border border-line bg-surface p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div className="text-heading font-semibold text-ink">Hot leads: what to do</div>
        <div className="tnum text-small text-muted">1–3 of 7</div>
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        <Pill tone="bg-good-soft text-good">Approve the email 3</Pill>
        <Pill tone="bg-surface-2 text-ink-2">Send the LinkedIn message 2</Pill>
        <Pill tone="bg-attention-soft text-attention">Add a person 2</Pill>
      </div>
      <ol className="mt-3 divide-y divide-line border-t border-line">
        {TRIAGE.map((t) => (
          <li key={t.company} className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2 py-3">
            <div className="min-w-0 flex-1 basis-56">
              <div className="flex flex-wrap items-center gap-2 text-body text-ink">
                <span>
                  <span className="font-semibold">
                    {t.rank}. {t.company}
                  </span>{" "}
                  <span className="tnum text-ink-2">({t.fit})</span> · <span className="font-semibold">{t.action}</span>
                </span>
                {t.badge}
              </div>
              {t.lines.map((l) => (
                <div key={l} className="text-small text-muted">
                  {l}
                </div>
              ))}
            </div>
            <Fake>{t.action}</Fake>
          </li>
        ))}
      </ol>
    </div>
  );
}

const PROMO: Record<Mode, Promo> = {
  customer: {
    headline: "Ask Claude or ChatGPT what your outreach needs today",
    body: "Connect your workspace once. Then ask about your leads, drafts and credits from the chat you already use. Approving and sending stay in Outbound.",
    questions: ["What needs me today?", "Go through my hot leads and tell me what to do next for each.", "Add Acme Robotics, Northwind Freight and Fabrikam Labs to my campaign."],
    note: "It asks before it adds anything. New leads use AI credits.",
    asked: "What needs me today?",
    reply: "Here's today's briefing for your workspace.",
    card: <BriefingCard />,
    caption: "An example of Outbound's briefing card in a chat app. The companies are invented.",
    chips: ["Show the hot leads", "Which leads need a decision, and why?"],
  },
  job: {
    headline: "Ask Claude or ChatGPT what your job search needs today",
    body: "Connect once. Then ask about your target companies, intro notes and next steps from the chat you already use. Approving and sending stay in Outbound.",
    questions: ["What needs me today?", "Which companies are my best matches right now, and what should I do next with each?", "Why did Acme Robotics stop, and what can I do about it?"],
    note: "It reads first; it changes something only when you ask and say yes.",
    asked: "Which companies are my best matches right now, and what should I do next with each?",
    reply: "Here are your best matches, each with one next step.",
    card: <TriageCard />,
    caption: "An example of Outbound's hot-leads card in a chat app. The companies are invented.",
    chips: ["Why did Northwind Freight stop?", "Show the intro notes to approve"],
  },
};

export function ChatAppsSection({ mode }: { mode: Mode }) {
  const p = PROMO[mode];
  return (
    <section id="chat-apps" aria-labelledby="chat-apps-title" className="scroll-mt-4 border-t border-line bg-bg-tint">
      <div className="mx-auto grid max-w-6xl items-start gap-10 px-4 py-12 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)] lg:px-6 lg:py-16">
        <div>
          <div className="flex items-center gap-2 text-label font-semibold tracking-wide text-muted uppercase">
            <MessagesSquare className="size-4 text-accent-mode" aria-hidden />
            Chat apps
          </div>
          <h2 id="chat-apps-title" className="mt-2 text-page font-semibold text-ink">
            {p.headline}
          </h2>
          <p className="mt-3 text-lead text-ink-2">{p.body}</p>
          <h3 className="mt-6 text-small font-semibold text-ink">Try asking</h3>
          <ul className="mt-2 space-y-2">
            {p.questions.map((q) => (
              <li key={q} className="flex items-start gap-3 rounded-xl border border-line bg-surface px-4 py-3 text-body text-ink">
                <MessageSquare className="mt-1 size-4 shrink-0 text-accent-mode" aria-hidden />
                <span>“{q}”</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-small text-muted">{p.note}</p>
          <p className="mt-6">
            <a href="/help/chat-apps" className={buttonClass("secondary")}>
              See how it works <ArrowRight className="size-4" aria-hidden />
            </a>
          </p>
          <p className="mt-3 text-small text-muted">Works with Claude, ChatGPT and Gemini. For workspace admins. Read-only mode available.</p>
        </div>

        <figure className="overflow-hidden rounded-card border border-line bg-surface shadow-2" aria-label="Example of Outbound in a chat app">
          <div className="flex items-center gap-3 border-b border-line bg-surface-2 px-4 py-2.5" aria-hidden>
            <span className="flex gap-1.5">
              <span className="size-2.5 rounded-full bg-line-strong" />
              <span className="size-2.5 rounded-full bg-line-strong" />
              <span className="size-2.5 rounded-full bg-line-strong" />
            </span>
            <span className="flex-1 pr-10 text-center text-small text-muted">Your chat app</span>
          </div>
          <div className="space-y-4 bg-bg p-4 sm:p-5">
            <p className="ml-auto w-fit max-w-[85%] rounded-2xl bg-surface-2 px-4 py-2.5 text-body text-ink">
              <span className="sr-only">You ask: </span>
              {p.asked}
            </p>
            <p className="text-body text-ink">
              <span className="sr-only">The chat app answers: </span>
              {p.reply}
            </p>
            {p.card}
            <div className="flex flex-wrap gap-2" aria-label="Suggested next questions">
              {p.chips.map((c) => (
                <span key={c} className="inline-flex min-h-8 items-center rounded-full border border-line bg-surface px-3 text-small text-ink-2">
                  {c}
                </span>
              ))}
            </div>
          </div>
          <figcaption className="border-t border-line px-4 py-2.5 text-small text-muted">{p.caption}</figcaption>
        </figure>
      </div>
    </section>
  );
}
