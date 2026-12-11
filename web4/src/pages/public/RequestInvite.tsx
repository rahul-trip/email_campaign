/**
 * /request-invite: a stranger asks for a place in the invite-only alpha (POST /api/invite-requests).
 * The server answers 202 whatever happened, so the thank-you never says whether the address was
 * known, and it never repeats the address. What the person types is kept as a draft in this tab
 * (sessionStorage) until the request goes through. `?kind=job` or `?kind=customer` (the landing
 * pages pass one) picks the choice; a choice the person made themselves wins over it.
 */
import { useMutation } from "@tanstack/react-query";
import { AlertTriangle, Briefcase, Building2, Check } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode, type RefObject } from "react";
import { ApiProblem, client, ok } from "../../api/client";
import { cx } from "../../lib/cx";
import { Button, buttonClass } from "../../ui/core";
import { Field, inputClass } from "../../ui/form";
import { TextInput, Wordmark, problemMessage, usePageTitle } from "./shared";

type Kind = "seller" | "job_seeker";
type FieldName = "email" | "name" | "kind" | "website" | "note";
type Draft = { email: string; name: string; website: string; note: string; kind?: Kind };

const DRAFT_KEY = "outbound.web4.inviteRequest.draft";
const NOTE_MAX = 500;
const FIELDS: readonly FieldName[] = ["email", "name", "kind", "website", "note"];

const CHOICES: { kind: Kind; icon: typeof Building2; title: string; text: string; placeholder: string }[] = [
  {
    kind: "seller",
    icon: Building2,
    title: "Finding customers",
    text: "Research B2B accounts and email the person who decides.",
    placeholder: "Who you want to reach, or what you're hoping to get done.",
  },
  {
    kind: "job_seeker",
    icon: Briefcase,
    title: "A job search",
    text: "Find companies that fit and write to the people who hire.",
    placeholder: "The roles you're after, or the kind of team you want to join.",
  },
];

/** The choice the link asked for: the job landing passes `job`, the customer landing `customer`. */
const kindFromLink = (search: string): Kind | undefined => {
  const asked = new URLSearchParams(search).get("kind");
  return asked === "job" ? "job_seeker" : asked === "customer" ? "seller" : undefined;
};

function readDraft(): Partial<Draft> {
  try {
    const saved = JSON.parse(sessionStorage.getItem(DRAFT_KEY) ?? "null") as Partial<Draft> | null;
    return saved && typeof saved === "object" ? saved : {};
  } catch {
    return {}; // storage refused or the saved text is broken: start blank
  }
}

function writeDraft(draft: Draft) {
  try {
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
  } catch {
    // Storage can be full or refused (private windows); the form still works without a draft.
  }
}

function clearDraft() {
  try {
    sessionStorage.removeItem(DRAFT_KEY);
  } catch {
    // nothing to clear
  }
}

const link = "inline-flex min-h-11 items-center rounded-lg px-2 text-small font-semibold text-ink-2 hover:text-ink hover:underline";
const inline = "font-semibold text-primary underline underline-offset-2 hover:text-primary-hover";

export function RequestInvite() {
  usePageTitle("Request an invite");
  const [saved] = useState(readDraft);
  const [email, setEmail] = useState(saved.email ?? "");
  const [name, setName] = useState(saved.name ?? "");
  const [website, setWebsite] = useState(saved.website ?? "");
  const [note, setNote] = useState((saved.note ?? "").slice(0, NOTE_MAX));
  // A choice the person made is kept in the draft; otherwise the link decides, then customers.
  const [picked, setPicked] = useState<Kind | undefined>(saved.kind === "seller" || saved.kind === "job_seeker" ? saved.kind : undefined);
  const kind: Kind = picked ?? kindFromLink(window.location.search) ?? "seller";
  const [trap, setTrap] = useState("");
  const [errors, setErrors] = useState<Partial<Record<FieldName, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  // Set the moment the request goes through, so a late blur or timer never writes the draft back.
  const sent = useRef(false);

  const refs = {
    email: useRef<HTMLInputElement>(null),
    name: useRef<HTMLInputElement>(null),
    kind: useRef<HTMLInputElement>(null),
    website: useRef<HTMLInputElement>(null),
    note: useRef<HTMLTextAreaElement>(null),
  };
  const focus = (field: FieldName) => refs[field].current?.focus();

  const draft = (): Draft => ({ email, name, website, note, ...(picked ? { kind: picked } : {}) });
  const save = () => {
    if (!sent.current) writeDraft(draft());
  };
  // Saved a moment after typing stops, and on leaving any field (the form's onBlur).
  useEffect(() => {
    if (done) return;
    const timer = window.setTimeout(() => {
      if (!sent.current) writeDraft({ email, name, website, note, ...(picked ? { kind: picked } : {}) });
    }, 400);
    return () => window.clearTimeout(timer);
  }, [email, name, website, note, picked, done]);

  const ask = useMutation({
    mutationFn: () =>
      ok(
        client.POST("/api/invite-requests", {
          body: {
            email: email.trim(),
            name: name.trim(),
            kind,
            website: kind === "seller" && website.trim() ? website.trim() : null,
            note: note.trim() || null,
            company_hp: trap || null,
          },
        }),
      ),
    onSuccess: () => {
      sent.current = true;
      clearDraft();
      setDone(true);
      window.scrollTo({ top: 0 });
    },
    onError: (error) => {
      if (error instanceof ApiProblem && error.status === 422 && FIELDS.includes(error.field as FieldName)) {
        const field = error.field as FieldName;
        setErrors({ [field]: error.message });
        focus(field);
      } else if (error instanceof ApiProblem && error.status === 429) {
        setFormError("Too many tries. Please wait a little and try again.");
      } else if (error instanceof ApiProblem && error.status < 500) {
        setFormError("Something in the form was not accepted. Check each field and try again.");
      } else {
        setFormError(problemMessage(error));
      }
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setFormError(null);
    const found: Partial<Record<FieldName, string>> = {};
    if (!email.trim()) found.email = "Enter your work email.";
    else if (!email.includes("@")) found.email = "Enter a valid email address.";
    if (!name.trim()) found.name = "Enter your name.";
    setErrors(found);
    const first = FIELDS.find((f) => found[f]);
    if (first) return focus(first);
    ask.mutate();
  };

  const edit = (field: FieldName, set: (value: string) => void) => (value: string) => {
    set(value);
    if (errors[field]) setErrors((e) => ({ ...e, [field]: undefined }));
  };

  const mode = kind === "job_seeker" ? "job" : "customer";
  const signIn = `/sign-in?intent=${mode}`;

  return (
    <div className="flex min-h-screen flex-col bg-bg-tint text-ink">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-10 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">
        Skip to the page
      </a>
      <header className="border-b border-line bg-bg">
        <div className="mx-auto flex max-w-6xl items-center gap-4 px-4 py-3 lg:px-6">
          <a href={`/welcome/${mode}`} className="inline-flex min-h-11 items-center rounded-lg" aria-label="Outbound, home">
            <Wordmark size={28} />
          </a>
          <nav aria-label="Page" className="ml-auto flex items-center gap-1">
            <a href={`/welcome/${mode}#how`} className={cx(link, "hidden md:inline-flex")}>
              How it works
            </a>
            <a href={`/welcome/${mode}#safety`} className={cx(link, "hidden md:inline-flex")}>
              Safety
            </a>
            <a href={signIn} className={link}>
              Sign in
            </a>
          </nav>
        </div>
      </header>

      <main id="main" className="flex-1">
        {done ? (
          <ThankYou mode={mode} signIn={signIn} />
        ) : (
          <div className="mx-auto grid max-w-6xl gap-8 px-4 py-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:grid-rows-[auto_1fr] lg:gap-x-16 lg:px-6 lg:py-20">
            <div className="animate-rise motion-reduce:animate-none">
              <p className="text-label font-semibold tracking-wide text-primary-on-soft uppercase">Invite-only alpha</p>
              <h1 className="mt-2 text-page font-semibold text-ink">Request an invite</h1>
              <p className="mt-4 text-lead text-ink-2">Outbound is open to a small group while we make it right. Tell us a little about you and we'll email you if a place opens.</p>
            </div>

            <form
              onSubmit={submit}
              onBlur={save}
              noValidate
              aria-label="Request an invite"
              className="card animate-rise space-y-5 p-5 motion-reduce:animate-none sm:p-8 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start"
            >
              <Field label="Work email" error={errors.email}>
                {(props) => (
                  <TextInput
                    {...props}
                    ref={refs.email}
                    type="email"
                    autoComplete="email"
                    inputMode="email"
                    maxLength={320}
                    placeholder="name@company.example"
                    value={email}
                    onChange={(e) => edit("email", setEmail)(e.target.value)}
                  />
                )}
              </Field>
              <Field label="Your name" error={errors.name}>
                {(props) => <TextInput {...props} ref={refs.name} autoComplete="name" maxLength={120} placeholder="Your name" value={name} onChange={(e) => edit("name", setName)(e.target.value)} />}
              </Field>

              <Choice
                kind={kind}
                onPick={(k) => {
                  setPicked(k);
                  if (errors.kind || errors.website) setErrors((e) => ({ ...e, kind: undefined, website: undefined }));
                }}
                error={errors.kind}
                firstRef={refs.kind}
              />

              {kind === "seller" && (
                <Field label="Company website (optional)" hint="So we can see what you sell." error={errors.website}>
                  {(props) => (
                    <TextInput
                      {...props}
                      ref={refs.website}
                      type="text"
                      inputMode="url"
                      autoComplete="url"
                      maxLength={300}
                      placeholder="acme-robotics.example"
                      value={website}
                      onChange={(e) => edit("website", setWebsite)(e.target.value)}
                    />
                  )}
                </Field>
              )}

              <NoteField
                value={note}
                onChange={edit("note", setNote)}
                placeholder={CHOICES.find((c) => c.kind === kind)!.placeholder}
                error={errors.note}
                inputRef={refs.note}
              />

              {/* Only a bot fills this in: people never see or reach it. */}
              <div aria-hidden className="sr-only">
                <label>
                  Company
                  <input type="text" name="company_hp" tabIndex={-1} autoComplete="off" value={trap} onChange={(e) => setTrap(e.target.value)} />
                </label>
              </div>

              <div className="space-y-3">
                {formError && (
                  <p role="alert" className="flex items-start gap-1.5 rounded-control bg-attention-soft px-3 py-2 text-small text-ink">
                    <AlertTriangle className="mt-0.5 size-4 shrink-0 text-attention" aria-hidden />
                    {formError}
                  </p>
                )}
                <Button type="submit" variant="primary" busy={ask.isPending} className="min-h-12 w-full">
                  Request an invite
                </Button>
                <p className="mx-auto text-center text-small text-ink-2">We read every request. It can take a few days.</p>
              </div>
            </form>

            <ul className="space-y-3 text-body text-ink-2 lg:col-start-1 lg:row-start-2">
              <Reassurance>No email is sent until a person on our team approves your request.</Reassurance>
              <Reassurance>We never share your details.</Reassurance>
              <Reassurance>
                Already invited?{" "}
                <a href={signIn} className={inline}>
                  Sign in
                </a>{" "}
                with the link in your email.
              </Reassurance>
            </ul>
          </div>
        )}
      </main>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-4 lg:px-6">
          <span className="text-small text-muted">© 2026 Outbound</span>
          <nav aria-label="Footer" className="flex flex-wrap items-center gap-1">
            <a href={`/welcome/${mode}#how`} className={link}>
              How it works
            </a>
            <a href={signIn} className={link}>
              Sign in
            </a>
          </nav>
        </div>
      </footer>
    </div>
  );
}

const Reassurance = ({ children }: { children: ReactNode }) => (
  <li className="flex items-start gap-3">
    <Check className="mt-1 size-4 shrink-0 text-ink-2" aria-hidden />
    <span>{children}</span>
  </li>
);

/** The two uses as cards: a real radio group, so arrow keys move between them. */
function Choice({ kind, onPick, error, firstRef }: { kind: Kind; onPick: (kind: Kind) => void; error?: string; firstRef: RefObject<HTMLInputElement | null> }) {
  const id = useId();
  return (
    <fieldset aria-describedby={error ? `${id}-error` : undefined}>
      <legend className="mb-1 block text-small font-semibold text-ink-2">What will you use Outbound for?</legend>
      <div className="grid gap-3 sm:grid-cols-2">
        {CHOICES.map((c) => {
          const chosen = kind === c.kind;
          const Icon = c.icon;
          return (
            <label
              key={c.kind}
              className={cx(
                "relative flex min-h-11 cursor-pointer flex-col gap-3 rounded-control border p-4 transition-colors duration-150 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary",
                chosen ? "border-primary bg-primary-soft" : "border-line-strong bg-surface hover:bg-surface-2",
              )}
            >
              <input
                ref={chosen ? firstRef : undefined}
                type="radio"
                name="kind"
                value={c.kind}
                checked={chosen}
                onChange={() => onPick(c.kind)}
                aria-invalid={error ? true : undefined}
                aria-describedby={`${id}-${c.kind}`}
                className="sr-only"
              />
              <span className="flex items-start justify-between gap-3">
                <Icon className={cx("size-5 shrink-0", chosen ? "text-primary" : "text-muted")} aria-hidden />
                <span aria-hidden className={cx("flex size-5 shrink-0 items-center justify-center rounded-full border-2", chosen ? "border-primary" : "border-faint")}>
                  {chosen && <span className="size-2 rounded-full bg-primary" />}
                </span>
              </span>
              <span className="block text-heading font-semibold text-ink">{c.title}</span>
              <span id={`${id}-${c.kind}`} className="-mt-2 block text-small text-muted">
                {c.text}
              </span>
            </label>
          );
        })}
      </div>
      {error && (
        <p id={`${id}-error`} role="alert" className="mt-1 flex items-start gap-1 text-small text-error">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {error}
        </p>
      )}
    </fieldset>
  );
}

/** The optional note with its running count; the count is part of the field's description. */
function NoteField({ value, onChange, placeholder, error, inputRef }: { value: string; onChange: (value: string) => void; placeholder: string; error?: string; inputRef: RefObject<HTMLTextAreaElement | null> }) {
  const id = useId();
  const described = [error ? `${id}-error` : null, `${id}-count`].filter(Boolean).join(" ");
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-small font-semibold text-ink-2">
        Anything we should know? (optional)
      </label>
      <textarea id={id} className={cx(inputClass, "min-h-24 py-2 leading-relaxed")} ref={inputRef} rows={4} maxLength={NOTE_MAX} placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} aria-invalid={error ? true : undefined} aria-describedby={described} />
      <div className="mt-1 flex items-start justify-between gap-3">
        {error ? (
          <p id={`${id}-error`} role="alert" className="flex items-start gap-1 text-small text-error">
            <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
            {error}
          </p>
        ) : (
          <span />
        )}
        <span id={`${id}-count`} className="tnum shrink-0 text-small text-muted">
          <span aria-hidden>
            {value.length} / {NOTE_MAX}
          </span>
          <span className="sr-only">
            {value.length} of {NOTE_MAX} characters
          </span>
        </span>
      </div>
    </div>
  );
}

/** After the request: what happens next, and never the address that was typed. */
function ThankYou({ mode, signIn }: { mode: "job" | "customer"; signIn: string }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  return (
    <div className="mx-auto max-w-2xl px-4 py-10 lg:py-20">
      <section className="card animate-rise p-6 motion-reduce:animate-none sm:p-10" aria-labelledby="thanks-title">
        <span className="grid size-11 place-items-center rounded-full bg-good-soft" aria-hidden>
          <Check className="size-5 text-good" />
        </span>
        <h1 id="thanks-title" ref={heading} tabIndex={-1} className="mt-6 text-page font-semibold text-ink">
          Thanks, we'll email you if a place opens.
        </h1>
        <p className="mt-4 text-body-lg text-ink-2">
          Your request is with our team. We read every one, and it can take a few days. If we can make room, the invitation comes from Outbound to the address you gave.
        </p>
        <div className="mt-6 border-t border-line pt-6">
          <h2 className="text-small font-semibold text-ink-2">What happens next</h2>
          <ol className="mt-3 list-decimal space-y-2 pl-5 text-body text-ink">
            <li>A person on our team reads your request.</li>
            <li>If there's a place, you get an invitation email with a link.</li>
            <li>Open the link to set a password and set up your workspace.</li>
          </ol>
          <p className="mt-5 text-small text-muted">Nothing is sent to you until then. If you don't hear from us, there's no need to ask again.</p>
        </div>
        <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
          <a href={`/welcome/${mode}`} className={buttonClass("primary", "md", "min-h-12")}>
            Back to the home page
          </a>
          <a href={signIn} className={cx(inline, "inline-flex min-h-11 items-center no-underline hover:underline")}>
            Already have an invitation? Sign in
          </a>
        </div>
      </section>
    </div>
  );
}
