/** What a job seeker wants, saved as the workspace's active search, and the brief made from it. Setup and the gate share it. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Ban, Briefcase, Building2, Check, CircleCheck, Globe2, MapPin, Sparkles, ThumbsUp, TrendingUp, UserSearch, type LucideIcon } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { Button, Callout, Input, Problem, Skeleton, Textarea } from "../../../ui/core";
import { Section } from "../../../ui/sections";
import { FormField, Pills, TagInput } from "./fields";
import { compose, parse, PLACES, QUESTIONS, SEEKER_STARTERS, STAGES, type Want } from "./want";

type Search = Schemas["CampaignOut"];

const ICONS: LucideIcon[] = [Sparkles, MapPin, Globe2];

/** The saved search and the one way to save it: its text first, then the brief written from it. */
export function useJobSearch() {
  const queryClient = useQueryClient();
  const { workspace } = useCurrent();
  const all = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  const search = all.data?.find((c) => c.status === "active") ?? all.data?.[0];
  const ready = Boolean(search && search.target_titles.length > 0 && search.icp_description);
  const refresh = () => Promise.all(["campaigns", "setup"].map((key) => queryClient.invalidateQueries({ queryKey: [key] })));
  const brief = useMutation({
    mutationFn: (id: string) => ok(client.POST("/api/settings/campaigns/{campaign_id}/brief/regenerate", { params: { path: { campaign_id: id } } })),
    // The gate closes as soon as the setup list is read again, so that waits for the brief.
    onSettled: refresh,
  });
  const save = useMutation({
    mutationFn: async (want: Want) => {
      const body = { target_titles: want.titles, icp_description: compose(want), ...(search?.research_questions.length ? {} : { research_questions: QUESTIONS }) };
      const name = !search || search.name === "default" ? `${workspace.name} job search`.slice(0, 120) : search.name;
      return search
        ? ok(client.PATCH("/api/settings/campaigns/{campaign_id}", { params: { path: { campaign_id: search.id } }, body: { ...body, name } }))
        : ok(client.POST("/api/settings/campaigns", { body: { research_questions: QUESTIONS, ...body, name, min_fit_score: 60, cadence_days: [0, 3, 8] } }));
    },
    onSuccess: (saved) => brief.mutate(saved.id),
  });
  return { all, search, ready, save, brief, saving: save.isPending || brief.isPending };
}
export type JobSearchState = ReturnType<typeof useJobSearch>;

type Errors = { roles?: string; titles?: string };

/** Wait for the profile and the saved search, so the form starts from them. */
export function WantForm(props: { s: JobSearchState; saveLabel: string; footer?: ReactNode }) {
  const profile = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")) });
  if (props.s.all.isError) return <Problem error={props.s.all.error} />;
  if (profile.isError) return <Problem error={profile.error} />;
  if (props.s.all.isPending || profile.isPending) return <Skeleton rows={8} />;
  return <WantFields {...props} start={parse(props.s.search, profile.data as Record<string, unknown>)} />;
}

function WantFields({ s, saveLabel, footer, start }: { s: JobSearchState; saveLabel: string; footer?: ReactNode; start: Want }) {
  const [want, setWant] = useState(start);
  const [picked, setPicked] = useState<string | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const box = useRef<HTMLFormElement>(null);
  const set = <K extends keyof Want>(key: K, value: Want[K]) => {
    setWant((old) => ({ ...old, [key]: value }));
    setErrors((old) => ({ ...old, [key]: undefined }));
  };
  const submit = () => {
    const found: Errors = {};
    if (!want.roles.length) found.roles = "Add at least one role.";
    if (!want.titles.length) found.titles = "Add at least one job title to write to.";
    setErrors(found);
    if (found.roles || found.titles) window.setTimeout(() => box.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus(), 0);
    else s.save.mutate(want);
  };
  return (
    <div className="@container space-y-4">
      <div>
        <h2 className="text-heading font-semibold text-ink">Start from one of these</h2>
        <p className="text-body text-muted">One click fills the form. Nothing is saved until you press {saveLabel}.</p>
        <div className="mt-3 grid gap-3 @2xl:grid-cols-3">
          {SEEKER_STARTERS.map(({ title, line, fill }, i) => {
            const Icon = ICONS[i] ?? Sparkles;
            const on = picked === title;
            return (
              <button
                key={title}
                type="button"
                aria-pressed={on}
                onClick={() => {
                  // Roles the person already chose stay; the rest of the starter replaces what is there.
                  setWant((old) => ({ ...old, ...fill, roles: old.roles.length ? old.roles : (fill.roles ?? []) }));
                  setErrors({});
                  setPicked(title);
                }}
                className={cx("card press flex flex-col p-4 text-left transition-colors", on ? "border-primary bg-primary-soft ring-1 ring-primary" : "hover:border-line-strong hover:bg-surface-2")}
              >
                <span className="flex w-full items-center justify-between">
                  <Icon className="size-5 text-primary" aria-hidden />
                  {on && (
                    <span className="inline-flex items-center gap-1 text-body font-semibold text-primary">
                      <Check className="size-4" aria-hidden /> Filled in
                    </span>
                  )}
                </span>
                <span className="mt-2 text-body font-semibold text-ink">{title}</span>
                <span className="mt-1 text-body text-muted">{line}</span>
              </button>
            );
          })}
        </div>
      </div>
      <form
        ref={box}
        noValidate
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <Section id="want-you" title="The job" icon={<Briefcase className="size-5" />} defaultOpen>
          <div className="space-y-5">
            <FormField label="Roles you want" hint="Press Enter after each one." error={errors.roles}>
              {(field) => <TagInput {...field} value={want.roles} max={10} placeholder="Backend Engineer" onChange={(value) => set("roles", value)} />}
            </FormField>
            <FormField label="Your stack" hint={start.stack.length ? "Change it for this search if you like." : "Languages and tools you want to work with."}>
              {(field) => <TagInput {...field} value={want.stack} placeholder="Go, PostgreSQL" onChange={(value) => set("stack", value)} />}
            </FormField>
          </div>
        </Section>
        <Section id="want-companies" title="The companies" icon={<Building2 className="size-5" />} defaultOpen>
          <div className="space-y-6">
            <FormField label="Kind of company" hint="Optional. What they build, or how they work.">
              {(field) => <Input {...field} value={want.companies} maxLength={300} placeholder="Startups that build developer tools" onChange={(event) => set("companies", event.target.value)} />}
            </FormField>
            <Pills label="Company stage" hint="Pick any. None means any stage." options={STAGES} value={want.stages} onChange={(value) => set("stages", value)} />
            <Pills label="Where" hint="Pick any. None means anywhere." options={PLACES} value={want.where} onChange={(value) => set("where", value)} />
            <FormField label="What to avoid" hint="Optional. Companies like this are left out.">
              {(field) => <Textarea {...field} rows={2} value={want.avoid} maxLength={1000} placeholder="Agencies, gambling" onChange={(event) => set("avoid", event.target.value)} />}
            </FormField>
            {start.more && (
              <FormField label="Anything else" hint="Already in your job search.">
                {(field) => <Textarea {...field} rows={3} value={want.more} maxLength={4000} onChange={(event) => set("more", event.target.value)} />}
              </FormField>
            )}
          </div>
        </Section>
        <Section id="want-people" title="Who to write to" icon={<UserSearch className="size-5" />} defaultOpen>
          <FormField label="Job titles, best first" hint="Outbound looks for a person with one of these titles at each company." error={errors.titles}>
            {(field) => <TagInput {...field} value={want.titles} max={12} placeholder="CTO" onChange={(value) => set("titles", value)} />}
          </FormField>
        </Section>
        <Problem error={s.save.error} className="!text-body" />
        <div className="flex flex-wrap items-center justify-between gap-3">
          {footer}
          <Button type="submit" size="lg" variant={s.ready && s.search?.icp_brief ? "secondary" : "primary"} busy={s.saving} className="max-sm:w-full sm:ml-auto">
            {saveLabel}
          </Button>
        </div>
      </form>
    </div>
  );
}

type Brief = { summary?: string; must_haves?: { text: string }[]; buying_signals?: string[]; disqualifiers?: string[]; regions?: string[]; funding_stages?: string[] };

/** What the search will look for, as written from the person's answers. */
export function BriefView({ search, busy, error }: { search?: Search; busy: boolean; error: unknown }) {
  const brief = search?.icp_brief as Brief | null | undefined;
  const groups: [string, LucideIcon, string, string[]][] = [
    ["Must have", CircleCheck, "text-good", (brief?.must_haves ?? []).map((m) => m.text)],
    ["Good signs", ThumbsUp, "text-working", brief?.buying_signals ?? []],
    ["Leave out", Ban, "text-error", brief?.disqualifiers ?? []],
    ["Where", MapPin, "text-primary", brief?.regions ?? []],
    ["Company stage", TrendingUp, "text-primary", brief?.funding_stages ?? []],
  ];
  const shown = groups.filter(([, , , items]) => items.length > 0);
  return (
    <section aria-labelledby="brief-title" aria-busy={busy} className="card space-y-4 p-5">
      <div>
        <h2 id="brief-title" className="text-heading font-semibold text-ink">
          What we will look for
        </h2>
        <p className="text-body text-muted">Written by a model from your answers, and again each time you save them. Each company is checked against it.</p>
      </div>
      <div role="status" className="space-y-4">
        {busy ? (
          <>
            <p className="text-body text-ink-2">Writing this from your answers…</p>
            <Skeleton rows={3} />
          </>
        ) : !brief ? (
          <p className="text-body text-ink-2">It could not be written just now. Save your job search again to retry. Your answers are kept.</p>
        ) : (
          <>
            {brief.summary && <p className="text-body whitespace-pre-line text-ink">{brief.summary}</p>}
            {shown.length > 0 && (
              <div className="grid gap-5 border-t border-line pt-4 sm:grid-cols-2">
                {shown.map(([label, Icon, tint, items]) => (
                  <div key={label}>
                    <h3 className="flex items-center gap-2 text-body font-semibold text-ink">
                      <Icon className={cx("size-4 shrink-0", tint)} aria-hidden /> {label}
                    </h3>
                    <ul className="mt-1.5 list-disc space-y-1 pl-5 text-body text-ink-2 marker:text-faint">
                      {items.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
            {!brief.must_haves?.length && <Callout tone="attention">There is no must-have yet, so companies are judged loosely. Add one under Job search.</Callout>}
            <Link to="/campaigns" className="inline-block text-body font-semibold text-primary hover:underline">
              Edit every part under Job search
            </Link>
          </>
        )}
      </div>
      <Problem error={error} className="!text-body" />
    </section>
  );
}
