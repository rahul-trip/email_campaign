/**
 * The pages outside a workspace: signing in, a forgotten password, an invitation, and `/`, which
 * opens the right workspace. They are few and plain, so they are picked by path here instead of
 * by the workspace router, and each one leaves with a full page load.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Briefcase, Building2, Check, Eye, EyeOff, Info, ShieldCheck, UserSearch, X } from "lucide-react";
import { LogoMark } from "../ui/Logo";
import { useEffect, useId, useState, type ReactNode } from "react";
import { ApiProblem, client, ok } from "../api/client";
import { Button, Callout, Checkbox, Field, Input, Problem } from "../ui/core";
import { ConnectGuide, FIRST_QUESTIONS, type ChatApp } from "../ui/ConnectGuide";
import { cx } from "../lib/cx";
import { SEEKER_STEPS } from "../lib/seeker";
import type { Kind } from "../lib/words";
import { Guide } from "../ui/Guide";
import { go, homeFor, inWorkspace, rememberWorkspace, useMe, type Me } from "./session";

const MIN_PASSWORD = 15;

/** Only a path on this site, so a crafted link cannot send someone elsewhere after signing in. */
export function safeNext(value: string | null): string | null {
  return value && value.startsWith("/") && !value.startsWith("//") && !value.startsWith("/\\") ? value : null;
}

export function PublicApp() {
  const { pathname, search } = window.location;
  const params = new URLSearchParams(search);
  if (pathname === "/sign-in") return <SignIn next={safeNext(params.get("next"))} email={params.get("email") ?? ""} />;
  if (pathname === "/forgot-password") return <ForgotPassword />;
  if (pathname === "/remove-my-data") return <RemoveMyData token={params.get("token") ?? ""} />;
  if (pathname === "/reset-password") return <ResetPassword token={params.get("token") ?? ""} />;
  if (pathname === "/oauth/callback") return <OAuthReturn params={params} />;
  if (pathname === "/connect") return <ConnectApp request={params.get("request") ?? ""} />;
  if (pathname === "/help/chat-apps") return <ChatAppsHelp />;
  const invite = pathname.match(/^\/invite\/([^/]+)\/?$/);
  if (invite) return <Invitation token={decodeURIComponent(invite[1]!)} />;
  return <Home path={pathname === "/" ? null : pathname + search} />;
}

// ------------------------------------------------------------------ frame

/** What the side panel says: one line, then three points. */
type Side = { line: string; points: [string, string][] };
const SELLER_SIDE: Side = {
  line: "The companies, the person, the first email. You approve.",
  points: [
    ["Find companies that fit your brief", "Discovery looks about four times a day and keeps only the ones that pass."],
    ["Every address checked before it is used", "Catch-all domains wait until they are proven."],
    ["You approve every email", "Approved emails land in your Drafts; you press send."],
  ],
};
const SEEKER_SIDE: Side = {
  line: "The companies, the right person, a short note. You send it.",
  points: [
    ["Find companies that fit you", "Outbound looks for companies that match the roles, places and stack you choose."],
    ["Reach the right person", "It finds their work address and checks it before any note uses it."],
    ["You check every note", "Approved notes are saved as drafts in your own mailbox. You press send."],
  ],
};

/** `wide` is for a page that grows as it is filled in: it starts at the top and the side text stays in view. */
function Frame({ title, subtitle, wide, side = SELLER_SIDE, children }: { title: string; subtitle?: ReactNode; wide?: boolean; side?: Side; children: ReactNode }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <main className={cx("flex justify-center px-5 py-12", wide ? "items-start" : "items-center")}>
        <div className={cx("w-full animate-rise", wide ? "max-w-[560px]" : "max-w-[420px]")}>
          <div className="mb-8 flex items-center gap-2.5">
            <LogoMark size={40} />
            <span className="text-title font-bold tracking-tight text-ink">Outbound</span>
          </div>
          <h1 className={cx("font-semibold text-ink", wide ? "text-[1.75rem] leading-9 tracking-tight" : "text-title")}>{title}</h1>
          {subtitle && <p className="mt-1.5 text-body text-muted">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </div>
      </main>
      <aside className={cx("relative hidden border-l border-line bg-bg-tint lg:block", wide ? "overflow-clip" : "overflow-hidden")} aria-hidden>
        <div className="aurora" />
        <div className="grain absolute inset-0" />
        <div className={cx("flex flex-col justify-center gap-4 px-16", wide ? "sticky top-0 h-screen" : "relative h-full")}>
          <p className="max-w-[24ch] text-display font-semibold text-ink">{side.line}</p>
          {side.points.map(([head, body], i) => (
            <div key={head} className="glass max-w-md animate-rise rounded-2xl border border-line p-5 shadow-2" style={{ animationDelay: `${150 + i * 120}ms` }}>
              <div className="text-heading font-semibold text-ink">{head}</div>
              <div className="mt-1 text-body text-muted">{body}</div>
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}

function Password({ id, label, value, onChange, autoComplete, hint, autoFocus }: { id: string; label: string; value: string; onChange: (value: string) => void; autoComplete: string; hint?: ReactNode; autoFocus?: boolean }) {
  const [shown, setShown] = useState(false);
  // Not a Field: its label wraps the control, and the show button would join the field's name.
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-small font-medium text-ink">
        {label}
      </label>
      <div className="relative">
        <Input id={id} type={shown ? "text" : "password"} autoFocus={autoFocus} autoComplete={autoComplete} value={value} onChange={(e) => onChange(e.target.value)} className="h-9 w-full pr-9" />
        <button type="button" aria-label={shown ? "Hide password" : "Show password"} onClick={() => setShown(!shown)} className="absolute right-2 top-2 text-muted hover:text-ink">
          {shown ? <EyeOff size={16} /> : <Eye size={16} />}
        </button>
      </div>
      {hint && <span className="mt-1 block text-label leading-snug text-muted">{hint}</span>}
    </div>
  );
}

const NEW_PASSWORD_HINT = `At least ${MIN_PASSWORD} characters. A few ordinary words in a row make a good one.`;

// ------------------------------------------------------------------ sign in

function SignIn({ next, email: given }: { next: string | null; email: string }) {
  const [email, setEmail] = useState(given);
  const [password, setPassword] = useState("");
  const signIn = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/login", { body: { email: email.trim(), password } })),
    onSuccess: (me) => go(next ?? landing(me)),
  });
  return (
    <Frame title="Sign in" subtitle="Use the email address your invitation was sent to.">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          signIn.mutate();
        }}
      >
        <Field label="Email">
          <Input id="email" type="email" autoFocus={!given} autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} className="h-9 w-full" />
        </Field>
        <Password id="password" label="Password" value={password} onChange={setPassword} autoComplete="current-password" autoFocus={Boolean(given)} />
        <Problem error={signIn.error} />
        <Button type="submit" busy={signIn.isPending} disabled={!email.trim() || !password} className="h-9 w-full">
          Sign in
        </Button>
        <div className="flex items-center justify-between text-[12px]">
          <a href="/forgot-password" className="font-semibold text-primary hover:underline">
            Forgot your password?
          </a>
          <span className="text-muted">
            No account?{" "}
            <a href="https://thehumanfriend.com/#contact" className="font-semibold text-primary hover:underline">
              Ask for an invitation
            </a>
          </span>
        </div>
      </form>
    </Frame>
  );
}

/** After signing in: the workspace used last, else the only one, else the list. */
function landing(me: Me): string {
  const home = homeFor(me);
  return home ? inWorkspace(home) : "/";
}

// ------------------------------------------------------------------ passwords

function ForgotPassword() {
  const [email, setEmail] = useState("");
  const ask = useMutation({ mutationFn: () => ok(client.POST("/api/auth/password/forgot", { body: { email: email.trim() } })) });
  return (
    <Frame title="Reset your password" subtitle="We email you a link that works once, for 30 minutes.">
      {ask.isSuccess ? (
        <Callout tone="good" title="Check your email">
          If {email.trim()} has an account, a reset link is on its way. It can take a minute or two; look in spam as well.
        </Callout>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            ask.mutate();
          }}
        >
          <Field label="Email">
            <Input id="email" type="email" autoFocus autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} className="h-9 w-full" />
          </Field>
          <Problem error={ask.error} />
          <Button type="submit" busy={ask.isPending} disabled={!email.includes("@")} className="h-9 w-full">
            Email me a link
          </Button>
        </form>
      )}
      <a href="/sign-in" className="block text-center text-[12px] font-semibold text-primary hover:underline">
        Back to sign in
      </a>
    </Frame>
  );
}

/** For anyone, signed in or not: ask to be taken out of the shared lead directory, then confirm from the emailed link. */
function RemoveMyData({ token }: { token: string }) {
  const [email, setEmail] = useState("");
  const ask = useMutation({ mutationFn: () => ok(client.POST("/api/auth/remove-my-data", { body: { email: email.trim() } })) });
  const confirm = useMutation({ mutationFn: () => ok(client.POST("/api/auth/remove-my-data/confirm", { body: { token } })) });
  if (token)
    return (
      <Frame title="Remove my data" subtitle="Confirm that your details should leave the lead directory.">
        {confirm.isSuccess ? (
          <Callout tone="good" title="Done">
            Your details were removed from the directory and will not be added again.
          </Callout>
        ) : (
          <>
            <p className="text-body text-muted">This removes the address this link was sent to, and any report or note about it, and blocks it from being added again.</p>
            <Problem error={confirm.error} />
            <Button busy={confirm.isPending} onClick={() => confirm.mutate()} className="h-9 w-full">
              Remove my details
            </Button>
          </>
        )}
      </Frame>
    );
  return (
    <Frame title="Remove my data" subtitle="Companies using Outbound share work email addresses they have checked. Ask here to be removed; we email a link to confirm it is you.">
      {ask.isSuccess ? (
        <Callout tone="good" title="Check your email">
          If that address is valid, a confirmation link is on its way. It works once, for a day.
        </Callout>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            ask.mutate();
          }}
        >
          <Field label="Your work email">
            <Input id="email" type="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} className="h-9 w-full" />
          </Field>
          <Problem error={ask.error} />
          <Button type="submit" busy={ask.isPending} disabled={!email.includes("@")} className="h-9 w-full">
            Email me a link
          </Button>
        </form>
      )}
    </Frame>
  );
}

function ResetPassword({ token }: { token: string }) {
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const reset = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/password/reset", { body: { token, password } })),
    onSuccess: (me) => go(landing(me)),
  });
  const mismatch = again !== "" && again !== password;
  return (
    <Frame title="Choose a new password" subtitle="This signs you out on every other device.">
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          reset.mutate();
        }}
      >
        <Password id="password" label="New password" value={password} onChange={setPassword} autoComplete="new-password" hint={NEW_PASSWORD_HINT} autoFocus />
        <Password id="again" label="New password again" value={again} onChange={setAgain} autoComplete="new-password" hint={mismatch ? "The two passwords differ." : undefined} />
        <Problem error={reset.error} />
        {reset.error instanceof ApiProblem && reset.error.code === "link_invalid" && (
          <a href="/forgot-password" className="block text-[12px] font-semibold text-primary hover:underline">
            Ask for a new link
          </a>
        )}
        <Button type="submit" busy={reset.isPending} disabled={!token || password.length < MIN_PASSWORD || password !== again} className="h-9 w-full">
          Save and sign in
        </Button>
      </form>
    </Frame>
  );
}

// ------------------------------------------------------------------ invitations

function Invitation({ token }: { token: string }) {
  const invitation = useQuery({ queryKey: ["invitation", token], queryFn: () => ok(client.GET("/api/auth/invitations/{token}", { params: { path: { token } } })) });
  const me = useMe();
  if (invitation.isPending || me.isPending) return <Frame title="Opening your invitation">Loading…</Frame>;
  if (invitation.isError)
    return (
      <Frame title="This invitation cannot be used">
        <Callout tone="attention">It was used already, replaced by a newer one, withdrawn, or is more than 7 days old. Ask the person who invited you to send it again.</Callout>
        <a href="/sign-in" className="block text-center text-[12px] font-semibold text-primary hover:underline">
          Sign in
        </a>
      </Frame>
    );
  const found = invitation.data;
  // No workspace named: an invitation to Outbound itself. They make a workspace or ask to join one next.
  const title = found.workspace_name ? `Join ${found.workspace_name}` : "Welcome to Outbound";
  const subtitle = found.workspace_name
    ? `You are invited as ${found.role === "admin" ? "an admin" : "a member"}.`
    : "Set up your account. Next you can start your own workspace or ask to join your team's.";
  if (!found.has_account) return <NewAccount token={token} email={found.email} title={title} subtitle={subtitle} workspace={found.workspace_name} />;
  const signedInAs = me.data?.user.email;
  return (
    <Frame title={title} subtitle={subtitle}>
      {signedInAs === found.email ? (
        <JoinAsYou token={token} workspace={found.workspace_name} />
      ) : (
        <SignInFirst token={token} email={found.email} signedInAs={signedInAs} />
      )}
    </Frame>
  );
}

/** The workspace someone just joined, by its name among their memberships. */
function joined(me: Me, name: string | null): string {
  if (!name) return "/"; // no workspace yet: `/` offers to make one or ask to join
  const found = me.workspaces.find((w) => w.name === name && w.role);
  if (found) rememberWorkspace(found.slug);
  // A new workspace's admin starts with the guided setup; everyone else on the dashboard.
  return found ? inWorkspace(found.slug, found.role === "admin" ? "/onboarding" : "/") : "/";
}

function NewAccount({ token, email, title, subtitle, workspace }: { token: string; email: string; title: string; subtitle: string; workspace: string | null }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [terms, setTerms] = useState(false);
  const accept = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/invitations/{token}/accept", { params: { path: { token } }, body: { name: name.trim(), password, accept_terms: terms } })),
    onSuccess: (me) => go(joined(me, workspace)),
  });
  return (
    <Frame title={title} subtitle={subtitle}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          accept.mutate();
        }}
      >
        <div>
          <div className="mb-1 text-small font-medium text-ink">Email</div>
          <div className="text-body font-semibold">{email}</div>
        </div>
        <Field label="Your name">
          <Input id="name" autoFocus autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} className="h-9 w-full" />
        </Field>
        <Password id="password" label="Choose a password" value={password} onChange={setPassword} autoComplete="new-password" hint={NEW_PASSWORD_HINT} />
        <Checkbox label="I accept the Terms of Service and the Acceptable Use Policy" hint="Lawful lists only, and every opt-out is honoured." checked={terms} onChange={setTerms} />
        <Problem error={accept.error} />
        <Button type="submit" busy={accept.isPending} disabled={password.length < MIN_PASSWORD || !terms} className="h-9 w-full">
          Create my account
        </Button>
      </form>
    </Frame>
  );
}

function JoinAsYou({ token, workspace }: { token: string; workspace: string | null }) {
  const accept = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/invitations/{token}/accept", { params: { path: { token } }, body: {} })),
    onSuccess: (me) => go(joined(me, workspace)),
  });
  return (
    <div className="space-y-4">
      <Problem error={accept.error} />
      <Button busy={accept.isPending} onClick={() => accept.mutate()} className="h-9 w-full">
        {workspace ? `Join ${workspace}` : "Continue"}
      </Button>
    </div>
  );
}

function SignInFirst({ token, email, signedInAs }: { token: string; email: string; signedInAs?: string }) {
  const next = `/sign-in?next=${encodeURIComponent(`/invite/${token}`)}&email=${encodeURIComponent(email)}`;
  const signOut = useMutation({ mutationFn: () => client.POST("/api/auth/logout"), onSuccess: () => go(next) });
  return (
    <div className="space-y-4 text-body">
      <p>
        {email} already has an account. {signedInAs ? `You are signed in as ${signedInAs}; sign in as ${email} to accept.` : "Sign in with it to accept."}
      </p>
      {signedInAs ? (
        <Button busy={signOut.isPending} onClick={() => signOut.mutate()} className="h-9 w-full">
          Sign out and continue as {email}
        </Button>
      ) : (
        <Button onClick={() => go(next)} className="h-9 w-full">
          Sign in as {email}
        </Button>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ back from Microsoft or Google

/** The provider sends the browser here with a code (or an error). The workspace is found from
 * the sign-in this session started, so the address needs no workspace in it. */
function OAuthReturn({ params }: { params: URLSearchParams }) {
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
  const back = (
    <a href="/" className="block text-center text-[12px] font-semibold text-primary hover:underline">
      Back to Outbound
    </a>
  );
  if (refused || !code || !state)
    return (
      <Frame title="The mailbox was not connected">
        <Callout tone="attention">{refused ?? "The provider did not send back what we need."} Nothing was saved. Start again from Settings → Mailboxes.</Callout>
        {back}
      </Frame>
    );
  if (finish.isError)
    return (
      <Frame title="The mailbox was not connected">
        <Problem error={finish.error} />
        {back}
      </Frame>
    );
  return <Frame title="Connecting your mailbox">Finishing sign-in…</Frame>;
}

// ------------------------------------------------------------------ connecting a chat app

/**
 * A chat app (Claude.ai, ChatGPT…) asks to sign in as you, through OAuth. You see which app,
 * where it sends you back and the workspaces it will reach, and approve or refuse. Either way the
 * browser goes back to the app.
 */
function ConnectApp({ request }: { request: string }) {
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
      <Frame title="Nothing to connect">
        <Callout tone="attention">This link is missing its request. Start connecting again from your chat app.</Callout>
      </Frame>
    );
  if (!me.data || signIn.isPending) return <Frame title="Connect a chat app">Loading…</Frame>;
  if (signIn.isError)
    return (
      <Frame title="This sign-in cannot be used">
        <Problem error={signIn.error} />
      </Frame>
    );
  const { client_name, redirect_host, workspaces, read_only_requested, verified_host } = signIn.data;
  const readOnlyChosen = readOnly || read_only_requested;
  const canAct = !readOnlyChosen;
  return (
    <Frame title={`Connect ${client_name}?`} subtitle={`Signed in as ${me.data.user.email}`}>
      <div className="space-y-5 text-body" data-testid="connect-app">
        {/* Who is asking */}
        <div className="flex items-center gap-3 rounded-xl border border-line bg-surface-2 px-4 py-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-primary-soft text-heading font-bold text-primary" aria-hidden>
            {client_name.slice(0, 1).toUpperCase()}
          </span>
          <div className="min-w-0">
            <div className="font-semibold text-ink">{client_name}</div>
            <div className="flex flex-wrap items-center gap-x-2 text-small text-muted">
              {verified_host ? (
                <span className="inline-flex items-center gap-1">
                  <ShieldCheck className="size-3.5 text-good" aria-hidden /> Published by <strong className="font-medium text-ink">{verified_host}</strong>
                </span>
              ) : null}
              <span>
                Returns to <strong className="font-medium text-ink">{redirect_host}</strong>
              </span>
            </div>
          </div>
        </div>

        {workspaces.length === 0 ? (
          <Callout tone="attention">You are not an admin of any workspace. Chat apps connect only for workspace admins; ask an admin of your workspace to make you one.</Callout>
        ) : (
          <>
            {/* What it may do */}
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <div className="mb-1.5 text-label font-semibold uppercase tracking-wide text-muted">It can</div>
                <ul className="space-y-1.5 text-small">
                  <Can yes>Read everything</Can>
                  <Can yes={canAct} muted={!canAct}>Add companies</Can>
                  <Can yes={canAct} muted={!canAct}>Retry failed leads</Can>
                  <Can yes={canAct} muted={!canAct}>Mark LinkedIn messages sent</Can>
                </ul>
              </div>
              <div>
                <div className="mb-1.5 text-label font-semibold uppercase tracking-wide text-muted">It can never</div>
                <ul className="space-y-1.5 text-small">
                  <Can>Approve or send an email</Can>
                  <Can>Change settings</Can>
                  <Can>See a password or secret</Can>
                </ul>
              </div>
            </div>

            {/* Where */}
            <div>
              <div className="mb-1.5 text-label font-semibold uppercase tracking-wide text-muted">{workspaces.length === 1 ? "Workspace" : `Workspaces (${workspaces.length})`}</div>
              <ul className="divide-y divide-line rounded-lg border border-line">
                {workspaces.map((w) => (
                  <li key={w.slug} className="flex items-center gap-2 px-3 py-2 text-small">
                    <Building2 className="size-4 text-muted" aria-hidden />
                    <span className="font-medium">{w.name}</span>
                    {w.slug !== w.name && <span className="text-muted">{w.slug}</span>}
                  </li>
                ))}
              </ul>
            </div>

            {/* Access */}
            <fieldset>
              <legend className="mb-1.5 text-label font-semibold uppercase tracking-wide text-muted">Access</legend>
              {read_only_requested ? (
                <p className="rounded-lg border border-line px-3 py-2 text-small">
                  <strong className="font-medium">Read only.</strong> {client_name} asked only to read, so that is all it gets.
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

        <Problem error={answer.error} />
        <div className="flex gap-2">
          {workspaces.length > 0 && (
            <Button className="h-10 flex-1" busy={answer.isPending && answer.variables === true} disabled={answer.isPending} onClick={() => answer.mutate(true)}>
              Approve
            </Button>
          )}
          <Button variant="secondary" className="h-10 flex-1" busy={answer.isPending && answer.variables === false} disabled={answer.isPending} onClick={() => answer.mutate(false)}>
            {workspaces.length > 0 ? "Refuse" : "Go back"}
          </Button>
        </div>
        {workspaces.length > 0 && (
          <p className="text-center text-label text-muted">Disconnect it any time in Settings → Integrations. Changing your password disconnects every app.</p>
        )}
      </div>
    </Frame>
  );
}

/** One line of what a connected app can or cannot do. */
function Can({ yes, muted, children }: { yes?: boolean; muted?: boolean; children: ReactNode }) {
  return (
    <li className={`flex items-start gap-2 ${muted ? "text-muted line-through" : ""}`}>
      {yes ? <Check className="mt-0.5 size-4 shrink-0 text-good" aria-label="Yes" /> : <X className="mt-0.5 size-4 shrink-0 text-muted" aria-label="No" />}
      <span>{children}</span>
    </li>
  );
}

/** One of the two access choices on the approval page. */
function AccessChoice({ checked, onChange, title, hint }: { checked: boolean; onChange: () => void; title: string; hint: string }) {
  return (
    <label className={`flex cursor-pointer items-start gap-2.5 rounded-lg border px-3 py-2.5 ${checked ? "border-primary bg-primary-soft" : "border-line hover:bg-surface-2"}`}>
      <input type="radio" name="access" className="mt-1 accent-[var(--primary)]" checked={checked} onChange={onChange} />
      <span>
        <span className="block font-medium text-ink">{title}</span>
        <span className="block text-small text-muted">{hint}</span>
      </span>
    </label>
  );
}

// ------------------------------------------------------------------ help: chat apps

/** A public page anyone can be sent to: what connecting a chat app does, and how, per app. */
function ChatAppsHelp() {
  const [app, setApp] = useState<ChatApp>("claude");
  const url = `${window.location.origin}/mcp`;
  const local = ["localhost", "127.0.0.1"].includes(window.location.hostname);
  return (
    <main className="mx-auto max-w-3xl px-5 py-10 text-body">
      <a href="/" className="mb-8 flex items-center gap-2.5">
        <LogoMark size={32} />
        <span className="text-heading font-bold tracking-tight text-ink">Outbound</span>
      </a>
      <h1 className="text-title font-semibold text-ink">Use Outbound from your chat app</h1>
      <p className="mt-2 text-muted">
        Connect Claude, ChatGPT, Gemini, Claude Code, Gemini CLI, Cursor or VS Code to Outbound once, then ask about your leads, drafts, runs and credits without opening Outbound. Workspace admins can connect; a member can ask an admin.
      </p>
      <h2 className="mt-8 text-heading font-semibold text-ink">What it can do</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        <li>Read everything you see in Outbound, in the workspaces you are an admin of, and show it as cards in Claude and ChatGPT.</li>
        <li>Add companies, retry a failed lead and mark a LinkedIn message sent, when you ask and say yes.</li>
        <li>Not approve, edit or send an email, change settings, or see a password or secret. Those stay in Outbound.</li>
      </ul>
      <h2 className="mt-8 text-heading font-semibold text-ink">Connect it</h2>
      <div className="mt-3">
        <ConnectGuide url={url} oauth={window.location.protocol === "https:" || local} app={app} onApp={setApp} tokenHint="make one in Outbound under Settings → Integrations" />
      </div>
      <h2 className="mt-8 text-heading font-semibold text-ink">Things to ask</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5">
        {FIRST_QUESTIONS.map((q) => (
          <li key={q}>“{q}”</li>
        ))}
      </ul>
      <p className="mt-2 text-muted">Claude and others also offer ready-made starters: Daily briefing, What's waiting for me?, Why did this lead stop?, My hottest leads, LinkedIn messages to send and Weekly report.</p>
      <h2 className="mt-8 text-heading font-semibold text-ink">Stay in control</h2>
      <p className="mt-2">
        See and disconnect connected apps in Outbound under <strong>Settings → Integrations</strong>. Approve an app for <em>Read only</em> if it should never change anything. Changing your password disconnects every app.
      </p>
      <p className="mt-8">
        <a href="/" className="font-semibold text-primary hover:underline">Open Outbound</a>
      </p>
    </main>
  );
}

// ------------------------------------------------------------------ `/` and old links

/** Opens the right workspace, or lists them. An old link such as /leads opens in the last one. */
function Home({ path }: { path: string | null }) {
  const me = useMe();
  const home = me.data ? homeFor(me.data) : null;
  useEffect(() => {
    if (me.isError) go(`/sign-in${path ? `?next=${encodeURIComponent(path)}` : ""}`);
    else if (home) go(inWorkspace(home, path ?? "/"));
  }, [me.isError, home, path]);
  if (!me.data || home) return <Frame title="Opening Outbound">Loading…</Frame>;
  return <Workspaces me={me.data} />;
}

function Workspaces({ me }: { me: Me }) {
  const signOut = useMutation({ mutationFn: () => client.POST("/api/auth/logout"), onSuccess: () => go("/sign-in") });
  const staff = me.user.platform_role === "superadmin";
  const none = me.workspaces.length === 0;
  const [kind, setKind] = useState<Kind | null>(null); // nobody is put in a kind they did not pick
  return (
    <Frame side={kind === "job_seeker" ? SEEKER_SIDE : undefined} wide={!me.needs_new_workspace} title={none ? "Get started" : "Choose a workspace"} subtitle={`Signed in as ${me.user.email}.`}>
      <div className="space-y-5">
        {!none && (
          <ul className="divide-y divide-line rounded-lg border border-line">
            {me.workspaces.map((w) => (
              <li key={w.id}>
                <a href={inWorkspace(w.slug)} onClick={() => w.role && rememberWorkspace(w.slug)} className="flex items-center justify-between gap-3 px-3 py-2.5 text-body hover:bg-surface-2">
                  <span className="flex items-center gap-2">
                    <Building2 size={16} className="text-muted" aria-hidden />
                    <span className="font-semibold">{w.name}</span>
                  </span>
                  <span className="text-label text-muted">{w.role ?? (staff ? "view only" : "")}</span>
                </a>
              </li>
            ))}
          </ul>
        )}
        <GetStarted none={none} askStaff={me.needs_new_workspace ?? false} kind={kind} onKind={setKind} />
        {me.user.platform_role && (
          <a href="/admin" className="flex h-9 w-full items-center justify-center rounded-lg border border-line-strong text-body font-semibold hover:bg-surface-2">
            Admin console
          </a>
        )}
        <Button variant="secondary" busy={signOut.isPending} onClick={() => signOut.mutate()} className="h-9 w-full">
          Sign out
        </Button>
      </div>
    </Frame>
  );
}

/** After their workspace was deleted, a person asks the platform team for a new one. */
function AskForWorkspace() {
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const [note, setNote] = useState("");
  const asked = useQuery({ queryKey: ["workspace-request"], queryFn: () => ok(client.GET("/api/me/workspace-request")) });
  const ask = useMutation({
    mutationFn: () => ok(client.POST("/api/me/workspace-request", { body: { name: name.trim(), website: website.trim(), note: note.trim() } })),
    onSuccess: () => void asked.refetch(),
  });
  if (asked.data) {
    return <Callout tone="primary">You asked for a new workspace, {asked.data.name}. The platform team will set it up and email you.</Callout>;
  }
  return (
    <form
      className="space-y-2 rounded-lg border border-line p-3"
      onSubmit={(event) => {
        event.preventDefault();
        ask.mutate();
      }}
    >
      <div className="text-body font-semibold">Your workspace was deleted</div>
      <p className="text-label text-muted">Your account is still here. Ask the platform team for a new workspace, and you become its admin.</p>
      <Field label="Company name">
        <Input aria-label="Company name" value={name} onChange={(e) => setName(e.target.value)} className="h-9 w-full" />
      </Field>
      <Field label="Website" hint="Optional.">
        <Input aria-label="Website" value={website} onChange={(e) => setWebsite(e.target.value)} className="h-9 w-full" />
      </Field>
      <Field label="Anything the team should know" hint="Optional.">
        <Input aria-label="Note" value={note} onChange={(e) => setNote(e.target.value)} className="h-9 w-full" />
      </Field>
      <Problem error={ask.error} />
      <Button type="submit" busy={ask.isPending} disabled={!name.trim()} className="h-9 w-full">
        Ask for a new workspace
      </Button>
    </form>
  );
}

const KINDS: { kind: Kind; title: string; line: string; icon: ReactNode }[] = [
  { kind: "seller", title: "I sell to companies", line: "Find companies that fit, and write to the person who decides.", icon: <Briefcase className="size-5" aria-hidden /> },
  { kind: "job_seeker", title: "I am looking for a job", line: "Find companies that fit you, and write to the person who hires engineers.", icon: <UserSearch className="size-5" aria-hidden /> },
];

/** Two cards, one choice. Real radio buttons, so the arrow keys and screen readers work as expected. */
function KindChoice({ value, onChange }: { value: Kind | null; onChange: (kind: Kind) => void }) {
  const id = useId();
  return (
    <fieldset aria-describedby={`${id}-note`} className="@container min-w-0">
      <legend className="text-title font-semibold text-ink">What will you use Outbound for?</legend>
      <div className="mt-4 grid gap-3 @md:grid-cols-2">
        {KINDS.map(({ kind, title, line, icon }) => {
          const chosen = value === kind;
          return (
            <label
              key={kind}
              className={cx(
                "relative flex cursor-pointer flex-col rounded-[var(--radius-card)] border p-4 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary",
                chosen ? "border-primary bg-primary-soft ring-1 ring-primary" : "border-line-strong bg-surface hover:bg-surface-2",
              )}
            >
              <input
                type="radio"
                name="kind"
                required
                value={kind}
                checked={chosen}
                onChange={() => onChange(kind)}
                aria-labelledby={`${id}-${kind}`}
                aria-describedby={`${id}-${kind}-line`}
                className="absolute inset-0 cursor-pointer opacity-0"
              />
              <span className="flex items-center justify-between">
                <span className={cx("flex size-10 items-center justify-center rounded-xl", chosen ? "bg-primary-soft text-primary" : "bg-surface-3 text-ink-2")}>{icon}</span>
                <span aria-hidden className={cx("flex size-6 items-center justify-center rounded-full border", chosen ? "border-primary bg-primary text-primary-ink" : "border-faint")}>
                  {chosen && <Check className="size-4" strokeWidth={3} />}
                </span>
              </span>
              <span id={`${id}-${kind}`} className="mt-3 text-heading font-semibold text-ink">
                {title}
              </span>
              <span id={`${id}-${kind}-line`} className="mt-1 text-body text-muted">
                {line}
              </span>
            </label>
          );
        })}
      </div>
      <p id={`${id}-note`} className="mt-3 flex items-center gap-2 text-body text-muted">
        <Info className="size-4 shrink-0" aria-hidden /> This cannot be changed later.
      </p>
    </fieldset>
  );
}

const SEEKER_VALUE = [
  "Outbound finds companies that fit you, and the work address of the right person there.",
  "It writes a short note to that person, with a proof-of-work page when there is something real to show. You check both.",
  "It saves the note as a draft in your own mailbox. It sends nothing itself.",
];

/** Make a workspace (and be its admin), or ask to join one with the code its team shares. */
function GetStarted({ none, askStaff, kind, onKind }: { none: boolean; askStaff: boolean; kind: Kind | null; onKind: (kind: Kind) => void }) {
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const seeker = kind === "job_seeker";
  const problem = useId();
  const [code, setCode] = useState("");
  const requests = useQuery({
    queryKey: ["join-requests"],
    queryFn: () => ok(client.GET("/api/me/join-requests")),
    refetchInterval: 15000, // an admin may approve while this page is open
  });
  const create = useMutation({
    mutationFn: (chosen: Kind) => ok(client.POST("/api/me/workspaces", { body: { name: name.trim(), website: chosen === "seller" ? website.trim() : "", kind: chosen } })),
    onSuccess: (made) => {
      rememberWorkspace(made.slug);
      go(inWorkspace(made.slug, "/onboarding"));
    },
  });
  const join = useMutation({
    mutationFn: () => ok(client.POST("/api/me/join-requests", { body: { code: code.trim() } })),
    onSuccess: () => {
      setCode("");
      void requests.refetch();
    },
  });
  const waiting = (requests.data ?? []).filter((r) => r.status === "pending");
  const refused = (requests.data ?? []).filter((r) => r.status === "rejected");
  // Approved: the workspace now shows in the person's list, so `/` opens it.
  useEffect(() => {
    if ((requests.data ?? []).some((r) => r.status === "approved") && none) go("/");
  }, [requests.data, none]);
  if (askStaff) {
    return (
      <div className="space-y-4" data-tour="get-started">
        <AskForWorkspace />
      </div>
    );
  }
  return (
    <div className="space-y-6" data-tour="get-started">
      {none && <p className="text-body text-muted">You are not in a workspace yet. Start your own, or ask to join your team's.</p>}
      <form
        className="space-y-5"
        onSubmit={(event) => {
          event.preventDefault();
          if (kind) create.mutate(kind);
        }}
      >
        <KindChoice
          value={kind}
          onChange={(chosen) => {
            onKind(chosen);
            create.reset();
          }}
        />
        {seeker && (
          <Guide
            value={SEEKER_VALUE}
            steps={SEEKER_STEPS}
            step={1}
            now="Write your name below, then create your workspace."
            then="After that comes step 2, About you."
          />
        )}
        {kind && (
          <Field label={seeker ? "Your name" : "Company name"}>
            <Input
              aria-label={seeker ? "Your name" : "Company name"}
              aria-invalid={create.isError || undefined}
              aria-describedby={create.isError ? problem : undefined}
              autoComplete={seeker ? "name" : "organization"}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
        )}
        {kind === "seller" && (
          <Field label="Website" hint="We read it to draft your profile, so you do not start from a blank page. Optional.">
            <Input aria-label="Website" value={website} onChange={(e) => setWebsite(e.target.value)} />
          </Field>
        )}
        <div id={problem}>
          <Problem error={create.error} />
        </div>
        <Button type="submit" busy={create.isPending} disabled={!kind || !name.trim()} className="w-full">
          Create workspace
        </Button>
        {kind === "seller" && <p className="text-small text-muted">You become its admin and can invite your team and approve requests to join.</p>}
      </form>
      <form
        className="space-y-2 rounded-lg border border-line p-3"
        onSubmit={(event) => {
          event.preventDefault();
          join.mutate();
        }}
      >
        <div className="text-body font-semibold">Join a workspace</div>
        <Field label="Join code">
          <Input aria-label="Join code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="Ask a workspace admin for it" className="h-9 w-full" />
        </Field>
        <Problem error={join.error} />
        <Button type="submit" variant="secondary" busy={join.isPending} disabled={!code.trim()} className="h-9 w-full">
          Ask to join
        </Button>
      </form>
      {waiting.map((r) => (
        <Callout key={r.id} tone="primary">
          Waiting for an admin of {r.workspace_name} to approve you. You will see it here and in your notifications.
        </Callout>
      ))}
      {refused.map((r) => (
        <Callout key={r.id} tone="attention">
          {r.workspace_name} did not accept your request.
        </Callout>
      ))}
    </div>
  );
}
