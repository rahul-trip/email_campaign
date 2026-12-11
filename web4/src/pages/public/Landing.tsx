/**
 * The two landing pages share this one template, fed by `LANDING[mode]`. The page has no workspace,
 * so it names the mode itself: the accent colour comes from `<html data-mode>`, set while the page
 * is shown. Sections, top to bottom: header, hero with a live product preview, chat apps (asking
 * Outbound from Claude or ChatGPT, ChatAppsSection.tsx), the guardrails (risk first), a three-step
 * pipeline, a closing call to action, the footer.
 */
import { ArrowDown, ArrowRight, Briefcase, Building2 } from "lucide-react";
import { useEffect } from "react";
import { DICTIONARY, type Mode } from "../../mode/dictionary";
import { buttonClass } from "../../ui/core";
import { ASK_FOR_INVITATION, Wordmark, usePageTitle } from "./shared";
import { ChatAppsSection } from "./ChatAppsSection";
import { LANDING } from "./landingContent";

const link = "inline-flex min-h-8 items-center rounded-lg px-2 text-small font-semibold text-ink-2 hover:text-ink hover:underline pointer-coarse:min-h-11";
const quiet = "text-small text-ink-2 underline decoration-line-strong underline-offset-4 hover:text-ink hover:decoration-ink";

export function Landing({ mode }: { mode: Mode }) {
  const c = LANDING[mode];
  const name = DICTIONARY[mode].name;
  const Icon = mode === "job" ? Briefcase : Building2;
  usePageTitle(name);
  useEffect(() => {
    document.documentElement.dataset.mode = mode;
    return () => {
      delete document.documentElement.dataset.mode;
    };
  }, [mode]);
  const signIn = `/sign-in?intent=${mode}`;
  return (
    <div className="min-h-screen bg-bg text-ink">
      <a href="#hero" className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-10 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">
        Skip to the page
      </a>
      <header className="bg-bg">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 lg:px-6">
          <a href={`/welcome/${mode}`} className="inline-flex min-h-8 items-center rounded-lg" aria-label="Outbound, home">
            <Wordmark size={28} />
          </a>
          <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-accent-mode-soft px-2.5 text-label font-semibold whitespace-nowrap text-ink">
            <Icon className="size-3.5 text-accent-mode" aria-hidden />
            {name}
          </span>
          <nav aria-label="Page" className="hidden items-center gap-1 md:flex">
            <a href="#how" className={link}>How it works</a>
            <a href="#chat-apps" className={link}>Chat apps</a>
            <a href="#safety" className={link}>Safety</a>
            <a href={signIn} className={link}>Sign in</a>
          </nav>
          <div className="ml-auto flex items-center gap-4">
            <a href={c.switchTo} className={`${quiet} hidden xl:inline`}>{c.switchText}</a>
            <a href={signIn} className={buttonClass("primary")}>{c.cta}</a>
          </div>
        </div>
      </header>

      <main id="hero">
        <section className="bg-bg">
          <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:px-6 lg:py-20">
            <div className="animate-rise motion-reduce:animate-none">
              <h1 className="text-page font-semibold text-ink md:text-display">{c.headline}</h1>
              <p className="mt-4 text-lead text-ink-2">{c.lead}</p>
              <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-3">
                <a href={signIn} className={buttonClass("primary")}>{c.cta}</a>
                <a href="#preview" className={buttonClass("tertiary")}>{c.sampleLink} {mode === "job" ? <ArrowRight className="size-4" aria-hidden /> : <ArrowDown className="size-4" aria-hidden />}</a>
              </div>
              <p className="mt-4 text-small text-muted">
                Accounts are by invitation during the alpha.{" "}
                <a href={ASK_FOR_INVITATION} className="font-semibold text-primary underline-offset-2 hover:underline">Ask for an invitation</a>.
              </p>
              <p className="mt-3 xl:hidden">
                <a href={c.switchTo} className={quiet}>{c.switchText}</a>
              </p>
            </div>
            <figure id="preview" className="card scroll-mt-6 animate-rise p-5 shadow-2 motion-reduce:animate-none" aria-label="Product preview">
              {c.preview}
              <figcaption className="mt-4 border-t border-line pt-3 text-small text-muted">{c.sample}</figcaption>
            </figure>
          </div>
        </section>

        <ChatAppsSection mode={mode} />

        <section id="safety" className="scroll-mt-4 border-y border-line bg-bg-tint">
          <div className="mx-auto max-w-6xl px-4 py-12 lg:px-6">
            {c.guardrailsTitle ? (
              <>
                <h2 className="text-title font-semibold text-ink">{c.guardrailsTitle}</h2>
                <p className="mt-1 text-body text-muted">{c.guardrailsLead}</p>
              </>
            ) : (
              <h2 className="sr-only">{c.guardrailsLead}</h2>
            )}
            <ul className={`${c.guardrailsTitle ? "mt-6 " : ""}grid gap-4 sm:grid-cols-2 lg:grid-cols-4`}>
              {c.guardrails.map(({ icon: Icon, title, text }) => (
                <li key={title} className="card p-5">
                  <span className="grid size-10 place-items-center rounded-xl bg-surface-2" aria-hidden>
                    <Icon className="size-5 text-ink-2" />
                  </span>
                  <h3 className="mt-3 text-heading font-semibold text-ink">{title}</h3>
                  <p className="mt-1 text-body text-muted">{text}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="how" className="scroll-mt-4 bg-bg">
          <div className="mx-auto max-w-6xl px-4 py-12 lg:px-6">
            <h2 className="text-title font-semibold text-ink">How Outbound works</h2>
            <p className="mt-1 text-body text-muted">{c.stepsLead}</p>
            <ol className="mt-6 grid gap-4 md:grid-cols-3">
              {c.steps.map(({ icon: Icon, title, text }, i) => (
                <li key={title} className="card p-5">
                  <div className="flex items-center justify-between">
                    <span className="tnum grid size-8 place-items-center rounded-full bg-primary text-small font-semibold text-primary-ink" aria-hidden>{i + 1}</span>
                    <Icon className="size-5 text-muted" aria-hidden />
                  </div>
                  <h3 className="mt-3 text-heading font-semibold text-ink"><span className="sr-only">Step {i + 1}: </span>{title}</h3>
                  <p className="mt-1 text-body text-muted">{text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section className="border-t border-line bg-bg-tint">
          <div className="mx-auto flex max-w-6xl flex-col items-center gap-3 px-4 py-14 text-center lg:px-6">
            <a href={signIn} className={buttonClass("primary")}>{c.cta}</a>
            <p className="text-small text-muted">
              Accounts are by invitation during the alpha.{" "}
              <a href={ASK_FOR_INVITATION} className="font-semibold text-primary underline-offset-2 hover:underline">Ask for an invitation</a>.
            </p>
          </div>
        </section>
      </main>

      <footer className="border-t border-line bg-surface">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-5 lg:px-6">
          <a href={c.switchTo} className={quiet}>{c.switchText}</a>
          <nav aria-label="Footer" className="flex flex-wrap items-center gap-1">
            <a href="/help/chat-apps" className={link}>Use from a chat app</a>
            <a href="/remove-my-data" className={link}>Remove my data</a>
          </nav>
        </div>
      </footer>
    </div>
  );
}
