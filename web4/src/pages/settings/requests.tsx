/**
 * A request to the Outbound team, shown where it was asked: "You asked for 500 credits on 11 Dec ·
 * Waiting" on the Plan page, and the same for more time on the access banner. One of each kind may
 * wait at a time; the server's 409 `already_waiting` shows as that same waiting line, never an error.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useId, useRef, type ReactNode } from "react";
import { client, ok } from "../../api/client";
import { alreadyWaiting, askedOn, threadSearch, useDraft, type ConversationItem } from "../../lib/conversations";
import { ConversationStatus } from "../../ui/ConversationStatus";
import { Button } from "../../ui/core";
import { Field, Textarea } from "../../ui/form";
import { useToast } from "../../ui/overlay";
import { Problem } from "./parts";

/** "You asked for 500 credits on 11 Dec · Waiting", or "· Answered · Read the reply". */
export function RequestLine({ request, className }: { request: ConversationItem; className?: string }) {
  const what = request.kind === "more_time" ? "more time" : request.credits ? `${request.credits.toLocaleString()} credits` : "more credits";
  const answered = request.status === "answered";
  return (
    <p className={className ?? "flex flex-wrap items-center gap-x-2 gap-y-1 text-body text-ink"}>
      <ConversationStatus status={request.status} />
      <span>
        You asked for {what} on {askedOn(request.created_at)} · {answered ? "Answered" : "Waiting"}
      </span>
      <Link to="/settings" search={threadSearch(request.id) as never} className="font-semibold text-primary-on-soft underline underline-offset-4 hover:text-primary">
        {answered ? "Read the reply" : "Open in Messages"}
      </Link>
    </p>
  );
}

/** A small form in a modal: Escape or Cancel closes it, one primary button sends. */
export function FormDialog({ open, title, intro, children, sendLabel, busy, onSend, onClose, canSend = true }: { open: boolean; title: string; intro?: ReactNode; children: ReactNode; sendLabel: string; busy?: boolean; onSend: () => void; onClose: () => void; canSend?: boolean }) {
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto w-[min(32rem,calc(100vw-1.5rem))] rounded-card border border-line-strong bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      {open && (
        <form
          className="space-y-4 p-6"
          onSubmit={(e) => {
            e.preventDefault();
            if (canSend) onSend();
          }}
        >
          <h2 id={titleId} className="text-heading font-semibold">
            {title}
          </h2>
          {intro && <p className="text-body text-ink-2">{intro}</p>}
          {children}
          <div className="flex justify-end gap-2 pt-1">
            <Button variant="tertiary" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" busy={busy} disabled={!canSend}>
              {sendLabel}
            </Button>
          </div>
        </form>
      )}
    </dialog>
  );
}

/** Send a request; a 409 `already_waiting` is not a failure: the waiting line shows instead. */
export function useSendRequest(onDone: () => void) {
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: async (body: { kind: "credits" | "more_time" | "question"; text?: string; credits?: number | null }) => {
      try {
        return await ok(client.POST("/api/requests", { body }));
      } catch (error) {
        if (alreadyWaiting(error)) return null;
        throw error;
      }
    },
    onSuccess: (made) => {
      void queryClient.invalidateQueries({ queryKey: ["my-conversations"] });
      if (made) toast({ message: "Sent. The team answers in Settings → Messages." });
      onDone();
    },
  });
}

/** "Ask for more time": a short optional note, sent as a more-time request. */
export function AskMoreTime({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [text, setText, clear] = useDraft("ask-more-time");
  const send = useSendRequest(() => {
    clear();
    onClose();
  });
  return (
    <FormDialog open={open} title="Ask for more time" intro="The Outbound team reads every request and answers in Settings → Messages." sendLabel="Send request" busy={send.isPending} onClose={onClose} onSend={() => send.mutate({ kind: "more_time", text: text.trim() || undefined })}>
      <Field label="How much longer do you need, and why? (optional)">
        {(p) => <Textarea {...p} maxLength={4000} placeholder="Two more weeks, please. We're still trying it out." value={text} onChange={(e) => setText(e.target.value)} />}
      </Field>
      <Problem error={send.error} />
    </FormDialog>
  );
}
