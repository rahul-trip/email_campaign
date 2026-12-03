/**
 * A job seeker's proof-of-work page: the panel beside a note that waits for them, and the section
 * on the company's page (state, address, views, take it down). Both show the page as its reader
 * sees it (ProofSheet) and open the same editor (ProofEditor). Only a job seeker's screens render
 * these.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Check, Copy, ExternalLink, Eye, Pencil } from "lucide-react";
import { useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { day } from "../lib/usage";
import { Card, Confirm } from "../ui/compat";
import { Button, buttonClass, Callout, Chip, Problem, Skeleton } from "../ui/core";
import { FullSheet, ProofEditor } from "./ProofEditor";
import { ProofSheet } from "./ProofSheet";

type Item = Schemas["ReviewItemOut"];
type Page = Schemas["ProofPageOut"];

/** Is the page's address in the note? The server looks for its last part, the secret one. */
const inNote = (page: Page, text: string) => Boolean(page.address && text.includes(page.address.split("/").pop()!));

/** The address back on its own line, where it was: before the line that followed it. */
function putBack(address: string, written: string, text: string): string | null {
  const next = written.split(address)[1]?.trim().split("\n")[0];
  const at = next ? text.lastIndexOf(`\n${next}`) : -1;
  return at < 0 ? null : `${text.slice(0, at).trimEnd()}\n\n${address}\n\n${text.slice(at + 1)}`;
}

/** What the note's screen needs to know about its page. No page for a seller. */
export function pageOf(item: Item, text: string) {
  const page = item.proof_page ?? null;
  const linked = Boolean(page && inNote(page, text));
  return { page, linked, publishes: page?.state === "draft" && linked, companyId: item.company.id };
}
export type NotePage = ReturnType<typeof pageOf>;

/** What pressing Approve does, in the Approve button's hint. */
export function approveHint({ page, linked }: Pick<NotePage, "page" | "linked">): string {
  if (page?.state === "draft" && linked) return "Saves a draft in your mailbox and makes the page public.";
  if (page?.state === "draft") return "Saves a draft in your mailbox. The page stays private: its address is not in the note.";
  if (page?.state === "published") return "Saves a draft in your mailbox. The page is live already.";
  return "Saves a draft in your mailbox. Nothing is sent.";
}

// ------------------------------------------------------------------ small parts

const quietLink = "inline-flex max-w-full items-center gap-1.5 text-body font-medium text-primary underline underline-offset-4 [overflow-wrap:anywhere] hover:decoration-2";
const shown = (url: string) => url.replace(/^https?:\/\//, "").replace(/\/$/, "");

function State({ page, linked = true }: { page: Page; linked?: boolean }) {
  if (page.state === "published") return <Chip tone="good" dot>Live</Chip>;
  if (page.state === "withdrawn") return <Chip tone="stopped" dot>Taken down</Chip>;
  return linked ? (
    <Chip tone="working" dot>Goes live when you approve</Chip>
  ) : (
    <Chip tone="attention" dot>Will not go live</Chip>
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

/** See the page full size, and change it: the same two buttons wherever the page is. */
function PageButtons({ page, companyId, readOnly }: { page: Page; companyId: string; readOnly: boolean }) {
  const [open, setOpen] = useState<"preview" | "edit" | null>(null);
  return (
    <div className="flex flex-wrap gap-2">
      {!readOnly && (
        <Button variant="secondary" onClick={() => setOpen("edit")}>
          <Pencil className="size-4" aria-hidden /> Edit this page
        </Button>
      )}
      <Button variant="ghost" onClick={() => setOpen("preview")}>
        <Eye className="size-4" aria-hidden /> Preview
      </Button>
      {open === "edit" && <ProofEditor companyId={companyId} page={page} onClose={() => setOpen(null)} />}
      {open === "preview" && (
        <FullSheet title="Preview" subtitle={page.state === "published" ? "This page is live." : page.state === "withdrawn" ? "This page is down." : "Not public yet."} onClose={() => setOpen(null)}>
          <div tabIndex={0} role="group" aria-label="The whole page" className="min-h-0 flex-1 overflow-y-auto overscroll-contain bg-bg">
            <ProofSheet content={page.content} />
          </div>
        </FullSheet>
      )}
    </div>
  );
}

export function ProofPanel({ note, readOnly }: { note: NotePage; readOnly: boolean }) {
  const { page, linked, companyId } = note;
  if (!page) return <NoPage />;
  return (
    <div className="space-y-3">
      <State page={page} linked={linked} />
      <Address page={page} />
      {page.state === "draft" && !linked && page.address && <p className="text-body text-ink-2">Its address is not in the note, so approving will not publish the page.</p>}
      <PageButtons page={page} companyId={companyId} readOnly={readOnly} />
      <ProofSheet content={page.content} className="overflow-hidden rounded-xl border border-line-strong" />
    </div>
  );
}

/** Said under the note the moment the page's address leaves it, or when it carries a dead one. */
export function AddressGone({ note, item, text, setText }: { note: NotePage; item: Item; text: string; setText: (text: string) => void }) {
  const { page, linked } = note;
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
          {page.state === "draft" && !noteId ? <Chip tone="stopped" dot>Not public</Chip> : <State page={page} />}
          <Address page={page} />
          <PageButtons page={page} companyId={companyId} readOnly={readOnly} />
          {page.state === "draft" && noteId && (
            <p className="text-ink-2">
              Its note waits for you.{" "}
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
            {page.state === "withdrawn" ? `Taken down ${day(page.withdrawn_at)}.` : page.state === "published" ? `Live since ${day(page.published_at)}.` : ""}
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
