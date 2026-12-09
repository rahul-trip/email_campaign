/**
 * Back from Microsoft or Google (`/oauth/callback`) and the consent page for a chat app
 * (`/connect`). A connected app reads, and may change things only as listed on the page; it never
 * approves or sends an email, changes settings or sees a secret.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Building2, Check, ShieldCheck, X } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { client, ok } from "../../api/client";
import { go, inWorkspace, useMe } from "../../app/session";
import { Button } from "../../ui/core";
import { Notice } from "../../ui/Notice";
import { FrameLoading, PublicFrame, QuietLink, problemMessage } from "./shared";

// ------------------------------------------------------------------ mailbox sign-in returns here

/** The provider sends the browser here with a code (or an error). The code can be exchanged once. */
export function OAuthReturn({ params }: { params: URLSearchParams }) {
  const code = params.get("code");
  const state = params.get("state");
  const refused = params.get("error_description") || params.get("error");
  const finish = useMutation({
    mutationFn: () => ok(client.POST("/api/mailboxes/oauth/finish", { body: { code: code ?? "", state: state ?? "" } })),
    onSuccess: ({ slug }) => go(`${inWorkspace(slug)}settings?tab=mailboxes`),
  });
  useEffect(() => {
    if (code && state && !refused) finish.mutate();
    // once: the code can be exchanged a single time
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  if (refused || !code || !state)
    return (
      <PublicFrame title="The mailbox was not connected">
        <Notice tone="warn" title="Nothing was saved">
          {refused ?? "The provider did not send back what we need."} Start again from Settings, then Mailboxes.
        </Notice>
        <QuietLink href="/">Back to Outbound</QuietLink>
      </PublicFrame>
    );
  if (finish.isError)
    return (
      <PublicFrame title="The mailbox was not connected">
        <Notice tone="error" title="Nothing was saved">
          {problemMessage(finish.error)} The sign-in link works once, so start again from Settings, then Mailboxes.
        </Notice>
        <QuietLink href="/">Back to Outbound</QuietLink>
      </PublicFrame>
    );
  return <FrameLoading title="Connecting your mailbox" />;
}

// ------------------------------------------------------------------ connect a chat app

/** One line of what a connected app can or cannot do: an icon and the words, never colour alone. */
function Can({ yes, muted, children }: { yes?: boolean; muted?: boolean; children: ReactNode }) {
  return (
    <li className={muted ? "flex items-start gap-2 text-muted line-through" : "flex items-start gap-2"}>
      {yes ? <Check className="mt-0.5 size-4 shrink-0 text-good" aria-label="Can" /> : <X className="mt-0.5 size-4 shrink-0 text-muted" aria-label="Cannot" />}
      <span>{children}</span>
    </li>
  );
}

function AccessChoice({ checked, onChange, title, hint }: { checked: boolean; onChange: () => void; title: string; hint: string }) {
  return (
    <label className={`flex min-h-11 cursor-pointer items-start gap-2.5 rounded-xl border px-3 py-2.5 transition-colors duration-150 ${checked ? "border-primary bg-primary-soft" : "border-line hover:bg-surface-2"}`}>
      <input type="radio" name="access" className="mt-1 size-4 accent-[var(--primary)]" checked={checked} onChange={onChange} />
      <span>
        <span className="block font-semibold text-ink">{title}</span>
        <span className="block text-small text-muted">{hint}</span>
      </span>
    </label>
  );
}

const Heading = ({ children }: { children: ReactNode }) => <h2 className="mb-1.5 text-label font-semibold tracking-wide text-muted uppercase">{children}</h2>;

/** A chat app (Claude, ChatGPT, ...) asks to sign in as you. You see which app, where it returns, and what it will reach. */
export function ConnectApp({ request }: { request: string }) {
  const me = useMe();
  const [readOnly, setReadOnly] = useState(false);
  const here = `/connect?request=${encodeURIComponent(request)}`;
  const signIn = useQuery({
    queryKey: ["oauth-sign-in", request],
    enabled: Boolean(me.data && request),
    retry: false,
    queryFn: () => ok(client.GET("/api/oauth/sign-ins/{request_id}", { params: { path: { request_id: request } } })),
  });
  const answer = useMutation({
    mutationFn: (approve: boolean) => ok(client.POST("/api/oauth/sign-ins/{request_id}", { params: { path: { request_id: request } }, body: { approve, read_only: readOnly } })),
    onSuccess: ({ redirect_url }) => go(redirect_url),
  });
  useEffect(() => {
    if (me.isError) go(`/sign-in?next=${encodeURIComponent(here)}`);
  }, [me.isError, here]);

  if (!request)
    return (
      <PublicFrame title="Nothing to connect">
        <Notice tone="warn" title="This link is missing its request">
          Start connecting again from your chat app.
        </Notice>
        <QuietLink href="/help/chat-apps">How to connect a chat app</QuietLink>
      </PublicFrame>
    );
  if (!me.data || signIn.isPending) return <FrameLoading title="Connect a chat app" />;
  if (signIn.isError)
    return (
      <PublicFrame title="This sign-in cannot be used">
        <Notice tone="error" title="The request is no longer open">
          {problemMessage(signIn.error)} Start connecting again from your chat app.
        </Notice>
        <QuietLink href="/">Back to Outbound</QuietLink>
      </PublicFrame>
    );

  const { client_name, redirect_host, workspaces, read_only_requested, verified_host } = signIn.data;
  const canAct = !(readOnly || read_only_requested);
  return (
    <PublicFrame title={`Connect ${client_name}?`} subtitle={`Signed in as ${me.data.user.email}`} wide>
      <div className="space-y-5 text-body" data-testid="connect-app">
        <div className="flex items-center gap-3 rounded-xl border border-line bg-surface-2 px-4 py-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-primary-soft text-heading font-bold text-primary-on-soft" aria-hidden>
            {client_name.slice(0, 1).toUpperCase()}
          </span>
          <div className="min-w-0">
            <div className="font-semibold text-ink">{client_name}</div>
            <div className="flex flex-wrap items-center gap-x-3 text-small text-muted">
              {verified_host ? (
                <span className="inline-flex items-center gap-1">
                  <ShieldCheck className="size-3.5 text-good" aria-hidden /> Published by <strong className="font-semibold text-ink">{verified_host}</strong>
                </span>
              ) : null}
              <span>
                Returns to <strong className="font-semibold text-ink">{redirect_host}</strong>
              </span>
            </div>
          </div>
        </div>

        {workspaces.length === 0 ? (
          <Notice tone="warn" title="You are not an admin of any workspace">
            Chat apps connect only for workspace admins. Ask an admin of your workspace to make you one.
          </Notice>
        ) : (
          <>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <Heading>It can</Heading>
                <ul className="space-y-1.5 text-small">
                  <Can yes>Read your leads, drafts, runs and credits</Can>
                  <Can yes={canAct} muted={!canAct}>Add companies and retry a failed lead</Can>
                  <Can yes={canAct} muted={!canAct}>Mark a LinkedIn message as sent</Can>
                  <Can yes={canAct} muted={!canAct}>Edit your profile and campaigns, with a preview of the change first</Can>
                </ul>
              </div>
              <div>
                <Heading>It can never</Heading>
                <ul className="space-y-1.5 text-small">
                  <Can>Approve or send an email</Can>
                  <Can>Change other settings</Can>
                  <Can>See a password or secret</Can>
                </ul>
              </div>
            </div>

            <div>
              <Heading>{workspaces.length === 1 ? "Workspace" : `Workspaces (${workspaces.length})`}</Heading>
              <ul className="divide-y divide-line rounded-xl border border-line">
                {workspaces.map((w) => (
                  <li key={w.slug} className="flex items-center gap-2 px-3 py-2 text-small">
                    <Building2 className="size-4 shrink-0 text-muted" aria-hidden />
                    <span className="font-semibold text-ink">{w.name}</span>
                    {w.slug !== w.name && <span className="text-muted">{w.slug}</span>}
                  </li>
                ))}
              </ul>
            </div>

            <fieldset>
              <legend className="mb-1.5 text-label font-semibold tracking-wide text-muted uppercase">Access</legend>
              {read_only_requested ? (
                <p className="rounded-xl border border-line px-3 py-2 text-small">
                  <strong className="font-semibold">Read only.</strong> {client_name} asked only to read, so that is all it gets.
                </p>
              ) : (
                <div className="grid gap-2 sm:grid-cols-2" role="radiogroup" aria-label="Access">
                  <AccessChoice checked={!readOnly} onChange={() => setReadOnly(false)} title="Read and act" hint="Reads, and acts when you ask" />
                  <AccessChoice checked={readOnly} onChange={() => setReadOnly(true)} title="Read only" hint="Reads everything, changes nothing" />
                </div>
              )}
            </fieldset>
          </>
        )}

        {answer.isError && (
          <Notice tone="error" title="That did not go through">
            {problemMessage(answer.error)}
          </Notice>
        )}
        <div className="flex flex-col gap-2 sm:flex-row-reverse">
          {workspaces.length > 0 && (
            <Button variant="primary" className="sm:flex-1" busy={answer.isPending && answer.variables === true} disabled={answer.isPending} onClick={() => answer.mutate(true)}>
              Approve
            </Button>
          )}
          <Button className="sm:flex-1" busy={answer.isPending && answer.variables === false} disabled={answer.isPending} onClick={() => answer.mutate(false)}>
            {workspaces.length > 0 ? "Refuse" : "Go back"}
          </Button>
        </div>
        {workspaces.length > 0 && <p className="text-small text-muted">Refuse sends {client_name} back with no access. Nothing is shared.</p>}
        {workspaces.length > 0 && <p className="text-small text-muted">Disconnect it any time in Settings, then Integrations. Changing your password disconnects every app.</p>}
      </div>
    </PublicFrame>
  );
}
