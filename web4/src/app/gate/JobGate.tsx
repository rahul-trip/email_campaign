/**
 * Job Search: "What are you looking for?". While the résumé or the profile is still open it names
 * that setup step instead; after that it is the form web3's gate had, and saves the same things.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronDown } from "lucide-react";
import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ApiProblem, client, ok } from "../../api/client";
import { cx } from "../../lib/cx";
import { useTrack } from "../../lib/track";
import { useMode } from "../../mode/ModeContext";
import { isDone, itemsOf } from "../../pages/onboarding/api";
import { resumeStep } from "../../pages/onboarding/job/Flow";
import { PickList } from "../../pages/onboarding/Parts";
import { Block, Button, Card, PageHeader } from "../../ui/core";
import { ChipEditor, ChipToggle, Field, Input, Textarea } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { useToast } from "../../ui/overlay";
import { useCurrent, useIsAdmin } from "../session";
import { existingOf, Paused } from "./shared";
import { withStartups } from "../../lib/words";
import { ChipPicker } from "./ChipPicker";
import type { GateData } from "./useGate";
import {
  compose,
  PLACE_LABELS,
  SEEKER_STARTERS,
  SIZES,
  sizesOf,
  STAGES,
  startOf,
  type Want,
} from "./want";

/** web4's setup steps that can still be ahead of this form. */
const STEP_NAMES = ["Résumé", "Target roles"];

export function JobGate({ data }: { data: GateData }) {
  const admin = useIsAdmin();
  const items = itemsOf(data.items);
  const ready =
    isDone(items, "sources") && isDone(items, "profile", "signature");
  const existing = existingOf(data);
  const track = useTrack();
  const paused = existing && existing.status !== "active";
  const untouched =
    !existing ||
    (!paused && !existing.icp_description?.trim() && !existing.icp_brief);
  const step = Math.min(resumeStep(data.items), STEP_NAMES.length);
  return (
    <div className="max-w-5xl">
      <PageHeader
        title="What are you looking for?"
        subtitle={
          ready
            ? `Your profile is confirmed. Say which jobs you want and who to write to.${untouched ? " Nothing is searched until you save." : ""}`
            : undefined
        }
      />
      {paused && <Paused name={existing.name} />}
      {ready && track.pending ? (
        <Block className="h-96" />
      ) : ready ? (
        <WantForm data={data} track={track} />
      ) : !admin ? (
        // The résumé and the profile are the admin's to write.
        <Notice title="An admin has to set this up">
          This workspace has no job search yet.
        </Notice>
      ) : (
        <p className="rounded-xl border border-line-strong bg-surface-2 px-5 py-3 text-body text-ink">
          Finish setting up first: Step {step} of 5, {STEP_NAMES[step - 1]} —{" "}
          <Link
            to="/onboarding"
            search={{ step } as never}
            className="font-semibold text-primary-on-soft underline"
          >
            Open step {step}
          </Link>
        </p>
      )}
    </div>
  );
}

type Errors = { roles?: string; titles?: string };

function WantForm({ data, track }: { data: GateData; track: ReturnType<typeof useTrack> }) {
  const { workspace } = useCurrent();
  const { words } = useMode();
  const admin = useIsAdmin();
  const toast = useToast();
  const queryClient = useQueryClient();
  const search = existingOf(data);
  const [start] = useState(() => startOf(search, data.profile, track.writeTo, track.words.places));
  const [want, setWant] = useState<Want>(start);
  const startupWords = withStartups({ ...track.words, titleOptions: track.titleOptions, titleGroups: track.titleGroups }, want.sizes.includes("startup"), track.corporate);
  const [errors, setErrors] = useState<Errors>({});
  const [open, setOpen] = useState(false);
  const [writing, setWriting] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const more = useId();
  const set = <K extends keyof Want>(key: K, value: Want[K]) => {
    setWant((old) => ({ ...old, [key]: value }));
    setErrors((old) => ({ ...old, [key]: undefined }));
  };

  const save = useMutation({
    mutationFn: async () => {
      // The notes read the roles from the profile. Only an admin may write it.
      if (admin)
        queryClient.setQueryData(
          ["sender"],
          await ok(
            client.PATCH("/api/settings/seeker-preferences", {
              body: { roles_sought: want.roles.slice(0, 10) },
            }),
          ),
        );
      const body = {
        target_titles: want.titles,
        icp_description: compose(want),
        ...(search?.research_questions.length
          ? {}
          : { research_questions: track.words.questions }),
      };
      const name =
        !search || search.name === "default"
          ? `${workspace.name} job search`.slice(0, 120)
          : search.name;
      const saved = search
        ? await ok(
            client.PATCH("/api/settings/campaigns/{campaign_id}", {
              params: { path: { campaign_id: search.id } },
              body: { ...body, name },
            }),
          )
        : await ok(
            client.POST("/api/settings/campaigns", {
              body: {
                research_questions: track.words.questions,
                ...body,
                name,
                min_fit_score: 60,
                cadence_days: [0, 3, 8],
              },
            }),
          );
      // Then the brief written from it. Sizes and remote are the person's own choices, so they are put back.
      setWriting(true);
      try {
        const path = { params: { path: { campaign_id: saved.id } } };
        const written = await ok(
          client.POST(
            "/api/settings/campaigns/{campaign_id}/brief/regenerate",
            path,
          ),
        );
        const brief = written.icp_brief as
          { remote?: unknown } | null | undefined;
        const remote = want.where.includes("Remote");
        if (
          brief &&
          (sizesOf(brief).join() !==
            sizesOf({ size_classes: want.sizes }).join() ||
            Boolean(brief.remote) !== remote)
        )
          await ok(
            client.PATCH("/api/settings/campaigns/{campaign_id}", {
              ...path,
              body: {
                icp_brief: {
                  ...brief,
                  size_classes: sizesOf({ size_classes: want.sizes }),
                  remote,
                },
              },
            }),
          );
        return { saved, briefed: true };
      } catch {
        return { saved, briefed: false };
      }
    },
    onSuccess: ({ saved, briefed }) => {
      const message =
        saved.status !== "active"
          ? `Saved. ${saved.name} is still paused.`
          : briefed
            ? "Job search saved"
            : `Saved. Finish the brief in ${words.criteria}.`;
      toast({ message });
    },
    // The gate closes when the setup list is read again, so that waits for the brief.
    onSettled: () => {
      setWriting(false);
      for (const key of ["campaigns", "setup"])
        void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (save.isPending) return;
    const found: Errors = {
      roles: want.roles.length ? undefined : "Add at least one role.",
      titles: want.titles.length
        ? undefined
        : "Add at least one job title to write to.",
    };
    setErrors(found);
    if (found.roles || found.titles) {
      window.setTimeout(
        () =>
          form.current
            ?.querySelector<HTMLElement>('[aria-invalid="true"]')
            ?.focus(),
        0,
      );
      return;
    }
    save.mutate();
  };

  const offered = track.words.places;
  const places = [...offered, ...want.where.filter((p) => !offered.includes(p))];
  const stages = [...STAGES, ...want.stages.filter((s) => !STAGES.includes(s))];
  const toggle = (list: string[], v: string) =>
    list.includes(v) ? list.filter((x) => x !== v) : [...list, v];

  const [example, setExample] = useState<string | null>(null);
  return (
    <>
      <div className="mb-4" hidden={track.corporate}>
        <div className="mb-2 text-small font-semibold text-ink-2">
          Start from an example{" "}
          <span className="font-normal text-muted">
            (optional: it fills the form, and you can change anything)
          </span>
        </div>
        <div className="flex flex-wrap gap-2">
          {SEEKER_STARTERS.map((x) => (
            <span key={x.title} title={x.line}>
              <ChipToggle
                picked={example === x.title}
                onToggle={() => (
                  setExample(x.title),
                  setWant((old) => ({
                    ...old,
                    ...x.fill,
                    roles: [
                      ...new Set([...old.roles, ...(x.fill.roles ?? [])]),
                    ].slice(0, 10),
                  }))
                )}
              >
                {x.title}
              </ChipToggle>
            </span>
          ))}
        </div>
      </div>
      <Card>
        <form ref={form} onSubmit={submit} noValidate>
          <div className="divide-y divide-line">
            <Part
              title="Roles you want"
              required
              hint="The jobs you would take."
              error={errors.roles}
            >
              {(p) => (
                <ChipPicker
                  {...p}
                  values={want.roles}
                  onChange={(v) => set("roles", v)}
                  options={track.roles(track.words.gateRoles)}
                  max={10}
                  placeholder="Search roles, or type your own"
                />
              )}
            </Part>
            <Part title="Where" hint="Pick none to look anywhere.">
              {(p) => (
                <div
                  role="group"
                  aria-labelledby={p.labelId}
                  aria-describedby={p["aria-describedby"]}
                  className="flex flex-wrap gap-2"
                >
                  {places.map((place) => (
                    <ChipToggle
                      key={place}
                      picked={want.where.includes(place)}
                      onToggle={() => set("where", toggle(want.where, place))}
                    >
                      {PLACE_LABELS[place] ?? place}
                    </ChipToggle>
                  ))}
                </div>
              )}
            </Part>
            <Part
              title="Job titles to write to, best first"
              required
              hint="Who we write to at each company, tried in this order."
              error={errors.titles}
            >
              {(p) => (
                <ChipPicker
                  {...p}
                  ordered
                  values={want.titles}
                  onChange={(v) => set("titles", v)}
                  options={startupWords.titleOptions}
                  groups={startupWords.titleGroups}
                  max={12}
                  placeholder="Search titles, or type your own"
                />
              )}
            </Part>
            <div className="px-5 py-3 sm:px-7">
              <h2>
                <button
                  type="button"
                  aria-expanded={open}
                  aria-controls={more}
                  onClick={() => setOpen(!open)}
                  className="flex min-h-11 w-full items-center justify-between gap-3 text-left text-heading font-semibold text-ink"
                >
                  More about the companies (optional)
                  <ChevronDown
                    className={cx(
                      "size-5 shrink-0 text-ink-2 transition-transform duration-150",
                      open && "rotate-180",
                    )}
                    aria-hidden
                  />
                </button>
              </h2>
              <div id={more} hidden={!open} className="space-y-5 pt-2 pb-3">
                <Field label="Kind of company">
                  {(p) => (
                    <Input
                      {...p}
                      value={want.companies}
                      maxLength={300}
                      onChange={(e) => set("companies", e.target.value)}
                      placeholder={track.corporate ? "e.g. global capability centres" : "e.g. startups that build developer tools"}
                    />
                  )}
                </Field>
                <Group label="Company size" hint="None picked means any size.">
                  <div className="flex flex-wrap gap-2">
                    {SIZES.map((s) => (
                      <ChipToggle
                        key={s.id}
                        picked={want.sizes.includes(s.id)}
                        onToggle={() => set("sizes", toggle(want.sizes, s.id))}
                      >
                        {s.label}{" "}
                        <span className="font-normal text-muted">{s.hint}</span>
                      </ChipToggle>
                    ))}
                  </div>
                </Group>
                {(track.words.asksStage || want.stages.length > 0) && (
                  <Group
                    label="Company stage"
                    hint="None picked means any stage."
                  >
                    <PickList
                      label="Company stage"
                      options={stages}
                      values={want.stages}
                      onChange={(v) => set("stages", v)}
                    />
                  </Group>
                )}
                <Group label={track.words.yourSkills}>
                  <ChipEditor
                    label={track.words.yourSkills}
                    values={want.stack}
                    onChange={(v) => set("stack", v)}
                    placeholder="Add"
                  />
                </Group>
                <Field label="What to avoid">
                  {(p) => (
                    <Input
                      {...p}
                      value={want.avoid}
                      maxLength={1000}
                      onChange={(e) => set("avoid", e.target.value)}
                      placeholder="e.g. agencies, gambling"
                    />
                  )}
                </Field>
                {start.more && (
                  <Field label="Anything else">
                    {(p) => (
                      <Textarea
                        {...p}
                        rows={3}
                        value={want.more}
                        maxLength={4000}
                        onChange={(e) => set("more", e.target.value)}
                      />
                    )}
                  </Field>
                )}
              </div>
            </div>
          </div>
          <div className="rounded-b-[inherit] border-t border-line bg-surface-2 px-5 py-4 sm:px-7">
            {save.isError && (
              <Notice tone="error" title="Not saved" className="mb-3">
                {save.error instanceof ApiProblem
                  ? save.error.message
                  : "Something went wrong. What you chose is still here; try again."}
              </Notice>
            )}
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
              <Button type="submit" variant="primary" busy={save.isPending}>
                Save my search
              </Button>
              <span role="status" className="text-small text-ink-2">
                {writing
                  ? "Writing what we look for. It can take up to a minute."
                  : `You can change it later in ${words.criteria}.`}
              </span>
            </div>
          </div>
        </form>
      </Card>
    </>
  );
}

type PartProps = {
  id: string;
  labelId: string;
  "aria-describedby": string;
  "aria-invalid"?: boolean;
};

/** One question of the form: its heading, the control, and a hint or the error under it. */
function Part({
  title,
  required,
  hint,
  error,
  children,
}: {
  title: string;
  required?: boolean;
  hint: string;
  error?: string;
  children: (props: PartProps) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="px-5 py-5 sm:px-7">
      <div className="mb-3 flex flex-wrap items-center gap-2.5">
        <h2 id={`${id}-label`} className="text-heading font-semibold text-ink">
          <label htmlFor={id}>{title}</label>
        </h2>
        {required && (
          <span className="rounded-full bg-surface-2 px-2.5 py-0.5 text-label font-semibold text-ink-2">
            Required
          </span>
        )}
      </div>
      {children({
        id,
        labelId: `${id}-label`,
        "aria-describedby": `${id}-note`,
        "aria-invalid": error ? true : undefined,
      })}
      <p
        id={`${id}-note`}
        role={error ? "alert" : undefined}
        className={cx(
          "mt-2 text-small",
          error ? "font-medium text-error" : "text-ink-2",
        )}
      >
        {error ?? hint}
      </p>
    </div>
  );
}

function Group({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div>
      <div className="mb-1.5 text-small font-semibold text-ink-2">{label}</div>
      {children}
      {hint && <p className="mt-1 text-small text-muted">{hint}</p>}
    </div>
  );
}
