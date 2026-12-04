/** What a job seeker wants, saved as the workspace's active search, and the brief made from it. Setup and the gate share it. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Ban, Check, CircleCheck, Globe2, MapPin, Sparkles, ThumbsUp, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { Button, Input, Problem, Skeleton, Textarea } from "../../../ui/core";
import { CompanySize, sizeClasses, type SizeClass } from "../../../ui/CompanySize";
import { Section } from "../../../ui/sections";
import { FormField, Pills, TagInput } from "./fields";
import { compose, parse, PLACE_LABELS, PLACES, QUESTIONS, SEEKER_STARTERS, STAGES, type Want } from "./want";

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
    // Sizes and remote are the person's own choices: a brief written again keeps them.
    mutationFn: async ({ id, sizes, remote }: { id: string; sizes: SizeClass[]; remote: boolean }) => {
      const path = { params: { path: { campaign_id: id } } };
      const written = await ok(client.POST("/api/settings/campaigns/{campaign_id}/brief/regenerate", path));
      const brief = written.icp_brief as { remote?: unknown } | null | undefined;
      if (!brief || (sizeClasses(brief).join() === sizes.join() && Boolean(brief.remote) === remote)) return written;
      return ok(client.PATCH("/api/settings/campaigns/{campaign_id}", { ...path, body: { icp_brief: { ...brief, size_classes: sizes, remote } } }));
    },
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
    onSuccess: (saved, want) => brief.mutate({ id: saved.id, sizes: want.sizes, remote: want.where.includes("Remote") }),
  });
  return { all, search, ready, save, brief, saving: save.isPending || brief.isPending };
}
export type JobSearchState = ReturnType<typeof useJobSearch>;

type Errors = { roles?: string; titles?: string };

/** Wait for the profile and the saved search, so the form starts from them. `onDone` continues once everything is saved. */
export function WantForm(props: { s: JobSearchState; saveLabel: string; footer?: ReactNode; onDone?: () => void }) {
  const profile = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")) });
  if (props.s.all.isError) return <Problem error={props.s.all.error} />;
  if (profile.isError) return <Problem error={profile.error} />;
  if (props.s.all.isPending || profile.isPending) return <Skeleton rows={6} />;
  return <WantFields {...props} start={parse(props.s.search, profile.data as Record<string, unknown>)} />;
}

function WantFields({ s, saveLabel, footer, onDone, start }: { s: JobSearchState; saveLabel: string; footer?: ReactNode; onDone?: () => void; start: Want }) {
  const [want, setWant] = useState(start);
  const [first] = useState(start);
  const [picked, setPicked] = useState<string | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const box = useRef<HTMLFormElement>(null);
  const set = <K extends keyof Want>(key: K, value: Want[K]) => {
    setWant((old) => ({ ...old, [key]: value }));
    setErrors((old) => ({ ...old, [key]: undefined }));
  };
  // Saved, and what we look for written (or not): go on. A refused save stays here.
  const leaving = useRef(false);
  useEffect(() => {
    if (s.save.error) leaving.current = false;
    else if (leaving.current && s.save.isSuccess && !s.saving && (s.brief.isSuccess || s.brief.isError)) {
      leaving.current = false;
      onDone?.();
    }
  }, [s.save.error, s.save.isSuccess, s.saving, s.brief.isSuccess, s.brief.isError, onDone]);
  const submit = () => {
    const found: Errors = {};
    if (!want.roles.length) found.roles = "Add at least one role.";
    if (!want.titles.length) found.titles = "Add at least one job title to write to.";
    setErrors(found);
    if (found.roles || found.titles) window.setTimeout(() => box.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus(), 0);
    else if (onDone && s.ready && s.search?.icp_brief && JSON.stringify(want) === JSON.stringify(first)) onDone();
    else {
      leaving.current = true;
      s.brief.reset();
      s.save.mutate(want);
    }
  };
  const more = [want.companies, want.stages.join(", "), want.stack.join(", "), want.avoid && `not ${want.avoid}`].filter(Boolean).join(" · ");
  return (
    <form
      ref={box}
      noValidate
      className="@container space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <div role="group" aria-label="Start from one of these" className="grid gap-2 @2xl:grid-cols-3">
        {SEEKER_STARTERS.map(({ title, line, fill }, i) => {
          const Icon = ICONS[i] ?? Sparkles;
          const on = picked === title;
          return (
            <button
              key={title}
              type="button"
              aria-pressed={on}
              title={line}
              onClick={() => {
                // Roles the person already chose stay; the rest of the starter replaces what is there.
                setWant((old) => ({ ...old, ...fill, roles: old.roles.length ? old.roles : (fill.roles ?? []) }));
                setErrors({});
                setPicked(title);
              }}
              className={cx("card press flex items-center gap-2.5 px-3 py-2.5 text-left text-small font-semibold transition-colors", on ? "border-primary bg-primary-soft" : "hover:border-line-strong hover:bg-surface-2")}
            >
              {on ? <Check className="size-4 shrink-0 text-primary" aria-label="Filled in:" /> : <Icon className="size-4 shrink-0 text-primary" aria-hidden />}
              <span className="text-ink">{title}</span>
            </button>
          );
        })}
      </div>
      <div className="card space-y-3 p-4">
        <FormField label="Roles you want" error={errors.roles}>
          {(field) => <TagInput {...field} value={want.roles} max={10} placeholder="Backend Engineer" onChange={(value) => set("roles", value)} />}
        </FormField>
        <Pills label="Where" hint="None means anywhere. Remote finds remote roles." options={PLACES} labels={PLACE_LABELS} value={want.where} onChange={(value) => set("where", value)} />
        <CompanySize value={want.sizes} onChange={(value) => set("sizes", value)} />
        <FormField label="Job titles to write to, best first" error={errors.titles}>
          {(field) => <TagInput {...field} value={want.titles} max={12} placeholder="CTO" onChange={(value) => set("titles", value)} />}
        </FormField>
      </div>
      <Section id="want-more" title="More filters" summary={more || "Kind, stage, stack, what to avoid"} defaultOpen={false}>
        <div className="space-y-3">
          <FormField label="Kind of company">
            {(field) => <Input {...field} value={want.companies} maxLength={300} placeholder="Startups that build developer tools" onChange={(event) => set("companies", event.target.value)} />}
          </FormField>
          <Pills label="Company stage" hint="None means any stage." options={STAGES} value={want.stages} onChange={(value) => set("stages", value)} />
          <FormField label="Your stack">
            {(field) => <TagInput {...field} value={want.stack} placeholder="Go, PostgreSQL" onChange={(value) => set("stack", value)} />}
          </FormField>
          <FormField label="What to avoid">
            {(field) => <Input {...field} value={want.avoid} maxLength={1000} placeholder="Agencies, gambling" onChange={(event) => set("avoid", event.target.value)} />}
          </FormField>
          {start.more && (
            <FormField label="Anything else">
              {(field) => <Textarea {...field} rows={3} value={want.more} maxLength={4000} onChange={(event) => set("more", event.target.value)} />}
            </FormField>
          )}
        </div>
      </Section>
      {s.search?.icp_brief && (
        <Section id="want-brief" title="See what we look for" summary={String((s.search.icp_brief as { summary?: string }).summary ?? "Written from your answers")} defaultOpen={false}>
          <BriefView search={s.search} />
        </Section>
      )}
      <Problem error={s.save.error ?? s.brief.error} />
      <div className="flex flex-wrap items-center gap-3">
        {footer}
        <Button type="submit" busy={s.saving} className="ml-auto">
          {saveLabel}
        </Button>
      </div>
      {s.saving && (
        <p role="status" className="text-right text-small text-muted">
          Writing what we look for…
        </p>
      )}
    </form>
  );
}

type Brief = { summary?: string; must_haves?: { text: string }[]; buying_signals?: string[]; disqualifiers?: string[]; regions?: string[]; funding_stages?: string[] };

/** What the search will look for, as written from the person's answers. */
export function BriefView({ search }: { search: Search }) {
  const brief = (search.icp_brief ?? {}) as Brief;
  const groups: [string, LucideIcon, string, string[]][] = [
    ["Must have", CircleCheck, "text-good", (brief.must_haves ?? []).map((m) => m.text)],
    ["Good signs", ThumbsUp, "text-working", brief.buying_signals ?? []],
    ["Leave out", Ban, "text-error", brief.disqualifiers ?? []],
  ];
  return (
    <div className="space-y-3">
      {brief.summary && <p className="text-body whitespace-pre-line text-ink-2">{brief.summary}</p>}
      <div className="grid gap-4 sm:grid-cols-3">
        {groups
          .filter(([, , , items]) => items.length > 0)
          .map(([label, Icon, tint, items]) => (
            <div key={label}>
              <h3 className="flex items-center gap-1.5 text-small font-semibold text-ink">
                <Icon className={cx("size-4 shrink-0", tint)} aria-hidden /> {label}
              </h3>
              <ul className="mt-1 space-y-1 text-small text-ink-2">
                {items.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ))}
      </div>
      <Link to="/campaigns" className="inline-block text-small font-semibold text-primary hover:underline">
        Change any of it
      </Link>
    </div>
  );
}
