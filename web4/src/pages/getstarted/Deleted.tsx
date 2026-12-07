/**
 * Screen 73, Workspace deleted. The person still has an account but no workspace to open, and
 * accounts are invite-only, so they ask the platform team for a new one (state 1). Once asked, the
 * request and when it was sent are shown (state 2). The API does not say who deleted the workspace
 * or when, so that line is left out.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { CircleCheck, Info } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../../api/client";
import type { Me } from "../../app/session";
import { cx } from "../../lib/cx";
import { Block, Button, ErrorState } from "../../ui/core";
import { Field, Input, Textarea } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { problemMessage } from "../public/shared";
import { DetailRows, GetStartedFrame, shortWhen, useSignOut, type Kind } from "./Frame";

const USES: { kind: Kind; label: string }[] = [
  { kind: "seller", label: "Finding customers" },
  { kind: "job_seeker", label: "Finding a job" },
];

const labelOf = (kind: Kind | null | undefined) => USES.find((u) => u.kind === kind)?.label ?? "Not said";

/** The server needs a name for the request; the person renames the workspace in Settings later. */
function requestName(me: Me, kind: Kind): string {
  const first = (me.user.name || me.user.email.split("@")[0] || "My").split(/\s+/)[0];
  return `${first}'s ${kind === "job_seeker" ? "job search" : "customer search"}`;
}

function Pill({ tone, children }: { tone: "deleted" | "sent"; children: string }) {
  const Icon = tone === "sent" ? CircleCheck : Info;
  return (
    <span className={cx("inline-flex min-h-7 items-center gap-1.5 rounded-full px-3 text-small font-semibold", tone === "sent" ? "bg-good-soft text-good" : "bg-surface-3 text-ink-2")}>
      <Icon className="size-4" aria-hidden />
      {children}
    </span>
  );
}

function Ask({ me, onSent }: { me: Me; onSent: () => void }) {
  const [kind, setKind] = useState<Kind>("seller");
  const [note, setNote] = useState("");
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const ask = useMutation({
    mutationFn: () => ok(client.POST("/api/me/workspace-request", { body: { name: name.trim() || requestName(me, kind), website: website.trim(), kind, note: note.trim() } })),
    onSuccess: onSent,
  });
  return (
    <section className="card p-6 sm:p-10">
      <Pill tone="deleted">Deleted</Pill>
      <h1 className="mt-6 text-page font-semibold text-ink">Your workspace was deleted</h1>
      <p className="mt-3 text-body-lg text-ink-2">Its companies, people and drafts are gone. You still have your account, but no workspace to open.</p>
      <form
        className="mt-6 space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          ask.mutate();
        }}
      >
        <fieldset>
          <legend className="mb-2 text-small font-semibold text-ink-2">What do you want to use Outbound for?</legend>
          <div className="space-y-3">
            {USES.map((u) => {
              const chosen = kind === u.kind;
              return (
                <label
                  key={u.kind}
                  className={cx(
                    "flex min-h-14 cursor-pointer items-center gap-3 rounded-control border px-4 transition-colors duration-150 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary",
                    chosen ? "border-primary bg-primary-soft" : "border-line-strong bg-surface hover:bg-surface-2",
                  )}
                >
                  <input type="radio" name="use" value={u.kind} checked={chosen} onChange={() => setKind(u.kind)} className="sr-only" />
                  <span aria-hidden className={cx("flex size-5 items-center justify-center rounded-full border-2", chosen ? "border-primary" : "border-faint")}>
                    {chosen && <span className="size-2 rounded-full bg-primary" />}
                  </span>
                  <span className="text-body-lg text-ink">{u.label}</span>
                </label>
              );
            })}
          </div>
        </fieldset>
        <Field label={kind === "job_seeker" ? "Name (optional)" : "Company name (optional)"}>
          {(props) => <Input {...props} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Field label="Website (optional)">
          {(props) => <Input {...props} type="url" value={website} maxLength={255} onChange={(e) => setWebsite(e.target.value)} placeholder="https://" />}
        </Field>
        <Field label="Anything we should know? (optional)">
          {(props) => <Textarea {...props} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} placeholder="For example: our team of 3 wants to keep prospecting in Canada." />}
        </Field>
        {ask.isError && <Notice tone="error" title="Your request was not sent">{problemMessage(ask.error)}</Notice>}
        <div>
          <Button type="submit" variant="primary" busy={ask.isPending} className="min-h-12 w-full">
            Ask for a new workspace
          </Button>
          <p className="mt-3 text-small text-ink-2">Accounts are invite-only, so a person at Outbound reads every request.</p>
        </div>
      </form>
    </section>
  );
}

function Sent({ me, sent }: { me: Me; sent: { created_at: string; kind?: Kind | null } }) {
  const signOut = useSignOut();
  return (
    <section className="card space-y-6 p-6 sm:p-10" aria-live="polite">
      <Pill tone="sent">Sent</Pill>
      <div>
        <h1 className="text-page font-semibold text-ink">Request sent</h1>
        <p className="mt-3 text-body-lg text-ink-2">We'll email {me.user.email} when a person at Outbound has answered.</p>
      </div>
      <DetailRows
        rows={[
          { label: "For", value: labelOf(sent.kind) },
          { label: "Sent", value: shortWhen(sent.created_at) },
        ]}
      />
      <button type="button" onClick={() => signOut.mutate()} disabled={signOut.isPending} className="min-h-10 rounded-lg text-body-lg font-medium text-primary hover:underline disabled:opacity-50">
        {signOut.isPending ? "Signing out…" : "Sign out"}
      </button>
    </section>
  );
}

export function WorkspaceDeleted({ me }: { me: Me }) {
  const asked = useQuery({ queryKey: ["workspace-request"], queryFn: () => ok(client.GET("/api/me/workspace-request")) });
  return (
    <GetStartedFrame me={me} title={asked.data ? "Request sent" : "Your workspace was deleted"}>
      {asked.isPending ? (
        <div role="status" aria-label="Loading" className="card space-y-4 p-10">
          <Block className="h-7 w-24" />
          <Block className="h-9 w-72" />
          <Block className="h-5 w-full" />
          <Block className="h-14 w-full" />
          <Block className="h-14 w-full" />
        </div>
      ) : asked.isError ? (
        <ErrorState title="We couldn't check for your request" onRetry={() => void asked.refetch()} />
      ) : asked.data ? (
        <Sent me={me} sent={asked.data} />
      ) : (
        <Ask me={me} onSent={() => void asked.refetch()} />
      )}
    </GetStartedFrame>
  );
}
