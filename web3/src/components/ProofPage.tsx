/**
 * A job seeker's proof-of-work page: the panel beside a note that waits for them (read, edit,
 * preview), and the section on the company's page (state, address, views, take it down). Only a
 * job seeker's screens render these. Its links and facts are made by the server; here the person
 * changes the words and leaves facts out.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Check, Copy, ExternalLink, Eye, Pencil, Trash2 } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ApiProblem, client, isConflict, ok, type Schemas } from "../api/client";
import { cx } from "../lib/cx";
import { when } from "../lib/format";
import { Card, Confirm } from "../ui/compat";
import { Button, buttonClass, Callout, Checkbox, Chip, Input, Problem, Skeleton, Textarea } from "../ui/core";
import { Dialog } from "../ui/overlay";

type Item = Schemas["ReviewItemOut"];
type Page = Schemas["ProofPageOut"];
type Content = Schemas["ProofContentOut"];

/** The server's limits (outbound/domain/proof_page.py); the server decides, these only count. */
const LIMIT = { noticed: 400, title: 80, text: 300 };

// ------------------------------------------------------------------ what the person is changing

type Words = { index: number; title: string; text: string };
/** Changes not saved yet. `base` is the page they were made on, so each text stays with its own link. */
export type PageDraft = { noticed: string; done: Words[]; hidden: string[]; base: Content; version: number; editing: boolean };

const draftOf = (page: Page, editing: boolean): PageDraft => ({
  noticed: page.content.noticed,
  done: page.content.done.map((d, index) => ({ index, title: d.title, text: d.text })),
  hidden: page.content.facts_hidden,
  base: page.content,
  version: page.row_version,
  editing,
});

const changed = ({ base, ...d }: PageDraft) =>
  d.noticed !== base.noticed || d.done.length !== base.done.length || d.done.some((x) => x.title !== base.done[x.index]?.title || x.text !== base.done[x.index]?.text) || [...d.hidden].sort().join() !== [...base.facts_hidden].sort().join();

/** The page as it would be with these changes. */
const applied = (draft: PageDraft): Content => ({
  ...draft.base,
  noticed: draft.noticed,
  done: draft.done.map((d) => ({ ...draft.base.done[d.index]!, title: d.title, text: d.text })),
  facts_hidden: draft.hidden,
});

/** The same words on a newer version of the page: each item goes to the one it came from, by its text or its link. */
function moveTo(page: Page, draft: PageDraft): PageDraft {
  const free = new Set(page.content.done.keys());
  const take = (index: number | undefined) => (index !== undefined && free.delete(index) ? index : undefined);
  const done = draft.done.flatMap((mine) => {
    const was = draft.base.done[mine.index];
    const find = (same: (d: Content["done"][number]) => boolean) => take([...free].find((i) => same(page.content.done[i]!)));
    const index = find((d) => d.title === was?.title && d.source?.url === was?.source?.url) ?? find((d) => d.source?.url === was?.source?.url) ?? take([...free][0]);
    return index === undefined ? [] : [{ ...mine, index }];
  });
  return { ...draft, done, hidden: draft.hidden.filter((key) => page.content.facts.some((f) => f.key === key)), base: page.content, version: page.row_version, editing: true };
}

// Kept outside the page's state, so leaving Notes ready and coming back does not lose the words.
let kept: Record<string, PageDraft> = {};

/** The unsaved page changes of every waiting note, by message. They outlive moving to another note. */
export function usePageDrafts(waiting: string[]) {
  const [drafts, setDrafts] = useState(kept);
  const set = (message: string, draft: PageDraft | null) => {
    kept = { ...kept };
    if (draft) kept[message] = draft;
    else delete kept[message];
    setDrafts(kept);
  };
  const unsaved = waiting.some((id) => drafts[id] && changed(drafts[id]));
  useEffect(() => {
    if (!unsaved) return;
    const ask = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", ask);
    return () => window.removeEventListener("beforeunload", ask);
  }, [unsaved]);
  return { drafts, set };
}

/** Is the page's address in the note? The server looks for its last part, the secret one. */
const inNote = (page: Page, text: string) => Boolean(page.address && text.includes(page.address.split("/").pop()!));

/** The address back on its own line, where it was: before the line that followed it. */
function putBack(address: string, written: string, text: string): string | null {
  const next = written.split(address)[1]?.trim().split("\n")[0];
  const at = next ? text.lastIndexOf(`\n${next}`) : -1;
  return at < 0 ? null : `${text.slice(0, at).trimEnd()}\n\n${address}\n\n${text.slice(at + 1)}`;
}

/** Everything the note's screen needs to know about its page. Null for a seller. */
export function usePageEdit({ item, text, draft, setDraft }: { item: Item; text: string; draft?: PageDraft; setDraft: (draft: PageDraft | null) => void }) {
  const queryClient = useQueryClient();
  const messageId = item.message.id;
  const page = item.proof_page ?? null;
  const dirty = Boolean(page?.state === "draft" && draft && changed(draft));
  const store = (fresh: Item) => queryClient.setQueryData<Item[]>(["review"], (all) => all?.map((x) => (x.message.id === messageId ? fresh : x)));
  const [note, setNote] = useState("");
  const save = useMutation({
    mutationFn: (d: PageDraft) =>
      ok(client.PUT("/api/review/{message_id}/page", { params: { path: { message_id: messageId } }, body: { noticed: d.noticed, done: d.done, facts_hidden: d.hidden, row_version: d.version } })),
    onMutate: () => setNote(""),
    onSuccess: (fresh) => {
      store(fresh);
      setDraft(null);
      setNote("Page saved.");
    },
    // A sentence about one field is shown beside it, so the fields must be open.
    onError: (error, d) => fieldOf(error) && setDraft({ ...d, editing: true }),
  });
  const reload = useMutation({
    mutationFn: () => ok(client.GET("/api/review/{message_id}", { params: { path: { message_id: messageId } } })),
    onSuccess: ({ item: fresh }) => {
      store(fresh);
      if (draft && fresh.proof_page) setDraft(moveTo(fresh.proof_page, draft));
      save.reset();
      setNote("Loaded again. Your words are kept. Save the page to use them.");
    },
  });
  const linked = Boolean(page && inNote(page, text));
  return { page, draft, setDraft, dirty, save, reload, linked, note, setNote, publishes: page?.state === "draft" && linked };
}
export type PageEdit = ReturnType<typeof usePageEdit>;

/** What pressing Approve does, in the Approve button's hint. */
export function approveHint({ page, linked, dirty }: Pick<PageEdit, "page" | "linked" | "dirty">): string {
  const saves = "Approving saves the note as a draft in your mailbox";
  if (page?.state === "draft" && linked) return `${saves} and makes the page public at this address.${dirty ? " Your changes to the page are saved first." : ""}`;
  if (page?.state === "draft") return `${saves}. The page is not published, because its address is not in the note.`;
  if (page?.state === "published") return `${saves}. The page is live already.`;
  return `${saves} within 15 minutes. Nothing is sent.`;
}

/** The field a 422 is about, from how its sentence starts ("Title 2 is empty."). */
function fieldOf(error: unknown): string | null {
  if (!(error instanceof ApiProblem) || error.status !== 422) return null;
  const m = /^(What you noticed|Title (\d)|Text (\d))/.exec(error.message);
  return m ? (m[2] ? `title-${Number(m[2]) - 1}` : m[3] ? `text-${Number(m[3]) - 1}` : "noticed") : null;
}

// ------------------------------------------------------------------ small parts

const heading = "text-body font-semibold text-ink";
const quietLink = "inline-flex max-w-full items-center gap-1.5 text-body font-medium text-primary underline underline-offset-4 [overflow-wrap:anywhere] hover:decoration-2";
const shown = (url: string) => url.replace(/^https?:\/\//, "").replace(/\/$/, "");

function State({ page, linked = true }: { page: Page; linked?: boolean }) {
  if (page.state === "published") return <Chip tone="good" dot className="h-7 !text-body">Live</Chip>;
  if (page.state === "withdrawn") return <Chip tone="stopped" dot className="h-7 !text-body">Taken down</Chip>;
  return linked ? (
    <Chip tone="working" dot className="h-7 !text-body">Goes live when you approve</Chip>
  ) : (
    <Chip tone="attention" dot className="h-7 !text-body">Will not go live</Chip>
  );
}

/** The address, with a copy button. It opens only while the page is live. */
function Address({ page }: { page: Page }) {
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);
  if (!page.address) return <p className="text-body text-muted">This page has no public address.</p>;
  if (page.state === "withdrawn")
    return (
      <div>
        <p className="text-body text-muted line-through [overflow-wrap:anywhere]">{shown(page.address)}</p>
        <p className="mt-1 text-body text-ink-2">This address does not work any more, and never will again.</p>
      </div>
    );
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(page.address!);
      setCopied("yes");
    } catch {
      setCopied("no");
    }
    window.setTimeout(() => setCopied(null), 2500);
  };
  return (
    <div>
      <div className="flex items-start gap-2 rounded-xl border border-line bg-surface-2 p-2 pl-3">
        <div className="min-w-0 flex-1 py-1">
          {page.state === "published" ? (
            <a href={page.address} target="_blank" rel="noreferrer" className={quietLink}>
              {shown(page.address)} <ExternalLink className="size-4 shrink-0" aria-label="(opens in a new tab)" />
            </a>
          ) : (
            <span className="text-body text-ink-2 [overflow-wrap:anywhere]">{shown(page.address)}</span>
          )}
        </div>
        <button type="button" aria-label="Copy the address" title="Copy the address" onClick={() => void copy()} className="press flex size-10 shrink-0 items-center justify-center rounded-lg text-ink-2 hover:bg-surface-3 hover:text-ink">
          {copied === "yes" ? <Check className="size-5 text-good" aria-hidden /> : <Copy className="size-5" aria-hidden />}
        </button>
      </div>
      <p role="status" className="text-body text-muted empty:hidden">
        {copied === "yes" ? "Copied." : copied === "no" ? "Your browser did not allow copying. Select the address instead." : ""}
      </p>
    </div>
  );
}

/** A labelled field that says how many characters are left, with the server's sentence beside it. */
function Limited({ label, value, limit, onChange, error, rows, disabled, autoFocus }: { label: string; value: string; limit: number; onChange: (value: string) => void; error?: string; rows?: number; disabled?: boolean; autoFocus?: boolean }) {
  const id = useId();
  const left = limit - [...value.replace(/\s+/g, " ").trim()].length;
  const props = { id, value, disabled, "data-first": autoFocus || undefined, "aria-invalid": Boolean(error) || left < 0 || undefined, "aria-describedby": error ? `${id}-error ${id}-left` : `${id}-left` };
  const look = cx("text-body", (error || left < 0) && "!border-error");
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-body font-semibold text-ink-2">
        {label}
      </label>
      {rows ? <Textarea {...props} rows={rows} maxLength={limit + 600} className={look} onChange={(e) => onChange(e.target.value)} /> : <Input {...props} maxLength={limit + 100} className={look} onChange={(e) => onChange(e.target.value)} />}
      <p id={`${id}-left`} className={cx("tnum mt-1 text-body", left < 0 ? "font-semibold text-error" : "text-muted")}>
        {left < 0 ? `${-left} too many` : `${left} characters left`}
      </p>
      {error && (
        <p id={`${id}-error`} className="mt-0.5 text-body text-error">
          {error}
        </p>
      )}
    </div>
  );
}

/** When nothing was strong enough for a page. Calm: the note is fine without one. */
function NoPage() {
  return (
    <div className="space-y-3 text-body text-ink-2">
      <p>This note has no page: nothing in your profile or their site was strong enough to show.</p>
      <p>Add your GitHub and your achievements to your profile, so later notes can have one.</p>
      <Link to="/settings" search={{ tab: "profile" }} className={buttonClass("secondary", "md")}>
        Open your profile
      </Link>
    </div>
  );
}

// ------------------------------------------------------------------ beside the note

export function ProofPanel({ edit, readOnly }: { edit: PageEdit; readOnly: boolean }) {
  const { page, draft, setDraft, dirty, save, reload, linked, note, setNote } = edit;
  const [preview, setPreview] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const editing = Boolean(draft?.editing);
  const wasEditing = useRef(editing);
  // The keyboard follows: into the first field when editing starts, back to the button when it ends.
  useEffect(() => {
    if (editing === wasEditing.current) return;
    wasEditing.current = editing;
    box.current?.querySelector<HTMLElement>(editing ? "[data-first]" : "[data-edit]")?.focus();
  }, [editing]);
  const field = fieldOf(save.error);
  useEffect(() => {
    if (field) box.current?.querySelector<HTMLElement>(`[data-field="${field}"] :is(input, textarea)`)?.focus();
  }, [field, save.submittedAt]);

  if (!page) return <NoPage />;
  const open = page.state === "draft" && !readOnly;
  const content = draft && page.state === "draft" ? applied(draft) : page.content;
  const busy = save.isPending || reload.isPending;
  const change = (part: Partial<PageDraft>) => {
    setNote("");
    const next = { ...(draft ?? draftOf(page, false)), ...part };
    setDraft(next.editing || changed(next) ? next : null);
  };
  const said = (name: string) => (field === name ? (save.error as Error).message : undefined);
  const conflict = isConflict(save.error) && (save.error as ApiProblem).code === "version_conflict";
  const undo = () => {
    save.reset();
    setNote(dirty ? "Your changes are undone." : "");
    setDraft(null);
  };

  return (
    <div ref={box} className="space-y-5">
      <div className="space-y-3">
        <State page={page} linked={linked} />
        <Address page={page} />
        {page.state === "draft" && !linked && page.address && <p className="text-body text-ink-2">Its address is not in the note, so approving will not publish the page.</p>}
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => setPreview(true)}>
            <Eye className="size-4" aria-hidden /> Preview
          </Button>
          {open && !editing && (
            <Button variant="secondary" data-edit onClick={() => change({ editing: true })}>
              <Pencil className="size-4" aria-hidden /> Edit the words
            </Button>
          )}
        </div>
      </div>

      {editing && draft && open ? (
        <>
          <div data-field="noticed">
            <Limited label="What I noticed" value={draft.noticed} limit={LIMIT.noticed} rows={6} disabled={busy} autoFocus error={said("noticed")} onChange={(noticed) => change({ noticed })} />
          </div>
          <div role="group" aria-label="Where I have done this" className="space-y-3">
            <h3 className={heading}>Where I have done this</h3>
            <p className="text-body text-muted">You can change the words. Each link stays as it is.</p>
            {draft.done.map((d, n) => {
              const put = (part: Partial<Words>) => change({ done: draft.done.map((x) => (x.index === d.index ? { ...x, ...part } : x)) });
              const source = draft.base.done[d.index]?.source;
              return (
                <div key={d.index} className="space-y-3 rounded-xl border border-line bg-surface-2 p-3">
                  <div data-field={`title-${n}`}>
                    <Limited label={`Title ${n + 1}`} value={d.title} limit={LIMIT.title} disabled={busy} error={said(`title-${n}`)} onChange={(title) => put({ title })} />
                  </div>
                  <div data-field={`text-${n}`}>
                    <Limited label={`Text ${n + 1}`} value={d.text} limit={LIMIT.text} rows={5} disabled={busy} error={said(`text-${n}`)} onChange={(text) => put({ text })} />
                  </div>
                  {source && (
                    <div>
                      <a href={source.url} target="_blank" rel="noreferrer" className={quietLink}>
                        {shown(source.url)} <ExternalLink className="size-4 shrink-0" aria-label="(opens in a new tab)" />
                      </a>
                    </div>
                  )}
                  {draft.done.length > 1 && (
                    <Button variant="ghost" className="-ml-2 px-2" disabled={busy} aria-label={`Remove ${d.title || `item ${n + 1}`}`} onClick={() => change({ done: draft.done.filter((x) => x.index !== d.index) })}>
                      <Trash2 className="size-4" aria-hidden /> Remove this one
                    </Button>
                  )}
                </div>
              );
            })}
          </div>
        </>
      ) : (
        <>
          <div>
            <h3 className={heading}>What I noticed</h3>
            <p className="mt-1.5 text-body text-ink-2 [overflow-wrap:anywhere]">{content.noticed}</p>
          </div>
          <div>
            <h3 className={heading}>Where I have done this</h3>
            <ul className="mt-2 space-y-2">
              {content.done.map((d, n) => (
                <li key={n} className="rounded-xl border border-line bg-surface-2 p-3 [overflow-wrap:anywhere]">
                  <p className="text-body font-semibold text-ink">{d.title}</p>
                  <p className="mt-1 text-body text-ink-2">{d.text}</p>
                  {d.source && (
                    <a href={d.source.url} target="_blank" rel="noreferrer" className={cx(quietLink, "mt-2")}>
                      {shown(d.source.url)} <ExternalLink className="size-4 shrink-0" aria-label="(opens in a new tab)" />
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </div>
        </>
      )}

      {content.facts.length > 0 && (
        <fieldset disabled={!open || busy}>
          <legend className={heading}>Plain facts</legend>
          <p className="mt-0.5 mb-2 text-body text-muted">From your profile and GitHub. Show on the page:</p>
          <div className="space-y-2">
            {content.facts.map((f) => (
              <Checkbox key={f.key} label={f.text} checked={!content.facts_hidden.includes(f.key)} disabled={!open || busy} onChange={(on) => change({ hidden: on ? content.facts_hidden.filter((k) => k !== f.key) : [...content.facts_hidden, f.key] })} />
            ))}
          </div>
        </fieldset>
      )}

      {draft && open && (
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <Button variant="soft" busy={save.isPending} disabled={!dirty || busy} onClick={() => save.mutate(draft)}>
            Save page
          </Button>
          <Button variant="ghost" disabled={busy} onClick={undo}>
            {dirty ? "Undo changes" : "Stop editing"}
          </Button>
        </div>
      )}
      <p role="status" className="text-body text-muted empty:hidden">
        {save.isPending ? "Saving…" : reload.isPending ? "Loading…" : note || (dirty && !save.error ? "Not saved yet. Your changes stay here if you open another note." : "")}
      </p>
      {conflict ? (
        <Callout tone="attention" title="The page was changed elsewhere">
          <p role="alert">Nothing was saved. Load it again: your words stay in the fields.</p>
          <Button variant="secondary" className="mt-3" busy={reload.isPending} onClick={() => reload.mutate()}>
            Load it again
          </Button>
        </Callout>
      ) : (
        save.error && <p role="alert" className="text-body font-medium text-error">{field ? "The page is not saved. Fix the field marked above." : save.error.message}</p>
      )}
      <Problem error={reload.error} />
      {preview && <ProofPreview content={content} live={page.state === "published"} unsaved={dirty} onClose={() => setPreview(false)} />}
    </div>
  );
}

/** Said under the note the moment the page's address leaves it, or when it carries a dead one. */
export function AddressGone({ edit, item, text, setText }: { edit: PageEdit; item: Item; text: string; setText: (text: string) => void }) {
  const { page, linked } = edit;
  const back = page?.address ? putBack(page.address, item.message.generated_body, text) : null;
  const gone = page?.state === "draft" && page.address && !linked;
  const dead = page?.state === "withdrawn" && page.address && linked;
  return (
    <div role="status" className="empty:hidden">
      {gone && (
        <Callout tone="attention" className="mt-3" title="The page's address is not in the note">
          <p>Approving will not publish the page, and this address will never work.</p>
          {back && (
            <Button variant="secondary" className="mt-3" onClick={() => setText(back)}>
              Put the address back
            </Button>
          )}
        </Callout>
      )}
      {dead && (
        <Callout tone="attention" className="mt-3" title="This note links a page you took down">
          <p>The address does not work any more. Take it out of the note before you approve.</p>
          <Button
            variant="secondary"
            className="mt-3"
            onClick={() =>
              setText(
                text
                  .split("\n")
                  .filter((line) => line.trim() !== page.address)
                  .join("\n")
                  .replace(/\n{3,}/g, "\n\n"),
              )
            }
          >
            Take the address out
          </Button>
        </Callout>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ as the reader will see it

/**
 * The public page, from the same content: the same parts, order, sizes and colours as
 * outbound/api/proof_html.py. Change one with the other.
 */
function ProofPreview({ content, live, unsaved, onClose }: { content: Content; live: boolean; unsaved: boolean; onClose: () => void }) {
  const inline = new Set(content.done.map((d) => d.source?.url));
  const facts = content.facts.filter((f) => !content.facts_hidden.includes(f.key));
  const links = content.links.filter((l) => !inline.has(l.url));
  const label = "text-[0.8125rem] font-semibold tracking-[0.06em] uppercase";
  const out = { target: "_blank", rel: "nofollow noopener noreferrer" };
  return (
    <Dialog wide title="Preview" onClose={onClose} footer={<Button onClick={onClose}>Close the preview</Button>}>
      <p className="mb-4 text-body text-muted">
        {live ? "The page is live. This is what the reader sees." : "This is what the reader will see. The page is not public yet."}
        {unsaved && " It shows your changes, which are not saved yet."}
      </p>
      <div role="region" aria-label="The page as the reader sees it" tabIndex={0} className="rounded-xl border border-line-strong bg-bg px-4 py-8 text-[1rem] leading-[1.6] text-ink [overflow-wrap:anywhere] focus-visible:outline-2 focus-visible:outline-primary sm:px-6 [font-family:system-ui,-apple-system,'Segoe_UI',Roboto,'Helvetica_Neue',Arial,sans-serif]">
        <p className={cx(label, "mb-3 flex items-center gap-2 text-primary")}>
          <span aria-hidden className="size-2 shrink-0 rounded-full bg-primary" /> Written for {content.company}
        </p>
        <h3 className="text-[2.25rem] leading-[1.15] font-bold tracking-[-0.01em]">{content.person}</h3>
        {content.headline && <p className="mt-2 text-[1.0625rem] text-muted">{content.headline}</p>}
        <Part>
          <h4 className={cx(label, "mb-3 text-muted")}>What I noticed</h4>
          <p className="rounded-[0.875rem] border border-line-strong bg-surface p-5 text-[1.0625rem]">{content.noticed}</p>
        </Part>
        <Part>
          <h4 className={cx(label, "mb-3 text-muted")}>Where I have done this</h4>
          {content.done.map((d, n) => (
            <div key={n} className="mb-3 rounded-[0.875rem] border border-line-strong bg-surface-2 px-5 py-[1.125rem]">
              <h5 className="text-[1.0625rem] leading-[1.35] font-semibold">{d.title}</h5>
              <p className="mt-1.5 text-ink-2">{d.text}</p>
              {d.source && (
                <a href={d.source.url} {...out} className="mt-2 inline-block text-[0.9375rem] text-primary underline underline-offset-[0.2em]">
                  {shown(d.source.url)}
                </a>
              )}
            </div>
          ))}
        </Part>
        {facts.length > 0 && (
          <Part>
            <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(14rem,100%),1fr))] gap-2">
              {facts.map((f) => (
                <li key={f.key} className="rounded-[0.625rem] border border-line-strong bg-surface px-3.5 py-2.5 text-[0.9375rem] text-ink-2">
                  {f.text}
                </li>
              ))}
            </ul>
          </Part>
        )}
        {links.length > 0 && (
          <Part>
            <div className="flex flex-wrap gap-2.5">
              {links.map((l, n) => (
                <a key={l.url} href={l.url} {...out} className={cx("rounded-[0.625rem] border px-4 py-2 font-semibold", n === 0 ? "border-primary bg-primary text-primary-ink" : "border-line-strong bg-surface text-ink")}>
                  {l.label}
                </a>
              ))}
            </div>
          </Part>
        )}
        <p className="mt-12 text-[0.8125rem] text-muted">Made with Outbound. {content.person.split(" ")[0] || "The author"} reviewed this page before sharing it.</p>
      </div>
    </Dialog>
  );
}

const Part = ({ children }: { children: ReactNode }) => <div className="mt-9">{children}</div>;

// ------------------------------------------------------------------ on the company's page

export function ProofSection({ companyId, noteId, written, readOnly }: { companyId: string; noteId?: string; written: boolean; readOnly: boolean }) {
  const queryClient = useQueryClient();
  const [asking, setAsking] = useState(false);
  const path = { params: { path: { company_id: companyId } } };
  const query = useQuery({
    queryKey: ["proof-page", companyId],
    // A company without a page answers 404: that is an answer here, not a failure.
    queryFn: () => ok(client.GET("/api/companies/{company_id}/proof-page", path)).catch((e: unknown) => (e instanceof ApiProblem && e.status === 404 ? null : Promise.reject(e))),
    enabled: written,
  });
  const down = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/{company_id}/proof-page/withdraw", path)),
    onSuccess: (fresh) => {
      queryClient.setQueryData(["proof-page", companyId], fresh);
      for (const key of ["review", "timeline"]) void queryClient.invalidateQueries({ queryKey: [key] });
      setAsking(false);
    },
  });
  if (!written) return null;
  const page = query.data;
  return (
    <Card tour="lead-proof-page" title="Your proof-of-work page">
      {query.isPending ? (
        <Skeleton rows={3} />
      ) : query.isError ? (
        <div className="space-y-3">
          <Problem error={query.error} />
          <Button variant="secondary" onClick={() => void query.refetch()}>
            Try again
          </Button>
        </div>
      ) : !page ? (
        <NoPage />
      ) : (
        <div className="space-y-4 text-body">
          {page.state === "draft" && !noteId ? <Chip tone="stopped" dot className="h-7 !text-body">Not public</Chip> : <State page={page} />}
          <Address page={page} />
          {page.state === "draft" && noteId && (
            <p className="text-ink-2">
              Read and change it beside its note.{" "}
              <Link to="/review" search={{ message: noteId }} className="font-semibold text-primary underline underline-offset-4">
                Open the note
              </Link>
            </p>
          )}
          {page.state !== "draft" && (
            <div>
              <p className="tnum font-semibold text-ink">
                {page.views} {page.views === 1 ? "view" : "views"}
              </p>
              <p className="text-muted">Mail scanners open links too, so this can be higher than the number of people.</p>
            </div>
          )}
          <p role="status" className="text-muted">
            {page.state === "withdrawn" ? `Taken down ${when(page.withdrawn_at)}.` : page.state === "published" ? `Live since ${when(page.published_at)}.` : ""}
          </p>
          {page.state === "published" && !readOnly && (
            <Button variant="danger" onClick={() => setAsking(true)}>
              Take it down…
            </Button>
          )}
        </div>
      )}
      {asking && (
        <Confirm title="Take this page down?" confirmLabel="Take it down" busy={down.isPending} error={down.error} onClose={() => setAsking(false)} onConfirm={() => down.mutate()}>
          <p className="text-body">Its address stops working for good. You cannot bring it back.</p>
          <p className="mt-2 text-body">A note you already sent will hold a dead link.</p>
        </Confirm>
      )}
    </Card>
  );
}
