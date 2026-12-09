/**
 * Job step 2, Target roles: what would make a role worth it. Every answer is kept in this browser as
 * it changes; Continue saves the search (its text and who to write to) and the person's wishes.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Ban, Check, TrendingUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiProblem, client, ok } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { useTrack } from "../../../lib/track";
import { browserZone, overlapOptions } from "../../../lib/timezone";
import { Block, Button } from "../../../ui/core";
import { TimezoneField } from "../../../ui/TimezoneField";
import { ChipEditor, ChipToggle, Field, Input, Segmented, Select } from "../../../ui/form";
import { activeOf, useCampaigns, useSaveSearch } from "../api";
import { SaveError, StepFooter, StepTitle } from "../Frame";
import { BriefRail, Facet, PickList, RowList } from "../Parts";
import { useDraft } from "../store";
import { briefOf, compose, emptyWant, type Seeker, type Want } from "./form";

const STAGES = ["Seed", "Series A", "Series B", "Series C or later", "Public"];
const SIZES = [
  { id: "startup", label: "Start-ups", hint: "under 200 people" },
  { id: "scaleup", label: "Scale-ups", hint: "200 to 2,000" },
  { id: "large", label: "Large companies", hint: "over 2,000" },
];

type Props = { go: (n: number) => void; rail: (node: React.ReactNode) => void; seeker: Seeker; set?: (p: Partial<Seeker>) => void };

/** Waits for the saved search, so the titles it already writes to start the form. */
export function Roles(props: Props) {
  const campaigns = useCampaigns();
  const track = useTrack();
  if (campaigns.isPending || track.pending) return <div aria-busy="true" className="space-y-3"><Block className="h-24" /><Block className="h-40" /></div>;
  return <RolesForm {...props} active={activeOf(campaigns.data)} track={track} />;
}

function RolesForm({ go, rail, seeker, set: setSeeker, active, track }: Props & { active: ReturnType<typeof activeOf>; track: ReturnType<typeof useTrack> }) {
  const options = track.roles(track.words.roles);
  const { workspace } = useCurrent();
  const [w, set] = useDraft<Want>(`ob.want.${workspace.id}`, { ...emptyWant(seeker.roles.length ? seeker.roles : [seeker.title || options[0]], track.writeTo), ...(active?.target_titles.length ? { titles: active.target_titles } : {}) });
  const overlap = seeker.overlap;
  const setOverlap = (v: string) => setSeeker?.({ overlap: v });
  const zone = seeker.timezone ?? "";
  // Nothing saved yet: start from the browser's own zone (the person can change it).
  useEffect(() => {
    if (!zone) {
      const found = browserZone();
      if (found) setSeeker?.({ timezone: found });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const save = useSaveSearch();
  const queryClient = useQueryClient();
  const prefs = useMutation({
    mutationFn: () => ok(client.PATCH("/api/settings/seeker-preferences", { body: { roles_sought: w.roles.slice(0, 10), geographic_focus: [...(w.arrangement === "remote" ? ["Remote"] : []), ...w.places.filter((p) => p !== "Remote")].join(", ").slice(0, 200), overlap_hours: overlap.slice(0, 80), timezone: zone, notice_period: seeker.notice.slice(0, 80) } })),
    onSuccess: (saved) => queryClient.setQueryData(["sender"], saved),
  });
  const box = useRef<HTMLFormElement>(null);
  const [errors, setErrors] = useState<{ roles?: string; titles?: string }>({});
  const [fail, setFail] = useState<string | null>(null);
  const brief = briefOf(w);
  useEffect(() => {
    rail(<BriefRail brief={brief} titles={w.titles} gaps={active?.brief_gaps} extra={narrows(w)} />);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [w, active?.brief_gaps, rail]);

  const next = (e: React.FormEvent) => {
    e.preventDefault();
    const found: typeof errors = {};
    if (!w.roles.length) found.roles = "Pick or add at least one role you want.";
    if (!w.titles.length) found.titles = "Add at least one job title to write to.";
    setErrors(found);
    if (!found.roles && found.titles) return void box.current?.querySelector<HTMLElement>('[aria-label="Job titles to write to: add"]')?.focus();
    if (found.roles) return void window.setTimeout(() => box.current?.querySelector<HTMLElement>('[aria-label="Roles: add"]')?.focus(), 0);
    setFail(null);
    const skills = seeker.skills;
    const patch = { target_titles: w.titles, icp_description: compose(w, skills), ...(active?.research_questions.length ? {} : { research_questions: track.words.questions }) };
    const name = !active || active.name === "default" ? `${workspace.name} job search`.slice(0, 120) : active.name;
    save.mutate(
      { campaign: active, patch, name },
      {
        onSuccess: () => prefs.mutate(undefined, { onSuccess: () => go(3), onError: (er) => setFail(er instanceof ApiProblem ? er.message : "We could not save your wishes just now. What you chose is still here; try again.") }),
        onError: (er) => setFail(er instanceof ApiProblem ? er.message : "We could not save your search just now. What you chose is still here; try again."),
      },
    );
  };
  const roleOptions = [...new Set([...w.roles, ...(seeker.title ? [seeker.title] : []), ...options])];
  const toggle = <K extends "sizes">(k: K, v: string) => set({ [k]: w[k].includes(v) ? w[k].filter((x) => x !== v) : [...w[k], v] } as Partial<Want>);

  return (
    <form ref={box} onSubmit={next} noValidate className="space-y-4">
      <StepTitle title="What would make a role worth it?">Define your criteria so we only surface roles and companies that fit your actual bar.</StepTitle>
      <Facet title="Roles you want" aside="Select all that apply">
        <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label="Roles you want">
          {roleOptions.slice(0, 14).map((r) => (
            <ChipToggle key={r} picked={w.roles.includes(r)} onToggle={() => (set({ roles: w.roles.includes(r) ? w.roles.filter((x) => x !== r) : [...w.roles, r] }), setErrors((o) => ({ ...o, roles: undefined })))}>
              {r}
            </ChipToggle>
          ))}
        </div>
        <ChipEditor label="Roles" values={w.roles.filter((r) => !roleOptions.slice(0, 14).includes(r))} onChange={(extra) => set({ roles: [...w.roles.filter((r) => roleOptions.slice(0, 14).includes(r)), ...extra] })} placeholder="Add a role" />
        {errors.roles && <p role="alert" className="mt-2 text-small text-error">{errors.roles}</p>}
      </Facet>
      <Facet title="Job titles to write to, best first" hint="Who we write to at each company, tried in this order. Not the role you want.">
        <ChipEditor label="Job titles to write to" values={w.titles} onChange={(titles) => (set({ titles }), setErrors((o) => ({ ...o, titles: undefined })))} placeholder="Add a title" />
        {errors.titles && <p role="alert" className="mt-2 text-small text-error">{errors.titles}</p>}
      </Facet>
      <Facet title="Where">
        <div className="space-y-4">
          <div>
            <div className="mb-1 text-small font-semibold text-ink-2">Work arrangement</div>
            <Segmented label="Work arrangement" value={w.arrangement} onChange={(v) => set({ arrangement: v })} options={[{ value: "remote", label: "Remote" }, { value: "hybrid", label: "Hybrid" }, { value: "onsite", label: "Onsite" }]} />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <TimezoneField value={zone} onChange={(z) => setSeeker?.({ timezone: z })} />
            <Field label={track.words.overlapAsk}>
              {(p) => (
                <Select {...p} value={overlap} onChange={(e) => setOverlap(e.target.value)}>
                  {[...new Set([overlap, ...overlapOptions(zone)])].map((o) => <option key={o} value={o}>{o || "Choose"}</option>)}
                </Select>
              )}
            </Field>
            <Field label="Notice period (optional)">
              {(p) => <Input {...p} value={seeker.notice} maxLength={80} placeholder="e.g. 30 days" onChange={(e) => setSeeker?.({ notice: e.target.value })} />}
            </Field>
            <div>
              <div className="mb-1 text-small font-semibold text-ink-2">Locations</div>
              <PickList label="Locations" options={track.words.places.filter((p) => p !== "Remote")} values={w.places} onChange={(v) => set({ places: v })} />
            </div>
          </div>
        </div>
      </Facet>
      <div className={track.words.asksStage || w.stages.length ? "grid gap-4 md:grid-cols-2" : "grid gap-4"}>
        {(track.words.asksStage || w.stages.length > 0) && (
          <Facet title="Company stage">
            <PickList label="Company stage" options={STAGES} values={w.stages} onChange={(v) => set({ stages: v })} />
          </Facet>
        )}
        <Facet title="Company size" hint="None picked means any size.">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Company size">
            {SIZES.map((s) => (
              <ChipToggle key={s.id} picked={w.sizes.includes(s.id)} onToggle={() => toggle("sizes", s.id)}>{s.label} <span className="font-normal text-muted">{s.hint}</span></ChipToggle>
            ))}
          </div>
        </Facet>
      </div>
      <Facet title="Salary floor" hint="Minimum base pay. Kept as a note on your search; it is not used to score companies.">
        <Input value={w.salary} onChange={(e) => set({ salary: e.target.value })} inputMode="text" placeholder="e.g. $150,000" aria-label="Salary floor" className="max-w-xs" />
      </Facet>
      <div className="grid gap-4 md:grid-cols-2">
        <Facet title="Must-haves" aside={`${w.must.length} active`}>
          <RowList label="Must-haves" icon={Check} values={w.must} onChange={(v) => set({ must: v })} placeholder={track.words.mustExample} />
        </Facet>
        <Facet title="Good signs" aside="Signals">
          <RowList label="Good signs" icon={TrendingUp} values={w.signs} onChange={(v) => set({ signs: v })} placeholder="e.g. Recently raised" />
        </Facet>
      </div>
      <Facet title="Deal-breakers" hint="We filter out companies that match these.">
        <RowList label="Deal-breakers" icon={Ban} tone="error" values={w.breakers} onChange={(v) => set({ breakers: v })} placeholder="e.g. No agencies or consultancies" />
      </Facet>
      <SaveError message={fail} />
      <StepFooter onBack={() => go(1)}>
        <Button type="submit" variant="primary" busy={save.isPending || prefs.isPending}>Continue to proof &amp; tone <ArrowRight className="size-4" aria-hidden /></Button>
      </StepFooter>
    </form>
  );
}

/** What narrows the search most, only when there is something to say. */
function narrows(w: Want) {
  const parts = [w.arrangement === "remote" ? "Remote only" : "", w.stages.length ? `Stage: ${w.stages.join(", ")}` : "", w.must.length ? `Must-have: ${w.must[0]}` : ""].filter(Boolean);
  if (!parts.length) return null;
  return (
    <div className="px-1 text-small text-ink-2">
      <div className="font-semibold text-ink">What narrows it most</div>
      <ul className="mt-1 list-disc pl-5">{parts.slice(0, 3).map((p) => <li key={p}>{p}</li>)}</ul>
    </div>
  );
}
