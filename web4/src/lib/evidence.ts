/**
 * A source link is shown only when it points to the page that holds the evidence. A bare homepage
 * proves nothing, so it is dropped (the server no longer stores one; older leads still have them).
 * Mirrors outbound/domain/evidence.py::is_homepage.
 */
const bare = (host: string) => host.replace(/^www\./, "").toLowerCase();

function parse(source: string | undefined): URL | null {
  if (!source) return null;
  try {
    const u = new URL(source);
    return u.protocol === "http:" || u.protocol === "https:" ? u : null;
  } catch {
    return null;
  }
}

function isOwn(host: string, domain: string): boolean {
  const h = bare(host);
  const d = bare(domain);
  return !!d && (h === d || h.endsWith(`.${d}`));
}

function isHome(u: URL, domain: string): boolean {
  const root = /^\/*(index\.(html?|php))?$/i.test(u.pathname);
  return root && (!domain || isOwn(u.host, domain));
}

/** The link to show and its label, or null when there is nothing specific to link. */
export function evidenceLink(source: string | undefined, domain = ""): { href: string; label: string } | null {
  const u = parse(source);
  if (!u || isHome(u, domain)) return null;
  const host = bare(u.host);
  if (!isOwn(u.host, domain)) return { href: u.href, label: host };
  const path = u.pathname.replace(/\/$/, "");
  return { href: u.href, label: path.length > 28 ? `${host}${path.slice(0, 27)}…` : `${host}${path}` };
}

/** True when the evidence is from their homepage: the stored source is the homepage, or the server said so. */
export function fromTheirSite(source: string | undefined, domain = "", fromSite = false): boolean {
  if (fromSite) return true;
  const u = parse(source);
  return !!u && isHome(u, domain) && !!domain && isOwn(u.host, domain);
}
