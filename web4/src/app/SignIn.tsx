import { useMutation } from "@tanstack/react-query";
import { AlertCircle, Briefcase, Building2, Eye, EyeOff } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ApiProblem, client, ok } from "../api/client";
import { DICTIONARY, type Mode } from "../mode/dictionary";
import { Button } from "../ui/core";
import { inputClass } from "../ui/form";
import { readAttribution } from "./attribution";
import { go } from "./session";
import { safeNext, saveLinkTarget } from "./signInLink";
import { Wordmark } from "../pages/public/shared";

/** "/w/acme-co" becomes "acme-co"; anything else says nothing. */
const workspaceOf = (next: string) => decodeURIComponent(next.match(/^\/w\/([^/?#]+)/)?.[1] ?? "");

const Brand = () => (
  <a href="/" className="mb-4 inline-flex min-h-11 items-center" aria-label="Outbound, home">
    <Wordmark />
  </a>
);

const RESEND_SECONDS = 30;
const OTHER: Record<Mode, Mode> = { job: "customer", customer: "job" };
const HEADING: Record<Mode, string> = { job: "You're setting up a job search", customer: "You're setting up customer search" };

/**
 * Email and password, with an emailed sign-in link as the second way. The design also shows
 * "Continue with Google / Microsoft"; the API has neither, so they are not drawn. What the landing page chose (`?intent=job|customer`) and the
 * address an invitation names (`?email=`) are read, so a person is never asked twice. What was typed
 * stays on a refusal, the field at fault gets focus, and the fix is said in plain words.
 */
export function SignIn() {
  const params = new URLSearchParams(window.location.search);
  const next = params.get("next") ?? "/";
  const intent = params.get("intent");
  const mode: Mode | null = intent === "job" || intent === "customer" ? intent : null;
  const [email, setEmail] = useState(params.get("email") ?? "");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [capsOn, setCapsOn] = useState(false);
  const target = workspaceOf(next);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (mode) document.documentElement.dataset.mode = mode;
    return () => {
      delete document.documentElement.dataset.mode;
    };
  }, [mode]);
  const login = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/login", { body: { email: email.trim(), password, attribution: readAttribution() } })),
    onSuccess: () => go(safeNext(next)),
    onError: (error) => (error instanceof ApiProblem && error.status === 429 ? undefined : passwordRef.current?.focus()),
  });
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [wait, setWait] = useState(0);
  const link = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/sign-in-link", { body: { email: email.trim() } })),
    onSuccess: () => {
      saveLinkTarget({ email: email.trim().toLowerCase(), next: safeNext(next), mode });
      setWait(RESEND_SECONDS);
    },
  });
  useEffect(() => {
    if (wait <= 0) return;
    const timer = window.setTimeout(() => setWait(wait - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [wait]);
  const [needEmail, setNeedEmail] = useState(false);
  const askForLink = () => {
    if (!email.includes("@")) {
      setNeedEmail(true);
      return emailRef.current?.focus();
    }
    login.reset();
    link.mutate(undefined, { onSuccess: () => setSentTo(email.trim()) });
  };
  const linkProblem = link.error ? (link.error instanceof ApiProblem && link.error.status === 422 ? "Check the email address, then try again." : "We couldn't ask for a link just now. Try again.") : null;
  const missingAt = (email !== "" && !email.includes("@")) || (needEmail && !email.includes("@"));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!email.includes("@")) return emailRef.current?.focus();
    login.mutate();
  };
  const refused = login.error instanceof ApiProblem ? login.error : null;
  const Icon = mode === "job" ? Briefcase : Building2;
  const badge = mode && (
    <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-accent-mode-soft px-2.5 text-label font-semibold text-ink">
      <Icon className="size-3.5 text-accent-mode" aria-hidden />
      {DICTIONARY[mode].name}
    </span>
  );
  // The server answers the same whether or not anything was sent, so this never says it was.
  if (sentTo)
    return (
      <main className="flex min-h-screen flex-col items-center bg-bg-tint px-4 py-6">
        <Brand />
        <div className="card w-full max-w-[440px] space-y-4 p-6" role="status">
          {badge}
          <h1 className="text-page font-semibold text-ink">Check your email</h1>
          <p className="text-body text-ink-2">
            If <strong className="font-semibold break-all text-ink">{sentTo}</strong> can sign in by email, a link is on its way. It works once, for 15 minutes.
          </p>
          <p className="text-small text-muted">Nothing after a few minutes? Check spam, or use your password. After several tries, wait 15 minutes.</p>
          {linkProblem && <p className="text-small text-error">{linkProblem}</p>}
          <Button variant="secondary" className="w-full" busy={link.isPending} disabled={wait > 0} disabledReason="Wait a moment before asking again." onClick={() => link.mutate()}>
            {wait > 0 ? `Send again (in ${wait}s)` : "Send again"}
          </Button>
          <Button
            variant="tertiary"
            className="w-full"
            onClick={() => {
              setSentTo(null);
              link.reset();
            }}
          >
            Back to sign in
          </Button>
        </div>
      </main>
    );
  return (
    <main className="flex min-h-screen flex-col items-center bg-bg-tint px-4 py-6">
      <Brand />
      <form onSubmit={submit} method="post" noValidate className="card w-full max-w-[440px] space-y-4 p-6">
        {badge}
        <h1 className="text-page font-semibold text-ink">{mode ? HEADING[mode] : "Sign in"}</h1>
        {target && <p className="text-small text-muted">Sign in to open workspace <strong className="font-semibold text-ink">{target}</strong>.</p>}
        <label className="block">
          <span className="mb-1 block text-small font-semibold text-ink-2">Work or personal email</span>
          <input
            ref={emailRef}
            type="email"
            autoFocus={!params.get("email")}
            autoComplete="username"
            name="email"
            placeholder="name@company.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            aria-invalid={missingAt}
            aria-describedby={missingAt ? "email-fix" : undefined}
            className={inputClass}
          />
          {missingAt && (
            <span id="email-fix" className="mt-1 flex items-center gap-1 text-small text-error">
              <AlertCircle className="size-4" aria-hidden />
              That address is missing an &lsquo;@&rsquo;. Check it and try again.
            </span>
          )}
        </label>
        {/* The label names the field only; the reset link sits beside it, so the field's name is "Password". */}
        <div className="block">
          <span className="mb-1 flex items-baseline justify-between gap-2 text-small font-semibold text-ink-2">
            <label htmlFor="sign-in-password">Password</label>
            <a href={`/forgot-password${email.includes("@") ? `?email=${encodeURIComponent(email.trim())}` : ""}`} className="font-normal text-muted underline underline-offset-2 hover:text-ink">
              Forgot password?
            </a>
          </span>
          <span className="relative block">
            <input
              id="sign-in-password"
              ref={passwordRef}
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              name="password"
              onKeyUp={(e) => setCapsOn(e.getModifierState("CapsLock"))}
              onBlur={() => setCapsOn(false)}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={refused !== null}
              className={`${inputClass} pr-11`}
            />
            <button
              type="button"
              onClick={() => setShowPassword(!showPassword)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-lg text-muted hover:text-ink"
            >
              {showPassword ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
            </button>
          </span>
          {capsOn && <span className="mt-1 block text-small text-muted">Caps Lock is on.</span>}
        </div>
        {refused && (
          <p role="alert" className="flex items-start gap-1.5 text-small text-error">
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {refused.status === 429 ? "Too many tries. Wait a minute, then try again." : "That email and password do not match. Check both and try again."}
          </p>
        )}
        <Button type="submit" variant="primary" busy={login.isPending} className="w-full" disabled={!email || !password} disabledReason="Enter your email and password.">
          Sign in
        </Button>
        <div className="flex items-center gap-3 text-small text-muted" aria-hidden>
          <span className="h-px flex-1 bg-line" />
          or
          <span className="h-px flex-1 bg-line" />
        </div>
        <Button variant="secondary" className="w-full" busy={link.isPending} onClick={askForLink}>
          Email a sign-in link instead
        </Button>
        {linkProblem && (
          <p role="alert" className="flex items-start gap-1.5 text-small text-error">
            <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {linkProblem}
          </p>
        )}
        {mode && (
          <p className="border-t border-line pt-3 text-small text-ink-2">
            {mode === "job" ? "Not looking for a job? " : "Looking for your next role? "}
            <a href={`/welcome/${OTHER[mode]}`} className="font-semibold text-ink underline underline-offset-2">
              Switch to {DICTIONARY[OTHER[mode]].name}
            </a>
          </p>
        )}
        <p className="text-small text-muted">
          New here? Accounts are by invitation.{" "}
          <a href={mode ? `/request-invite?kind=${mode}` : "/request-invite"} className="font-semibold text-ink underline underline-offset-2">
            Ask for one
          </a>
        </p>
      </form>
    </main>
  );
}
