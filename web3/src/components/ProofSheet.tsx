/**
 * A job seeker's proof-of-work page as its reader sees it, printed from the same content with the
 * same structure and the same style as the public page (outbound/api/proof_html.py). The style is
 * made from the server's by scripts/proof_css.py; the markup here is kept in step by hand, so
 * change one with the other. Width rules answer to the sheet's own width: in a narrow panel it
 * looks as it does on a phone.
 */
import { Fragment, type ReactNode } from "react";
import type { Schemas } from "../api/client";
import { cx } from "../lib/cx";
import "./proof-page.css";

export type Content = Schemas["ProofContentOut"];
export type Work = Content["done"][number];
type PageLink = Content["links"][number];

export const ASK_DEFAULT = "A reply to my email reaches me."; // outbound/domain/proof_page.py
const LONG_COMPANY = 28;
const LONG_ADDRESS = 48;
const ORDER = ["first", "second", "third", "fourth"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const CODE_HOSTS = ["github.com", "gitlab.com", "bitbucket.org", "codeberg.org"];

export const hostOf = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
};
export const kindOf = (url?: string) => (!url ? "none" : CODE_HOSTS.includes(hostOf(url)) ? "code" : "write_up");

/** An address as it reads on the page: no scheme, no www, no trailing slash; a long one is its host. */
export function shown(url: string): string {
  const said = url.replace(/^.*?:\/\//, "").replace(/^www\./, "").replace(/\/+$/, "");
  return said.length <= LONG_ADDRESS ? said : `${said.split("/")[0]}/…`;
}

function A({ url, children, className }: { url: string; children?: ReactNode; className?: string }) {
  if (!/^https?:\/\//.test(url)) return <>{children ?? url}</>;
  return (
    <a className={className} href={url} target="_blank" rel="nofollow noopener noreferrer">
      {children ?? shown(url)}
    </a>
  );
}

function date(value: string): string {
  const [year, month, day] = value.split("-").map(Number);
  if (!year || !month || !MONTHS[month - 1]) return value;
  return `${day ? `${day} ` : ""}${MONTHS[month - 1]} ${year}`;
}

// ------------------------------------------------------------------ what goes where

/** The parts not printed as stored; the same as `_plan` in proof_html.py. */
export function plan(c: Content) {
  const fact = (key: string) => (c.facts_hidden.includes(key) ? undefined : c.facts.find((f) => f.key === key)?.text);
  const edited = c.edited ?? [];
  let figures = c.figures ?? [];
  const saidYears = figures.some((f) => f.label.toLowerCase().includes("year"));
  const years = fact("years");
  const yearsFigure = Boolean(years && !figures.length && !edited.includes("figures") && !c.headline.includes(years) && /^\S{1,6} ./.test(years));
  if (yearsFigure) figures = [{ value: years!.split(" ")[0]!, label: years!.slice(years!.indexOf(" ") + 1) }];
  return {
    role: saidYears || edited.includes("figures") ? c.headline.replace(/,? ?[\d.+]+ years? of experience$/, "") : c.headline,
    figures,
    yearsFigure,
    notes: ["overlap_hours", "notice_period"].flatMap((key): [string, string][] => {
      const text = fact(key);
      const at = text?.indexOf(": ") ?? -1;
      return !text ? [] : at < 0 ? [["Also", text]] : [[text.slice(0, at), text.slice(at + 2)]];
    }),
    github: c.links.some((l) => hostOf(l.url).includes("github") && l.detail) ? "" : ["github_since", "github_repos"].flatMap((k) => fact(k) ?? []).join(", "),
    ask: c.ask || (edited.includes("ask") ? "" : ASK_DEFAULT),
  };
}

const labelOf = (l: PageLink) => {
  const said = l.label.split(" (")[0]!;
  return [hostOf(l.url), l.url].includes(said.toLowerCase().replace(/^www\./, "")) ? "Link" : said;
};

function splitLinks(c: Content): [PageLink[], PageLink[]] {
  if (c.links.length <= 3) return [c.links, []];
  let main = c.links.filter((l) => ["Website", "GitHub"].includes(labelOf(l))).slice(0, 3);
  if (c.edited?.includes("links") || !main.length) main = c.links.slice(0, 3);
  return [main, c.links.filter((l) => !main.includes(l))];
}

export const headOf = (company: string) => (company.length <= LONG_COMPANY ? `${company} is building` : "You are building");
export const openAt = (company: string) => `Open at ${company.length <= LONG_COMPANY ? company : "your company"}`;

// ------------------------------------------------------------------ the parts (the editor shows them too)

/** The paper: everything inside has the page's own colours and type. */
export function Paper({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx("proof-page", className)}>{children}</div>;
}

export function Figures({ figures }: { figures: NonNullable<Content["figures"]> }) {
  return (
    <dl className="figs">
      {figures.map((f, n) => (
        <div key={n}>
          <dt>{f.label}</dt>
          <dd>{f.value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Noticed({ content }: { content: Content }) {
  const sources = content.noticed_sources ?? [];
  return (
    <>
      <p className="lede">{content.noticed}</p>
      {sources.length > 0 && (
        <p className="read">
          Read at{" "}
          {sources.map((s) => (
            <A key={s.url} url={s.url} className="src">
              {s.date ? `${s.host}, ${date(s.date)}` : s.host}
            </A>
          ))}
        </p>
      )}
    </>
  );
}

export function WorkRow({ work: d, head, sharedSource }: { work: Work; head: string; /** Its address is said once, under the list. */ sharedSource?: boolean }) {
  const steps = d.how ? ([["The problem", d.how.problem], ["What I did", d.how.did], ["The trade-off", d.how.tradeoff]] as const).filter(([, text]) => text) : [];
  return (
    <div className="row">
      {d.match && (
        <>
          <div className="theirs">
            <span className="lab">{head}</span>
            <p>{d.match}</p>
          </div>
          <span className="wire" aria-hidden />
        </>
      )}
      <div className="mine">
        <span className="lab">I have built</span>
        <h5 className="n3">{d.title}</h5>
        {d.metric && (
          <p className="metric">
            <b>{d.metric.value}</b>
            <span>{d.metric.label}</span>
          </p>
        )}
        {d.text !== d.title && <p className="say">{d.text}</p>}
        {steps.length > 0 && (
          <details className="how">
            <summary>How it was built</summary>
            <dl className="steps">
              {steps.map(([label, text]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{text}</dd>
                </div>
              ))}
            </dl>
          </details>
        )}
        {d.source && !sharedSource && (
          <p>
            <a className="ev" href={d.source.url} target="_blank" rel="nofollow noopener noreferrer">
              <b>{d.source_kind === "code" ? "Code" : "Write-up"}</b>
              {shown(d.source.url)}
              <svg className="ar" viewBox="0 0 12 12" aria-hidden>
                <path d="M3 9l6-6M4 3h5v5" />
              </svg>
            </a>
          </p>
        )}
      </div>
    </div>
  );
}

export function Tech({ names }: { names: string[] }) {
  return (
    <>
      <ul className="tech">
        {names.map((t, n) => (
          <li key={n}>{t}</li>
        ))}
      </ul>
      <p className="note">Named in their stack and in my own work.</p>
    </>
  );
}

export function RecordRows({ record: r }: { record: NonNullable<Content["record"]> }) {
  return (
    <>
      <dl className="rec">
        {r.items.map((i, n) => (
          <div key={n}>
            <dt>{i.label}</dt>
            <dd>{i.value}</dd>
          </div>
        ))}
      </dl>
      <p className="note">
        {r.unit}
        {r.source && (
          <>
            , as counted on <A url={r.source.url} />
          </>
        )}
        .
      </p>
    </>
  );
}

export function Roles({ roles }: { roles: NonNullable<Content["open_roles"]> }) {
  if (new Set(roles.map((r) => r.url)).size === 1)
    return (
      <>
        {roles.map((r) => r.title).join(", ")} <A url={roles[0]!.url} className="src" />
      </>
    );
  return (
    <>
      {roles.map((r, n) => (
        <Fragment key={n}>
          {n > 0 && <br />}
          {r.title} <A url={r.url} className="src" />
        </Fragment>
      ))}
    </>
  );
}

export function LinkList({ links }: { links: PageLink[] }) {
  return (
    <ul className="links">
      {links.map((l, n) => (
        <li key={n}>
          <span className="lab">{labelOf(l)}</span>
          <span>
            <A url={l.url} />
            {l.detail && <small>{l.detail}</small>}
          </span>
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ the whole page

const Band = ({ title, part, children }: { title: string; part: string; children: ReactNode }) => (
  <section className="band" data-part={part}>
    <h4 className="n2">{title}</h4>
    <div>{children}</div>
  </section>
);

export function ProofSheet({ content: c, className }: { content: Content; className?: string }) {
  const p = plan(c);
  const head = headOf(c.company);
  const urls = c.done.flatMap((d) => d.source?.url ?? []);
  const repeated = [...new Set(urls)].filter((u) => urls.indexOf(u) !== urls.lastIndexOf(u));
  const [main, rest] = splitLinks(c);
  const next: [string, ReactNode, string][] = [
    ...(c.open_roles?.length ? [[openAt(c.company), <Roles roles={c.open_roles} />, "open_roles"] as [string, ReactNode, string]] : []),
    ...(p.ask ? [["Reply", p.ask, "ask"] as [string, ReactNode, string]] : []),
    ...p.notes.map(([label, text]): [string, ReactNode, string] => [label, text, "facts_hidden"]),
  ];
  const once = (url: string) => {
    const at = c.done.flatMap((d, n) => (d.source?.url === url ? [n] : []));
    const names = at.map((n) => ORDER[n]);
    const lead = at.length === c.done.length ? ({ 2: "Both are", 3: "All three are" }[at.length] ?? "All four are") : `The ${names.slice(0, -1).join(", ")} and ${names.at(-1)} are`;
    return `${lead} ${c.done[at[0]!]!.source_kind === "code" ? "in the code at" : "written up at"} `;
  };
  return (
    // A section, so the page's own header and footer are not landmarks of this app.
    <section aria-label="The page as the reader sees it" data-true-size="" className={className}>
      <Paper>
        <div className="page">
          <header className="top" data-part="top">
            <div>
              <p className="for">
                Written for <b>{c.company}</b>
              </p>
              <h3 className="n1">{c.person}</h3>
              {p.role && <p className="role">{p.role}</p>}
              {c.looking_for && (
                <p className="want" data-part="looking_for">
                  <b>Looking for:</b> {c.looking_for}
                </p>
              )}
            </div>
            {p.figures.length > 0 && <Figures figures={p.figures} />}
          </header>
          <Band title="What I noticed" part="noticed">
            <Noticed content={c} />
          </Band>
          <section className="thread" data-part="done">
            <div className="heads" aria-hidden>
              {c.done.some((d) => d.match) && <h4 className="n2 c">{head}</h4>}
              <h4 className="n2 m">I have built</h4>
            </div>
            <ol>
              {c.done.map((d, n) => {
                const row = <WorkRow work={d} head={head} sharedSource={repeated.includes(d.source?.url ?? "")} />;
                return (
                  <li key={n} className="item" data-part={`done-${n}`}>
                    {n < 2 ? (
                      row
                    ) : (
                      <details className="fold wide">
                        <summary>
                          <span>
                            {d.title}
                            <small>One more piece of work</small>
                          </span>
                        </summary>
                        {row}
                      </details>
                    )}
                  </li>
                );
              })}
            </ol>
            {repeated.map((u) => (
              <p key={u} className="once">
                <span>
                  {once(u)}
                  <A url={u} />.
                </span>
              </p>
            ))}
          </section>
          {c.shared_tech && c.shared_tech.length > 0 && (
            <Band title="On both sides" part="shared_tech">
              <Tech names={c.shared_tech} />
            </Band>
          )}
          {c.record && (
            <Band title="Public record" part="record">
              <details className="fold wide">
                <summary className="plain">
                  {c.record.unit} in {c.record.items.length === 1 ? "1 project" : `${c.record.items.length} projects`}
                </summary>
                <RecordRows record={c.record} />
              </details>
            </Band>
          )}
          {next.length > 0 && (
            <Band title="Next" part="next">
              <dl className="ask">
                {next.map(([label, text, part], n) => (
                  <div key={n} data-part={part} className={next.length === 1 ? "wide" : undefined}>
                    <dt>{label}</dt>
                    <dd>{text}</dd>
                  </div>
                ))}
              </dl>
            </Band>
          )}
          {(c.links.length > 0 || p.github) && (
            <Band title="Elsewhere" part="links">
              {main.length > 0 && <LinkList links={main} />}
              {rest.length > 0 && (
                <details className="fold">
                  <summary className="plain">
                    {rest.length} more: {[...new Set(rest.map((l) => (labelOf(l) === "Link" ? shown(l.url) : labelOf(l))))].join(", ")}
                  </summary>
                  <LinkList links={rest} />
                </details>
              )}
              {p.github && <p className="note">{p.github}.</p>}
            </Band>
          )}
          <footer>Made with Outbound. {c.person.split(" ")[0] || "The author"} reviewed this page before sharing it.</footer>
        </div>
      </Paper>
    </section>
  );
}
