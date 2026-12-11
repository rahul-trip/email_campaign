/**
 * Customer step 2, ICP brief: who to look for, as structured inputs. The campaign and its brief are
 * drafted from the company profile the first time; every edit is kept in this browser at once and
 * written to the search a moment after the last keystroke.
 */
import { ArrowRight, Ban, Zap } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { Block, Button } from "../../../ui/core";
import { Thinking } from "../../../ui/Thinking";
import { ChipEditor, ChipToggle, Textarea } from "../../../ui/form";
import { Notice } from "../../../ui/Notice";
import { activeOf, mergeBrief, readBrief, strs, thinGaps, useCampaigns, useDraftBrief, useProfile, useSaveSearch, type Brief, type Campaign } from "../api";
import { focusFirstInvalid, SaveError, StepFooter, StepTitle } from "../Frame";
import { BriefRail, Facet, MustHaves, PickList, PresetText, RowList } from "../Parts";
import { useAfterQuiet, useDraft } from "../store";
import { BRIEF_LABELS } from "../../finding/briefModel";

const SIZES = ["1-10", "11-50", "50-200", "201-500", "501-1,000", "1,000+"];
const STAGES = ["Bootstrapped", "Seed", "Series A", "Series B", "Series C or later", "PE-backed", "Public"];

type D = Brief & { titles: string[] };
const initial = (c: Campaign): D => ({ ...readBrief(c.icp_brief), summary: readBrief(c.icp_brief).summary || c.icp_description || "", titles: c.target_titles });

export function BriefStep({ go, rail }: { go: (n: number) => void; rail: (node: React.ReactNode) => void }) {
  const { workspace } = useCurrent();
  const campaigns = useCampaigns();
  const active = activeOf(campaigns.data);
  const create = useSaveSearch();
  const drafted = useDraftBrief();
  const started = useRef({ campaign: false });
  const [problem, setProblem] = useState<string | null>(null);

  // First visit: draft the search from the company profile (one call), then the brief from it (one call).
  useEffect(() => {
    if (!campaigns.isSuccess || active || started.current.campaign) return;
    started.current.campaign = true;
    void (async () => {
      try {
        const draft = await ok(client.POST("/api/setup/campaign-draft"));
        await create.mutateAsync({
          name: `${workspace.name} outreach`.slice(0, 120),
          patch: { target_titles: draft.target_titles, icp_description: draft.icp_description || null, research_questions: draft.research_questions },
        });
      } catch {
        setProblem("We could not draft this from your profile just now. Fill it in yourself; every box saves as you type.");
        // an empty search to type into
        await create.mutateAsync({ name: `${workspace.name} outreach`.slice(0, 120), patch: { target_titles: [], icp_description: null, research_questions: [] } }).catch(() => undefined);
      }
    })();
  }, [campaigns.isSuccess, active, create, workspace.name]);
  // The brief is drafted once, after the person has had the chance to say who their best customers are.
  const draftNow = (own?: Schemas["BriefOwnAnswersIn"]) => {
    if (active) drafted.mutate({ id: active.id, own }, { onError: () => setProblem("The brief could not be drafted just now. Fill it in yourself; every box saves as you type.") });
  };
  const empty = active ? readBrief(active.icp_brief) : null;
  const needsDraft = !!active && !!empty && !empty.segments.length && !empty.must_haves.length && !empty.summary && !!(active.icp_description || active.target_titles.length) && !drafted.isPending && !drafted.isSuccess && !drafted.isError;

  const waiting = campaigns.isPending || (!active && !problem) || drafted.isPending;
  if (campaigns.isError) return <Notice tone="error" title="We could not load your search" action={<Button size="sm" onClick={() => void campaigns.refetch()}>Try again</Button>}>Nothing was lost.</Notice>;
  if (active && needsDraft) return <IdealCustomer campaign={active} go={go} onDraft={draftNow} />;
  if (waiting || !active)
    return (
      <>
        <StepTitle title="Who should we look for?">{drafted.isPending ? "Drafting this from your company profile. It can take up to a minute; you can stay on this page." : "Getting your search ready."}</StepTitle>
        <Thinking active={drafted.isPending} steps={["Reading your company profile", "Writing who to look for"]} every={10000} delayMs={0} showElapsed />
        <div className="space-y-3" aria-busy="true">
          <Block className="h-28" />
          <Block className="h-28" />
          <Block className="h-28" />
        </div>
      </>
    );
  return <Form key={`${active.id}-${drafted.isSuccess}`} campaign={active} go={go} rail={rail} problem={problem} />;
}

function Form({ campaign, go, rail, problem }: { campaign: Campaign; go: (n: number) => void; rail: (node: React.ReactNode) => void; problem: string | null }) {
  const { workspace } = useCurrent();
  const [d, set] = useDraft<D>(`ob.brief.${workspace.id}.${campaign.id}`, initial(campaign));
  const save = useSaveSearch();
  const box = useRef<HTMLFormElement>(null);
  const [errors, setErrors] = useState<{ summary?: string; titles?: string }>({});
  const [fail, setFail] = useState<string | null>(null);
  // The size the company serves (step 1, saved with the profile) starts the size range once, when nothing is set.
  const profile = useProfile();
  const served = strs(profile.data?.size_served).join(", ");
  useEffect(() => {
    if (served && !d.size_range.trim()) set({ size_range: served });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [served]);
  const [asked, setAsked] = useState(false); // a thin brief was met once: say so, then let them go on
  const gaps = thinGaps(d);

  const body = () => ({ target_titles: d.titles, icp_description: d.summary.trim() || null, icp_brief: mergeBrief(campaign.icp_brief, { ...readBrief(campaign.icp_brief), ...d, summary: d.summary.trim() }) });
  useAfterQuiet(JSON.stringify(d), () => save.mutate({ campaign, patch: body(), name: campaign.name }, { onError: () => undefined }));
  useEffect(() => {
    rail(<BriefRail brief={d} titles={d.titles} gaps={campaign.brief_gaps} extra={<Narrows d={d} />} />);
  }, [d, campaign.brief_gaps, rail]);

  const proceed = () => {
    setFail(null);
    // The starting search is named here, never left as the placeholder "default".
    const named = campaign.name === "default" ? { name: `${workspace.name} outreach`.slice(0, 80) } : {};
    save.mutate({ campaign, patch: { ...body(), ...named }, name: campaign.name }, { onSuccess: () => go(3), onError: (er) => setFail(er instanceof ApiProblem ? er.message : "We could not save the brief just now. What you typed is still here; try again.") });
  };
  const next = (e: React.FormEvent) => {
    e.preventDefault();
    const found: typeof errors = {};
    if (!d.summary.trim()) found.summary = "Say in a sentence who you look for. Every company is judged against it.";
    if (!d.titles.length) found.titles = "Add at least one job title to write to, such as VP Operations.";
    setErrors(found);
    if (found.summary || found.titles) {
      if (found.summary) focusFirstInvalid(box.current);
      else window.setTimeout(() => box.current?.querySelector<HTMLElement>('input[aria-label="Decision-maker titles: add"]')?.focus(), 0);
      return;
    }
    if (gaps.length && !asked) {
      setAsked(true);
      window.setTimeout(() => box.current?.querySelector<HTMLElement>("#brief-thin")?.focus(), 0);
      return;
    }
    proceed();
  };

  return (
    <form ref={box} onSubmit={next} noValidate className="space-y-4">
      <StepTitle title="Who should we look for?">Define your ideal customer with structured criteria. We use them to score and rank the accounts we find.</StepTitle>
      {problem && <Notice tone="warn" title="Drafting did not work">{problem}</Notice>}
      <Facet title="In your own words" hint="One or two sentences. Every company is judged against this.">
        <Textarea rows={3} value={d.summary} aria-invalid={errors.summary ? true : undefined} aria-label="Who you look for" onChange={(e) => (set({ summary: e.target.value }), setErrors((o) => ({ ...o, summary: undefined })))} />
        {errors.summary && <p role="alert" className="mt-1 text-small text-error">{errors.summary}</p>}
      </Facet>
      <Facet title={BRIEF_LABELS.segments} aside={`${d.segments.length} selected`} hint="Industries or kinds of business. You can change them later on the brief page.">
        <ChipEditor label={BRIEF_LABELS.segments} values={d.segments} onChange={(v) => set({ segments: v })} placeholder="Add an industry or kind" />
      </Facet>
      <div className="grid gap-4 md:grid-cols-2">
        <Facet title="Company size" hint="Staff numbers, or write your own.">
          <PresetText label="Company size" presets={SIZES} value={d.size_range} onChange={(v) => set({ size_range: v })} placeholder="e.g. 50-500 staff" />
        </Facet>
        <Facet title="Stage">
          <PickList label="Stage" options={STAGES} values={d.funding_stages} onChange={(v) => set({ funding_stages: v })} />
        </Facet>
      </div>
      <Facet title="Regions">
        <ChipEditor label="Regions" values={d.regions} onChange={(v) => set({ regions: v })} placeholder="Add a country or region" />
      </Facet>
      <Facet title="Must-haves" aside="Weighted criteria">
        <MustHaves values={d.must_haves} onChange={(v) => set({ must_haves: v })} placeholder="e.g. Holds inventory across 2+ warehouses" />
      </Facet>
      <Facet title="Buying signals" hint="Things that suggest a company is ready to buy now.">
        <RowList label="Buying signals" icon={Zap} values={d.buying_signals} onChange={(v) => set({ buying_signals: v })} placeholder="e.g. Hiring a demand planner" />
      </Facet>
      <Facet title="Decision-maker titles">
        <ChipEditor label="Decision-maker titles" values={d.titles} onChange={(v) => (set({ titles: v }), setErrors((o) => ({ ...o, titles: undefined })))} placeholder="Add a title" />
        {errors.titles && <p role="alert" className="mt-2 text-small text-error">{errors.titles}</p>}
        {campaign.title_warnings && campaign.title_warnings.length > 0 && <ul className="mt-2 list-disc pl-5 text-small text-attention">{campaign.title_warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
      </Facet>
      <Facet title="Example customers" hint="Companies like the ones you want, or past wins. Their names or websites help us find lookalikes.">
        <ChipEditor label="Example customers" values={d.seed_companies ?? []} onChange={(v) => set({ seed_companies: v })} placeholder="Add a company or website" max={12} maxLen={120} />
      </Facet>
      <Facet title="Rule-outs" hint="A company that matches any of these is dropped.">
        <RowList label="Rule-outs" icon={Ban} tone="error" values={d.disqualifiers} onChange={(v) => set({ disqualifiers: v })} placeholder="e.g. Retailers selling direct to consumers" />
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label="Rule-outs: quick answers">
          {RULE_OUT_PRESETS.filter((o) => !d.disqualifiers.includes(o)).map((o) => (
            <ChipToggle key={o} picked={false} onToggle={() => set({ disqualifiers: [...d.disqualifiers, o] })}>{o}</ChipToggle>
          ))}
        </div>
      </Facet>
      {asked && gaps.length > 0 && (
        <div id="brief-thin" tabIndex={-1} className="outline-none">
          <Notice tone="warn" title="This brief is still thin" action={<Button type="button" size="sm" onClick={proceed} busy={save.isPending}>Continue anyway</Button>}>
            <ul className="list-disc pl-5">{gaps.map((g) => <li key={g}>{g}</li>)}</ul>
            <p className="mt-1">A thin brief finds weaker leads. You can add these now, or go on and add them later on the brief page.</p>
          </Notice>
        </div>
      )}
      <SaveError message={fail} />
      <StepFooter onBack={() => go(1)} note={save.isPending ? "Saving…" : undefined}>
        <Button type="submit" variant="primary" busy={save.isPending}>Continue to proof &amp; CTA <ArrowRight className="size-4" aria-hidden /></Button>
      </StepFooter>
    </form>
  );
}

const RULE_OUT_PRESETS = ["Agencies and consultancies", "Retail sold direct to consumers", "Public sector", "Fewer than 10 staff"];

/** What narrows the brief most: the heaviest must-have, else the size range. Said only when there is one. */
function Narrows({ d }: { d: D }) {
  const top = [...d.must_haves].sort((a, b) => b.weight - a.weight)[0];
  const what = top ? `Must-have “${top.text}”` : d.size_range.trim() ? `Size: ${d.size_range}` : null;
  if (!what) return null;
  return (
    <p className="px-1 text-small text-ink-2">
      <span className="font-semibold text-ink">What narrows it most: </span>
      {what}
    </p>
  );
}

type Own = { example_customers: string[]; never_sell_to: string[]; buying_trigger: string[] };

/**
 * Before the first draft: three short, optional questions about the ideal customer. The model writes the
 * must-haves and keywords to fit them, and the three answers go into the brief exactly as typed. What is
 * typed is kept in this browser as it is typed, and comes back if the person leaves and returns.
 */
function IdealCustomer({ campaign, go, onDraft }: { campaign: Campaign; go: (n: number) => void; onDraft: (own: Own) => void }) {
  const { workspace } = useCurrent();
  const [own, set] = useDraft<Own>(`ob.ideal.${workspace.id}.${campaign.id}`, { example_customers: [], never_sell_to: [], buying_trigger: [] });
  const draft = (e: React.FormEvent) => {
    e.preventDefault();
    onDraft(own);
  };
  return (
    <form onSubmit={draft} className="space-y-4">
      <StepTitle title="Who is your ideal customer?">Three short questions, all optional. The more you tell us here, the better the companies we find; we write the rest of the brief from your company profile and keep your answers as you type them.</StepTitle>
      <Facet title="Your best customers" hint="Two or three companies you would love more of, or past wins. Names or websites.">
        <ChipEditor label="Example customers" values={own.example_customers} onChange={(v) => set({ example_customers: v })} placeholder="e.g. acme-example.com" max={5} maxLen={120} />
      </Facet>
      <Facet title="Who you never sell to" hint="Kinds of company to leave out, such as competitors or very small firms.">
        <ChipEditor label="Never sell to" values={own.never_sell_to} onChange={(v) => set({ never_sell_to: v })} placeholder="e.g. Agencies and consultancies" max={5} maxLen={120} />
      </Facet>
      <Facet title="What makes a buyer act now" hint="An event that tells you a company is ready to buy.">
        <ChipEditor label="Buying trigger" values={own.buying_trigger} onChange={(v) => set({ buying_trigger: v })} placeholder="e.g. Just raised a funding round" max={5} maxLen={120} />
      </Facet>
      <StepFooter onBack={() => go(1)} note="Leave them blank to draft from your profile alone.">
        <Button type="submit" variant="primary">Draft my brief <ArrowRight className="size-4" aria-hidden /></Button>
      </StepFooter>
    </form>
  );
}
