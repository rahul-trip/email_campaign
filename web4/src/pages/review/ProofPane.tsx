import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Eye, Pencil } from "lucide-react";
import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { client, ok, type Schemas } from "../../api/client";
import { StatusBadge } from "../../ui/badges";
import { Button } from "../../ui/core";
import { Field, Textarea } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { pagesSeen, putBack, takeOut } from "./local";
import { Modal } from "./Parts";

type Page = Schemas["ProofPageOut"];

/** Is the page's address in the note? The server looks for its last part, the secret one. */
export const linkedIn = (page: Page | null | undefined, text: string) => Boolean(page?.address && text.includes(page.address.split("/").pop() ?? "\0"));

/** What approving does to the page, in words. */
export function pageHint(page: Page | null | undefined, linked: boolean): string {
  if (!page) return "This note has no page.";
  if (page.state === "published") return "The page is live already.";
  if (page.state === "withdrawn") return "The page is taken down.";
  return linked ? "Approving makes the page public." : "The page stays private: its address is not in the note.";
}

/**
 * No page goes live unseen: approving a note that links a draft page publishes it, so every place
 * that approves holds back until the person has opened the page's preview (`PagePreview`).
 */
export function usePageGate(messageId: string, page: Page | null | undefined, text: string) {
  const [openFor, setOpenFor] = useState<string | null>(null);
  return {
    unseen: needsLook(messageId, page, text),
    previewOpen: openFor === messageId,
    openPreview: () => {
      pagesSeen.add(messageId);
      setOpenFor(messageId);
    },
    closePreview: () => setOpenFor(null),
  };
}

export const needsLook = (messageId: string, page: Page | null | undefined, text: string) => page?.state === "draft" && linkedIn(page, text) && !pagesSeen.has(messageId);

/** The page's own words, as its reader will see them. Opened from the pane or from "See the page first". */
export function PagePreview({ page, open, onClose }: { page: Page; open: boolean; onClose: () => void }) {
  const c = page.content;
  return (
    <Modal open={open} title="Preview of your page" wide onClose={onClose}>
      <div className="space-y-3 text-body text-ink-2">
        <p className="text-heading font-semibold text-ink">{c.headline}</p>
        {c.noticed && <p>{c.noticed}</p>}
        {c.looking_for && <p>{c.looking_for}</p>}
        {c.done.length > 0 && (
          <ul className="list-disc space-y-1 pl-5">
            {c.done.map((d) => (
              <li key={d.title}>
                <span className="font-semibold text-ink">{d.title}</span> {d.text}
              </li>
            ))}
          </ul>
        )}
        {c.ask && <p>{c.ask}</p>}
      </div>
      <p className="text-small text-muted">{page.state === "published" ? "This page is live." : page.state === "withdrawn" ? "This page is down." : "Not public yet."}</p>
    </Modal>
  );
}

/** Is the page's address missing from a note that should carry it, or still in one whose page is down? */
export function addressTrouble(page: Page | null | undefined, text: string): "gone" | "dead" | null {
  if (!page?.address) return null;
  const linked = linkedIn(page, text);
  if (page.state === "draft" && !linked) return "gone";
  if (page.state === "withdrawn" && linked) return "dead";
  return null;
}

/**
 * A job seeker's proof-of-work page, kept small: its state, a preview, a short edit of the parts
 * people change most, and a fix when the note and the page disagree about the address.
 */
export function ProofPane({
  messageId,
  companyId,
  page,
  text,
  original,
  setText,
  onPreview,
  readOnly,
}: {
  messageId: string;
  companyId: string;
  page: Page | null | undefined;
  text: string;
  /** The note as the engine wrote it, to find where the address stood. */
  original: string;
  setText: (text: string) => void;
  onPreview: () => void;
  readOnly: boolean;
}) {
  const [editing, setEditing] = useState(false);
  if (!page)
    return (
      <p className="text-body text-ink-2">
        This note has no page: nothing in your profile or their site was strong enough to show.{" "}
        <Link to="/settings" search={{ tab: "profile" }} className="font-semibold text-primary hover:underline">
          Add to your profile
        </Link>
      </p>
    );
  const linked = linkedIn(page, text);
  const trouble = addressTrouble(page, text);
  const back = trouble === "gone" && page.address ? putBack(page.address, original, text) : null;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {page.state === "published" ? <StatusBadge kind="verified" label="Live" /> : page.state === "withdrawn" ? <StatusBadge kind="unknown" label="Taken down" /> : linked ? <StatusBadge kind="working" label="Goes live when you approve" /> : <StatusBadge kind="check" label="Will not go live" />}
        {page.address && <span className="min-w-0 text-small break-all text-muted">{page.address.replace(/^https?:\/\//, "")}</span>}
      </div>
      <p className="text-small text-muted">{pageHint(page, linked)}</p>
      {trouble === "gone" && (
        <Notice
          tone="warn"
          title="The page's address is not in the note"
          action={
            back && (
              <Button variant="secondary" size="sm" disabled={readOnly} title={readOnly ? "Read-only access" : undefined} onClick={() => setText(back)}>
                Put the address back
              </Button>
            )
          }
        >
          {back ? "Approving will not publish the page." : "Approving will not publish the page. Add the address to the note by hand to publish it."}
        </Notice>
      )}
      {trouble === "dead" && page.address && (
        <Notice
          tone="warn"
          title="The note links a page you took down"
          action={
            <Button variant="secondary" size="sm" disabled={readOnly} title={readOnly ? "Read-only access" : undefined} onClick={() => setText(takeOut(page.address!, text))}>
              Take the address out
            </Button>
          }
        >
          The address no longer works.
        </Notice>
      )}
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" size="sm" onClick={onPreview}>
          <Eye className="size-4" aria-hidden /> Preview
        </Button>
        {!readOnly && (
          <Button variant="tertiary" size="sm" onClick={() => setEditing(true)}>
            <Pencil className="size-4" aria-hidden /> Edit page
          </Button>
        )}
      </div>
      {editing && <EditPage key={page.row_version} messageId={messageId} companyId={companyId} page={page} onClose={() => setEditing(false)} />}
    </div>
  );
}

function EditPage({ messageId, companyId, page, onClose }: { messageId: string; companyId: string; page: Page; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [noticed, setNoticed] = useState(page.content.noticed ?? "");
  const [lookingFor, setLookingFor] = useState(page.content.looking_for ?? "");
  const [ask, setAsk] = useState(page.content.ask ?? "");
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/review/{message_id}/page", { params: { path: { message_id: messageId } }, body: { noticed, looking_for: lookingFor, ask, row_version: page.row_version } })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["review"] });
      onClose();
    },
  });
  return (
    <Modal
      open
      title="Edit your page"
      wide
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Cancel
          </Button>
          <Button variant="primary" busy={save.isPending} onClick={() => save.mutate()}>
            Save page
          </Button>
        </>
      }
    >
      <Field label="What you noticed about them">{(p) => <Textarea {...p} value={noticed} onChange={(e) => setNoticed(e.target.value)} />}</Field>
      <Field label="What you are looking for">{(p) => <Textarea {...p} value={lookingFor} onChange={(e) => setLookingFor(e.target.value)} />}</Field>
      <Field label="Your ask">{(p) => <Textarea {...p} value={ask} onChange={(e) => setAsk(e.target.value)} />}</Field>
      <p className="text-small text-muted">
        Projects, links and open roles are edited on the{" "}
        <Link to="/leads/$companyId" params={{ companyId }} className="font-semibold text-primary hover:underline">
          company&rsquo;s page
        </Link>
        .
      </p>
      {save.isError && (
        <Notice tone="error" title="The page was not saved">
          {save.error instanceof Error ? save.error.message : "Try again."}
        </Notice>
      )}
      {page.live && <Notice tone="warn" title="This page is live">Saving changes the public page at once.</Notice>}
    </Modal>
  );
}
