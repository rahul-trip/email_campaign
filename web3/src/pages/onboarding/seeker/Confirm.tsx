/**
 * Check and confirm: what the person added on What we suggest, in open fields, each with where it
 * came from. One tick and one Save: the profile first (the tick confirms it), then the job search
 * and what we look for, written from it. Nothing was saved before this.
 */
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { cx } from "../../../lib/cx";
import { Button, Input, Problem, Skeleton } from "../../../ui/core";
import { CompanySize, sizeClasses } from "../../../ui/CompanySize";
import { PickMany } from "../../../ui/PickMany";
import { FormField, Pills, Required, TagInput } from "./fields";
import { senderQuery, useJobSearch } from "./JobSearch";
import { Confirm, Fields, OwnAssistant, type ProfileKey, type SeekerProfileState } from "./Profile";
import { suggestedOptions, type SearchPart, type SuggestState } from "./Suggest";
import { ownRoles, parse, PLACE_LABELS, PLACES, TITLE_GROUPS, type Want } from "./want";

const YOU: ProfileKey[] = ["name", "signature_title", "years", "location"];
const WORK: ProfileKey[] = ["narrative", "case_studies", "technologies"];
const TIMING: ProfileKey[] = ["notice_period", "overlap_hours"];
/** The profile form's fields by the name What we suggest knows them by. */
const SUGGESTED: Partial<Record<ProfileKey, string>> = {
  name: "signature_name", signature_title: "signature_title", years: "years", location: "location", narrative: "narrative",
  case_studies: "case_studies", technologies: "technologies", roles_sought: "roles_sought", notice_period: "notice_period", overlap_hours: "overlap_hours",
}; // prettier-ignore

const WRITING = "Writing what we look for from your answers (3 of 3). It can take up to a minute; please stay on this page.";

/** The job search's part as it is saved now: where Check and confirm starts when nothing was added. */
export function useSavedSearch(): { ready: boolean; part: SearchPart; want: Want } {
  const s = useJobSearch();
  const profile = useQuery(senderQuery);
  const data = profile.data as Record<string, unknown> | undefined;
  const want = parse(s.search, data);
  const links = typeof data?.contact_info === "string" ? data.contact_info.split(/,\s*/).filter(Boolean) : [];
  // Titles are the person's choice: the usual ones are suggested, never filled in.
  return { ready: !s.all.isPending && !profile.isPending, want, part: { where: want.where, sizes: sizeClasses(s.search?.icp_brief), titles: s.search?.target_titles ?? [], companies: want.companies, avoid: want.avoid, links } };
}

const Card = ({ title, children }: { title: string; children: ReactNode }) => (
  <section aria-label={title} className="card">
    <h2 className="border-b border-line px-4 py-3 text-heading font-semibold text-ink">{title}</h2>
    <div className="space-y-3 p-4">{children}</div>
  </section>
);

export function CheckAndConfirm({ p, sg, footer, onBusy, onDone }: { p: SeekerProfileState; sg: SuggestState; footer?: ReactNode; /** Told while a save runs: leaving then would drop it. */ onBusy: (busy: boolean) => void; onDone: () => void }) {
  const s = useJobSearch();
  const saved = useSavedSearch();
  const part = sg.search ?? saved.part;
  const set = (patch: Partial<SearchPart>) => {
    sg.setSearch(patch, saved.part);
    setErrors({});
  };
  const [errors, setErrors] = useState<{ roles?: string; titles?: string }>({});
  const box = useRef<HTMLFormElement>(null);
  // One save at a time; once the search is saved and what we look for is written (or not), go on.
  const sending = useRef(false);
  const leaving = useRef(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (s.save.error) {
      leaving.current = sending.current = false;
      setSaving(false);
    } else if (leaving.current && s.save.isSuccess && !s.saving && (s.brief.isSuccess || s.brief.isError)) {
      leaving.current = sending.current = false;
      setSaving(false);
      onDone();
    }
  }, [s.save.error, s.save.isSuccess, s.saving, s.brief.isSuccess, s.brief.isError, onDone]);
  const busy = saving || p.save.isPending || s.saving;
  useEffect(() => {
    onBusy(busy);
  }, [busy, onBusy]);
  useEffect(() => () => onBusy(false), [onBusy]);
  // Opened without Next on What we suggest (the step list, an address): the fields hold what was
  // added there, which may be nothing, never the draft itself. Done once, after the draft is known.
  const filled = useRef(false);
  const ready = p.loaded && !p.waitingForDraft && saved.ready && Boolean(sg.data);
  useEffect(() => {
    if (filled.current || !ready || p.confirmedAt) return;
    filled.current = true;
    if (Object.keys(sg.picks.sent).length === 0) sg.next(saved.part);
  }, [ready]); // eslint-disable-line react-hooks/exhaustive-deps
  // Seconds spent writing what we look for, so a long wait visibly moves.
  const [waited, setWaited] = useState(0);
  useEffect(() => {
    if (!s.brief.isPending) return setWaited(0);
    const started = Date.now();
    const timer = window.setInterval(() => setWaited(Math.round((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [s.brief.isPending]);

  if (p.query.isError) return <Problem error={p.query.error} />;
  if (s.all.isError) return <Problem error={s.all.error} />;
  if (p.query.isPending || !p.loaded || !saved.ready || p.waitingForDraft) return <Skeleton rows={8} className="card p-4" />;

  // The person's own line of work, never a generic list: what What we suggest suggested, in its
  // groups, then the rest of those families; the headline first where it is a job title.
  const own = ownRoles({ signature_title: p.form.signature_title });
  const roleOptions = [
    ...(own.length ? [{ label: "From your profile", options: own.filter((r) => !p.form.roles_sought.some((v) => v.toLowerCase() === r.toLowerCase())) }] : []),
    ...suggestedOptions(sg, "roles_sought", p.form.roles_sought),
  ].filter((g) => g.options.length);
  // Titles: the usual ones for the roles wanted; the generic set only where nothing was suggested.
  const titleOptions = sg.fields.some((f) => f.key === "target_titles") ? suggestedOptions(sg, "target_titles", part.titles) : TITLE_GROUPS;
  const chip = (key: ProfileKey) => (SUGGESTED[key] ? sg.origin(SUGGESTED[key], p.form[key]) : undefined);
  const submit = async () => {
    if (sending.current || busy) return;
    const found = { roles: p.form.roles_sought.length ? undefined : "Add at least one role.", titles: part.titles.length ? undefined : "Add at least one job title to write to." };
    setErrors(found);
    if (!p.check([...YOU, ...WORK, ...TIMING]) || found.roles || found.titles) {
      window.setTimeout(() => box.current?.querySelector<HTMLElement>("[aria-invalid]")?.focus(), 0);
      return;
    }
    sending.current = true;
    setSaving(true);
    const want: Want = { ...saved.want, roles: p.form.roles_sought, stack: p.form.technologies, where: part.where, sizes: part.sizes, titles: part.titles, companies: part.companies.trim(), avoid: part.avoid.trim() };
    try {
      // The profile first: the search is written for the person as they are now.
      await p.save.mutateAsync({ contact_info: part.links.join(", "), ...(part.where.length ? { geographic_focus: part.where.join(", ") } : {}) });
      leaving.current = true;
      s.brief.reset();
      s.save.mutate(want);
    } catch {
      sending.current = false;
      setSaving(false);
    }
  };
  return (
    <form
      ref={box}
      noValidate
      className="@container space-y-3"
      data-testid="confirm"
      // Enter in a box does not save: only the button does.
      onKeyDown={(event) => {
        if (event.key === "Enter" && event.target instanceof HTMLInputElement && event.target.type !== "checkbox") event.preventDefault();
      }}
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <Card title="You">
        <Fields p={p} keys={YOU} chip={chip} />
      </Card>
      <Card title="Your work">
        <Fields p={p} keys={WORK} chip={chip} />
        <FormField label="Links" hint="Optional. Your GitHub, website or LinkedIn address." badge={sg.origin("contact_info", part.links)}>
          {(field) => <TagInput {...field} value={part.links} max={6} placeholder="e.g. https://github.com/your-username" onChange={(links) => set({ links })} />}
        </FormField>
      </Card>
      <Card title="Your job search">
        <FormField label="Roles you want" badge={chip("roles_sought") ?? <Required />} hint="The jobs you would take." error={errors.roles}>
          {(field) => (
            <PickMany
              {...field}
              value={p.form.roles_sought}
              max={10}
              groups={roleOptions}
              placeholder="Search roles, or type your own"
              onChange={(value) => {
                p.set("roles_sought", value);
                setErrors({});
              }}
            />
          )}
        </FormField>
        <FormField label="Job titles to write to, best first" badge={sg.origin("target_titles", part.titles) ?? <Required />} hint="Who we write to at each company, tried in this order." error={errors.titles}>
          {(field) => <PickMany {...field} value={part.titles} max={12} groups={titleOptions} placeholder="Search titles, or type your own" onChange={(titles) => set({ titles })} />}
        </FormField>
        <Pills label="Where to look" hint="Pick none to look anywhere. Remote finds remote jobs." options={PLACES} labels={PLACE_LABELS} value={part.where} onChange={(where) => set({ where })} badge={sg.origin("regions", part.where)} />
        <CompanySize value={part.sizes} onChange={(sizes) => set({ sizes })} badge={sg.origin("company_sizes", part.sizes)} />
        <div className="grid gap-x-4 gap-y-3 md:grid-cols-2">
          <FormField label="Kind of company" hint="Optional." badge={sg.origin("kind", part.companies)}>
            {(field) => <Input {...field} value={part.companies} maxLength={300} placeholder="e.g. startups that build developer tools" onChange={(event) => set({ companies: event.target.value })} />}
          </FormField>
          <FormField label="What to avoid" hint="Optional." badge={sg.origin("avoid", part.avoid)}>
            {(field) => <Input {...field} value={part.avoid} maxLength={1000} placeholder="e.g. agencies, gambling" onChange={(event) => set({ avoid: event.target.value })} />}
          </FormField>
        </div>
        <Fields p={p} keys={TIMING} chip={chip} />
      </Card>
      <OwnAssistant p={p} />
      <Problem error={p.save.error ?? s.save.error ?? s.brief.error} />
      <div className="sticky bottom-0 z-10 -mx-4 flex flex-wrap items-center gap-3 border-t border-line bg-bg px-4 py-3 sm:-mx-6 sm:px-6 lg:mx-0 lg:px-0" data-testid="confirm-bar">
        <p role="status" data-testid="confirm-progress" className={cx("max-w-none basis-full text-small text-muted", !busy && "sr-only")}>
          {s.brief.isPending ? (
            <>
              {WRITING}
              {waited > 0 && <span className="tnum"> ({waited} s)</span>}
            </>
          ) : s.save.isPending ? (
            "Saving your job search (2 of 3)…"
          ) : busy ? (
            "Saving your profile (1 of 3)…"
          ) : null}
        </p>
        <span className="max-sm:hidden">{footer}</span>
        <Confirm p={p} about="One save: your profile and your job search. Nothing was saved before this." />
        {/* While saving it stays readable, says what it does, and cannot be pressed again. */}
        <Button type="submit" busy={busy} className={cx("ml-auto max-sm:w-full pointer-coarse:h-11", busy && "cursor-progress disabled:opacity-100!")}>
          {busy ? (s.brief.isPending ? "Writing what we look for…" : "Saving…") : "Save and continue"}
        </Button>
      </div>
    </form>
  );
}
