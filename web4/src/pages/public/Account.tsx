/**
 * Password and invitation pages: forgot, reset, the emailed sign-in link, remove my data, accept an invitation. Each keeps
 * what was typed on a refusal, puts focus on the field at fault, and says the fix in plain words.
 * No CAPTCHA, and no password rule beyond the server's own (a minimum length).
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { client, ok } from "../../api/client";
import { readAttribution } from "../../app/attribution";
import { forgetLinkTarget, linkTarget } from "../../app/signInLink";
import { DICTIONARY } from "../../mode/dictionary";
import { go, homeFor, inWorkspace, rememberWorkspace, useMe, type Me } from "../../app/session";
import { Button, buttonClass } from "../../ui/core";
import { Field } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { FrameLoading, PasswordField, PublicFrame, QuietLink, passwordMeetsRule, TextInput, isDeadLink, problemMessage } from "./shared";

const landing = (me: Me): string => {
  const home = homeFor(me);
  return home ? inWorkspace(home) : "/";
};

// ------------------------------------------------------------------ forgot password

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const emailRef = useRef<HTMLInputElement>(null);
  const ask = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/password/forgot", { body: { email: email.trim() } })),
    onError: () => emailRef.current?.focus(),
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!email.includes("@")) return emailRef.current?.focus();
    ask.mutate();
  };
  const missingAt = email !== "" && !email.includes("@");
  return (
    <PublicFrame title="Reset your password" subtitle="We email you a link that works once, for 30 minutes.">
      {ask.isSuccess ? (
        <Notice tone="good" title="Check your email">
          If an account exists for {email.trim()}, we have emailed a reset link. It can take a minute or two; look in spam as well.
        </Notice>
      ) : (
        <form onSubmit={submit} noValidate className="space-y-4">
          <Field label="Email" error={missingAt ? 'That address is missing an "@". Check it and try again.' : ask.isError ? problemMessage(ask.error) : null}>
            {(props) => <TextInput {...props} ref={emailRef} type="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          <Button type="submit" variant="primary" busy={ask.isPending} disabled={!email.trim()} className="w-full">
            Email me a reset link
          </Button>
        </form>
      )}
      <QuietLink href="/sign-in">Back to sign in</QuietLink>
    </PublicFrame>
  );
}

// ------------------------------------------------------------------ reset password

export function ResetPassword({ token }: { token: string }) {
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const passwordRef = useRef<HTMLInputElement>(null);
  const reset = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/password/reset", { body: { token, password } })),
    onSuccess: (me) => go(landing(me)),
    onError: (error) => (isDeadLink(error) ? undefined : passwordRef.current?.focus()),
  });
  // Ask first whether the link still works, so a dead one never shows the form. If that check
  // itself fails (offline, or asked too often) the form shows as before and the save still says.
  const check = useQuery({
    queryKey: ["reset-link", token],
    queryFn: () => ok(client.GET("/api/auth/password/reset/{token}", { params: { path: { token } } })),
    enabled: Boolean(token),
    retry: false,
    staleTime: Infinity,
  });
  const mismatch = again !== "" && again !== password;
  const dead = reset.isError && isDeadLink(reset.error);
  if (token && check.isPending) return <FrameLoading title="Checking your reset link" />;
  if (token && check.data?.valid === false)
    return (
      <PublicFrame title="This link cannot be used">
        <Notice tone="error" title="This reset link has run out">
          Reset links work once and expire after 30 minutes. This one was used or has run out. Your password has not changed.
        </Notice>
        <a href="/forgot-password" className={buttonClass("primary", "md", "w-full text-center")}>
          Email me a new reset link
        </a>
      </PublicFrame>
    );
  if (!token)
    return (
      <PublicFrame title="This link is incomplete">
        <Notice tone="warn" title="The reset link is missing its code">
          Open the link from your email again, or ask for a new one.
        </Notice>
        <QuietLink href="/forgot-password">Ask for a new link</QuietLink>
      </PublicFrame>
    );
  return (
    <PublicFrame title="Choose a new password" subtitle="This signs you out on every other device.">
      <form
        noValidate
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (passwordMeetsRule(password) && password === again) reset.mutate();
        }}
      >
        <PasswordField
          label="New password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          rules
          error={reset.isError && !dead ? problemMessage(reset.error) : null}
          inputRef={passwordRef}
          autoFocus
        />
        <PasswordField label="New password again" value={again} onChange={setAgain} autoComplete="new-password" error={mismatch ? "The two passwords differ." : null} />
        {dead && (
          <Notice tone="error" title="This link cannot be used" action={<a href="/forgot-password" className="text-small font-semibold text-primary underline-offset-2 hover:underline">Ask for a new link</a>}>
            Reset links work once and expire after 30 minutes. This one was used or has run out. Ask for a new one; your password has not changed.
          </Notice>
        )}
        <Button type="submit" variant="primary" busy={reset.isPending} disabled={!passwordMeetsRule(password) || password !== again} disabledReason="Use a password that meets the rule, typed twice." className="w-full">
          Save and sign in
        </Button>
      </form>
    </PublicFrame>
  );
}

// ------------------------------------------------------------------ emailed sign-in link

/**
 * Where an emailed sign-in link lands. It signs in only when the button is pressed, never on load:
 * mail scanners open links, and a link works once.
 */
export function SignInLink({ token }: { token: string }) {
  const [asked] = useState(linkTarget);
  const [again, setAgain] = useState(asked?.email ?? "");
  const resend = useMutation({ mutationFn: () => ok(client.POST("/api/auth/sign-in-link", { body: { email: again.trim() } })) });
  const use = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/sign-in-link/use", { body: { token, attribution: readAttribution() } })),
    onSuccess: (me) => {
      // Only for the person who asked in this browser: another account starts at its own home.
      const next = asked && asked.email === me.user.email.toLowerCase() ? asked.next : "/";
      forgetLinkTarget();
      go(next);
    },
  });
  const dead = !token || (use.isError && isDeadLink(use.error));
  return (
    <PublicFrame title={dead ? "This link cannot be used" : "Sign in"} subtitle={!dead && asked?.mode ? DICTIONARY[asked.mode].name : undefined}>
      {dead ? (
        <>
          <Notice tone="warn" title={token ? "It was used, replaced or has expired" : "The link is missing its code"}>
            A sign-in link works once, for 15 minutes, and a newer one replaces it. Ask for a new one, or use your password.
          </Notice>
          {resend.isSuccess ? (
            <Notice tone="good" title="Check your email">
              If that address can sign in by email, a new link is on its way. It works once, for 15 minutes.
            </Notice>
          ) : (
            <>
              <Field label="Your email">{(props) => <TextInput {...props} type="email" autoComplete="email" placeholder="name@company.com" value={again} onChange={(e) => setAgain(e.target.value)} />}</Field>
              <Button variant="primary" busy={resend.isPending} disabled={!again.includes("@")} onClick={() => resend.mutate()} className="w-full">
                Email me a new link
              </Button>
              {resend.isError && <p role="alert" className="text-small text-error">We could not send a link just now. Try again.</p>}
            </>
          )}
          <QuietLink href="/sign-in">Use your password</QuietLink>
        </>
      ) : (
        <>
          <p className="text-body text-muted">Press the button to finish signing in.</p>
          {use.isError && (
            <Notice tone="error" title="Not signed in">
              {problemMessage(use.error)}
            </Notice>
          )}
          <Button variant="primary" busy={use.isPending || use.isSuccess} onClick={() => use.mutate()} className="w-full">
            Sign me in
          </Button>
          <QuietLink href="/sign-in">Back to sign in</QuietLink>
        </>
      )}
    </PublicFrame>
  );
}

// ------------------------------------------------------------------ remove my data

/** For anyone, signed in or not: ask to leave the shared lead directory, then confirm from the emailed link. */
export function RemoveMyData({ token }: { token: string }) {
  const [email, setEmail] = useState("");
  const emailRef = useRef<HTMLInputElement>(null);
  const ask = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/remove-my-data", { body: { email: email.trim() } })),
    onError: () => emailRef.current?.focus(),
  });
  const confirm = useMutation({ mutationFn: () => ok(client.POST("/api/auth/remove-my-data/confirm", { body: { token } })) });
  if (token)
    return (
      <PublicFrame title="Remove my data" subtitle="Confirm that your details should leave the lead directory.">
        {confirm.isSuccess ? (
          <Notice tone="good" title="Done">
            Your details were removed from the directory and will not be added again.
          </Notice>
        ) : (
          <>
            <p className="text-body text-muted">This removes the address this link was sent to, and any report or note about it, and blocks it from being added again.</p>
            {confirm.isError && (
              <Notice tone="error" title={isDeadLink(confirm.error) ? "This link cannot be used" : "Nothing was removed"}>
                {isDeadLink(confirm.error) ? "It was used already or has expired (it works once, for a day). Ask for a new link below." : problemMessage(confirm.error)}
              </Notice>
            )}
            <Button variant="primary" busy={confirm.isPending} onClick={() => confirm.mutate()} className="w-full">
              Remove my details
            </Button>
            {confirm.isError && isDeadLink(confirm.error) && <QuietLink href="/remove-my-data">Ask for a new link</QuietLink>}
          </>
        )}
      </PublicFrame>
    );
  const missingAt = email !== "" && !email.includes("@");
  return (
    <PublicFrame title="Remove my data" subtitle="Companies using Outbound share work email addresses they have checked. Ask here to be removed; we email a link to confirm it is you.">
      {ask.isSuccess ? (
        <Notice tone="good" title="Check your email">
          If that address is valid, a confirmation link is on its way. It works once, for a day.
        </Notice>
      ) : (
        <form
          noValidate
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            if (!email.includes("@")) return emailRef.current?.focus();
            ask.mutate();
          }}
        >
          <Field label="Your work email" error={missingAt ? 'That address is missing an "@". Check it and try again.' : ask.isError ? problemMessage(ask.error) : null}>
            {(props) => <TextInput {...props} ref={emailRef} type="email" autoComplete="email" placeholder="name@company.com" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          <Button type="submit" variant="primary" busy={ask.isPending} disabled={!email.trim()} className="w-full">
            Send confirmation link
          </Button>
        </form>
      )}
      <QuietLink href="/welcome/customer">What is Outbound?</QuietLink>
    </PublicFrame>
  );
}

// ------------------------------------------------------------------ invitation

export function Invitation({ token }: { token: string }) {
  const invitation = useQuery({
    queryKey: ["invitation", token],
    retry: false,
    queryFn: () => ok(client.GET("/api/auth/invitations/{token}", { params: { path: { token } } })),
  });
  const me = useMe();
  if (invitation.isPending || me.isPending) return <FrameLoading title="Opening your invitation" />;
  if (invitation.isError)
    return (
      <PublicFrame title="This invitation cannot be used">
        <Notice tone="warn" title="It is no longer valid">
          It was used already, replaced by a newer one, withdrawn, or is more than 7 days old. Ask the person who invited you to send it again.
        </Notice>
        <QuietLink href="/sign-in">Sign in</QuietLink>
      </PublicFrame>
    );
  const found = invitation.data;
  // A job seeker's own new workspace carries their name: they are not joining anyone.
  const own = found.workspace_kind === "job_seeker" && Boolean(found.first_person);
  const title = own ? "Your workspace is ready" : found.workspace_name ? `Join ${found.workspace_name}` : "Welcome to Outbound";
  const subtitle = own
    ? found.has_account
      ? "It is yours alone. Open it to start your job search."
      : "Set up your account to start your job search."
    : found.workspace_name
      ? `You are invited as ${found.role === "admin" ? "an admin" : "a member"}.`
      : "Set up your account. Next you can start your own workspace or ask to join your team's.";
  if (!found.has_account) return <NewAccount token={token} email={found.email} title={title} subtitle={subtitle} workspace={found.workspace_name} />;
  const signedInAs = me.data?.user.email;
  return (
    <PublicFrame title={title} subtitle={subtitle}>
      {signedInAs === found.email ? <JoinAsYou token={token} workspace={found.workspace_name} own={own} /> : <SignInFirst token={token} email={found.email} signedInAs={signedInAs} />}
    </PublicFrame>
  );
}

/** The workspace someone just joined, by its name among their memberships. */
function joined(me: Me, name: string | null): string {
  if (!name) return "/"; // no workspace yet: `/` offers to make one or ask to join
  const found = me.workspaces.find((w) => w.name === name && w.role);
  if (found) rememberWorkspace(found.slug);
  // A new workspace's admin starts with the guided setup; everyone else on Today.
  return found ? inWorkspace(found.slug, found.role === "admin" ? "/onboarding" : "/") : "/";
}

function NewAccount({ token, email, title, subtitle, workspace }: { token: string; email: string; title: string; subtitle: string; workspace: string | null }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [terms, setTerms] = useState(false);
  const [news, setNews] = useState(false);
  const nameRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const accept = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/invitations/{token}/accept", { params: { path: { token } }, body: { name: name.trim(), password, accept_terms: terms, marketing_opt_in: news, attribution: readAttribution() } })),
    onSuccess: (me) => go(joined(me, workspace)),
    onError: () => (name.trim() ? passwordRef.current : nameRef.current)?.focus(),
  });
  return (
    <PublicFrame title={title} subtitle={subtitle}>
      <form
        noValidate
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (!name.trim()) return nameRef.current?.focus();
          if (!passwordMeetsRule(password)) return passwordRef.current?.focus();
          if (terms) accept.mutate();
        }}
      >
        <div>
          <div className="mb-1 text-small font-semibold text-ink-2">Email</div>
          <div className="text-body font-semibold text-ink">{email}</div>
        </div>
        <Field label="Your name">{(props) => <TextInput {...props} ref={nameRef} autoFocus autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <PasswordField
          label="Choose a password"
          value={password}
          onChange={setPassword}
          autoComplete="new-password"
          rules
          error={accept.isError ? problemMessage(accept.error) : null}
          inputRef={passwordRef}
        />
        <label className="flex min-h-8 cursor-pointer items-start gap-2.5 text-body text-ink pointer-coarse:min-h-11">
          <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} className="mt-1 size-4 accent-[var(--primary)]" />
          <span>
            I accept the Terms of Service and the Acceptable Use Policy
            <span className="block text-small text-muted">Lawful lists only, and every opt-out is honoured.</span>
          </span>
        </label>
        <label className="flex min-h-8 cursor-pointer items-start gap-2.5 text-body text-ink pointer-coarse:min-h-11">
          <input type="checkbox" checked={news} onChange={(e) => setNews(e.target.checked)} className="mt-1 size-4 accent-[var(--primary)]" />
          <span>Product news and tips by email</span>
        </label>
        <Button type="submit" variant="primary" busy={accept.isPending} disabled={!passwordMeetsRule(password) || !terms || !name.trim()} disabledReason="Add your name, a password and accept the terms." className="w-full">
          Create my account
        </Button>
      </form>
    </PublicFrame>
  );
}

function JoinAsYou({ token, workspace, own }: { token: string; workspace: string | null; own: boolean }) {
  const accept = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/invitations/{token}/accept", { params: { path: { token } }, body: { attribution: readAttribution() } })),
    onSuccess: (me) => go(joined(me, workspace)),
  });
  return (
    <div className="space-y-4">
      {accept.isError && (
        <Notice tone="error" title="The invitation was not accepted">
          {problemMessage(accept.error)}
        </Notice>
      )}
      <Button variant="primary" busy={accept.isPending} onClick={() => accept.mutate()} className="w-full">
        {own ? "Open my workspace" : workspace ? `Join ${workspace}` : "Continue"}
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
        <Button variant="primary" busy={signOut.isPending} onClick={() => signOut.mutate()} className="w-full">
          Sign out and continue as {email}
        </Button>
      ) : (
        <Button variant="primary" onClick={() => go(next)} className="w-full">
          Sign in as {email}
        </Button>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ unknown address

/** An address that matches nothing, outside a workspace: say so, and offer the way in. */
export function PageNotFound() {
  return (
    <PublicFrame title="Page not found" subtitle="That address does not lead anywhere. The link may be old or mistyped.">
      <a href="/sign-in" className="inline-flex min-h-10 w-full items-center justify-center rounded-control bg-primary px-4 text-body font-semibold text-primary-ink hover:bg-primary-hover">
        Go to sign in
      </a>
      <Button variant="secondary" onClick={() => window.history.back()} className="w-full">
        Back
      </Button>
    </PublicFrame>
  );
}
