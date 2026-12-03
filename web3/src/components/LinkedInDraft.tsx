import { useMutation } from "@tanstack/react-query";
import { Check, Copy, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { cx } from "../lib/cx";
import { ago, when } from "../lib/format";
import { useSay } from "../lib/words";
import { Button, Callout, Confirm, Field, Problem, Textarea } from "../ui/compat";

type Draft = Schemas["LinkedInDraftOut"];
const NOTE_LIMIT = 200; // a free LinkedIn account's connection note

/** Only a web address may be opened from a button; a profile link is data a search found. */
const safeLink = (url?: string | null) => (url && /^https?:\/\//i.test(url) ? url : null);

/**
 * A text with one button. With the person's LinkedIn profile known, the button copies the text and
 * opens the profile in a new tab, ready to paste; without it, the button only copies. LinkedIn is
 * pasted into by hand: nothing here is ever sent.
 */
function Copyable({ label, text, hint, open, quiet }: { label: string; text: string; hint?: string; open?: string | null; /** Not the main button of its screen. */ quiet?: boolean }) {
  const [copied, setCopied] = useState(false);
  const target = safeLink(open);
  return (
    <div>
      <div className="mb-1 flex flex-wrap items-center justify-between gap-x-2 gap-y-1.5">
        <span className="text-small font-medium text-ink">{label}</span>
        <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1.5">
          {hint && <span className="text-label text-muted">{hint}</span>}
          <Button
            variant={target && !quiet ? "primary" : "secondary"}
            size="sm"
            aria-label={target ? `Copy the ${label.toLowerCase()} and open their LinkedIn` : `Copy the ${label.toLowerCase()}`}
            title={target ? "Copies the text, then opens their profile in a new tab: paste it there" : undefined}
            onClick={() => {
              void navigator.clipboard?.writeText(text);
              // Opened in the same click, so the browser does not block it as a pop-up.
              if (target) window.open(target, "_blank", "noopener,noreferrer");
              setCopied(true);
              window.setTimeout(() => setCopied(false), 1500);
            }}
          >
            {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
            {copied ? "Copied" : target ? "Copy & open LinkedIn" : "Copy"}
            {target && !copied && <ExternalLink className="size-3.5" aria-hidden />}
          </Button>
        </span>
      </div>
      <p className="whitespace-pre-wrap rounded-lg border border-line bg-surface-2 p-3 text-body leading-relaxed">{text}</p>
    </div>
  );
}

/**
 * One button that copies the connection note and opens the person's LinkedIn profile in a new
 * tab, ready to paste. Without a profile link it only copies. Nothing is ever sent from here.
 */
export function CopyNoteButton({ note, profile, size = "sm", variant = "primary", className }: { note: string; profile?: string | null; size?: "sm" | "md"; variant?: "primary" | "secondary"; className?: string }) {
  const [copied, setCopied] = useState(false);
  const target = safeLink(profile);
  return (
    <Button
      variant={variant}
      size={size}
      className={className}
      title={target ? "Copies the note, then opens their profile in a new tab: paste it there" : "Copies the note"}
      onClick={() => {
        void navigator.clipboard?.writeText(note);
        // Opened in the same click, so the browser does not block it as a pop-up.
        if (target) window.open(target, "_blank", "noopener,noreferrer");
        setCopied(true);
        window.setTimeout(() => setCopied(false), 1500);
      }}
    >
      {copied ? <Check className="size-3.5" aria-hidden /> : <Copy className="size-3.5" aria-hidden />}
      {copied ? "Copied" : target ? "Copy note & open" : "Copy note"}
    </Button>
  );
}

/**
 * One person's LinkedIn note and message, to copy and paste into LinkedIn. On the lead page and
 * on the LinkedIn page. ``profile`` opens their LinkedIn page.
 */
export function LinkedInDraftCard({
  draft,
  person,
  title,
  details,
  profile,
  readOnly,
  quiet,
  onChanged,
}: {
  draft: Draft;
  person?: string | null;
  title?: string | null;
  /** What else is known about the person, shown under their name (the LinkedIn page passes it). */
  details?: ReactNode;
  profile?: string | null;
  readOnly?: boolean;
  /** Another button is the main one on this screen. */
  quiet?: boolean;
  onChanged: () => void;
}) {
  const say = useSay();
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState(draft.note);
  const [message, setMessage] = useState(draft.message);
  const [confirming, setConfirming] = useState(false);
  const done = () => {
    setEditing(false);
    onChanged();
  };
  const path = { params: { path: { linkedin_id: draft.id } } };
  const save = useMutation({ mutationFn: () => ok(client.PATCH("/api/linkedin/{linkedin_id}", { ...path, body: { note, message } })), onSuccess: done });
  const skip = useMutation({ mutationFn: () => ok(client.POST("/api/linkedin/{linkedin_id}/skip", path)), onSuccess: done });
  const restore = useMutation({ mutationFn: () => ok(client.POST("/api/linkedin/{linkedin_id}/restore", path)), onSuccess: done });
  const rewrite = useMutation({
    mutationFn: () => ok(client.POST("/api/contacts/{contact_id}/linkedin", { params: { path: { contact_id: draft.contact_id } } })),
    onSuccess: (fresh) => {
      setNote(fresh.note);
      setMessage(fresh.message);
      done();
    },
  });
  const sent = useMutation({
    mutationFn: () => ok(client.POST("/api/linkedin/{linkedin_id}/sent", path)),
    onSuccess: () => {
      setConfirming(false);
      onChanged();
    },
  });
  const isSent = draft.state === "sent";
  const skipped = draft.state === "skipped";
  return (
    <div className={cx("min-w-0 space-y-3 rounded-lg border border-line p-3", skipped && "opacity-70")}>
      <div className="flex flex-wrap items-center gap-2">
        {person && <span className="font-semibold">{person}</span>}
        {title && <span className="text-small text-muted">{title}</span>}
        {safeLink(profile) && (
          <a href={safeLink(profile)!} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-label font-medium text-primary hover:underline">
            Open their LinkedIn <ExternalLink className="size-3" aria-hidden />
          </a>
        )}
        {isSent && draft.sent_at && (
          <span className="rounded-full bg-good-soft px-2 py-0.5 text-label font-medium text-good" title={when(draft.sent_at)}>
            Sent on LinkedIn {ago(draft.sent_at)}
          </span>
        )}
        {skipped && <span className="rounded-full bg-surface-3 px-2 py-0.5 text-label font-medium text-muted">Skipped</span>}
        {draft.edited && !isSent && <span className="text-label text-muted">edited by you</span>}
      </div>
      {details}

      {draft.issues.length > 0 && !isSent && (
        <Callout tone="attention" title="Check this before you send it">
          <ul className="list-disc pl-5">
            {draft.issues.map((issue) => (
              <li key={issue}>{issue}</li>
            ))}
          </ul>
        </Callout>
      )}

      {editing ? (
        <div className="space-y-3">
          <Field label={`Connection note (${note.trim().length} of ${NOTE_LIMIT} characters)`}>
            <Textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <Field label="Message after they accept">
            <Textarea rows={8} value={message} onChange={(e) => setMessage(e.target.value)} />
          </Field>
          <div className="flex gap-2">
            <Button size="sm" busy={save.isPending} disabled={!note.trim() || !message.trim()} onClick={() => save.mutate()}>
              Save
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <>
          <Copyable label="Connection note" text={draft.note} hint={`${draft.note.length} of ${NOTE_LIMIT} characters`} open={isSent ? null : profile} quiet={quiet} />
          <Copyable label="Message after they accept" text={draft.message} open={isSent ? null : profile} quiet={quiet || say(false, true)} />
        </>
      )}

      {!readOnly && !isSent && !editing && (
        <div className="flex flex-wrap gap-1">
          <Button size="sm" variant={say("primary", "secondary")} onClick={() => setConfirming(true)} disabled={skipped}>
            Mark sent on LinkedIn
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
            Edit
          </Button>
          <Button variant="ghost" size="sm" busy={rewrite.isPending} onClick={() => rewrite.mutate()} title="Write a fresh note and message">
            Rewrite
          </Button>
          {skipped ? (
            <Button variant="ghost" size="sm" busy={restore.isPending} onClick={() => restore.mutate()}>
              Use it again
            </Button>
          ) : (
            <Button variant="ghost" size="sm" busy={skip.isPending} onClick={() => skip.mutate()}>
              Skip
            </Button>
          )}
        </div>
      )}
      <Problem error={save.error ?? skip.error ?? restore.error ?? rewrite.error} />
      {confirming && (
        <Confirm
          title="Mark this as sent on LinkedIn?"
          confirmLabel="Yes, I sent it"
          busy={sent.isPending}
          error={sent.error}
          onConfirm={() => sent.mutate()}
          onClose={() => setConfirming(false)}
        >
          {say("Say so only after you pasted it into LinkedIn and sent it. The email to this lead then waits, so the person is not contacted twice at once; an email waiting for review is withdrawn. Release the hold on the lead when you want the email written again.", "Say so only after you pasted it into LinkedIn and sent it. The note to this company then waits, so the person is not contacted twice at once; a note waiting for you is withdrawn. Release the hold on the company's page when you want the note written again.")}
        </Confirm>
      )}
    </div>
  );
}
