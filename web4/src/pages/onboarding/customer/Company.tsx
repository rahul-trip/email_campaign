/**
 * Customer step 1, Your company: the website is read (the same call web3 makes), and what was found
 * lands in blocks a person edits in place. What the reading left empty is amber "Needs check".
 */
import { useMutation } from "@tanstack/react-query";
import { ArrowRight, Link2, Sparkles } from "lucide-react";
import { useRef, useState } from "react";
import { ApiProblem, client, ok } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { Block, Button, Card } from "../../../ui/core";
import { ChipEditor, Field, Input } from "../../../ui/form";
import { StatusBadge } from "../../../ui/badges";
import { Notice } from "../../../ui/Notice";
import { str, strs, useProfile, useSaveProfile, type Profile } from "../api";
import { focusFirstInvalid, SaveError, StepFooter, StepTitle } from "../Frame";
import { TrueCheck } from "../Parts";
import { useDraft } from "../store";

const WHY: Record<string, string> = {
  site_unreadable: "We could not read that website. Check the address, or fill the blocks in yourself.",
  bad_website: "We could not read that website. Check the address, or fill the blocks in yourself.",
  no_model: "A draft could not be written just now. Fill the blocks in yourself; it takes a few minutes.",
  no_search: "A draft could not be written just now. Fill the blocks in yourself; it takes a few minutes.",
  model_failed: "A draft could not be written just now. Fill the blocks in yourself; it takes a few minutes.",
  daily_limit: "Your website has been read five times today. Fill the rest in yourself, or try again tomorrow.",
};

type D = {
  website: string;
  mission: string;
  company_name: string;
  industry: string;
  geographic_focus: string;
  narrative: string;
  value_propositions: string[];
  target_verticals: string[];
  case_studies: string[];
  technologies: string[];
  /** Sizes the company serves, saved with the profile; the brief draft and its size range start from it. */
  size_served: string;
  /** What the last reading filled, and the pages it used. */
  read: { keys: string[]; pages: string[] } | null;
};

const initial = (p: Profile): D => ({
  website: str(p.domain),
  mission: str(p.mission),
  company_name: str(p.company_name),
  industry: str(p.industry),
  geographic_focus: str(p.geographic_focus),
  narrative: str(p.narrative),
  value_propositions: strs(p.value_propositions),
  target_verticals: strs(p.target_verticals),
  case_studies: strs(p.case_studies),
  technologies: strs(p.technologies),
  size_served: strs(p.size_served).join(", "),
  read: null,
});

export function Company({ go }: { go: (n: number) => void }) {
  const profile = useProfile();
  if (profile.isPending)
    return (
      <>
        <StepTitle title="Your company" />
        <Block className="h-72" />
      </>
    );
  if (profile.isError) return <Notice tone="error" title="We could not load your profile" action={<Button size="sm" onClick={() => void profile.refetch()}>Try again</Button>}>Nothing was lost.</Notice>;
  return <Form profile={profile.data} go={go} />;
}

function Form({ profile, go }: { profile: Profile; go: (n: number) => void }) {
  const { workspace } = useCurrent();
  const [d, set] = useDraft<D>(`ob.company.${workspace.id}`, initial(profile));
  const save = useSaveProfile();
  const box = useRef<HTMLFormElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [fail, setFail] = useState<string | null>(null);
  const [sure, setSure] = useState(false);
  const read = useMutation({
    mutationFn: () => ok(client.POST("/api/setup/profile-draft", { body: { website: d.website.trim() } })),
    onSuccess: (found) => {
      if (!found.drafted) return;
      setSure(false); // new words arrived: they are checked again
      // Only blank fields change: what the person typed stays.
      const f = found.fields as Record<string, unknown>;
      const patch: Partial<D> = {};
      const keys: string[] = [];
      const text = ["company_name", "industry", "geographic_focus", "narrative", "mission"] as const;
      for (const k of text) if (!d[k].trim() && str(f[k]).trim()) (patch[k] = str(f[k])), keys.push(k);
      const lists = ["value_propositions", "target_verticals", "case_studies"] as const;
      for (const k of lists) if (!d[k].length && strs(f[k]).length) (patch[k] = strs(f[k])), keys.push(k);
      set({ ...patch, read: { keys, pages: found.pages } });
    },
  });
  const from = (k: string) => (d.read?.keys.includes(k) ? "From your website. Check it." : undefined);
  const readFailed = read.data && !read.data.drafted ? WHY[read.data.reason ?? "model_failed"] : null;

  const next = (e: React.FormEvent) => {
    e.preventDefault();
    if (!sure) return;
    if (!d.company_name.trim() && !d.website.trim()) {
      setError("Add your company name, or your website and press Read, so we have something to write from.");
      focusFirstInvalid(box.current);
      return;
    }
    if (!d.company_name.trim()) {
      setError("Add your company name: it signs the emails and the footer.");
      focusFirstInvalid(box.current);
      return;
    }
    setError(null);
    setFail(null);
    save.mutate(
      {
        company_name: d.company_name.trim(),
        domain: d.website.trim() || null,
        industry: d.industry.trim(),
        geographic_focus: d.geographic_focus.trim(),
        narrative: d.narrative.trim(),
        mission: d.mission.trim(),
        value_propositions: d.value_propositions,
        target_verticals: d.target_verticals,
        case_studies: d.case_studies,
        technologies: d.technologies,
        size_served: d.size_served ? d.size_served.split(", ").filter(Boolean) : [],
      },
      { onSuccess: () => go(2), onError: (e) => setFail(e instanceof ApiProblem ? e.message : "We could not save this just now. What you typed is still here; try again.") },
    );
  };

  const empties = [
    { key: "company_name", label: "Company name", value: d.company_name, hint: "Not found on the site" },
    { key: "narrative", label: "What you sell", value: d.narrative, hint: "Not found on the site" },
    { key: "industry", label: "Industry", value: d.industry, hint: "Not found on the site" },
    { key: "geographic_focus", label: "Where you sell (regions)", value: d.geographic_focus, hint: "Region: countries, or global?" },
  ].filter((f) => !f.value.trim());
  const label = "mb-1 block text-small font-semibold text-ink-2";

  return (
    <form ref={box} onSubmit={next} noValidate>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        <div>
          <StepTitle title="Start with your website">We read your site and draft what you sell and who buys it. You correct anything we got wrong.</StepTitle>
          <Card className="p-5">
            <label htmlFor="ob-site" className={label}>Company website</label>
            <div className="flex flex-wrap gap-2">
              <Input id="ob-site" className="min-w-0 flex-1" value={d.website} onChange={(e) => set({ website: e.target.value })} placeholder="example.com" inputMode="url" autoComplete="url" />
              <Button type="button" busy={read.isPending} disabled={!d.website.trim()} onClick={() => read.mutate()}>
                <Sparkles className="size-4" aria-hidden /> Read site
              </Button>
            </div>
            <label htmlFor="ob-line" className={`${label} mt-4`}>One line about what you sell <span className="font-normal text-muted">(optional)</span></label>
            <Input id="ob-line" value={d.mission} onChange={(e) => set({ mission: e.target.value })} placeholder="e.g. Demand planning software" />
            {read.isPending && <p role="status" className="mt-3 text-small text-muted">Reading your website and drafting your profile. This takes about half a minute.</p>}
            {read.error && <SaveError message={read.error instanceof ApiProblem ? read.error.message : "We could not read the website just now. Fill the blocks in yourself."} />}
            {readFailed && <Notice tone="warn" className="mt-3" title="We could not draft from the site">{readFailed}</Notice>}
          </Card>
        </div>

        <Card className="p-5" as="section" aria-label="What we read from your site">
          <div className="mb-4 flex items-baseline justify-between gap-3 border-b border-line pb-3">
            <h2 className="inline-flex items-center gap-2 text-heading font-semibold text-ink"><Sparkles className="size-4 text-accent-mode" aria-hidden /> What we read from your site</h2>
            <span className="text-small text-muted">Click any field to edit</span>
          </div>
          {read.isPending ? (
            <div className="space-y-3" aria-hidden><Block className="h-10" /><Block className="h-10" /><Block className="h-24" /></div>
          ) : (
            <div className="space-y-5">
              <p className="inline-flex items-start gap-2 text-small text-muted">
                <Link2 className="mt-0.5 size-4 shrink-0" aria-hidden />
                {d.read ? (
                  <span>
                    From {d.read.pages.length} page{d.read.pages.length === 1 ? "" : "s"}
                    {d.read.pages.slice(0, 2).map((u) => (
                      <span key={u}> · <a href={u} target="_blank" rel="noreferrer" className="font-semibold text-primary hover:underline">{u.replace(/^https?:\/\/(www\.)?/, "")}</a></span>
                    ))}
                    {d.read.pages.length > 2 && " …"}
                  </span>
                ) : (
                  <span>Typed by you. Press Read site to draft from your website.</span>
                )}
              </p>
              {empties.length > 0 && (
                <div className="rounded-xl border border-attention-dot/50 bg-attention-soft p-4" role="group" aria-label="Needs check">
                  <div className="mb-2 flex flex-wrap items-center gap-2"><StatusBadge kind="check" /> <span className="text-small text-ink-2">We could not find these. Add them here.</span></div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    {empties.map((f) => (
                      <Field key={f.key} label={f.label} hint={f.hint} error={f.key === "company_name" ? error : null}>
                        {(p) => <Input {...p} value={String(d[f.key as "company_name"])} onChange={(e) => (set({ [f.key]: e.target.value } as Partial<D>), setError(null))} />}
                      </Field>
                    ))}
                  </div>
                </div>
              )}
              {d.narrative.trim() && (
                <div>
                  <label htmlFor="ob-product" className={label}>Product</label>
                  <Input id="ob-product" value={d.narrative} onChange={(e) => set({ narrative: e.target.value })} />
                  {from("narrative") && <p className="mt-1 text-label text-muted">{from("narrative")}</p>}
                </div>
              )}
              <div>
                <div className={label}>Value props</div>
                <ChipEditor label="Value props" values={d.value_propositions} onChange={(v) => set({ value_propositions: v })} placeholder="Add a point" />
              </div>
              <div className="grid gap-5 sm:grid-cols-[minmax(0,1fr)_auto]">
                <div>
                  <div className={label}>Target verticals</div>
                  <ChipEditor label="Target verticals" values={d.target_verticals} onChange={(v) => set({ target_verticals: v })} placeholder="Add an industry" />
                </div>
                <div>
                  <div className={label}>Company size served</div>
                  <ChipEditor label="Company size served" values={d.size_served ? d.size_served.split(", ") : []} onChange={(v) => set({ size_served: v.join(", ") })} placeholder="e.g. 50-500 staff" />
                </div>
              </div>
              <div>
                <div className={label}>Proof you can show</div>
                <ChipEditor label="Proof" values={d.case_studies} onChange={(v) => set({ case_studies: v })} placeholder="Add a result" />
              </div>
              <div>
                <div className={label}>Technologies (optional)</div>
                <ChipEditor label="Technologies" values={d.technologies} onChange={(v) => set({ technologies: v })} placeholder="Add a tool" />
              </div>
              {(d.company_name.trim() || d.industry.trim()) && (
                <div className="grid gap-3 sm:grid-cols-2">
                  {d.company_name.trim() && <Field label="Company name" error={error}>{(p) => <Input {...p} value={d.company_name} onChange={(e) => (set({ company_name: e.target.value }), setError(null))} autoComplete="organization" />}</Field>}
                  {d.industry.trim() && <Field label="Industry">{(p) => <Input {...p} value={d.industry} onChange={(e) => set({ industry: e.target.value })} />}</Field>}
                </div>
              )}
            </div>
          )}
        </Card>
      </div>
      <SaveError message={fail} />
      <StepFooter note={<TrueCheck checked={sure} onChange={setSure} about="Continue saves and confirms your company profile. Nothing is sent." />}>
        <Button type="submit" variant="primary" busy={save.isPending} disabled={!sure} disabledReason="Tick the box that confirms it first.">Continue to Ideal Customer Profile <ArrowRight className="size-4" aria-hidden /></Button>
      </StepFooter>
    </form>
  );
}
