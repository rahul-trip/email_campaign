/**
 * The page as the company will see it. The parts, their order and their wording follow the server's
 * public page (outbound/api/proof_html.py::render_page): the top (written for, name, role, looking
 * for, figures), What I noticed, the work thread, On both sides, Public record, Next, Elsewhere, the
 * footer. A part with nothing in it leaves no gap. Everything shown comes from the page; nothing is
 * sample text. The look is the public page's (design-refs/04).
 */
import { ArrowUpRight } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../../lib/cx";
import { useTrack } from "../../lib/track";
import { PROOF_WORDS } from "../../lib/words";
import { hostOf, type Content } from "./model";

type Link = Content["links"][number];
type Done = Content["done"][number];

const ASK_DEFAULT = "A reply to my email reaches me.";
const ORDER = ["first", "second", "third", "fourth"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const LONG_COMPANY = 28;
const LONG_ADDRESS = 48;
const YEARS_OF = /,? ?[\d.+]+ years? of experience$/;

const safe = (url: string) => /^https?:\/\/[^\s@/]+/i.test(url.trim()) ? url.trim() : null;

/** An address as the page prints it: no scheme, no www, no trailing slash; a long one is its host. */
function shown(url: string): string {
  const said = url.split("://").slice(-1)[0].replace(/^www\./, "").replace(/\/+$/, "");
  return said.length <= LONG_ADDRESS ? said : `${said.split("/")[0]}/…`;
}

/** "2026-10-02" as "2 Oct 2026"; anything else as it is. */
function date(value: string): string {
  const parts = value.split("-");
  if (!parts.every((p) => /^\d+$/.test(p)) || parts.length < 2 || parts.length > 3) return value;
  const m = Number(parts[1]);
  if (m < 1 || m > 12) return value;
  const month = `${MONTHS[m - 1]} ${parts[0]}`;
  return parts.length === 3 ? `${Number(parts[2])} ${month}` : month;
}

/** The small word beside an address ("GitHub"); a typed address (labelled with its host) is "Link". */
function label(link: Link): string {
  const said = link.label.split(" (")[0];
  const bare = said.toLowerCase().replace(/^www\./, "");
  return bare === hostOf(link.url) || bare === link.url ? "Link" : said;
}

function A({ url, children, className }: { url: string; children?: ReactNode; className?: string }) {
  const href = safe(url);
  if (!href) return <>{children}</>;
  return (
    <a href={href} target="_blank" rel="nofollow noopener noreferrer" className={cx("text-primary underline decoration-1 underline-offset-4 hover:decoration-2", className)}>
      {children ?? shown(href)}
    </a>
  );
}

/** What the server prints differently from how it is stored (proof_html.py::_plan). */
function plan(c: Content, edited: string[]) {
  const facts = Object.fromEntries(c.facts.filter((f) => !c.facts_hidden.includes(f.key)).map((f) => [f.key, f]));
  let figures = c.figures ?? [];
  const saidYears = figures.some((f) => f.label.toLowerCase().includes("year"));
  const years = facts.years;
  if (years && !figures.length && !edited.includes("figures") && !c.headline.includes(years.text)) {
    const [value, ...rest] = years.text.split(" ");
    if (rest.length && value.length <= 6) figures = [{ value, label: rest.join(" ") }];
  }
  const role = saidYears || edited.includes("figures") ? c.headline.replace(YEARS_OF, "") : c.headline;
  const detailed = c.links.some((x) => hostOf(x.url).includes("github") && x.detail);
  const github = ["github_since", "github_repos"].filter((k) => facts[k]).map((k) => facts[k].text);
  const notes = ["overlap_hours", "notice_period"]
    .filter((k) => facts[k])
    .map((k) => {
      const [l, ...t] = facts[k].text.split(": ");
      return t.length ? [l, t.join(": ")] : ["Also", l];
    });
  return { role, figures, notes, github: detailed ? "" : github.join(", "), ask: c.ask || (edited.includes("ask") ? "" : ASK_DEFAULT) };
}

function Band({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-line pt-5 md:grid md:grid-cols-[minmax(0,12rem)_minmax(0,1fr)] md:gap-8">
      <h2 className="mb-2 text-label font-semibold tracking-wider text-muted uppercase md:pt-1">{title}</h2>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

function Work({ d, head, repeated, words }: { d: Done; head: string; repeated: Set<string>; words: (typeof PROOF_WORDS)["engineering"] }) {
  const steps = (
    [
      ["The problem", d.how?.problem],
      ["What I did", d.how?.did],
      ["The trade-off", d.how?.tradeoff],
    ] as const
  ).filter(([, t]) => t);
  const source = d.source && !repeated.has(d.source.url) ? safe(d.source.url) : null;
  return (
    <li className="rounded-xl border border-line bg-surface-2 p-5">
      {d.match && (
        <div className="mb-3 border-b border-line pb-3">
          <div className="flex items-center gap-2 text-label font-semibold tracking-wider text-muted uppercase">
            <span aria-hidden className="size-2 rounded-full bg-accent-mode" />
            {head}
          </div>
          <p className="mt-1 text-body text-ink-2">{d.match}</p>
        </div>
      )}
      <span className="sr-only">{words.mine}</span>
      <h3 className="text-heading font-semibold text-ink">{d.title}</h3>
      {d.metric && (
        <p className="mt-2 flex items-baseline gap-2.5">
          <b className="tnum text-title font-semibold text-primary">{d.metric.value}</b>
          <span className="text-small text-ink-2">{d.metric.label}</span>
        </p>
      )}
      {d.text !== d.title && <p className="mt-2 text-body text-ink-2">{d.text}</p>}
      {steps.length > 0 && (
        <details className="mt-3">
          <summary className="cursor-pointer text-small font-semibold text-primary">{words.how}</summary>
          <dl className="mt-2 space-y-2 border-l border-line pl-3">
            {steps.map(([l, t]) => (
              <div key={l}>
                <dt className="text-label font-semibold tracking-wider text-muted uppercase">{l}</dt>
                <dd className="text-small text-ink-2">{t}</dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      {source && (
        <a href={source} target="_blank" rel="nofollow noopener noreferrer" className="mt-3 inline-flex max-w-full items-center gap-2 rounded-full border border-primary px-3 py-1 font-mono text-small text-primary hover:bg-primary-soft">
          <b className="font-sans text-label font-semibold tracking-wider uppercase">{d.source_kind === "code" ? "Code" : "Write-up"}</b>
          <span className="truncate">{shown(source)}</span>
          <ArrowUpRight className="size-3.5 shrink-0" aria-hidden />
        </a>
      )}
    </li>
  );
}

export function PagePreview({ content: c, edited, className }: { content: Content; edited: string[]; className?: string }) {
  const p = plan(c, edited);
  const words = PROOF_WORDS[useTrack().track];
  const head = c.company.length <= LONG_COMPANY ? words.theirs(c.company) : words.theirsLong;
  const urls = c.done.map((d) => d.source?.url).filter((u): u is string => !!u);
  const repeated = new Set(urls.filter((u) => urls.indexOf(u) !== urls.lastIndexOf(u)));
  const once = [...new Set(urls)].filter((u) => repeated.has(u)).map((url) => {
    const at = c.done.flatMap((d, n) => (d.source?.url === url ? [n] : []));
    const lead = at.length === c.done.length ? ({ 2: "Both are", 3: "All three are" } as Record<number, string>)[at.length] ?? "All four are" : `The ${at.slice(0, -1).map((n) => ORDER[n]).join(", ")} and ${ORDER[at[at.length - 1]]} are`;
    const where = c.done[at[0]].source_kind === "code" ? "in the code at" : "written up at";
    return (
      <p key={url} className="text-small text-muted">
        {lead} {where} <A url={url} />.
      </p>
    );
  });
  const where = c.company.length <= LONG_COMPANY ? c.company : "your company";
  const roles = c.open_roles ?? [];
  const next: [string, ReactNode][] = [
    ...(roles.length ? [[`Open at ${where}`, new Set(roles.map((r) => r.url)).size === 1 ? <>{roles.map((r) => r.title).join(", ")} <A url={roles[0].url} className="font-mono text-small" /></> : roles.map((r) => <span key={r.url} className="block">{r.title} <A url={r.url} className="font-mono text-small" /></span>)] as [string, ReactNode]] : []),
    ...(p.ask ? [["Reply", p.ask] as [string, ReactNode]] : []),
    ...p.notes.map(([l, t]) => [l, t] as [string, ReactNode]),
  ];
  let main = c.links.slice();
  let rest: Link[] = [];
  if (c.links.length > 3) {
    main = c.links.filter((x) => ["Website", "GitHub"].includes(label(x))).slice(0, 3);
    if (edited.includes("links") || !main.length) main = c.links.slice(0, 3);
    rest = c.links.filter((x) => !main.includes(x));
  }
  const linkItem = (l: Link) => (
    <li key={l.url} className="grid grid-cols-[5rem_minmax(0,1fr)] items-baseline gap-3">
      <span className="text-label font-semibold tracking-wider text-muted uppercase">{label(l)}</span>
      <span className="min-w-0">
        <A url={l.url} className="font-mono text-small" />
        {l.detail && <small className="block text-small text-muted">{l.detail}</small>}
      </span>
    </li>
  );
  const first = c.person ? c.person.split(" ")[0] : "The author";

  return (
    <article className={cx("space-y-6 rounded-card border border-line bg-bg p-6 text-ink shadow-1 md:p-10", className)} aria-label={`The page for ${c.company}`}>
      <header className="md:flex md:items-end md:justify-between md:gap-8">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-small text-muted">
            <span aria-hidden className="h-px w-6 bg-accent-mode" />
            Written for <b className="font-semibold text-ink">{c.company}</b>
          </p>
          <h1 className="mt-2 text-display font-semibold">{c.person}</h1>
          {p.role && <p className="mt-2 text-lead text-ink-2">{p.role}</p>}
          {c.looking_for && (
            <p className="mt-1 text-lead">
              <b className="font-semibold">Looking for:</b> {c.looking_for}
            </p>
          )}
        </div>
        {p.figures.length > 0 && (
          <dl className="mt-4 flex gap-8 md:mt-0">
            {p.figures.map((f) => (
              <div key={f.label} className="flex max-w-44 flex-col-reverse justify-end">
                <dt className="text-small text-muted">{f.label}</dt>
                <dd className="tnum text-stat font-semibold">{f.value}</dd>
              </div>
            ))}
          </dl>
        )}
      </header>

      <Band title="What I noticed">
        <p className="max-w-2xl text-lead">{c.noticed}</p>
        {(c.noticed_sources ?? []).length > 0 && (
          <p className="mt-2 flex flex-wrap gap-x-3 text-small text-muted">
            Read at{" "}
            {(c.noticed_sources ?? []).map((n) => (
              <A key={n.url} url={n.url} className="font-mono">
                {n.date ? `${n.host}, ${date(n.date)}` : n.host}
              </A>
            ))}
          </p>
        )}
      </Band>

      <section className="border-t border-line pt-5">
        <h2 className="mb-3 text-label font-semibold tracking-wider text-muted uppercase">{words.mine}</h2>
        <ol className="grid gap-3 lg:grid-cols-2">
          {c.done.map((d, n) => (
            <Work key={n} d={d} head={head} repeated={repeated} words={words} />
          ))}
        </ol>
        {once.length > 0 && <div className="mt-3 space-y-1">{once}</div>}
      </section>

      {(c.shared_tech ?? []).length > 0 && (
        <Band title="On both sides">
          <ul className="flex flex-wrap gap-2">
            {(c.shared_tech ?? []).map((t) => (
              <li key={t} className="rounded bg-surface-3 px-2.5 py-0.5 font-mono text-small">
                {t}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-small text-muted">{words.shared}</p>
        </Band>
      )}

      {c.record && (
        <Band title="Public record">
          <p className="text-small font-semibold text-primary">
            {c.record.unit} in {c.record.items.length === 1 ? "1 project" : `${c.record.items.length} projects`}
          </p>
          <dl className="mt-2 grid grid-cols-2 gap-4 md:grid-cols-4">
            {c.record.items.map((i) => (
              <div key={i.label} className="flex flex-col-reverse justify-end">
                <dt className="text-small text-ink-2">{i.label}</dt>
                <dd className="tnum text-title font-semibold">{i.value}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-small text-muted">
            {c.record.unit}
            {c.record.source && (
              <>
                , as counted on <A url={c.record.source.url} />
              </>
            )}
            .
          </p>
        </Band>
      )}

      {next.length > 0 && (
        <Band title="Next">
          <dl className="grid gap-3 md:grid-cols-2">
            {next.map(([l, x]) => (
              <div key={l} className={next.length === 1 ? "md:col-span-2" : undefined}>
                <dt className="text-small text-muted">{l}</dt>
                <dd className="text-lead">{x}</dd>
              </div>
            ))}
          </dl>
        </Band>
      )}

      {(main.length > 0 || p.github) && (
        <Band title="Elsewhere">
          {main.length > 0 && <ul className="space-y-2">{main.map(linkItem)}</ul>}
          {rest.length > 0 && (
            <details className="mt-3">
              <summary className="cursor-pointer text-small font-semibold text-primary">
                {rest.length} more: {[...new Set(rest.map((x) => (label(x) === "Link" ? shown(x.url) : label(x))))].join(", ")}
              </summary>
              <ul className="mt-2 space-y-2">{rest.map(linkItem)}</ul>
            </details>
          )}
          {p.github && <p className="mt-2 text-small text-muted">{p.github}.</p>}
        </Band>
      )}

      <footer className="border-t border-line pt-4 text-small text-muted">Made with Outbound. {first} reviewed this page before sharing it.</footer>
    </article>
  );
}
