import { evidenceLink } from "../../lib/evidence";
import { AlertTriangle, ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import { shortDay } from "../../lib/format";
import { Card } from "../../ui/core";
import type { Company } from "./data";

type NewsItem = { date?: string; headline?: string; url?: string; source?: string; detail?: string; matters?: string };

const text = (v: unknown): string => (typeof v === "string" ? v.trim() : "");
const list = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x): x is string => typeof x === "string" && x.trim() !== "").map((x) => x.trim()) : []);
const hostOf = (url?: string): string => {
  try {
    return url ? new URL(url).host.replace(/^www\./, "") : "";
  } catch {
    return "";
  }
};
const dayOf = (iso?: string): string => {
  if (!iso) return "";
  const t = Date.parse(iso);
  return Number.isNaN(t) ? iso : shortDay(iso);
};

/** A research answer is a string; an answer with its own source link is shown with it. */
function answerOf(value: unknown): { answer: string; source?: string } {
  if (typeof value === "string") return { answer: value.trim() };
  if (value && typeof value === "object") {
    const v = value as { answer?: unknown; text?: unknown; source?: unknown; url?: unknown };
    return { answer: text(v.answer) || text(v.text), source: text(v.source) || text(v.url) || undefined };
  }
  return { answer: "" };
}

function Section({ title, children, first }: { title: string; children: ReactNode; first?: boolean }) {
  return (
    <div className={first ? "pt-1" : "border-t border-line pt-4"}>
      <h3 className="mb-2 text-label font-semibold tracking-wide text-muted uppercase">{title}</h3>
      {children}
    </div>
  );
}

/**
 * What research found, from `company.research` and `company.research_answers`. Every section is
 * left out when it has nothing; the whole card is left out when research has nothing yet.
 */
export function ResearchCard({ company }: { company: Company }) {
  const r = (company.research ?? {}) as Record<string, unknown>;
  const summary = text(r.summary);
  const products = list(r.products);
  const hooks = list(r.hooks);
  const news = [...((Array.isArray(r.news_items) ? r.news_items : []) as NewsItem[])].filter((n) => text(n?.headline));
  const market = [...((Array.isArray(r.triggers) ? r.triggers : []) as NewsItem[])].filter((n) => text(n?.headline));
  const hiring = text(r.hiring) || list(r.hiring).join(" · ");
  const tech = list(r.tech);
  const answers = Object.entries(company.research_answers ?? {})
    .map(([q, v]) => ({ q, ...answerOf(v) }))
    .filter((a) => a.q.trim());
  const qual = (r.qualification ?? {}) as { why_now?: unknown; risks?: unknown };
  const whyNow = text(qual.why_now);
  const risks = list(qual.risks);
  const hiringLine = [hiring, tech.length ? `Uses ${tech.join(", ")}` : ""].filter(Boolean).join(" · ");

  const sections: { key: string; node: (first: boolean) => ReactNode }[] = [];
  if (summary || products.length)
    sections.push({
      key: "learned",
      node: (first) => (
        <Section title="What we learned" first={first}>
          {summary && <p className="max-w-[72ch] text-body leading-relaxed whitespace-pre-line text-ink">{summary}</p>}
          {products.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="text-small text-ink-2">Products:</span>
              {products.map((p) => (
                <span key={p} className="inline-flex min-h-6 items-center rounded-full border border-line-strong bg-surface-2 px-2.5 text-label font-semibold text-ink-2">
                  {p}
                </span>
              ))}
            </div>
          )}
        </Section>
      ),
    });
  if (hooks.length)
    sections.push({
      key: "hooks",
      node: (first) => (
        <Section title="Worth mentioning" first={first}>
          <ul className="list-disc space-y-1.5 pl-5 text-body break-words text-ink marker:text-muted">
            {hooks.map((h, i) => (
              <li key={i}>{h}</li>
            ))}
          </ul>
        </Section>
      ),
    });
  const newsList = (items: NewsItem[]) => (
    <ul className="list-disc space-y-1.5 pl-5 text-body text-ink marker:text-muted">
      {items.map((n, i) => (
        <li key={i}>
          {n.date && <span className="tnum">{dayOf(n.date)} · </span>}
          {n.headline}
          {evidenceLink(n.url) && (
            <>
              {" "}
              <span className="text-muted">—</span>{" "}
              <a href={evidenceLink(n.url)?.href} target="_blank" rel="noreferrer" className="text-muted hover:text-primary hover:underline">
                {text(n.source) || hostOf(n.url) || "source"}
              </a>
            </>
          )}
          {text(n.detail) && <span className="block text-small text-ink-2">{text(n.detail)}</span>}
          {text(n.matters) && <span className="block text-small text-ink-2">Why it matters: {text(n.matters)}</span>}
        </li>
      ))}
    </ul>
  );
  if (news.length)
    sections.push({
      key: "news",
      node: (first) => (
        <Section title="In the news" first={first}>
          {newsList(news)}
        </Section>
      ),
    });
  if (market.length)
    sections.push({
      key: "market",
      node: (first) => (
        <Section title="Market news that may matter" first={first}>
          {newsList(market)}
        </Section>
      ),
    });
  if (hiringLine)
    sections.push({
      key: "hiring",
      node: (first) => (
        <Section title="Hiring and technology" first={first}>
          <p className="text-body text-ink">{hiringLine}</p>
        </Section>
      ),
    });
  if (answers.length)
    sections.push({
      key: "answers",
      node: (first) => (
        <Section title="Answers to your research questions" first={first}>
          <ul className="space-y-2">
            {answers.map((a) => (
              <li key={a.q} className="flex flex-wrap items-end justify-between gap-x-4 gap-y-1 rounded-lg border border-line bg-surface-2 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-body font-semibold text-ink">Q: {a.q}</p>
                  <p className="text-body text-ink-2">A: {a.answer || "No answer found."}</p>
                </div>
                {evidenceLink(a.source) && (
                  <a href={evidenceLink(a.source)?.href} target="_blank" rel="noreferrer" className="inline-flex min-h-6 items-center gap-1 text-small font-semibold text-primary hover:underline">
                    Source <ExternalLink className="size-3.5" aria-hidden />
                  </a>
                )}
              </li>
            ))}
          </ul>
        </Section>
      ),
    });
  if (whyNow || risks.length)
    sections.push({
      key: "why",
      node: (first) => (
        <div className={first ? "grid gap-4 pt-1 sm:grid-cols-2" : "grid gap-4 border-t border-line pt-4 sm:grid-cols-2"}>
          {whyNow && (
            <div>
              <h3 className="mb-2 text-label font-semibold tracking-wide text-muted uppercase">Why now</h3>
              <p className="text-body text-ink">{whyNow}</p>
            </div>
          )}
          {risks.length > 0 && (
            <div>
              <h3 className="mb-2 text-label font-semibold tracking-wide text-muted uppercase">Risks</h3>
              <ul className="space-y-1">
                {risks.map((risk) => (
                  <li key={risk} className="flex items-start gap-2 text-body text-attention">
                    <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden /> {risk}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      ),
    });
  if (!sections.length) return null;
  return (
    <Card as="section" aria-labelledby="research" className="p-5">
      <h2 id="research" className="mb-4 text-title font-semibold text-ink">
        Research
      </h2>
      <div className="space-y-4">
        {sections.map((s, i) => (
          <div key={s.key}>{s.node(i === 0)}</div>
        ))}
      </div>
    </Card>
  );
}
