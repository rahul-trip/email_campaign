/** The four things a job seeker can show about themselves. Each card says what it holds, what was read, or why it was not. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Briefcase, CheckCircle2, CodeXml, FileText, Globe, Link2, Loader2 } from "lucide-react";
import { useId, useState, type FormEvent, type ReactNode } from "react";
import { asUpload, client, multipart, ok, type Schemas } from "../../../api/client";
import { Button, Input } from "../../../ui/core";
import { FileBox, FormField } from "./fields";

type Source = Schemas["CandidateSourceOut"];
type View = Schemas["CandidateSourcesOut"];
type SourceKind = Schemas["CandidateSourceKind"];

const DOCUMENTS = ".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const MAX_BYTES = 5 * 1024 * 1024;

export const useSources = () => useQuery({ queryKey: ["candidate-sources"], queryFn: () => ok(client.GET("/api/candidate/sources")) });

/** "2 of 4 added", and how many are still needed. */
export const sourcesLine = (view: View) => `${view.counted} of 4 added${view.ready ? "" : `, add ${view.needed - view.counted} more`}`;

type Change = { url: string } | { file: File } | "remove";

function useChange(kind: SourceKind) {
  const queryClient = useQueryClient();
  const change = useMutation({
    mutationKey: ["candidate-source", kind],
    mutationFn: (change: Change) => {
      const path = { params: { path: { kind } } };
      if (change === "remove") return ok(client.DELETE("/api/candidate/sources/{kind}", path));
      if ("url" in change) return ok(client.PUT("/api/candidate/sources/{kind}", { ...path, body: { url: change.url } }));
      if (change.file.size > MAX_BYTES) throw new Error("The file is larger than 5 MB.");
      return ok(client.POST("/api/candidate/sources/{kind}/upload", { ...path, body: { file: asUpload(change.file) }, bodySerializer: multipart }));
    },
    onSuccess: (view) => {
      queryClient.setQueryData(["candidate-sources"], view);
      // Another card may have finished in between, so the list is read again as well.
      for (const key of ["candidate-sources", "setup"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  return { ...change, kind };
}

/** The message a card's controls point at when it could not be read. */
const errorId = (kind: SourceKind) => `source-${kind}-error`;

const count = (n: number, one: string, many: string) => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;

/** What was read, such as "12,400 characters read" or "41 public repositories". */
function whatWasRead(source: Source): string {
  if (source.kind === "github") return count(Number(source.facts.public_repos ?? 0), "public repository", "public repositories");
  if (source.characters > 0) return `${count(source.characters, "character", "characters")} read`;
  return "Address saved";
}

const shortUrl = (url: string) => url.replace(/^https?:\/\/(www\.)?/, "");

export function SourceCards({ view }: { view: View }) {
  const of = (kind: SourceKind) => view.sources.find((s) => s.kind === kind);
  return (
    <div className="@container">
      <ul className="grid items-stretch gap-3 @2xl:grid-cols-2">
        <Resume source={of("resume")} />
        <LinkSource
          kind="github"
          title="GitHub"
          icon={<CodeXml className="size-5" aria-hidden />}
          source={of("github")}
          label="GitHub username"
          placeholder="octocat"
        />
        <LinkSource
          kind="website"
          title="Website"
          icon={<Globe className="size-5" aria-hidden />}
          source={of("website")}
          label="Website address"
          placeholder="https://example.com"
        />
        <LinkedIn source={of("linkedin")} />
      </ul>
    </div>
  );
}

type Changing = ReturnType<typeof useChange>;

/** One card: its name, whether it is added, and its state in words a screen reader hears when it changes. */
function SourceCard({ title, icon, source, change, reading, children }: { title: string; icon: ReactNode; source?: Source; change: Changing; reading: string; children?: ReactNode }) {
  const id = useId();
  const removing = change.isPending && change.variables === "remove";
  const error = change.isPending ? null : change.error ? change.error.message : source?.error;
  const added = Boolean(source?.counted);
  const file = change.variables && change.variables !== "remove" && "file" in change.variables;
  // The same thing again: what was just sent, or the saved address that could not be read.
  const again = change.error && change.variables ? change.variables : source?.error && source.url ? { url: source.url } : null;
  return (
    <li aria-labelledby={id} className="card flex min-w-0 flex-col gap-3 p-4">
      <div className="flex items-center gap-3">
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-surface-3 text-primary">{icon}</span>
        <h3 id={id} className="text-heading font-semibold text-ink">
          {title}
        </h3>
        {added && (
          <span className="ml-auto inline-flex items-center gap-1.5 text-small font-semibold text-good">
            <CheckCircle2 className="size-4" aria-hidden /> Added
          </span>
        )}
      </div>
      <div role="status" className="empty:hidden">
        {change.isPending ? (
          <p className="flex items-center gap-2.5 rounded-xl bg-working-soft px-4 py-3 text-body font-medium text-working">
            <Loader2 className="size-4 shrink-0 animate-spin motion-reduce:animate-none" aria-hidden />
            {removing ? `Removing ${title}…` : reading}
          </p>
        ) : added && source ? (
          <div className="flex items-center gap-3 rounded-xl bg-surface-2 px-3 py-2">
            <div className="min-w-0 flex-1 text-body">
              {source.filename && <p className="truncate font-medium text-ink">{source.filename}</p>}
              {source.url && <p className="truncate font-medium text-ink">{shortUrl(source.url)}</p>}
              <p className="text-small text-muted">{whatWasRead(source)}</p>
            </div>
            <Button variant="ghost" aria-label={`Remove ${title}`} className="-mr-2 px-3" onClick={() => change.mutate("remove")}>
              Remove
            </Button>
          </div>
        ) : null}
      </div>
      {error && (
        <div id={errorId(change.kind)} role="alert" className="rounded-xl bg-error-soft px-4 py-3 text-body">
          <p className="flex gap-2.5 text-ink">
            <AlertCircle className="mt-1 size-4 shrink-0 text-error" aria-hidden />
            <span className="min-w-0 [overflow-wrap:anywhere]">{error}</span>
          </p>
          <div className="mt-2 flex flex-wrap gap-2 pl-6.5">
            {again && !(file && change.error) && (
              <Button variant="secondary" size="sm" onClick={() => change.mutate(again)}>
                Try again
              </Button>
            )}
            <Button variant="secondary" size="sm" aria-label={added ? "Dismiss this message" : `Remove ${title}`} onClick={() => (source && !added ? change.mutate("remove") : change.reset())}>
              {added ? "Dismiss" : "Remove"}
            </Button>
          </div>
        </div>
      )}
      {!change.isPending && children && <div className="space-y-3">{children}</div>}
    </li>
  );
}

function Resume({ source }: { source?: Source }) {
  const change = useChange("resume");
  const failed = Boolean(change.error);
  return (
    <SourceCard title="Résumé" icon={<FileText className="size-5" aria-hidden />} source={source} change={change} reading="Reading your résumé…">
      {!source?.counted && <FileBox label={failed ? "Try again with another file" : "Choose your résumé, or drop it here"} line="PDF or Word (.docx), up to 5 MB" accept={DOCUMENTS} describedBy={failed ? errorId("resume") : undefined} onFile={(file) => change.mutate({ file })} />}
    </SourceCard>
  );
}

/** A box for an address or a name, with its own Add button. Enter works too. */
function LinkForm({ title, label, placeholder, hint, initial, change, failed }: { failed: boolean; title: string; label: string; placeholder: string; hint?: string; initial?: string; change: Changing }) {
  const [text, setText] = useState(initial ?? "");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim()) change.mutate({ url: text.trim() });
  };
  return (
    <form onSubmit={submit}>
      <FormField label={label} hint={hint}>
        {(field) => (
          <div className="flex gap-2">
            <Input {...field} aria-invalid={failed || undefined} aria-describedby={[field["aria-describedby"], failed && errorId(change.kind)].filter(Boolean).join(" ") || undefined} value={text} maxLength={500} autoCapitalize="none" autoCorrect="off" spellCheck={false} placeholder={placeholder} onChange={(event) => setText(event.target.value)} className="min-w-0" />
            <Button type="submit" variant="secondary" disabled={!text.trim()} aria-label={`Add ${title}`}>
              Add
            </Button>
          </div>
        )}
      </FormField>
    </form>
  );
}

function LinkSource({ kind, title, icon, source, label, placeholder, hint }: { kind: "github" | "website"; title: string; icon: ReactNode; source?: Source; label: string; placeholder: string; hint?: string }) {
  const change = useChange(kind);
  const typed = change.variables && change.variables !== "remove" && "url" in change.variables ? change.variables.url : undefined;
  return (
    <SourceCard title={title} icon={icon} source={source} change={change} reading={`Reading your ${title === "GitHub" ? "GitHub profile" : "website"}…`}>
      {!source?.counted && <LinkForm title={title} label={label} placeholder={placeholder} hint={hint} initial={typed ?? (source?.url ? shortUrl(source.url) : "")} change={change} failed={Boolean(change.error ?? source?.error)} />}
    </SourceCard>
  );
}

function LinkedIn({ source }: { source?: Source }) {
  const change = useChange("linkedin");
  const typed = change.variables && change.variables !== "remove" && "url" in change.variables ? change.variables.url : undefined;
  return (
    <SourceCard title="LinkedIn" icon={<Briefcase className="size-5" aria-hidden />} source={source} change={change} reading="Saving your LinkedIn…">
      {!source?.url && <LinkForm title="LinkedIn" label="LinkedIn address" placeholder="https://linkedin.com/in/you" initial={typed} change={change} failed={Boolean(change.error) && typed !== undefined} />}
      {!source?.filename && (
        <details open={Boolean(change.error && typed === undefined) || undefined}>
          <summary className="w-fit cursor-pointer text-small font-semibold text-primary">Add PDF export</summary>
          <div className="mt-2">
            <FileBox compact label="Choose the export, or drop it here" line="On LinkedIn: More, then Save to PDF." accept={DOCUMENTS} describedBy={change.error && typed === undefined ? errorId("linkedin") : undefined} onFile={(file) => change.mutate({ file })} />
          </div>
        </details>
      )}
      <p className="flex items-center gap-2 text-small text-muted">
        <Link2 className="size-4 shrink-0" aria-hidden /> We never open your LinkedIn profile.
      </p>
    </SourceCard>
  );
}
