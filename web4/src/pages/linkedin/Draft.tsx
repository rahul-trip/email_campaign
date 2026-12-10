import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { AlertTriangle, Check, ChevronRight, Copy, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { client, ok } from "../../api/client";
import { ago, when } from "../../lib/format";
import { saidIn, useTrack } from "../../lib/track";
import { PRIVACY_WORDS } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Button } from "../../ui/core";
import { Field, Textarea } from "../../ui/form";
import { LeadIcon } from "../../ui/LeadIcon";
import { Notice } from "../../ui/Notice";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { NOTE_LIMIT, safeLink, type Row } from "./data";

/** Copies a text; the page never sends anything to LinkedIn. */
function useCopy() {
  const [copied, setCopied] = useState<string | null>(null);
  return {
    copied,
    copy: (key: string, text: string) => {
      void navigator.clipboard?.writeText(text);
      setCopied(key);
      window.setTimeout(() => setCopied((c) => (c === key ? null : c)), 1500);
    },
  };
}

/**
 * One person's message, to copy into LinkedIn by hand: the connection note up front, the message
 * to send once they accept folded below it. One primary button copies the note and opens their
 * profile. `children` is why this person is here, shown above the note.
 */
export function PersonDraft({ row, readOnly, onChanged, onRestored, children }: { row: Row; readOnly: boolean; onChanged: () => void; onRestored: (id: string) => void; children: ReactNode }) {
  const { mode, words } = useMode();
  const toast = useToast();
  const draft = row.item;
  const { privateTerms } = useTrack();
  const { copied, copy } = useCopy();
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState(draft.note);
  const [message, setMessage] = useState(draft.message);
  const [confirm, setConfirm] = useState<"sent" | "rewrite" | null>(null);
  const path = { params: { path: { linkedin_id: draft.id } } };
  const profile = safeLink(row.profile);
  const isSent = draft.state === "sent";
  const skipped = draft.state === "skipped";
  const name = row.person ?? words.contact;
  const fail = () => toast({ tone: "error", message: "That did not work. Nothing was changed." });

  const save = useMutation({
    mutationFn: () => ok(client.PATCH("/api/linkedin/{linkedin_id}", { ...path, body: { note, message } })),
    onSuccess: () => {
      setEditing(false);
      onChanged();
    },
    onError: fail,
  });
  const restore = useMutation({
    mutationFn: () => ok(client.POST("/api/linkedin/{linkedin_id}/restore", path)),
    onSuccess: () => {
      onRestored(draft.id);
      onChanged();
    },
    onError: fail,
  });
  const skip = useMutation({
    mutationFn: () => ok(client.POST("/api/linkedin/{linkedin_id}/skip", path)),
    onSuccess: () => {
      onChanged();
      toast({ message: `Skipped ${name}`, undo: () => restore.mutate() });
    },
    onError: fail,
  });
  const rewrite = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/linkedin", { params: { path: { contact_id: draft.contact_id } } })),
    onSuccess: (fresh) => {
      setNote(fresh.note);
      setMessage(fresh.message);
      setConfirm(null);
      onChanged();
    },
    onError: () => {
      setConfirm(null);
      fail();
    },
  });
  const sent = useMutation({
    mutationFn: () => ok(client.POST("/api/linkedin/{linkedin_id}/sent", path)),
    onSuccess: () => {
      setConfirm(null);
      onChanged();
      toast({ message: `Marked as sent to ${name}` });
    },
    onError: () => {
      setConfirm(null);
      fail();
    },
  });

  const openCopy = () => {
    copy("note", draft.note);
    // Opened in the same click, so the browser does not block it as a pop-up.
    if (profile) window.open(profile, "_blank", "noopener,noreferrer");
  };

  const tooLong = draft.note.length > NOTE_LIMIT;
  const company = row.company_name ?? row.domain;
  // As in the review screen: a warning only, on the text as typed while editing.
  const said = isSent ? [] : saidIn(editing ? `${note}\n${message}` : `${draft.note}\n${draft.message}`, privateTerms);
  const startEdit = () => {
    setNote(draft.note);
    setMessage(draft.message);
    setEditing(true);
  };

  return (
    <article className="card min-w-0 space-y-4 p-5 sm:p-7" aria-label={`Message to ${name}`}>
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-line pb-5">
        <div className="flex min-w-0 items-start gap-3">
          <LeadIcon domain={row.domain} name={company} size="lg" />
          <div className="min-w-0">
            <h2 className="text-title font-semibold text-ink [overflow-wrap:anywhere]">{name}</h2>
            <p className="text-small text-ink-2 [overflow-wrap:anywhere]">
              {row.title && <>{row.title} · </>}
              <Link to="/leads/$companyId" params={{ companyId: draft.company_id }} className="inline-block min-h-6 underline-offset-4 hover:underline" title={`Open the ${words.record.toLowerCase()}`}>
                {company}
              </Link>
            </p>
            {(isSent || skipped || draft.issues.length > 0 || draft.edited) && (
              <div className="mt-2 flex flex-wrap items-center gap-2">
                {isSent && <StatusBadge kind="pass" label={`Sent${draft.sent_at ? ` ${ago(draft.sent_at)}` : ""}`} />}
                {skipped && <StatusBadge kind="unknown" label="Skipped" />}
                {!isSent && !skipped && draft.issues.length > 0 && <StatusBadge kind="check" label="Check wording" />}
                {draft.edited && !isSent && <span className="text-label text-muted">Edited by you</span>}
              </div>
            )}
          </div>
        </div>
        {profile ? (
          <a href={profile} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-6 items-center gap-1.5 text-small font-semibold text-primary-on-soft underline-offset-4 hover:underline">
            LinkedIn profile <ExternalLink className="size-4" aria-hidden />
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        ) : (
          <span className="text-small text-muted">LinkedIn profile not known</span>
        )}
      </header>

      {children}

      {draft.issues.length > 0 && !isSent && (
        <Notice tone="warn" title="Check this before you send it">
          <ul className="list-disc pl-5">
            {draft.issues.map((issue) => (
              <li key={issue}>{issue}</li>
            ))}
          </ul>
        </Notice>
      )}

      {said.length > 0 && (
        <Notice tone="warn" title={PRIVACY_WORDS.warnTitle}>
          {PRIVACY_WORDS.warnLinkedIn(said.map((t) => `“${t}”`).join(", "))}
        </Notice>
      )}

      {editing ? (
        <div className="space-y-3">
          <Field label={`Connection note (${note.trim().length} of ${NOTE_LIMIT} characters)`} error={note.trim().length > NOTE_LIMIT ? "Longer than a free LinkedIn account allows." : null}>
            {(props) => <Textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} {...props} />}
          </Field>
          <Field label="Message after they accept">{(props) => <Textarea rows={8} value={message} onChange={(e) => setMessage(e.target.value)} {...props} />}</Field>
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" busy={save.isPending} disabled={!note.trim() || !message.trim()} disabledReason="Both the note and the message need text." onClick={() => save.mutate()}>
              Save changes
            </Button>
            <Button
              variant="secondary"
              onClick={() => {
                setNote(draft.note);
                setMessage(draft.message);
                setEditing(false);
              }}
            >
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <div className="space-y-2">
          <section aria-label="Connection note">
            <p className="max-w-none rounded-xl border border-line bg-surface-2 px-5 py-4 text-body-lg whitespace-pre-wrap text-ink [overflow-wrap:anywhere]">{draft.note}</p>
          </section>
          <div className="flex flex-wrap items-center justify-between gap-2">
            {!isSent && !skipped && !readOnly ? (
              <Button variant="tertiary" size="sm" className="-ml-3" aria-label={`Edit the message to ${name}`} onClick={startEdit}>
                Edit
              </Button>
            ) : (
              <span />
            )}
            <span className="tnum inline-flex items-center gap-1 text-small text-muted">
              {tooLong && <AlertTriangle className="size-3.5 text-attention" aria-hidden />}
              {draft.note.length} of {NOTE_LIMIT} characters{tooLong && " · too long"}
            </span>
          </div>
          {/* A sent connection note is waiting to be accepted: this is the text wanted next, so it starts open. */}
          <details className="group" open={isSent || undefined}>
            <summary className="flex min-h-8 cursor-pointer list-none items-center gap-1.5 text-small font-semibold text-ink-2 hover:text-ink [&::-webkit-details-marker]:hidden">
              <ChevronRight className="size-4 shrink-0 transition-transform duration-150 group-open:rotate-90" aria-hidden />
              Message after they accept
            </summary>
            <div className="mt-2 space-y-2">
              <p className="max-w-none rounded-xl border border-line bg-surface-2 px-5 py-4 text-body whitespace-pre-wrap text-ink [overflow-wrap:anywhere]">{draft.message}</p>
              <Button variant="secondary" size="sm" aria-label={`Copy the message to ${name}`} onClick={() => copy("message", draft.message)}>
                {copied === "message" ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
                {copied === "message" ? "Copied" : "Copy message"}
              </Button>
            </div>
          </details>
        </div>
      )}

      {!editing && !isSent && !readOnly && (
        <div className="flex flex-wrap items-center gap-3 border-t border-line pt-5">
          {skipped ? (
            <Button variant="secondary" busy={restore.isPending} onClick={() => restore.mutate()}>
              Use it again
            </Button>
          ) : (
            <>
              <Button variant="primary" className="max-sm:w-full" onClick={openCopy} aria-label={profile ? `Copy & open LinkedIn: ${name}` : `Copy note: ${name}`}>
                {copied === "note" ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
                {copied === "note" ? "Copied" : profile ? "Copy & open LinkedIn" : "Copy note"}
              </Button>
              <Button variant="secondary" busy={rewrite.isPending} title="Write a fresh note and message" onClick={() => (draft.edited ? setConfirm("rewrite") : rewrite.mutate())}>
                Rewrite
              </Button>
              <span className="ml-auto flex flex-wrap gap-1">
                <Button variant="tertiary" onClick={() => setConfirm("sent")}>
                  Mark as sent
                </Button>
                <Button variant="tertiary" busy={skip.isPending} onClick={() => skip.mutate()}>
                  Skip
                </Button>
              </span>
            </>
          )}
        </div>
      )}
      {isSent && draft.sent_at && <p className="text-label text-muted">Marked as sent {when(draft.sent_at)}</p>}

      <ConfirmDialog
        open={confirm === "sent"}
        title="Mark this as sent on LinkedIn?"
        confirmLabel="Yes, I sent it"
        busy={sent.isPending}
        onConfirm={() => sent.mutate()}
        onCancel={() => setConfirm(null)}
      >
        Say so only after you pasted it into LinkedIn and sent it. The {mode === "job" ? "note" : "email"} to this {words.record.toLowerCase()} then waits, so the person is not contacted twice at once; one waiting for review is withdrawn. You can release the hold on the {words.record.toLowerCase()}'s page.
      </ConfirmDialog>
      <ConfirmDialog
        open={confirm === "rewrite"}
        title="Write a fresh message?"
        confirmLabel="Rewrite"
        busy={rewrite.isPending}
        onConfirm={() => rewrite.mutate()}
        onCancel={() => setConfirm(null)}
      >
        Your edits to this note and message are replaced by new text.
      </ConfirmDialog>
    </article>
  );
}
