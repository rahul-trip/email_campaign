/**
 * Settings → Your profile (Job Search): the sources a profile is drafted from. The résumé, a
 * LinkedIn "Save to PDF" file, GitHub accounts, websites and other documents; how many each may
 * hold and every refusal come from the server (/api/candidate/sources).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CodeXml, FileText, Globe, IdCard, Loader2, Paperclip, Plus, TriangleAlert } from "lucide-react";
import { useRef, useState, type FormEvent, type ReactNode } from "react";
import { ApiProblem, client, ok, SIGNED_OUT, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { useMode } from "../../../mode/ModeContext";
import { cx } from "../../../lib/cx";
import { shortDay } from "../../../lib/format";
import { Block, Button, Card, ErrorState } from "../../../ui/core";
import { Input } from "../../../ui/form";
import { Notice } from "../../../ui/Notice";
import { errorText } from "../parts";

type View = Schemas["CandidateSourcesOut"];
type Source = Schemas["CandidateSourceOut"];
type Kind = Schemas["CandidateSourceKind"];

/** What the server reads: PDF or Word for a résumé and LinkedIn's file; also .txt and .md for other documents. */
const PDF_WORD = ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const ANY_DOCUMENT = `${PDF_WORD},.txt,.md,text/plain,text/markdown`;
const MAX_BYTES = 5 * 1024 * 1024;

// A job-seeker route: a seller's workspace answers 409, so ask only in Job Search mode.
export const useSources = () => {
  const { mode } = useMode();
  return useQuery({ queryKey: ["candidate-sources"], queryFn: () => ok(client.GET("/api/candidate/sources")), staleTime: 10_000, enabled: mode === "job" });
};

const short = (url: string) => url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");
const nameOf = (s: Source) => s.filename ?? (s.url ? short(s.url) : "");
const ofKind = (view: View, kind: Kind) => view.sources.filter((s) => s.kind === kind);

/** Upload one file with real progress (fetch cannot report it). Answers the whole list, or the server's refusal. */
function upload(kind: Kind, file: File, workspaceId: string, onProgress: (share: number) => void): Promise<View> {
  return new Promise((resolve, reject) => {
    if (file.size > MAX_BYTES) return reject(new Error("The file is larger than 5 MB."));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/candidate/sources/${kind}/upload`);
    xhr.setRequestHeader("X-Requested-With", "outbound");
    xhr.setRequestHeader("X-Workspace-Id", workspaceId);
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    xhr.onerror = () => reject(new Error("The upload did not reach us. Check your connection and try again."));
    xhr.onload = () => {
      let body: { detail?: string; code?: string } | View | null = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = null;
      }
      if (xhr.status >= 200 && xhr.status < 300 && body) return resolve(body as View);
      if (xhr.status === 401) window.dispatchEvent(new Event(SIGNED_OUT));
      const problem = (body ?? {}) as { detail?: string; code?: string };
      reject(new ApiProblem(xhr.status, problem.code ?? "unknown", problem.detail ?? `Upload failed (${xhr.status})`));
    };
    const data = new FormData();
    data.append("file", file);
    xhr.send(data);
  });
}

type Change = { kind: Kind; url: string } | { kind: Kind; file: File } | { remove: string };

/** One change at a time per control, each with its own progress and its own error. */
function useChange() {
  const queryClient = useQueryClient();
  const { workspace } = useCurrent();
  const [progress, setProgress] = useState<number | null>(null);
  const mutation = useMutation({
    mutationKey: ["candidate-source"],
    mutationFn: (change: Change) => {
      if ("remove" in change) return ok(client.DELETE("/api/candidate/sources/id/{source_id}", { params: { path: { source_id: change.remove } } }));
      if ("url" in change) return ok(client.PUT("/api/candidate/sources/{kind}", { params: { path: { kind: change.kind } }, body: { url: change.url } }));
      setProgress(0);
      return upload(change.kind, change.file, workspace.id, setProgress).finally(() => setProgress(null));
    },
    onSuccess: (view) => {
      queryClient.setQueryData(["candidate-sources"], view);
      for (const key of ["candidate-sources", "setup"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  return { ...mutation, progress };
}
type Changing = ReturnType<typeof useChange>;

/** "Uploading 40%" while the file travels, then "Reading…" while the server reads it. */
function Working({ change, reading = "Reading…" }: { change: Changing; reading?: string }) {
  if (!change.isPending) return null;
  const variables = change.variables;
  const text = variables && "remove" in variables ? "Removing…" : change.progress !== null && change.progress < 1 ? `Uploading ${Math.round(change.progress * 100)}%` : reading;
  return (
    <p role="status" className="flex items-center gap-1.5 text-small text-working">
      <Loader2 className="size-3.5 animate-spin motion-reduce:animate-none" aria-hidden />
      {text}
    </p>
  );
}

const ErrorLine = ({ children }: { children: ReactNode }) => (
  <p role="alert" className="flex items-start gap-1.5 text-small text-error [overflow-wrap:anywhere]">
    <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
    <span className="min-w-0">{children}</span>
  </p>
);

/** A hidden file input behind a normal button. */
function FilePick({ label, accept, multiple, onFiles, busy }: { label: string; accept: string; multiple?: boolean; onFiles: (files: File[]) => void; busy?: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button variant="secondary" size="sm" busy={busy} onClick={() => input.current?.click()}>
        {label}
      </Button>
      <input
        ref={input}
        type="file"
        accept={accept}
        multiple={multiple}
        aria-label={label}
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])];
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </>
  );
}

/** One kind of source: its icon, its name (with "N of M" where it holds several) and its action. */
function Section({ icon, title, action, children, first }: { icon: ReactNode; title: string; action?: ReactNode; children?: ReactNode; first?: boolean }) {
  return (
    <section className={cx("py-4", !first && "border-t border-line")} aria-label={title}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="flex size-6 shrink-0 items-center justify-center text-ink-2" aria-hidden>
          {icon}
        </span>
        <h3 className="tnum min-w-32 flex-1 text-small font-semibold text-ink-2">{title}</h3>
        {action && <div className="max-[480px]:w-full max-[480px]:pl-9">{action}</div>}
      </div>
      {children && <div className="mt-2 space-y-2 pl-9">{children}</div>}
    </section>
  );
}

/** One thing held: its name, when it was read or why not, and Remove. */
function Entry({ source, can, note }: { source: Source; can: boolean; note?: ReactNode }) {
  const change = useChange();
  const [sure, setSure] = useState(false);
  const name = nameOf(source);
  return (
    <div>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-body text-ink [overflow-wrap:anywhere]">
            <span className="font-medium">{name}</span>
            {source.read_at && !source.error && <span className="text-small text-muted"> · Read {shortDay(source.read_at)}</span>}
          </p>
          {note && <p className="text-small text-muted">{note}</p>}
          {source.error && <ErrorLine>{source.error}</ErrorLine>}
          <Working change={change} />
          {change.error && <ErrorLine>{errorText(change.error)}</ErrorLine>}
        </div>
        {can && source.error && source.url && (
          <Button variant="tertiary" size="sm" disabled={change.isPending} onClick={() => change.mutate({ kind: source.kind, url: source.url! })}>
            Try again
          </Button>
        )}
        {can && !sure && (
          <Button variant="tertiary" size="sm" className="-mr-2" aria-label={`Remove ${name}`} disabled={change.isPending} onClick={() => setSure(true)}>
            Remove
          </Button>
        )}
        {can && sure && (
          <span className="flex items-center gap-1">
            <Button variant="tertiary" size="sm" onClick={() => setSure(false)}>Keep</Button>
            <Button variant="danger" size="sm" aria-label={`Remove ${name} anyway`} disabled={change.isPending} onClick={() => (setSure(false), change.mutate({ remove: source.id }))}>Remove anyway</Button>
          </span>
        )}
      </div>
    </div>
  );
}

/** A box for a GitHub name or a website address, opened by the section's "Add" button. */
function LinkForm({ kind, label, placeholder, change, onDone }: { kind: Kind; label: string; placeholder: string; change: Changing; onDone: () => void }) {
  const [text, setText] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim()) change.mutate({ kind, url: text.trim() }, { onSuccess: onDone });
  };
  return (
    <form onSubmit={submit} onKeyDown={(e) => e.key === "Escape" && onDone()} className="flex flex-wrap gap-2">
      <Input aria-label={label} value={text} maxLength={500} autoFocus autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder={placeholder} onChange={(e) => setText(e.target.value)} className="min-w-0 flex-1 basis-56" disabled={change.isPending} />
      <Button type="submit" variant="secondary" busy={change.isPending} disabled={!text.trim()} disabledReason="Add some text first.">
        Add
      </Button>
      <Button variant="tertiary" onClick={onDone} disabled={change.isPending}>
        Cancel
      </Button>
    </form>
  );
}

/** GitHub accounts and websites: several each, added by name or address. */
function Links({ view, kind, icon, title, add, label, placeholder, can }: { view: View; kind: "github" | "website"; icon: ReactNode; title: string; add: string; label: string; placeholder: string; can: boolean }) {
  const held = ofKind(view, kind);
  const change = useChange();
  const [open, setOpen] = useState(false);
  const limit = view.limits[kind];
  return (
    <Section
      icon={icon}
      title={`${title} (${held.length}${limit ? ` of ${limit}` : ""})`}
      action={
        can && !open ? (
          <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>
            {add}
          </Button>
        ) : undefined
      }
    >
      {held.map((s) => (
        <Entry key={s.id} source={s} can={can} />
      ))}
      {open && (
        <LinkForm
          kind={kind}
          label={label}
          placeholder={placeholder}
          change={change}
          onDone={() => {
            setOpen(false);
            change.reset();
          }}
        />
      )}
      <Working change={change} reading={kind === "github" ? "Reading the account…" : "Reading the site…"} />
      {change.error && <ErrorLine>{errorText(change.error)}</ErrorLine>}
      {!held.length && !open && <p className="text-small text-muted">None yet.</p>}
    </Section>
  );
}

/** A résumé or LinkedIn's PDF: one file, which a new upload replaces. */
function OneFile({ view, kind, icon, title, pick, note, can, first }: { view: View; kind: "resume" | "linkedin"; icon: ReactNode; title: string; pick: string; note?: string; can: boolean; first?: boolean }) {
  const held = ofKind(view, kind);
  const change = useChange();
  const [typing, setTyping] = useState(false);
  const hasFile = held.some((s) => s.filename);
  // LinkedIn also takes the profile's address (kept, never opened).
  const address = kind === "linkedin" && can && !typing && !held.some((s) => s.url);
  return (
    <Section
      first={first}
      icon={icon}
      title={title}
      action={
        can && (!hasFile || address) ? (
          <span className="flex flex-wrap gap-2">
            {address && <Button variant="secondary" size="sm" onClick={() => setTyping(true)}>Add the address</Button>}
            {!hasFile && <FilePick label={pick} accept={PDF_WORD} busy={change.isPending} onFiles={([file]) => change.mutate({ kind, file })} />}
          </span>
        ) : undefined
      }
    >
      {typing && (
        <LinkForm
          kind="linkedin"
          label="LinkedIn profile address"
          placeholder="https://www.linkedin.com/in/your-name"
          change={change}
          onDone={() => {
            setTyping(false);
            change.reset();
          }}
        />
      )}
      {held.map((s) => (
        <Entry key={s.id} source={s} can={can} note={kind === "linkedin" ? (s.filename ? note : "Address only, never opened. Upload its Save to PDF file for us to read.") : undefined} />
      ))}
      {!held.length && <p className="text-small text-muted">{note ?? "PDF or Word (.docx), up to 5 MB."}</p>}
      <Working change={change} />
      {change.error && <ErrorLine>{errorText(change.error)}</ErrorLine>}
    </Section>
  );
}

/** Other documents: read for detail, several at once, one after another. */
function Documents({ view, can }: { view: View; can: boolean }) {
  const held = ofKind(view, "document");
  const change = useChange();
  const [failed, setFailed] = useState<{ name: string; error: string }[]>([]);
  const [queue, setQueue] = useState<{ at: number; of: number } | null>(null);
  const limit = view.limits.document;
  const choose = async (files: File[]) => {
    setFailed([]);
    for (const [i, file] of files.entries()) {
      setQueue({ at: i + 1, of: files.length });
      await change.mutateAsync({ kind: "document", file }).catch((error: unknown) => setFailed((now) => [...now, { name: file.name, error: errorText(error) }]));
    }
    setQueue(null);
  };
  return (
    <Section
      icon={<Paperclip className="size-5" />}
      title={`Other documents (${held.length}${limit ? ` of ${limit}` : ""})`}
      action={can ? <FilePick label="Upload a document" accept={ANY_DOCUMENT} multiple busy={change.isPending} onFiles={(files) => void choose(files)} /> : undefined}
    >
      {held.map((s) => (
        <Entry key={s.id} source={s} can={can} />
      ))}
      <p className="text-small text-muted">Read for detail, does not count toward the two kinds. PDF, Word, .txt or .md, up to 5 MB each.</p>
      {queue && queue.of > 1 && <p className="tnum text-small text-muted">File {queue.at} of {queue.of}</p>}
      <Working change={change} />
      {failed.map((f) => (
        <ErrorLine key={f.name}>
          {f.name}: {f.error}
        </ErrorLine>
      ))}
    </Section>
  );
}

/** Links read from the résumé's text (never opened), each added with one press, or all at once. */
function Found({ view }: { view: View }) {
  const change = useChange();
  // The run in progress: its own copy of the links, since each answer shrinks the found list.
  const [run, setRun] = useState<{ at: number; of: number } | null>(null);
  const [failed, setFailed] = useState<string[]>([]);
  const links = view.suggested_links ?? [];
  const at = run?.at ?? 0;
  if (!links.length && !change.isPending && !run && !failed.length) return null;
  const addAll = async () => {
    const all = [...links];
    setFailed([]);
    for (const [i, link] of all.entries()) {
      setRun({ at: i + 1, of: all.length });
      // One after another: each answer is the whole list. A failure does not stop the rest.
      await change.mutateAsync({ kind: link.kind, url: link.url }).catch((error: unknown) => setFailed((now) => [...now, `${link.label || short(link.url)}: ${errorText(error)}`]));
    }
    setRun(null);
  };
  return (
    <div className="mt-2 rounded-xl bg-surface-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <p className="mr-1 text-small font-semibold text-ink-2">Found in your résumé</p>
        {links.map((link) => (
          <span key={link.url} className="inline-flex h-8 max-w-full items-center gap-2 rounded-full border border-line-strong bg-surface pr-1 pl-3 text-small text-ink">
            <span className="truncate" title={link.url}>
              {link.label || short(link.url)}
            </span>
            <button
              type="button"
              disabled={change.isPending}
              aria-label={`Add ${link.label || short(link.url)}`}
              onClick={() => change.mutate({ kind: link.kind, url: link.url })}
              className="inline-flex h-6 items-center gap-0.5 rounded-full px-2 font-semibold text-primary hover:bg-primary-soft disabled:opacity-50 pointer-coarse:h-9"
            >
              <Plus className="size-3.5" aria-hidden /> Add
            </button>
          </span>
        ))}
      </div>
      {links.length > 1 && (
        <Button variant="tertiary" size="sm" className="mt-2 -ml-2 text-primary hover:text-primary" disabled={change.isPending} onClick={() => void addAll()}>
          Add all found
        </Button>
      )}
      <div role="status" className="empty:hidden">
        {at > 0 && <p className="tnum mt-1 text-small text-working">Adding {at} of {run?.of}…</p>}
      </div>
      {!at && change.isPending && <Working change={change} />}
      {!at && !change.isPending && change.error && failed.length === 0 && <ErrorLine>{errorText(change.error)}</ErrorLine>}
      {failed.map((f) => (
        <ErrorLine key={f}>{f}</ErrorLine>
      ))}
    </div>
  );
}

const KIND_WORD: { [kind: string]: string } = { resume: "résumé", linkedin: "LinkedIn", github: "GitHub", website: "website" };

/** "Enough to write from: résumé plus 2 more kinds", or what is still missing. From the server's count. */
function Status({ view }: { view: View }) {
  const kinds = view.counted_kinds ?? [];
  const resume = kinds.includes("resume");
  const others = kinds.filter((k) => k !== "resume").length;
  if (view.ready) {
    const title = resume ? `Enough to write from: résumé${others ? ` plus ${others} more ${others === 1 ? "kind" : "kinds"}` : ""}` : `Enough to write from: ${kinds.map((k) => KIND_WORD[k] ?? k).join(", ")}`;
    return <Notice tone="good" title={title} />;
  }
  return (
    <Notice tone="warn" title={`Not enough yet: ${view.counted} of ${view.needed} kinds`}>
      Add your résumé, or {view.needed} of LinkedIn, GitHub and a website.
    </Notice>
  );
}

export function SourcesCard({ can }: { can: boolean }) {
  const sources = useSources();
  const view = sources.data;
  return (
    <Card as="section" id="sources" className="scroll-mt-4 p-5" aria-labelledby="sources-title">
      <h2 id="sources-title" className="mb-4 text-title font-semibold text-ink">
        Your sources
      </h2>
      {sources.isError && !view ? (
        <ErrorState onRetry={() => void sources.refetch()} />
      ) : !view ? (
        <Block className="h-64" />
      ) : (
        <>
          <Status view={view} />
          <div className="mt-2">
            <OneFile first view={view} kind="resume" icon={<FileText className="size-5" />} title="Résumé" pick="Upload your résumé" can={can} />
            <OneFile view={view} kind="linkedin" icon={<IdCard className="size-5" />} title="LinkedIn" pick="Upload the PDF" note="We never open LinkedIn itself; upload its Save to PDF file." can={can} />
            <Links view={view} kind="github" icon={<CodeXml className="size-5" />} title="GitHub accounts" add="Add a GitHub account" label="GitHub username or link" placeholder="your-username" can={can} />
            <Links view={view} kind="website" icon={<Globe className="size-5" />} title="Websites" add="Add a website" label="Website address" placeholder="https://your-site.com" can={can} />
            <Documents view={view} can={can} />
          </div>
          {can && <Found view={view} />}
        </>
      )}
    </Card>
  );
}

/** The sources beside the résumé, for setup's first step: LinkedIn, GitHub accounts, websites and other documents. */
export function MoreSources() {
  const view = useSources().data;
  if (!view) return <Block className="h-40" />;
  return (
    <div>
      <Found view={view} />
      <OneFile first view={view} kind="linkedin" icon={<IdCard className="size-5" />} title="LinkedIn" pick="Upload the PDF" note="We never open LinkedIn itself; upload its Save to PDF file." can />
      <Links view={view} kind="github" icon={<CodeXml className="size-5" />} title="GitHub accounts" add="Add a GitHub account" label="GitHub username or link" placeholder="your-username" can />
      <Links view={view} kind="website" icon={<Globe className="size-5" />} title="Websites" add="Add a website" label="Website address" placeholder="https://your-site.com" can />
      <Documents view={view} can />
    </div>
  );
}

/** Whether anything counts yet: drafting needs at least one source to read. */
export const hasCounted = (view?: View) => Boolean(view && view.counted > 0);
