/** Customer Search: three templates that only fill the form, and the form itself. */
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Ban, MapPin, Sparkles, UserRound, Zap, type LucideIcon } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { ApiProblem, client, ok } from "../../api/client";
import { lines } from "../../lib/format";
import { useMode } from "../../mode/ModeContext";
import { useSaveSearch } from "../../pages/onboarding/api";
import { Button, Card, PageHeader } from "../../ui/core";
import { Field, Input, Textarea } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { useToast } from "../../ui/overlay";
import { useCurrent } from "../session";
import { existingOf, Paused } from "./shared";
import { STARTERS, type Starter } from "./starters";
import type { GateData } from "./useGate";

type Errors = { name?: string; titles?: string; icp?: string };

export function SellerGate({ data }: { data: GateData }) {
  const { workspace } = useCurrent();
  const { words } = useMode();
  const toast = useToast();
  const existing = existingOf(data);
  const paused = existing && existing.status !== "active";
  // A campaign that already says something is shown, so a save never wipes it unseen.
  const written = Boolean(existing && (existing.target_titles.length || existing.icp_description?.trim()));
  const [name, setName] = useState(written ? existing!.name : `${workspace.name} outreach`);
  const [titles, setTitles] = useState(existing?.target_titles.join("\n") ?? "");
  const [icp, setIcp] = useState(existing?.icp_description ?? "");
  const [errors, setErrors] = useState<Errors>({});
  const form = useRef<HTMLFormElement>(null);
  // Discovery needs an ideal customer on an active campaign: only without one is "nothing is searched" true.
  const untouched = !existing || (!paused && !existing.icp_description?.trim() && !existing.icp_brief);

  const use = (s: Starter) => {
    setName(s.title);
    setTitles(s.titles.join("\n"));
    setIcp(s.icp);
    setErrors({});
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    form.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
    form.current?.querySelector("input")?.focus({ preventScroll: true });
  };
  const suggest = useMutation({
    mutationFn: () => ok(client.POST("/api/setup/campaign-draft")),
    // Only empty fields, judged when the answer arrives: what was typed meanwhile stays.
    onSuccess: (found) => {
      if (!found.drafted) return;
      setTitles((old) => (old.trim() ? old : found.target_titles.join("\n")));
      setIcp((old) => (old.trim() ? old : found.icp_description));
      setErrors({});
    },
  });
  const save = useSaveSearch();
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (save.isPending) return;
    const found: Errors = {
      name: name.trim() ? undefined : "Give the campaign a name.",
      titles: lines(titles).length ? undefined : "Add at least one job title.",
      icp: icp.trim().length > 20 ? undefined : "Say a little more: at least a full sentence.",
    };
    setErrors(found);
    if (found.name || found.titles || found.icp) {
      window.setTimeout(() => form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
      return;
    }
    const patch = { name: name.trim(), target_titles: lines(titles), icp_description: icp.trim() };
    save.mutate(
      { campaign: existing, patch, name: patch.name },
      { onSuccess: (saved) => toast({ message: saved.status === "active" ? "Campaign saved" : `Saved. ${saved.name} is still paused.` }) },
    );
  };

  return (
    <div>
      <PageHeader
        title="Create your campaign"
        subtitle={untouched ? "Say who you want to reach. Nothing is searched or written until you save it." : "Say who you want to reach: job titles and an ideal customer."}
      />
      {paused && <Paused name={existing.name} />}

      <section aria-labelledby="gate-templates">
        <h2 id="gate-templates" className="mb-3 text-label font-semibold tracking-wide text-ink-2 uppercase">
          Start from a template
        </h2>
        <div className="grid gap-4 md:grid-cols-3">
          {STARTERS.map((s) => (
            <Card as="article" key={s.key} className="flex flex-col p-5 transition-colors duration-150 hover:border-line-strong hover:bg-surface-2">
              <h3 className="text-heading font-semibold text-ink">{s.title}</h3>
              <ul className="mt-3 mb-4 space-y-2">
                <Line icon={UserRound} label="Who">{s.who}</Line>
                <Line icon={MapPin} label="Where">{s.where}</Line>
                <Line icon={Zap} label="Signal">{s.signal}</Line>
                <Line icon={Ban} label="Rule out">{s.ruleOut}</Line>
              </ul>
              <div className="mt-auto border-t border-line pt-3">
                <button type="button" onClick={() => use(s)} aria-label={`Use this: ${s.title}`} className="min-h-8 rounded-md text-body font-semibold text-primary-on-soft hover:underline pointer-coarse:min-h-11">
                  Use this
                </button>
              </div>
            </Card>
          ))}
        </div>
        <p className="mt-3 text-small text-ink-2">A template only fills the form. You can change everything.</p>
      </section>

      <Card className="mt-8 p-5 sm:p-7">
        <form ref={form} onSubmit={submit} noValidate className="scroll-mt-24 space-y-5" aria-labelledby="gate-own">
          <h2 id="gate-own" className="text-heading font-semibold text-ink">
            Or write your own
          </h2>
          <Field label="Campaign name" error={errors.name}>
            {(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} />}
          </Field>
          <Field label="Job titles to reach (one per line)" error={errors.titles}>
            {(p) => <Textarea {...p} rows={4} value={titles} onChange={(e) => setTitles(e.target.value)} placeholder={"Head of Operations\nCOO"} />}
          </Field>
          <Field label="Ideal customer" error={errors.icp}>
            {(p) => <Textarea {...p} rows={4} value={icp} onChange={(e) => setIcp(e.target.value)} placeholder="What they do, where, how big, and who you do not want." />}
          </Field>
          <div className="flex flex-wrap items-center gap-3">
            <Button busy={suggest.isPending} onClick={() => suggest.mutate()}>
              {!suggest.isPending && <Sparkles className="size-4" aria-hidden />}
              Suggest from my profile
            </Button>
            <span className="text-small text-ink-2">Fills only the empty fields.</span>
          </div>
          {suggest.data && !suggest.data.drafted && (
            <Notice
              title="No suggestion"
              action={
                suggest.data.reason === "profile_empty" ? (
                  <Link to="/settings" search={{ tab: "profile" } as never} className="text-small font-semibold text-primary-on-soft hover:underline">
                    Open your profile
                  </Link>
                ) : undefined
              }
            >
              {suggest.data.reason === "profile_empty" ? "Confirm your company profile first: the suggestion is written from it." : "None could be written just now. Fill it in yourself."}
            </Notice>
          )}
          {suggest.isError && <Notice tone="error" title="No suggestion">{said(suggest.error)}</Notice>}
          {save.isError && <Notice tone="error" title="Not saved">{said(save.error)}</Notice>}
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-t border-line pt-5">
            <Button type="submit" variant="primary" busy={save.isPending}>
              Save campaign
            </Button>
            <span className="text-small text-ink-2">You can edit it later in {words.criteria}.</span>
          </div>
        </form>
      </Card>
    </div>
  );
}

const said = (error: unknown) => (error instanceof ApiProblem ? error.message : "Something went wrong. What you typed is still here; try again.");

function Line({ icon: Icon, label, children }: { icon: LucideIcon; label: string; children: string }) {
  return (
    <li className="flex items-start gap-2.5 text-small text-ink-2">
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span>
        <b className="font-semibold text-ink">{label}:</b> {children}
      </span>
    </li>
  );
}
