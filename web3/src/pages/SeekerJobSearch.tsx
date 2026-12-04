/** A job seeker's job search: what it looks for as chips, each group changed in place, the rest under Advanced, one save bar. */
import { useMutation } from "@tanstack/react-query";
import { Pencil, Sparkles } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { lines } from "../lib/format";
import { Callout, Field, Input, Problem, SaveNote, Segmented, Textarea } from "../ui/compat";
import { CompanySize, sizeClasses, type SizeClass } from "../ui/CompanySize";
import { Button, Card, Checkbox, Chip } from "../ui/core";
import { Section } from "../ui/sections";
import { BRIEF_LISTS, CampaignSwitch, COMPANY_TYPES, criteriaFrom, criteriaText, SEEKER_BRIEF, type Brief, type CompanyType } from "./Campaigns";

type Campaign = Schemas["CampaignOut"];
type Form = Record<string, string>;

/** What is on the page itself; every other list is under Advanced. */
const GROUPS: [string, string, string?][] = [
  ["titles", "Who to write to", "One job title per line, best first."],
  ["must_haves", "Must have", "One per line. Add (3) to an essential one, (2) to one that matters."],
  ["buying_signals", "Good signs", "One per line."],
  ["disqualifiers", "Leave out", "One per line."],
  ["regions", "Where", "One per line."],
  ["segments", "Kinds of company", "One per line."],
];
const SHOWN = new Set(GROUPS.map(([key]) => key));
// A function, because this file and Campaigns.tsx use each other.
const advanced = () => BRIEF_LISTS.filter(([key]) => !SHOWN.has(key) && key !== "industry_codes");

function toForm(c: Campaign): Form {
  const brief = (c.icp_brief ?? {}) as Brief;
  return {
    name: c.name,
    titles: c.target_titles.join("\n"),
    icp: c.icp_description ?? "",
    questions: c.research_questions.join("\n"),
    min_fit: String(c.min_fit_score),
    summary: String(brief.summary ?? ""),
    company_type: String(brief.company_type ?? "any"),
    size_range: String(brief.size_range ?? ""),
    size_classes: sizeClasses(brief).join(","),
    remote: (brief as { remote?: unknown }).remote === true ? "yes" : "",
    founded_after: brief.founded_after ? String(brief.founded_after) : "",
    must_haves: criteriaText(brief.must_haves),
    ...Object.fromEntries(BRIEF_LISTS.map(([key]) => [key, ((brief[key] as string[] | undefined) ?? []).join("\n")])),
  };
}

export function JobSearchCard({ campaign, active, onSaved, tour }: { campaign: Campaign; active?: Campaign; onSaved: () => void; tour?: boolean }) {
  const [start] = useState(() => toForm(campaign));
  const [form, setForm] = useState(start);
  const [editing, setEditing] = useState<string | null>(null);
  const set = (key: string) => (e: { target: { value: string } }) => setForm((old) => ({ ...old, [key]: e.target.value }));
  const path = { params: { path: { campaign_id: campaign.id } } };
  const changed = Object.keys(form).some((key) => form[key] !== start[key]);
  const tooMany = lines(form.questions!).length > 3;
  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PATCH("/api/settings/campaigns/{campaign_id}", {
          ...path,
          body: {
            name: form.name!.trim(),
            target_titles: lines(form.titles!),
            icp_description: form.icp!.trim() || null,
            min_fit_score: Math.min(100, Math.max(0, Number(form.min_fit) || 0)),
            research_questions: lines(form.questions!),
            // No brief yet and nothing typed into one: leave it to be drafted.
            ...(campaign.icp_brief || ["summary", "must_haves", "size_classes", "remote", ...BRIEF_LISTS.map(([key]) => key)].some((key) => form[key]!.trim())
              ? {
                  icp_brief: {
                    summary: form.summary!.trim(),
                    company_type: form.company_type,
                    size_range: form.size_range!.trim(),
                    size_classes: form.size_classes!.split(",").filter(Boolean),
                    remote: form.remote === "yes",
                    founded_after: Number.parseInt(form.founded_after!, 10) || null,
                    must_haves: criteriaFrom(form.must_haves!),
                    ...Object.fromEntries(BRIEF_LISTS.map(([key]) => [key, lines(form[key]!)])),
                  },
                }
              : {}),
          },
        }),
      ),
    onSuccess: onSaved,
  });
  const draft = useMutation({ mutationFn: () => ok(client.POST("/api/settings/campaigns/{campaign_id}/brief/regenerate", path)), onSuccess: onSaved });
  const warnings = [...(campaign.title_warnings ?? []), ...(campaign.brief_gaps ?? [])];
  return (
    <div data-tour={tour ? "campaign-active" : undefined} className="space-y-3">
      <Card className="p-4" data-tour={tour ? "campaign-brief" : undefined}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="min-w-0 text-heading font-semibold text-ink [overflow-wrap:anywhere]">{campaign.name}</h2>
          <Chip tone={campaign.status === "active" ? "good" : "neutral"}>{campaign.status === "active" ? "Active" : "Paused"}</Chip>
          <span className="ml-auto flex flex-wrap gap-2">
            <Button variant="ghost" size="sm" busy={draft.isPending} disabled={changed} title="Written again from your answers" onClick={() => draft.mutate()}>
              <Sparkles className="size-4" aria-hidden /> {campaign.icp_brief ? "Draft again" : "Draft it"}
            </Button>
            <CampaignSwitch campaign={campaign} active={active} onDone={onSaved} />
          </span>
        </div>
        <Problem error={draft.error} className="mt-2" />
        {form.summary && <p className="mt-2 max-w-[80ch] text-body text-ink-2">{form.summary}</p>}
        {warnings.length > 0 && (
          <Callout tone="attention" title="Make this clearer" className="mt-3">
            <ul className="list-disc pl-4">
              {warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </Callout>
        )}
        <dl className="mt-3 divide-y divide-line border-t border-line">
          {GROUPS.map(([key, label, hint]) => {
            const items = lines(form[key]!);
            const open = editing === key;
            return (
              <div key={key} className="grid items-start gap-x-4 gap-y-1 py-2.5 max-sm:grid-cols-[minmax(0,1fr)_auto] sm:grid-cols-[140px_minmax(0,1fr)_auto]">
                <dt className="pt-1.5 text-small font-semibold text-ink sm:pt-1">{label}</dt>
                <dd className="min-w-0 max-sm:col-span-2 max-sm:row-start-2">
                  {open ? (
                    <>
                      <Textarea autoFocus aria-label={label} rows={Math.max(2, items.length + 1)} value={form[key]} onChange={set(key)} className="[field-sizing:content]" />
                      <p className="mt-1 text-small text-muted">{hint}</p>
                    </>
                  ) : items.length ? (
                    <ul className="flex flex-wrap gap-1.5">
                      {items.map((item) => (
                        <li key={item} className="rounded-lg bg-surface-3 px-2 py-0.5 text-small text-ink-2 [overflow-wrap:anywhere]">
                          {item.replace(/\s*\([1-3]\)$/, "")}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <span className="text-small text-muted">Any</span>
                  )}
                  {key === "regions" && (
                    <div className="mt-2">
                      <Checkbox label="Remote roles" checked={form.remote === "yes"} onChange={(on) => setForm((old) => ({ ...old, remote: on ? "yes" : "" }))} />
                    </div>
                  )}
                </dd>
                <dd className="max-sm:col-start-2 max-sm:row-start-1">
                  <Button variant="ghost" size="sm" aria-expanded={open} aria-label={open ? `Close ${label}` : `Edit ${label}`} onClick={() => setEditing(open ? null : key)}>
                    {open ? "Close" : <Pencil className="size-3.5" aria-hidden />}
                  </Button>
                </dd>
              </div>
            );
          })}
        </dl>
        {/* A border on the fieldset itself would run through its legend. */}
        <div className="border-t border-line pt-3">
          <CompanySize value={form.size_classes!.split(",").filter(Boolean) as SizeClass[]} onChange={(sizes) => setForm((old) => ({ ...old, size_classes: sizes.join(",") }))} />
        </div>
      </Card>
      <Section id={`advanced-${campaign.id}`} title="Advanced" summary={`Minimum fit ${form.min_fit}`} defaultOpen={false}>
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Name">
            <Input value={form.name} onChange={set("name")} />
          </Field>
          <Field label="Minimum fit score" hint="Companies below it are left out, except those you add.">
            <Input type="number" min={0} max={100} value={form.min_fit} onChange={set("min_fit")} className="w-24" />
          </Field>
          <Field label="In short" className="md:col-span-2">
            <Textarea rows={3} value={form.summary} onChange={set("summary")} />
          </Field>
          <Field label="In your own words" className="md:col-span-2">
            <Textarea rows={3} value={form.icp} onChange={set("icp")} />
          </Field>
          <Field label="Research questions" hint={tooMany ? "At most 3 questions." : "Up to 3, one per line."}>
            <Textarea rows={3} value={form.questions} onChange={set("questions")} />
          </Field>
          <Field label="Size and age">
            <div className="flex flex-wrap gap-2">
              <Input aria-label="Size" value={form.size_range} onChange={set("size_range")} placeholder="10-200 employees" className="w-44" />
              <Input aria-label="Founded after" type="number" value={form.founded_after} onChange={set("founded_after")} placeholder="2015" className="w-24" />
            </div>
          </Field>
          <Field label="Kind of company" className="md:col-span-2">
            <Segmented label="Kind of company" value={form.company_type as CompanyType} options={COMPANY_TYPES} onChange={(kind: CompanyType) => setForm((old) => ({ ...old, company_type: kind }))} />
          </Field>
          {advanced().map(([key, label, hint]) => (
            <Field key={key} label={SEEKER_BRIEF[key]?.[0] ?? label} hint={SEEKER_BRIEF[key]?.[1] ?? hint}>
              <Textarea rows={3} value={form[key]} onChange={set(key)} />
            </Field>
          ))}
        </div>
      </Section>
      {changed && (
        <div className="card sticky bottom-0 z-10 flex flex-wrap items-center gap-3 px-4 py-2.5">
          <span className="flex-1 text-small text-muted">Not saved yet.</span>
          <SaveNote mutation={save} done="Saved." />
          <Button variant="ghost" onClick={() => setForm(start)}>
            Undo
          </Button>
          <Button busy={save.isPending} disabled={!form.name!.trim() || tooMany} onClick={() => save.mutate()}>
            Save
          </Button>
        </div>
      )}
    </div>
  );
}
