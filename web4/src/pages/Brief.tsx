import { Thinking } from "../ui/Thinking";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Building2, FileText, Globe, Info, ListChecks, PencilLine, SlidersHorizontal, Sparkles, ThumbsUp, UserRound, X, Zap } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";
import { client, ok } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { useMode } from "../mode/ModeContext";
import { StatusBadge } from "../ui/badges";
import { Block, Button, buttonClass, Card, Empty, ErrorState, PageHeader } from "../ui/core";
import { ChipToggle, Field, Input, Segmented, Select, Switch } from "../ui/form";
import { SpecificityMeter } from "../ui/Meter";
import { Notice } from "../ui/Notice";
import { ConfirmDialog, useToast } from "../ui/overlay";
import { BRIEF_LABELS, COMPANY_TYPES, SIZE_CLASSES, sameForm, specificity, toBody, toForm, type Campaign, type CompanyType, type Form, type ListKey } from "./finding/briefModel";
import { Section, summaryOf } from "./brief/Section";
import { ChipRow, MustHaves, RowList } from "./finding/BriefInputs";
import { inSentence, problemText } from "./finding/common";
import { useUrlParam } from "./finding/useUrlParam";

const draftKey = (id: string) => `web4.brief.${id}`;
const readDraft = (id: string): Form | null => {
  try {
    const raw = localStorage.getItem(draftKey(id));
    return raw ? (JSON.parse(raw) as Form) : null;
  } catch {
    return null;
  }
};
const writeDraft = (id: string, form: Form | null) => {
  try {
    if (form) localStorage.setItem(draftKey(id), JSON.stringify(form));
    else localStorage.removeItem(draftKey(id));
  } catch {
    // private windows refuse storage: the editor still works, it just cannot keep a draft
  }
};

/**
 * Who to look for. One editor per campaign (a workspace has one active), with structured inputs,
 * a live specificity guide, one Save, and a local draft so a reload loses nothing.
 */
export function BriefPage() {
  const { words } = useMode();
  const viewing = isViewing(useCurrent().workspace);
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  const [creating, setCreating] = useState(false);
  const all = campaigns.data ?? [];
  const firstId = (all.find((c) => c.status === "active") ?? all[0])?.id ?? "";
  const [chosen, setChosen] = useUrlParam<string>("c", firstId, all.map((c) => c.id));
  const campaign = all.find((c) => c.id === chosen);

  return (
    <>
      <PageHeader
        title={words.criteria}
        subtitle={`${words.criteria === "Ideal Customer Profile" ? "The Ideal Customer Profile (ICP) says who to look for." : "Who to look for."} Searches, research and the ${words.score.toLowerCase()} all read this.`}
        actions={
          <>
            {all.length > 1 && (
              <Select aria-label="Which one to edit" value={chosen} onChange={(e) => setChosen(e.target.value)} className="!w-auto">
                {all.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}{c.status === "active" ? " (active)" : ""}
                  </option>
                ))}
              </Select>
            )}
            {campaign && (
              <Link to="/leads" search={{ campaign: campaign.id } as never} className={buttonClass("tertiary")} data-testid="campaign-leads">
                See its {words.records.toLowerCase()}
              </Link>
            )}
            {campaign && <Activation campaign={campaign} active={all.find((c) => c.status === "active")} />}
            {!creating && !viewing && (
              <Button variant="secondary" onClick={() => setCreating(true)}>
                New
              </Button>
            )}
          </>
        }
      />
      {creating && <NewCampaign onDone={() => setCreating(false)} onCreated={setChosen} />}
      {campaigns.isPending ? (
        <Block className="h-96" />
      ) : campaigns.isError ? (
        <ErrorState onRetry={() => void campaigns.refetch()} />
      ) : !campaign ? (
        !creating && (
          <Empty title={`No ${inSentence(words.criteria)} yet`} action={<Button variant="primary" onClick={() => setCreating(true)}>Write it</Button>}>
            Say who you want to find. Searches cannot start without it.
          </Empty>
        )
      ) : (
        <Editor key={campaign.id + JSON.stringify([campaign.icp_brief, campaign.target_titles, campaign.name, campaign.min_fit_score, campaign.research_questions, campaign.icp_description])} campaign={campaign} />
      )}
    </>
  );
}

function Editor({ campaign }: { campaign: Campaign }) {
  const { words, mode } = useMode();
  const queryClient = useQueryClient();
  const toast = useToast();
  const start = useMemo(() => toForm(campaign), [campaign]);
  const { workspace } = useCurrent();
  // Nobody chose the starting campaign's name "default": offer one until a name is saved. A job
  // seeker's comes from the roles they seek (the titles are the people written to), a seller's from the company.
  const unnamed = campaign.name.trim().toLowerCase() === "default";
  const sender = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")), enabled: unnamed && mode === "job" });
  const sought = (sender.data as { roles_sought?: unknown } | undefined)?.roles_sought;
  const roles = Array.isArray(sought) ? sought.map(String).filter((r) => r.trim()) : [];
  const suggested = unnamed ? (mode === "job" ? roles.slice(0, 2).join(" or ") : `${workspace.name} outreach`).slice(0, 80) : "";
  const [form, setForm] = useState<Form>(start);
  const [stored, setStored] = useState<Form | null>(() => {
    const d = readDraft(campaign.id);
    return d && !sameForm(d, start) ? d : null;
  });
  const dirty = !sameForm(form, start);
  const set = (patch: Partial<Form>) => setForm((f) => ({ ...f, ...patch }));
  const setList = (key: ListKey) => (v: string[]) => setForm((f) => ({ ...f, lists: { ...f.lists, [key]: v } }));

  // Keep a local draft while there are unsaved changes (a reload or a closed tab loses nothing).
  const first = useRef(true);
  const [keptAt, setKeptAt] = useState<string | null>(null);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    const t = window.setTimeout(() => {
      writeDraft(campaign.id, dirty ? form : null);
      setKeptAt(dirty ? new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : null);
    }, 600);
    return () => window.clearTimeout(t);
  }, [form, dirty, campaign.id]);
  const discard = () => {
    setForm(start);
    writeDraft(campaign.id, null);
  };

  const save = useMutation({
    mutationFn: () => ok(client.PATCH("/api/settings/campaigns/{campaign_id}", { params: { path: { campaign_id: campaign.id } }, body: toBody(form, campaign) })),
    onSuccess: () => {
      writeDraft(campaign.id, null);
      toast({ message: `${words.criteria} saved.` });
      for (const key of ["campaigns", "setup", "run-plan"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const draft = useMutation({
    mutationFn: () => ok(client.POST("/api/settings/campaigns/{campaign_id}/brief/regenerate", { params: { path: { campaign_id: campaign.id } } })),
    onSuccess: () => {
      toast({ message: "Drafted. Check it, then save any change." });
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    },
    onError: () => toast({ tone: "error", message: "No draft could be written just now. Fill it in yourself." }),
  });

  const [confirmRefresh, setConfirmRefresh] = useState(false);
  const dismiss = useMutation({
    mutationFn: () => ok(client.POST("/api/settings/campaigns/{campaign_id}/brief/dismiss-refresh", { params: { path: { campaign_id: campaign.id } } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["campaigns"] }),
    onError: () => toast({ tone: "error", message: "We could not save that. Try again." }),
  });
  const guide = specificity(form);
  const narrowest = form.mustHaves.find((m) => m.weight === 3 && m.text.trim())?.text.trim();
  const warnings = [...(campaign.title_warnings ?? []), ...(campaign.brief_gaps ?? [])];
  const tooMany = form.questions.length > 3;
  const empty = !campaign.icp_brief;
  const noun = words.record.toLowerCase();
  // Staff viewing a customer read-only: every field and button is disabled (the server would refuse a save).
  const viewing = isViewing(workspace);

  const job = mode === "job";
  const changes = changedCount(form, start);
  const newRuleOuts = form.lists.disqualifiers.filter((d) => !start.lists.disqualifiers.includes(d)).length;
  const sizeWords = job ? SIZE_CLASSES.filter((c) => form.sizeClasses.includes(c.value)).map((c) => c.label) : [form.sizeRange.trim()].filter(Boolean);
  const kindWord = form.companyType !== "any" ? COMPANY_TYPES.find((t) => t.value === form.companyType)?.label : undefined;
  const saveLabel = `Save ${inSentence(words.criteria)}`;
  const canSave = !!form.name.trim() && !tooMany;

  return (
    <fieldset disabled={viewing} className="min-w-0">
    {viewing && <Notice tone="info" title="Read-only access" className="mb-4">You can read this but not change it.</Notice>}
    {!viewing && dirty && (
      <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-line bg-surface-2 px-4 py-2.5 text-small text-ink-2" role="status">
        <PencilLine className="size-4 shrink-0 text-attention" aria-hidden />
        <span className="min-w-0 flex-1">
          You have <strong className="tnum font-semibold text-ink">{changes}</strong> unsaved {changes === 1 ? "change" : "changes"} · kept on this device
        </span>
        {keptAt && <span className="tnum text-label font-semibold text-ink-2">Draft · {keptAt}</span>}
      </div>
    )}
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="min-w-0 space-y-4 pb-24 lg:pb-0">
        {stored && (
          <Notice
            tone="info"
            title="You have unsaved changes from an earlier visit"
            action={
              <span className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={() => { setForm(stored); setStored(null); }}>Restore</Button>
                <Button size="sm" variant="tertiary" onClick={() => { writeDraft(campaign.id, null); setStored(null); }}>Discard</Button>
              </span>
            }
          >
            They were kept on this device only.
          </Notice>
        )}
        {!empty && !viewing && campaign.brief_profile_changed && (
          <div data-testid="brief-refresh">
          <Notice
            tone="info"
            title="Your profile changed after this was drafted. Draft it again?"
            action={
              <span className="flex gap-2">
                <Button size="sm" variant="secondary" busy={draft.isPending} ai disabled={dirty} onClick={() => setConfirmRefresh(true)}>
                  <Sparkles className="size-4" aria-hidden /> Draft it again
                </Button>
                <Button size="sm" variant="tertiary" busy={dismiss.isPending} onClick={() => dismiss.mutate()}>Keep it as it is</Button>
              </span>
            }
          >
            {dirty ? "Save your changes first: a new draft replaces the fields below." : "Nothing changes unless you say so."}
          </Notice>
          </div>
        )}
        <ConfirmDialog
          open={confirmRefresh}
          title="Draft it again?"
          confirmLabel="Draft it again"
          busy={draft.isPending}
          onConfirm={() => { draft.mutate(undefined, { onSettled: () => setConfirmRefresh(false) }); }}
          onCancel={() => setConfirmRefresh(false)}
        >
          A new draft from your current profile replaces what you see here, including your own edits. Your company size choices are kept.
        </ConfirmDialog>
        {empty && (
          <Notice tone="info" title="Not written yet" action={<Button size="sm" variant="secondary" busy={draft.isPending} ai onClick={() => draft.mutate()}><Sparkles className="size-4" aria-hidden /> Draft it</Button>}>
            Draft it from your profile, then check it. The first search drafts it if you have not.
          </Notice>
        )}

        {/* The name is always in sight: folded away, nobody found where to change it. */}
        <Card className="p-5">
          <Field
            label="Name"
            hint={
              suggested && form.name === start.name ? (
                <>
                  Nobody named it yet. Suggested: <strong className="font-semibold text-ink">{suggested}</strong>{" "}
                  <button type="button" className="min-h-6 font-semibold text-primary underline" onClick={() => set({ name: suggested })}>
                    Use this name
                  </button>
                </>
              ) : (
                "Shown in your searches and lists. Change it here, then save."
              )
            }
          >
            {(p) => <Input {...p} value={form.name} onChange={(e) => set({ name: e.target.value })} />}
          </Field>
        </Card>

        <Section icon={FileText} title="Summary" summary={form.summary.trim()} open={!form.summary.trim()}>
          <Field label="In short" hint={`Who you want, in plain words. Research and the ${words.score.toLowerCase()} read it.`}>
            {(p) => <textarea {...p} rows={3} value={form.summary} onChange={(e) => set({ summary: e.target.value })} className="min-h-24 w-full rounded-control border border-line-strong bg-surface px-3 py-2 text-body text-ink hover:border-ink-2 focus-visible:border-primary" />}
          </Field>
        </Section>

        <Section
          icon={UserRound}
          title={job ? "Who to write to" : "Decision-makers"}
          count={`${form.titles.length} ${form.titles.length === 1 ? "title" : "titles"}`}
          open
          hint={job ? "Job titles of the people we write to at each company, best first. The roles you want are in Settings, under your profile." : "Best first. People found are ranked against these."}
        >
          <ChipRow label={job ? "Job titles to write to" : "Decision-maker titles"} values={form.titles} onChange={(v) => set({ titles: v })} />
          {!job && <QuickChips label="Titles: quick answers" options={QUICK_TITLES} taken={form.titles} onPick={(t) => set({ titles: [...form.titles, t] })} />}
        </Section>

        <Section icon={Globe} title="Where" summary={summaryOf(job && form.remote && "Remote", form.lists.regions)} open>
          <ChipRow label="Regions" values={form.lists.regions} onChange={setList("regions")} />
          {!job && <QuickChips label="Regions: quick answers" options={QUICK_REGIONS} taken={form.lists.regions} onPick={(r) => setList("regions")([...form.lists.regions, r])} />}
          {job && (
            <div className="mt-3 flex items-center gap-3">
              <Switch checked={form.remote} onChange={(v) => set({ remote: v })} label="Include remote roles" />
              <span className="text-small text-ink-2">Include remote roles</span>
            </div>
          )}
        </Section>

        <Section icon={Building2} title="Company" summary={summaryOf(form.lists.funding_stages, sizeWords, kindWord, form.lists.segments)}>
          <div className="space-y-5">
            <div>
              <div className="mb-1 text-small font-semibold text-ink-2">{BRIEF_LABELS.segments}</div>
              <p className="mb-2 text-small text-muted">{job ? "For example seed-stage AI start-ups, or developer tools." : "Industries or kinds of business, for example wholesale distribution."}</p>
              <ChipRow label={BRIEF_LABELS.segments} values={form.lists.segments} onChange={setList("segments")} addLabel="Add a kind" />
            </div>
            <div>
              <div className="mb-1 text-small font-semibold text-ink-2">{BRIEF_LABELS.keywords}</div>
              <p className="mb-2 text-small text-muted">Market, product and technology words. Searches are built from them.</p>
              <ChipRow label={BRIEF_LABELS.keywords} values={form.lists.keywords} onChange={setList("keywords")} addLabel="Add a word" />
            </div>
            <div>
              <div className="mb-2 text-small font-semibold text-ink-2">Size</div>
              {job ? (
                <div role="group" aria-label="Company size" className="flex flex-wrap gap-2">
                  {SIZE_CLASSES.map((c) => (
                    <ChipToggle key={c.value} picked={form.sizeClasses.includes(c.value)} onToggle={() => set({ sizeClasses: form.sizeClasses.includes(c.value) ? form.sizeClasses.filter((x) => x !== c.value) : [...form.sizeClasses, c.value] })}>
                      {c.label}
                    </ChipToggle>
                  ))}
                </div>
              ) : (
                <div className="space-y-2">
                <QuickChips label="Size: quick answers" options={SIZE_BANDS} taken={[form.sizeRange.trim()]} onPick={(b) => set({ sizeRange: b })} />
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="Employees">{(p) => <Input {...p} value={form.sizeRange} onChange={(e) => set({ sizeRange: e.target.value })} placeholder="50-200 employees" />}</Field>
                  <Field label="Founded after">{(p) => <Input {...p} type="number" value={form.foundedAfter} onChange={(e) => set({ foundedAfter: e.target.value })} placeholder="2015" />}</Field>
                </div>
                </div>
              )}
            </div>
            <div className="space-y-3">
              <div className="text-small font-semibold text-ink-2">Kind and stage</div>
              <Segmented label="Kind of organisation" value={form.companyType} options={COMPANY_TYPES} onChange={(v: CompanyType) => set({ companyType: v })} />
              <ChipRow label="Funding stage" values={form.lists.funding_stages} onChange={setList("funding_stages")} addLabel="Add stage" />
            </div>
          </div>
        </Section>

        <Section icon={ListChecks} title="Must-haves" count={`${form.mustHaves.length} ${form.mustHaves.length === 1 ? "criterion" : "criteria"}`} open>
          <MustHaves items={form.mustHaves} onChange={(v) => set({ mustHaves: v })} noun={noun} />
        </Section>

        <Section icon={ThumbsUp} title={job ? "Good signs" : "Buying signals"} summary={summaryOf(form.lists.buying_signals)}>
          <RowList label={job ? "Good signs" : "Buying signals"} icon={Zap} values={form.lists.buying_signals} onChange={setList("buying_signals")} addLabel="Add a sign" />
        </Section>

        <Section
          icon={Ban}
          title={job ? "Deal-breakers" : "Rule-outs"}
          count={newRuleOuts ? `${newRuleOuts} new` : String(form.lists.disqualifiers.length)}
          countTone={newRuleOuts ? "error" : "plain"}
          open
          hint={`We drop any ${noun} that matches one of these. Ones added since the last save are marked New.`}
        >
          <RowList label={job ? "Deal-breakers" : "Rule-outs"} icon={X} danger values={form.lists.disqualifiers} saved={start.lists.disqualifiers} onChange={setList("disqualifiers")} addLabel={job ? "Add deal-breaker" : "Add rule-out"} />
        </Section>

        <Section icon={SlidersHorizontal} title="More" summary={`Minimum ${words.score.toLowerCase()} ${form.minFit} · research questions · examples`}>
          <div className="space-y-4">
            <Field label={`Minimum ${words.score.toLowerCase()}: ${form.minFit}`} hint={`Discovered ${words.records.toLowerCase()} below this are left out. Ones you add by hand skip this check.`}>
              {(p) => <input {...p} type="range" min={0} max={100} value={form.minFit} onChange={(e) => set({ minFit: Number(e.target.value) })} className="h-8 w-full accent-primary" />}
            </Field>
            <div>
              <div className="mb-1 text-small font-semibold text-ink-2">Research questions</div>
              <ChipRow label="Research questions" values={form.questions} onChange={(v) => set({ questions: v })} addLabel="Add question" />
              <p className={tooMany ? "mt-1 text-small text-error" : "mt-1 text-small text-muted"}>{tooMany ? "At most 3 questions." : "Up to 3. Research answers each one for every company."}</p>
            </div>
            <div>
              <div className="mb-1 text-small font-semibold text-ink-2">{job ? "Example companies" : "Example customers"}</div>
              <ChipRow label="Examples" values={form.lists.seed_companies} onChange={setList("seed_companies")} addLabel="Add website" />
            </div>
            <div>
              <div className="mb-1 text-small font-semibold text-ink-2">Where such companies are listed</div>
              <ChipRow label="Where such companies are listed" values={form.lists.source_hints} onChange={setList("source_hints")} />
            </div>
            {!job && (
              <div>
                <div className="mb-1 text-small font-semibold text-ink-2">UK SIC codes</div>
                <ChipRow label="UK SIC codes" values={form.lists.industry_codes} onChange={setList("industry_codes")} />
              </div>
            )}
            <Field label="In your own words" hint="Optional. Kept alongside the structured fields.">
              {(p) => <textarea {...p} rows={3} value={form.icp} onChange={(e) => set({ icp: e.target.value })} className="min-h-24 w-full rounded-control border border-line-strong bg-surface px-3 py-2 text-body text-ink hover:border-ink-2 focus-visible:border-primary" />}
            </Field>
          </div>
        </Section>
      </div>

      <aside className="min-w-0 space-y-4 lg:sticky lg:top-4 lg:self-start">
        <Card className="space-y-4 p-5">
          <div className="text-label font-semibold tracking-wide text-ink-2 uppercase">Specificity</div>
          <SpecificityMeter level={guide.level} note={guide.note} />
          {narrowest && (
            <p className="flex items-start gap-2 text-small text-ink-2">
              <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span><strong className="font-semibold text-ink">What narrows it most:</strong> Must-have &lsquo;{narrowest}&rsquo;</span>
            </p>
          )}
          {warnings.length > 0 && (
            <Notice tone="warn" title="Make this clearer">
              <ul className="list-disc pl-4">{warnings.map((w) => <li key={w}>{w}</li>)}</ul>
            </Notice>
          )}
          <Thinking active={draft.isPending} steps={["Reading your company profile", "Writing who to look for"]} every={8000} showElapsed className="mb-2" />
          <Button variant="secondary" size="sm" busy={draft.isPending} ai disabled={dirty} onClick={() => draft.mutate()} title={dirty ? "Save first: regenerating replaces the fields" : "Writes a new brief from your company profile; it replaces the fields above"}>
            <Sparkles className="size-4" aria-hidden /> {empty ? "Draft it" : "Regenerate brief"}
          </Button>
        </Card>
        {!viewing && (
          <div className="hidden space-y-3 lg:block">
            {save.isError && <Notice tone="error" title={problemText(save.error)} />}
            <Button variant="primary" className="w-full" busy={save.isPending} disabled={!dirty || !canSave} disabledReason="Nothing to save yet." onClick={() => save.mutate()}>
              {saveLabel}
            </Button>
            <Button variant="secondary" className="w-full" disabled={!dirty} onClick={discard}>
              Discard changes
            </Button>
          </div>
        )}
      </aside>

      {!viewing && (dirty || save.isError) && (
        <div className="card fixed inset-x-4 bottom-4 z-20 mx-auto flex max-w-3xl flex-wrap items-center gap-3 px-4 py-3 shadow-2 lg:hidden" role="region" aria-label="Unsaved changes">
          <span className="min-w-0 flex-1 text-small text-ink">{save.isError ? problemText(save.error) : `${changes} unsaved ${changes === 1 ? "change" : "changes"}`}</span>
          <Button variant="tertiary" onClick={discard}>
            Discard
          </Button>
          <Button variant="primary" busy={save.isPending} disabled={!canSave} disabledReason="Fill in the required fields first." onClick={() => save.mutate()}>
            Save
          </Button>
        </div>
      )}
    </div>
    </fieldset>
  );
}

/** How many fields differ from the saved brief (each list counts once). */
function changedCount(a: Form, b: Form): number {
  let n = 0;
  for (const key of Object.keys(a) as (keyof Form)[]) {
    if (key === "lists") n += (Object.keys(a.lists) as ListKey[]).filter((k) => JSON.stringify(a.lists[k]) !== JSON.stringify(b.lists[k])).length;
    else if (JSON.stringify(a[key]) !== JSON.stringify(b[key])) n += 1;
  }
  return n;
}

/** Switch a campaign on (the active one pauses and its leads wait) or pause the active one. */
function Activation({ campaign, active }: { campaign: Campaign; active?: Campaign }) {
  const { words } = useMode();
  // Members switch campaigns on and off too (the server allows it); staff looking in only read.
  const viewing = isViewing(useCurrent().workspace);
  const queryClient = useQueryClient();
  const toast = useToast();
  const [asking, setAsking] = useState(false);
  const path = { params: { path: { campaign_id: campaign.id } } };
  const done = (message: string) => () => {
    setAsking(false);
    toast({ message });
    for (const key of ["campaigns", "setup", "runs", "status"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
  const on = useMutation({ mutationFn: () => ok(client.POST("/api/settings/campaigns/{campaign_id}/activate", path)), onSuccess: done(`${campaign.name} is on.`) });
  const off = useMutation({
    mutationFn: () => ok(client.POST("/api/settings/campaigns/{campaign_id}/pause", path)),
    onSuccess: done(`${campaign.name} is paused. Its ${words.records.toLowerCase()} wait where they are.`),
    onError: (e) => toast({ tone: "error", message: problemText(e) }),
  });
  if (viewing)
    return (
      <span title="Read-only access">
        <StatusBadge kind={campaign.status === "active" ? "pass" : "unknown"} label={`${campaign.status === "active" ? "On" : "Paused"} · Read-only access`} />
      </span>
    );
  if (campaign.status === "active")
    return (
      <Button variant="secondary" busy={off.isPending} onClick={() => off.mutate()}>
        Pause
      </Button>
    );
  return (
    <>
      <Button variant="secondary" busy={on.isPending && !asking} onClick={() => (active ? setAsking(true) : on.mutate(undefined, { onError: (e) => toast({ tone: "error", message: problemText(e) }) }))}>
        Switch on
      </Button>
      <ConfirmDialog open={asking} title={`Switch on ${campaign.name}?`} confirmLabel="Switch on" busy={on.isPending} onConfirm={() => on.mutate()} onCancel={() => setAsking(false)}>
        {active?.name} is paused. Its {words.records.toLowerCase()} wait where they are and lose nothing until it is switched on again. Searches follow {campaign.name}.
        {on.isError && <span className="mt-2 block text-error">{problemText(on.error)}</span>}
      </ConfirmDialog>
    </>
  );
}

function NewCampaign({ onDone, onCreated }: { onDone: () => void; onCreated: (id: string) => void }) {
  const { words } = useMode();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const create = useMutation({
    mutationFn: () => ok(client.POST("/api/settings/campaigns", { body: { name: name.trim(), target_titles: [] } })),
    onSuccess: (made) => {
      toast({ message: `${made.name} created. It starts paused if another is active.` });
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
      onCreated(made.id);
      onDone();
    },
  });
  return (
    <Card className="mb-6 p-5">
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (name.trim()) create.mutate();
        }}
      >
        <Field label={`Name the new ${inSentence(words.criteria)}`} error={create.isError ? problemText(create.error) : null} className="min-w-60 flex-1">
          {(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} autoFocus />}
        </Field>
        <Button variant="tertiary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" variant="secondary" busy={create.isPending} disabled={!name.trim()} disabledReason="Give it a name first.">
          Create
        </Button>
      </form>
    </Card>
  );
}

/** Three common titles, size bands and regions a seller may tap. A tap only fills the field above: nothing is saved or submitted. */
const QUICK_TITLES = ["Founder", "Head of Operations", "Managing Director"];
const QUICK_REGIONS = ["United Kingdom", "United States", "Europe", "India"];
const SIZE_BANDS = ["1-10 employees", "11-50 employees", "51-200 employees", "201-1,000 employees", "1,000+ employees"];

function QuickChips({ label, options, taken, onPick }: { label: string; options: readonly string[]; taken: readonly string[]; onPick: (value: string) => void }) {
  const left = options.filter((o) => !taken.some((t) => t.toLowerCase() === o.toLowerCase()));
  if (left.length === 0) return null;
  return (
    <div role="group" aria-label={label} className="mt-2 flex flex-wrap items-center gap-2">
      <span className="text-small text-muted">Quick answers</span>
      {left.map((o) => (
        <ChipToggle key={o} picked={false} onToggle={() => onPick(o)}>
          {o}
        </ChipToggle>
      ))}
    </div>
  );
}
