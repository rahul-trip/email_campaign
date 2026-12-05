/**
 * What a job seeker shows about themselves: the résumé (enough by itself), three more cards, and a quieter row
 * for other documents. GitHub and Website hold several. Each entry, field and file has its own
 * progress and its own error, so one that fails never hides another.
 */
import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Briefcase, CheckCircle2, CodeXml, FileText, Globe, Link2, Loader2, Plus } from "lucide-react";
import { createContext, useContext, useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { asUpload, client, multipart, ok, type Schemas } from "../../../api/client";
import { cx } from "../../../lib/cx";
import { Button, Input } from "../../../ui/core";
import { FileBox, FormField } from "./fields";

type Source = Schemas["CandidateSourceOut"];
type View = Schemas["CandidateSourcesOut"];
type SourceKind = Schemas["CandidateSourceKind"];
type Suggested = Schemas["SuggestedLinkOut"];

const RESUME_FILES = ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const DOCUMENT_FILES = `${RESUME_FILES},.txt,.md,text/plain,text/markdown`;
const MAX_BYTES = 5 * 1024 * 1024;

export const useSources = (enabled = true) => useQuery({ queryKey: ["candidate-sources"], queryFn: () => ok(client.GET("/api/candidate/sources")), enabled, staleTime: 10_000 });

/** Something is still being read, added or removed. */
export const useSourcesBusy = () => useIsMutating({ mutationKey: ["candidate-source"] }) > 0;

/** The links found in the résumé that are not added yet (the server leaves out what is held). */
export const foundLinks = (view: View) => {
  const have = new Set(view.sources.map((s) => linkKey(s.url)));
  return (view.suggested_links ?? []).filter((link) => !have.has(linkKey(link.url)));
};

const KIND_WORD: Record<string, string> = { github: "GitHub", linkedin: "LinkedIn", website: "website" };

/** "3 added", or what is still needed. */
export const sourcesLine = (view: View) => (view.ready ? `${view.sources.length} added` : "Add your résumé");

/** What is missing before we can suggest anything, or that nothing is. A résumé alone is enough. */
export function sourcesNeed(view: View): string {
  if (view.ready) return view.sources.some((s) => s.kind === "resume" && s.counted) ? "Your résumé is enough; other sources make the suggestions better." : "Ready.";
  return "Upload your résumé to go on. No résumé? Two of the other sources work too.";
}

type Change = { kind: SourceKind; url: string } | { kind: SourceKind; file: File } | { remove: string };

function useChange() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: ["candidate-source"],
    mutationFn: (change: Change) => {
      if ("remove" in change) return ok(client.DELETE("/api/candidate/sources/id/{source_id}", { params: { path: { source_id: change.remove } } }));
      const path = { params: { path: { kind: change.kind } } };
      if ("url" in change) return ok(client.PUT("/api/candidate/sources/{kind}", { ...path, body: { url: change.url } }));
      if (change.file.size > MAX_BYTES) throw new Error("The file is larger than 5 MB.");
      return ok(client.POST("/api/candidate/sources/{kind}/upload", { ...path, body: { file: asUpload(change.file) }, bodySerializer: multipart }));
    },
    onSuccess: (view) => {
      queryClient.setQueryData(["candidate-sources"], view);
      // Another change may have finished in between, so the list is read again as well.
      for (const key of ["candidate-sources", "setup"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
}
type Changing = ReturnType<typeof useChange>;

/** The list, and whether the profile was confirmed: then removing the last one has a consequence. */
const ViewContext = createContext<{ view: View; confirmed: boolean } | null>(null);
const useView = () => useContext(ViewContext)!;

const count = (n: number, one: string, many: string) => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;

/** What was read, such as "12,400 characters read" or "41 public repositories". */
function whatWasRead(source: Source): string {
  if (source.kind === "github") return count(Number(source.facts.public_repos ?? 0), "public repository", "public repositories");
  if (source.characters > 0) return `${count(source.characters, "character", "characters")} read`;
  return "Address saved";
}

const shortUrl = (url: string) => url.replace(/^https?:\/\/(www\.)?/, "");

/** A scan has no text to read: another file, or two of the other sources, are the ways on. */
const SCAN = "We could not read text in this file.";
const orOthers = (message: string) => {
  if (!message.startsWith(SCAN)) return message;
  return /try again\.$/.test(message) ? message.replace(/try again\.$/, "try again, or add two of the other sources.") : `${message} Or add two of the other sources.`;
};

/** After a control that had the keyboard is gone, the keyboard goes to the card it was in. */
function useKeepFocus() {
  const ref = useRef<HTMLHeadingElement>(null);
  const keep = () =>
    window.setTimeout(() => {
      if (!document.activeElement || document.activeElement === document.body) ref.current?.focus({ preventScroll: true });
    }, 50);
  return { ref, keep };
}

/** `part`: the résumé alone (setup asks for nothing else), or the other sources (behind "Add more sources"). */
export function SourceCards({ view, confirmed, part }: { view: View; confirmed: boolean; part?: "resume" | "more" }) {
  return (
    <ViewContext value={{ view, confirmed }}>
      <div className="@container">
        <ul className={cx("grid items-stretch gap-3", part !== "resume" && "@2xl:grid-cols-2")}>
          {part !== "more" && <Resume />}
          {part !== "resume" && (
            <>
              <LinkSources kind="github" title="GitHub" icon={<CodeXml className="size-5" aria-hidden />} label="GitHub username" placeholder="e.g. your-username" reading="Reading your GitHub profile…" about="What you build and the languages you use, from your public repositories." />
              <LinkSources kind="website" title="Website" icon={<Globe className="size-5" aria-hidden />} label="Website address" placeholder="e.g. https://your-site.com" reading="Reading your website…" about="Your projects and writing in your own words, such as a portfolio or a blog." />
              <LinkedIn />
              <Documents />
            </>
          )}
        </ul>
      </div>
    </ViewContext>
  );
}

/** One card: its name, whether it is added, what is held, and the ways to add. */
function SourceCard({ title, icon, sources, adding, reading, about, children }: { title: string; icon: ReactNode; sources: Source[]; /** The card's own way to add. */ adding: Changing; reading: string; /** What it gives the profile, in one line. */ about: string; children?: ReactNode }) {
  const id = useId();
  const { ref, keep } = useKeepFocus();
  const was = useRef(false);
  useEffect(() => {
    if (was.current && !adding.isPending) keep(); // the form that had the keyboard was hidden meanwhile
    was.current = adding.isPending;
  });
  return (
    <li aria-labelledby={id} className="card flex min-w-0 flex-col gap-3 p-4">
      <div className="flex items-center gap-3">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-surface-3 text-primary">{icon}</span>
        <h3 id={id} ref={ref} tabIndex={-1} className="text-heading font-semibold text-ink outline-none">
          {title}
        </h3>
        {sources.some((s) => s.counted) && (
          <span className="ml-auto inline-flex items-center gap-1.5 text-small font-semibold text-good">
            <CheckCircle2 className="size-4" aria-hidden /> Added
          </span>
        )}
      </div>
      <p className="-mt-1 text-small text-muted">{about}</p>
      <Entries sources={sources} title={title} onRemoved={keep} />
      <Reading on={adding.isPending}>{reading}</Reading>
      {!adding.isPending && children && <div className="space-y-3">{children}</div>}
    </li>
  );
}

/** Work under way, in words a screen reader hears when they appear. */
const Reading = ({ on, children }: { on: boolean; children: ReactNode }) => (
  <div role="status" className="empty:hidden">
    {on && (
      <p className="flex items-center gap-2.5 rounded-xl bg-working-soft px-3 py-2 text-body font-medium text-working">
        <Loader2 className="size-4 shrink-0 animate-spin motion-reduce:animate-none" aria-hidden />
        {children}
      </p>
    )}
  </div>
);

function Entries({ sources, title, onRemoved }: { sources: Source[]; title: string; onRemoved: () => void }) {
  if (!sources.length) return null;
  return (
    <ul aria-label={`${title}: added`} className="divide-y divide-line rounded-xl bg-surface-2">
      {sources.map((source) => (
        <Entry key={source.id} source={source} title={title} onRemoved={onRemoved} />
      ))}
    </ul>
  );
}

const ErrorLine = ({ id, children }: { id?: string; children: ReactNode }) => (
  <p id={id} role="alert" className="flex gap-1.5 text-small text-error [overflow-wrap:anywhere]">
    <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
    <span className="min-w-0">{children}</span>
  </p>
);

/** One thing added: what was read or why not, and Remove. */
function Entry({ source, title, onRemoved }: { source: Source; title: string; onRemoved: () => void }) {
  const { view, confirmed } = useView();
  const change = useChange();
  const [asking, setAsking] = useState<boolean>(); // false after "Keep": the keyboard goes back to Remove
  const only = view.sources.filter((s) => s.kind === source.kind).length === 1;
  const name = source.filename ?? (source.url ? shortUrl(source.url) : title);
  const error = change.isPending ? null : change.error ? change.error.message : source.error;
  // Removing asks nothing, unless a confirmed profile would be left with too little to draft from.
  const last = source.counted && source.kind !== "document" && !view.sources.some((s) => s.id !== source.id && s.kind === source.kind && s.counted);
  const below = confirmed && last && view.counted === view.needed;
  // A promise, because this entry is gone by then and its own callbacks no longer run.
  const remove = () => void change.mutateAsync({ remove: source.id }).then(onRemoved, () => undefined);
  const removing = change.isPending && "remove" in change.variables;
  return (
    <li className="px-3 py-2">
      <div className="flex items-center gap-3">
        <div className="min-w-0 flex-1 text-body">
          <p className="truncate font-medium text-ink" title={name}>
            {name}
          </p>
          {source.filename && source.url && <p className="truncate text-ink-2">{shortUrl(source.url)}</p>}
          {change.isPending ? (
            <p role="status" className="text-small text-working">
              {removing ? "Removing…" : "Reading again…"}
            </p>
          ) : (
            !source.error && !source.glance && !source.about && <p className="text-small text-muted">{whatWasRead(source)}</p>
          )}
        </div>
        {!asking && (
          <Button variant="ghost" size="sm" aria-label={`Remove ${only && source.kind !== "document" ? title : name}`} className="-mr-2" autoFocus={asking === false} disabled={change.isPending} onClick={() => (below ? setAsking(true) : remove())}>
            Remove
          </Button>
        )}
      </div>
      {!change.isPending && !source.error && source.glance && <Glance glance={source.glance} />}
      {!change.isPending && !source.error && !source.glance && source.about && (
        <p data-testid="site-glance" className="mt-1 text-small text-ink-2 [overflow-wrap:anywhere]">
          <span className="font-semibold text-ink">We read:</span> {source.about}
        </p>
      )}
      {error && (
        <div className="flex flex-wrap items-start justify-between gap-x-3">
          <ErrorLine>{error}</ErrorLine>
          {source.error && source.url && (
            <button type="button" aria-label={`Try again: ${name}`} onClick={() => change.mutate({ kind: source.kind, url: source.url! })} className="press rounded text-small font-semibold text-primary hover:underline">
              Try again
            </button>
          )}
        </div>
      )}
      {asking && (
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1">
          <p role="alert" className="min-w-0 flex-1 basis-40 text-small text-attention">
            Your profile is drafted from this. Without it there is too little to draft from.
          </p>
          <div className="-mr-2 ml-auto flex">
            <Button variant="ghost" size="sm" disabled={change.isPending} autoFocus onClick={() => setAsking(false)}>
              Keep
            </Button>
            <Button variant="ghost" size="sm" disabled={change.isPending} onClick={remove}>
              Remove anyway
            </Button>
          </div>
        </div>
      )}
    </li>
  );
}

const ofKind = (view: View, kind: SourceKind) => view.sources.filter((s) => s.kind === kind);

/** What was understood from the résumé, read by code from its text, so the person sees it at once. */
function Glance({ glance }: { glance: NonNullable<Source["glance"]> }) {
  // "Role at Employer": the employer comes without its legal form (LLC, Ltd).
  const role = glance.role && glance.employer ? `${glance.role} at ${glance.employer}` : glance.role;
  const parts = [glance.name, role, glance.years != null ? `${glance.years} ${glance.years === 1 ? "year" : "years"}` : "", (glance.skills ?? []).join(", ")].filter(Boolean);
  return (
    <div data-testid="resume-glance" className="mt-1 text-small">
      <p className="text-ink-2">
        <span className="font-semibold text-ink">We read:</span> {parts.join(" · ")}
      </p>
      <p className="text-muted">Not right? You check every line on the next step.</p>
    </div>
  );
}

function Resume() {
  const { view } = useView();
  const sources = ofKind(view, "resume");
  const add = useChange();
  const id = useId();
  return (
    <SourceCard title="Résumé" icon={<FileText className="size-5" aria-hidden />} sources={sources} adding={add} reading="Reading your résumé…" about="The one thing we need. We read who you are, your work and the jobs to look for from it.">
      {!sources.some((s) => s.counted) && (
        <>
          <FileBox label={add.error ? "Try again with another file" : "Choose your résumé, or drop it here"} line="PDF or Word (.docx), up to 5 MB" accept={RESUME_FILES} describedBy={add.error ? id : undefined} onFiles={([file]) => file && add.mutate({ kind: "resume", file })} />
          {add.error && <ErrorLine id={id}>{orOthers(add.error.message)}</ErrorLine>}
        </>
      )}
    </SourceCard>
  );
}

/** A box for an address or a name, with its own Add button and its own error. Enter works too. */
function LinkForm({ kind, title, label, placeholder, change, focus, onCancel, onAdded }: { kind: SourceKind; title: string; label: string; placeholder: string; change: Changing; focus?: boolean; onCancel?: () => void; onAdded?: () => void }) {
  // What was typed is kept while it is being read, and after a refusal.
  const sent = change.error && change.variables && "url" in change.variables ? change.variables.url : "";
  const [text, setText] = useState(sent);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (focus || sent) form.current?.querySelector("input")?.focus({ preventScroll: true });
  }, [focus, sent]);
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim()) change.mutate({ kind, url: text.trim() }, { onSuccess: onAdded });
  };
  return (
    <form ref={form} onSubmit={submit} onKeyDown={(event) => event.key === "Escape" && onCancel?.()}>
      <FormField label={label} error={sent ? change.error?.message : undefined}>
        {(field) => (
          <div className="flex gap-2">
            <Input {...field} value={text} maxLength={500} autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder={placeholder} onChange={(event) => setText(event.target.value)} className="min-w-0" />
            <Button type="submit" variant="secondary" disabled={!text.trim()} aria-label={`Add ${title}`}>
              Add
            </Button>
            {onCancel && (
              <Button variant="ghost" className="-ml-1 px-2" onClick={onCancel}>
                Cancel
              </Button>
            )}
          </div>
        )}
      </FormField>
    </form>
  );
}

/** What makes two links the same: case, the scheme, a leading "www." and a trailing slash do not count. */
const linkKey = (url: string | null) =>
  (url ?? "")
    .trim()
    .toLowerCase()
    .replace(/\/+$/, "")
    .replace(/^[a-z]+:\/\//, "")
    .replace(/^www\./, "");

/** Links read from the résumé's text (never opened), each added with one press; an added one goes. */
function FromResume({ kind, title, change }: { kind: Suggested["kind"]; title: string; change: Changing }) {
  const { view } = useView();
  const id = useId();
  const have = new Set(view.sources.map((s) => linkKey(s.url)));
  const links = (view.suggested_links ?? []).filter((link) => link.kind === kind && !have.has(linkKey(link.url)));
  if (!links.length) return null;
  return (
    <div className="rounded-xl bg-surface-2 px-3 py-2">
      <p id={id} className="text-small font-semibold text-ink-2">
        Found in your résumé
      </p>
      <ul aria-labelledby={id} className="divide-y divide-line">
        {links.map((link) => (
          <li key={link.url} className="flex items-center gap-3 py-1.5">
            <span className="min-w-0 flex-1 truncate text-body text-ink" title={link.url}>
              {link.label || shortUrl(link.url)}
            </span>
            <Button variant="secondary" size="sm" aria-label={`Add ${link.label || shortUrl(link.url)} to ${title}`} onClick={() => change.mutate({ kind, url: link.url })}>
              <Plus className="size-4" aria-hidden /> Add
            </Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Every link found in the résumé, added with one press (each card still offers its own). Beside the count, as the fastest way on. */
export function FoundAll({ view }: { view: View }) {
  const add = useChange();
  const [at, setAt] = useState(0);
  const [failed, setFailed] = useState(0);
  const links = foundLinks(view);
  if (!links.length && !add.isPending) return null;
  const names = [...new Set(links.map((link) => KIND_WORD[link.kind] ?? link.kind))];
  const addAll = async () => {
    setFailed(0);
    let missed = 0;
    for (const [i, link] of links.entries()) {
      setAt(i + 1);
      // One after another: each answer is the whole list, and the last one wins.
      await add.mutateAsync({ kind: link.kind, url: link.url }).catch(() => (missed += 1));
    }
    setAt(0);
    setFailed(missed);
  };
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-card border border-primary-line bg-primary-soft px-4 py-3" data-testid="found-all">
      <p className="min-w-0 flex-1 basis-56 text-body text-ink" role="status">
        {at ? (
          `Adding ${at} of ${links.length}…`
        ) : (
          <>
            <span className="font-semibold">Found in your résumé:</span> {names.join(", ")}. They make the suggestions better: add them in one go, or one at a time under “Add more sources”.
          </>
        )}
        {failed > 0 && !at && <span className="block text-small text-error">{failed === 1 ? "One could not be added." : `${failed} could not be added.`} Try it again under “Add more sources”.</span>}
      </p>
      <Button busy={add.isPending} disabled={!links.length} onClick={() => void addAll()}>
        <Plus className="size-4" aria-hidden /> Add all found ({links.length})
      </Button>
    </div>
  );
}

/** GitHub and Website: every account or site, and a quiet "Add another" until the limit. */
function LinkSources({ kind, title, icon, label, placeholder, reading, about }: { kind: "github" | "website"; title: string; icon: ReactNode; label: string; placeholder: string; reading: string; about: string }) {
  const { view } = useView();
  const sources = ofKind(view, kind);
  const add = useChange();
  const [more, setMore] = useState<boolean>(); // false after the form closed: the keyboard goes to "Add another"
  const limit = view.limits[kind] ?? 1;
  const full = sources.length >= limit;
  const first = !sources.some((s) => s.counted);
  return (
    <SourceCard title={title} icon={icon} sources={sources} adding={add} reading={reading} about={about}>
      {!full && <FromResume kind={kind} title={title} change={add} />}
      {full ? (
        <p className="text-small text-muted">{limit} is the most. Remove one to add another.</p>
      ) : first || more ? (
        <LinkForm
          kind={kind}
          title={title}
          label={label}
          placeholder={placeholder}
          change={add}
          focus={more}
          onAdded={() => setMore(false)}
          onCancel={
            first
              ? undefined
              : () => {
                  setMore(false);
                  add.reset();
                }
          }
        />
      ) : (
        <Button variant="ghost" size="sm" aria-label={`Add another ${title}`} autoFocus={more === false} className="-ml-2 px-2 text-primary hover:text-primary" onClick={() => setMore(true)}>
          <Plus className="size-4" aria-hidden /> Add another
        </Button>
      )}
    </SourceCard>
  );
}

function LinkedIn() {
  const { view } = useView();
  const sources = ofKind(view, "linkedin");
  const add = useChange();
  const id = useId();
  const fileFailed = Boolean(add.error && add.variables && "file" in add.variables);
  return (
    <SourceCard title="LinkedIn" icon={<Briefcase className="size-5" aria-hidden />} sources={sources} adding={add} reading="Saving your LinkedIn…" about="Your work history, read from a PDF of your profile.">
      {!sources.some((s) => s.url) && <FromResume kind="linkedin" title="LinkedIn" change={add} />}
      {!sources.some((s) => s.url) && <LinkForm kind="linkedin" title="LinkedIn" label="LinkedIn address" placeholder="e.g. https://linkedin.com/in/you" change={add} />}
      {!sources.some((s) => s.filename) && (
        <details open={fileFailed || undefined}>
          <summary className="w-fit cursor-pointer py-0.5 text-small font-semibold text-primary pointer-coarse:py-3">Upload your LinkedIn profile as a PDF</summary>
          <div className="mt-2 space-y-2">
            <FileBox compact label="Choose the PDF, or drop it here" line="On LinkedIn: your profile → More → Save to PDF." accept={RESUME_FILES} describedBy={fileFailed ? id : undefined} onFiles={([file]) => file && add.mutate({ kind: "linkedin", file })} />
            {fileFailed && <ErrorLine id={id}>{add.error!.message}</ErrorLine>}
          </div>
        </details>
      )}
      <p className="flex gap-2 text-small text-muted">
        <Link2 className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span className="min-w-0">We show the address on your proof-of-work page, so a reader can find you. We never open or read it: your profile is drafted from the PDF.</span>
      </p>
    </SourceCard>
  );
}

/** A chosen file that is not in the list yet: waiting, being read, or refused. */
type Queued = { id: number; file: File; state: "waiting" | "reading" | "failed"; error?: string };

/** Other papers, quieter than the four: any number at once, read one after another. */
function Documents() {
  const { view } = useView();
  const sources = ofKind(view, "document");
  const add = useChange();
  const id = useId();
  const { ref, keep } = useKeepFocus();
  const [queue, setQueue] = useState<Queued[]>([]);
  const next = useRef(0);
  const reading = useRef(Promise.resolve());
  const set = (item: number, change: Partial<Queued>) => setQueue((now) => now.map((q) => (q.id === item ? { ...q, ...change } : q)));
  const drop = (item: number) => setQueue((now) => now.filter((q) => q.id !== item));
  const choose = (files: File[]) => {
    const chosen = files.map((file): Queued => ({ id: next.current++, file, state: "waiting" }));
    // The files refused before are done with: the person has chosen again.
    setQueue((now) => [...now.filter((q) => q.state !== "failed"), ...chosen]);
    for (const item of chosen)
      reading.current = reading.current.then(async () => {
        set(item.id, { state: "reading" });
        try {
          await add.mutateAsync({ kind: "document", file: item.file });
          drop(item.id);
        } catch (error) {
          set(item.id, { state: "failed", error: error instanceof Error ? error.message : "The file could not be read." });
        }
      });
  };
  const limit = view.limits.document ?? 10;
  const full = sources.length >= limit;
  return (
    <li aria-labelledby={id} className="min-w-0 rounded-card border border-line p-4 @2xl:col-span-2">
      <div className="grid items-center gap-3 @2xl:grid-cols-2">
        <div className="min-w-0">
          <h3 id={id} ref={ref} tabIndex={-1} className="text-body font-semibold text-ink outline-none">
            Other documents (optional)
          </h3>
          <p id={`${id}-about`} className="text-small text-muted">
            More detail for your profile, such as a project write-up. They add to your résumé and never stand in for it. Leave out anything an employer keeps confidential.
          </p>
        </div>
        {full ? (
          <p className="text-small text-muted">{limit} is the most. Remove one to add another.</p>
        ) : (
          <FileBox compact multiple label="Choose files, or drop them here" line="PDF, Word, text or Markdown, up to 5 MB each" accept={DOCUMENT_FILES} describedBy={`${id}-about`} onFiles={choose} />
        )}
      </div>
      {(sources.length > 0 || queue.length > 0) && (
        <div className="mt-3 space-y-2">
          <Entries sources={sources} title="Other documents" onRemoved={keep} />
          {queue.length > 0 && (
            <ul aria-label="Files being added" className="divide-y divide-line rounded-xl bg-surface-2">
              {queue.map((item) => (
                <li key={item.id} className="flex items-center gap-3 px-3 py-2">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-body font-medium text-ink" title={item.file.name}>
                      {item.file.name}
                    </p>
                    {item.state === "failed" ? (
                      <ErrorLine>{item.error}</ErrorLine>
                    ) : (
                      <p role="status" className={cx("flex items-center gap-1.5 text-small", item.state === "reading" ? "text-working" : "text-muted")}>
                        {item.state === "reading" && <Loader2 className="size-3.5 animate-spin motion-reduce:animate-none" aria-hidden />}
                        {item.state === "reading" ? "Reading…" : "Waiting"}
                      </p>
                    )}
                  </div>
                  {item.state === "failed" && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="-mr-2"
                      aria-label={`Dismiss ${item.file.name}`}
                      onClick={() => {
                        drop(item.id);
                        keep();
                      }}
                    >
                      Dismiss
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </li>
  );
}
