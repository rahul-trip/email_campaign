/** What a job seeker wants, saved as the workspace's active search, and the brief made from it. Setup and the gate share it. */
import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Ban, Check, CircleCheck, Globe2, MapPin, Sparkles, ThumbsUp, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { jobTitles } from "../../../lib/jobTitle";
import { Button, Input, Problem, Skeleton, Textarea } from "../../../ui/core";
import { CompanySize, sizeClasses, type SizeClass } from "../../../ui/CompanySize";
import { Section } from "../../../ui/sections";
import { FormField, Pills, Required, TagInput } from "./fields";
import { OVERLAP_HINT } from "./Profile";
import { compose, parse, PLACE_LABELS, placesIn, PLACES, QUESTIONS, roleGroups, SEEKER_STARTERS, STAGES, TITLE_GROUPS, type Want } from "./want";
import { PickMany, type PickGroup } from "../../../ui/PickMany";

type Search = Schemas["CampaignOut"];

const ICONS: LucideIcon[] = [Sparkles, MapPin, Globe2];

/** The job searches and the profile: what this form starts from. Setup asks for them as it opens, beside its step list. */
// Fresh for ten seconds, so the step that mounts a moment later uses the same answer (a save still reads them again).
export const searchesQuery = queryOptions({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")), staleTime: 10_000 });
export const senderQuery = queryOptions({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")) });

/** The saved search and the one way to save it: its text first, then the brief written from it. */
export function useJobSearch() {
  const queryClient = useQueryClient();
  const { workspace } = useCurrent();
  const all = useQuery(searchesQuery);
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

/** What the notes say about the next job: profile fields, saved without confirming the profile again. */
export type Prefs = { geographic_focus: string; notice_period: string; overlap_hours: string };
/** The profile as the form starts from it: the saved one, or the draft not yet saved. */
export type Seed = Prefs & { roles_sought: string[] };
const LIMITS: Record<keyof Prefs, number> = { geographic_focus: 200, notice_period: 80, overlap_hours: 80 };
const text = (value: unknown, max: number) => (typeof value === "string" ? value.trim().slice(0, max) : "");
const toSeed = (from: Record<string, unknown> | undefined): Seed => ({
  roles_sought: Array.isArray(from?.roles_sought) ? (from.roles_sought as unknown[]).map(String).slice(0, 10) : [],
  geographic_focus: text(from?.geographic_focus, LIMITS.geographic_focus),
  notice_period: text(from?.notice_period, LIMITS.notice_period),
  overlap_hours: text(from?.overlap_hours, LIMITS.overlap_hours),
});

/** What was typed and not saved yet, kept in this browser so Back, another step or a reload loses nothing. */
type Kept = { want: Want; prefs: Prefs };
const kept = {
  read(key: string): Kept | null {
    try {
      const found = JSON.parse(window.localStorage.getItem(key) ?? "null") as Kept | null;
      return found && found.want && Array.isArray(found.want.roles) && found.prefs ? found : null;
    } catch {
      return null;
    }
  },
  write(key: string, value: Kept) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* not kept */
    }
  },
  clear(key: string) {
    try {
      window.localStorage.removeItem(key);
    } catch {
      /* nothing to clear */
    }
  },
};
export const wantKey = (workspaceId: string) => `outbound.seeker-want.${workspaceId}`;

/**
 * Wait for the profile (and any refetch of it) and the saved search, so the form starts from them.
 * `onDone` continues once everything is saved. `prefs`: also ask the profile's "looking for" fields
 * (setup), starting from `seed` where given (a draft not yet saved), and save them with the search.
 * `keep`: where in this browser what is typed waits until it is saved. `onBusy`: told while a save runs.
 */
type WantProps = { s: JobSearchState; saveLabel: string; footer?: ReactNode; onDone?: () => void; prefs?: boolean; seed?: Partial<Seed>; keep?: string; onBusy?: (busy: boolean) => void };
export function WantForm(props: WantProps) {
  const profile = useQuery(senderQuery);
  // A refetch on opening is waited for (the profile may just have changed); one later never resets the form.
  const fresh = !profile.isPending && !profile.isFetching;
  const [started, setStarted] = useState(false);
  useEffect(() => {
    if (fresh && !props.s.all.isPending) setStarted(true);
  }, [fresh, props.s.all.isPending]);
  if (props.s.all.isError) return <Problem error={props.s.all.error} />;
  if (profile.isError) return <Problem error={profile.error} />;
  if (props.s.all.isPending || profile.isPending || (!started && !fresh)) return <Skeleton rows={6} />;
  const saved = toSeed(profile.data as Record<string, unknown>);
  // A saved value wins over the draft's: the person may have changed it here before.
  const seed: Seed = {
    roles_sought: saved.roles_sought.length ? saved.roles_sought : (props.seed?.roles_sought ?? []).slice(0, 10),
    geographic_focus: saved.geographic_focus || text(props.seed?.geographic_focus, LIMITS.geographic_focus),
    notice_period: saved.notice_period || text(props.seed?.notice_period, LIMITS.notice_period),
    overlap_hours: saved.overlap_hours || text(props.seed?.overlap_hours, LIMITS.overlap_hours),
  };
  const start = parse(props.s.search, profile.data as Record<string, unknown>);
  // Started from the profile, only what reads as a job title (a drafted "advisory" service is not a role to apply for).
  if (!start.roles.length) start.roles = jobTitles(seed.roles_sought);
  if (!start.where.length) start.where = placesIn(seed.geographic_focus);
  return <WantFields {...props} roles={roleGroups({ signature_title: (profile.data as Record<string, unknown>).signature_title, roles_sought: [...seed.roles_sought] })} start={start} startPrefs={{ geographic_focus: seed.geographic_focus, notice_period: seed.notice_period, overlap_hours: seed.overlap_hours }} />;
}

/** Said while the brief is written: it is one model call, and can be slow. */
const WRITING = "Writing what we look for from your answers (2 of 2). It can take up to a minute; please stay on this page.";

function WantFields({ s, saveLabel, footer, onDone, start, prefs: asking, startPrefs, keep, onBusy, roles }: Omit<WantProps, "seed"> & { start: Want; startPrefs: Prefs; roles: PickGroup[] }) {
  const queryClient = useQueryClient();
  const [held] = useState(() => (keep ? kept.read(keep) : null));
  const [want, setWant] = useState(held?.want ?? start);
  const [first] = useState(start);
  const [prefs, setPrefs] = useState(held?.prefs ?? startPrefs);
  // Kept while it differs from what is saved; dropped once saved.
  useEffect(() => {
    if (!keep) return;
    if (JSON.stringify(want) === JSON.stringify(first) && JSON.stringify(prefs) === JSON.stringify(startPrefs)) kept.clear(keep);
    else kept.write(keep, { want, prefs });
  }, [keep, want, prefs, first, startPrefs]);
  const savePrefs = useMutation({
    mutationFn: () =>
      ok(
        client.PATCH("/api/settings/seeker-preferences", {
          body: { roles_sought: want.roles, geographic_focus: prefs.geographic_focus.trim(), notice_period: prefs.notice_period.trim(), overlap_hours: prefs.overlap_hours.trim() },
        }),
      ),
    onSuccess: (saved) => queryClient.setQueryData(["sender"], saved),
  });
  const [picked, setPicked] = useState<string | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const box = useRef<HTMLFormElement>(null);
  const set = <K extends keyof Want>(key: K, value: Want[K]) => {
    setWant((old) => ({ ...old, [key]: value }));
    setErrors((old) => ({ ...old, [key]: undefined }));
  };
  // Saved, and what we look for written (or not): go on. A refused save stays here.
  const leaving = useRef(false);
  // One save at a time: a second press (a double click) before the first is seen does nothing.
  const sending = useRef(false);
  useEffect(() => {
    if (s.save.error || savePrefs.error) leaving.current = sending.current = false;
    else if (leaving.current && s.save.isSuccess && !s.saving && (s.brief.isSuccess || s.brief.isError)) {
      leaving.current = sending.current = false;
      if (keep) kept.clear(keep);
      onDone?.();
    }
  }, [s.save.error, savePrefs.error, s.save.isSuccess, s.saving, s.brief.isSuccess, s.brief.isError, onDone, keep]);
  const busy = s.saving || savePrefs.isPending;
  useEffect(() => {
    onBusy?.(busy);
  }, [busy, onBusy]);
  useEffect(() => () => onBusy?.(false), [onBusy]);
  // Seconds spent writing the brief, so a long wait visibly moves.
  const [waited, setWaited] = useState(0);
  useEffect(() => {
    if (!s.brief.isPending) return setWaited(0);
    const started = Date.now();
    const timer = window.setInterval(() => setWaited(Math.round((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [s.brief.isPending]);
  const submit = () => {
    if (sending.current || busy) return;
    const found: Errors = {};
    if (!want.roles.length) found.roles = "Add at least one role.";
    if (!want.titles.length) found.titles = "Add at least one job title to write to.";
    setErrors(found);
    if (found.roles || found.titles) {
      window.setTimeout(() => box.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus(), 0);
      return;
    }
    const searchSaved = onDone && s.ready && s.search?.icp_brief && JSON.stringify(want) === JSON.stringify(first);
    sending.current = true;
    const saveSearch = () => {
      if (searchSaved) {
        sending.current = false;
        if (keep) kept.clear(keep);
        return onDone();
      }
      leaving.current = true;
      s.brief.reset();
      s.save.mutate(want);
    };
    // The profile's part first: the search is written for the person as they are now.
    if (asking) savePrefs.mutate(undefined, { onSuccess: saveSearch, onError: () => (sending.current = false) });
    else saveSearch();
  };
  const setPref = (key: keyof Prefs, value: string) => setPrefs((old) => ({ ...old, [key]: value }));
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
      <p id="want-starters" className="text-small font-semibold text-ink">
        Start from an example <span className="font-normal text-muted">(optional: it fills the form, and you can change anything)</span>
      </p>
      <div role="group" aria-labelledby="want-starters" className="grid gap-2 @2xl:grid-cols-3">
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
        <FormField label="Roles you want" badge={<Required />} hint="The jobs you would take. Pick from the list or type your own." error={errors.roles}>
          {(field) => <PickMany {...field} value={want.roles} max={10} groups={roles} placeholder="Search roles, or type your own" onChange={(value) => set("roles", value)} />}
        </FormField>
        <Pills label="Where" hint="Pick none to look anywhere. Remote finds remote jobs." options={PLACES} labels={PLACE_LABELS} value={want.where} onChange={(value) => set("where", value)} />
        {asking && (
          <>
            <FormField label="Where you want to work, in your words" hint="Optional. Your notes say this; the places above choose where we look.">
              {(field) => <Input {...field} value={prefs.geographic_focus} maxLength={LIMITS.geographic_focus} placeholder="e.g. Remote, or a city" onChange={(event) => setPref("geographic_focus", event.target.value)} />}
            </FormField>
            <div className="grid gap-3 @lg:grid-cols-2">
              <FormField label="Notice period" hint="Optional.">
                {(field) => <Input {...field} value={prefs.notice_period} maxLength={LIMITS.notice_period} placeholder="e.g. 30 days" onChange={(event) => setPref("notice_period", event.target.value)} />}
              </FormField>
              <FormField label="Overlap hours" hint={`Optional. ${OVERLAP_HINT}.`}>
                {(field) => <Input {...field} value={prefs.overlap_hours} maxLength={LIMITS.overlap_hours} placeholder="e.g. 4 hours with UK time" onChange={(event) => setPref("overlap_hours", event.target.value)} />}
              </FormField>
            </div>
          </>
        )}
        <CompanySize value={want.sizes} onChange={(value) => set("sizes", value)} />
        <FormField label="Job titles to write to, best first" badge={<Required />} hint="Who we write to at each company, tried in this order." error={errors.titles}>
          {(field) => <PickMany {...field} value={want.titles} max={12} groups={TITLE_GROUPS} placeholder="Search titles, or type your own" onChange={(value) => set("titles", value)} />}
        </FormField>
      </div>
      <Section id="want-more" title="More filters (optional)" summary={more || "Kind of company, stage, stack, what to avoid"} defaultOpen={false}>
        <div className="space-y-3">
          <FormField label="Kind of company">
            {(field) => <Input {...field} value={want.companies} maxLength={300} placeholder="e.g. startups that build developer tools" onChange={(event) => set("companies", event.target.value)} />}
          </FormField>
          <Pills label="Company stage" hint="None means any stage." options={STAGES} value={want.stages} onChange={(value) => set("stages", value)} />
          <FormField label="Your stack">
            {(field) => <TagInput {...field} value={want.stack} placeholder="e.g. Go, PostgreSQL" onChange={(value) => set("stack", value)} />}
          </FormField>
          <FormField label="What to avoid">
            {(field) => <Input {...field} value={want.avoid} maxLength={1000} placeholder="e.g. agencies, gambling" onChange={(event) => set("avoid", event.target.value)} />}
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
      <Problem error={savePrefs.error ?? s.save.error ?? s.brief.error} />
      <div className="flex flex-wrap items-center gap-3">
        <p role="status" data-testid="want-progress" className={cx("max-w-none basis-full text-right text-small text-muted max-sm:text-left", !busy && "sr-only")}>
          {s.brief.isPending ? (
            <>
              {WRITING}
              {waited > 0 && <span className="tnum"> ({waited} s)</span>}
            </>
          ) : busy ? (
            <>
              Saving what you want (1 of 2)…
            </>
          ) : null}
        </p>
        {footer}
        {/* While saving it stays readable, says what it does, and cannot be pressed again. */}
        <Button type="submit" busy={busy} className={cx("ml-auto", busy && "cursor-progress disabled:opacity-100!")}>
          {busy ? (s.brief.isPending ? "Writing what we look for…" : "Saving…") : saveLabel}
        </Button>
      </div>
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
