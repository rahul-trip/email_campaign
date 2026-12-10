/** Settings → Sender profile: who the writer is, in every message. Saving confirms it. */
import { canonicalOverlap } from "../../lib/timezone";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { client, ok } from "../../api/client";
import { useCurrent } from "../../app/session";
import { lines, when } from "../../lib/format";
import { avoidOf, termsOf, useTrack } from "../../lib/track";
import { useSay } from "../../lib/words";
import { Block, Button, ErrorState } from "../../ui/core";
import { ChipToggle, Field, Input, Select, Textarea } from "../../ui/form";
import { TimezoneField } from "../../ui/TimezoneField";
import { Notice } from "../../ui/Notice";
import { useToast } from "../../ui/overlay";
import { DontContact, KeepPrivate } from "../../ui/PrivacyLists";
import { TrueCheck } from "../onboarding/Parts";
import { activeOf, useCampaigns } from "../onboarding/api";
import { aboutFromRoles, refusedFields, refusedKeys, withDerived } from "./profile/derive";
import { ApiProblem } from "../../api/client";
import { Details, Panel, Problem, ReadOnly, useAdmin, useViewing } from "./parts";
import { JobProfile } from "./profile/JobProfile";

type Draft = { [key: string]: unknown };
type Edits = { fields?: Draft; lists?: { [key: string]: string }; examples?: string[] };

function readEdits(key: string): Edits | null {
  try {
    const found: unknown = JSON.parse(window.localStorage.getItem(key) ?? "null");
    return found && typeof found === "object" ? (found as Edits) : null;
  } catch {
    return null;
  }
}

const SELLER_LISTS = [
  ["value_propositions", "What you offer", "One per line."],
  ["case_studies", "Proof points", "One per line, and only what you can show. The writer may quote them."],
  ["technologies", "Technologies", "One per line."],
  ["target_verticals", "Target industries", "One per line."],
] as const;
const SEEKER_LISTS = [
  ["roles_sought", "Roles you want", "One per line."],
  ["technologies", "Skills and tools", "One per line."],
  ["case_studies", "Work you can show", "One per line, and only what you can show. The writer may quote them."],
  ["target_verticals", "Industries you like", "One per line."],
  ["value_propositions", "Strengths", "One per line."],
] as const;

/** Why a privacy link cannot be saved, or null. Blank is fine; otherwise an https address. */
export function privacyProblem(value: unknown): string | null {
  const text = String(value ?? "").trim();
  if (!text) return null;
  if (text.length > 300) return "Keep the privacy link to 300 characters or fewer.";
  try {
    const url = new URL(text);
    if (url.protocol === "https:" && url.hostname.includes(".")) return null;
  } catch {
    // not an address at all: the message below says what is wanted
  }
  return "Enter the full https address, such as https://example.com/privacy.";
}

/** Customer Search: the form as it is. Job Search: sources and drafting first, the same form under them. */
export function ProfileTab() {
  const seeker = useCurrent().workspace.kind === "job_seeker";
  const admin = useAdmin();
  const viewing = useViewing();
  if (!seeker) return <ProfileForm />;
  return <JobProfile can={admin && !viewing} form={<ProfileForm embedded />} />;
}

/** `embedded`: inside Job Search's page, which says read-only once and owns the one primary button. */
function ProfileForm({ embedded = false }: { embedded?: boolean }) {
  const seeker = useCurrent().workspace.kind === "job_seeker";
  const say = useSay();
  const admin = useAdmin();
  const viewing = useViewing();
  const toast = useToast();
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")) });
  const lists = seeker ? SEEKER_LISTS : SELLER_LISTS;
  // What the person typed and has not saved, kept in this browser (only the parts they changed).
  const storeKey = `web4.profile.draft.${useCurrent().workspace.id}`;
  const [edits, setEdits] = useState<Edits | null>(() => readEdits(storeKey));
  const keep = (next: Edits | null) => {
    setEdits(next);
    try {
      if (next) window.localStorage.setItem(storeKey, JSON.stringify(next));
      else window.localStorage.removeItem(storeKey);
    } catch {
      // private windows may refuse storage: the form still works, it is just not kept
    }
  };
  const campaigns = useCampaigns();
  const given = (query.data ?? {}) as Draft;
  // A job seeker's roles, field and wish may sit only in the saved search: show them (saved with the next save).
  const stored = seeker ? withDerived(given, activeOf(campaigns.data)?.icp_description, activeOf(campaigns.data)?.target_titles ?? []) : given;
  // An older saved choice may name a zone by its old name ("Asia/Calcutta"): show the current one.
  const loaded: Draft = typeof stored.overlap_hours === "string" ? { ...stored, overlap_hours: canonicalOverlap(stored.overlap_hours) } : stored;
  const draft: Draft = { ...loaded, ...edits?.fields };
  const typed: { [key: string]: string } = {
    ...Object.fromEntries([...SELLER_LISTS, ...SEEKER_LISTS].map(([k]) => [k, ((loaded[k] as string[] | undefined) ?? []).join("\n")])),
    ...edits?.lists,
  };
  const sent = (loaded.style_examples as string[] | undefined) ?? [];
  const examples = edits?.examples ?? [0, 1, 2, 3].map((i) => sent[i] ?? "");
  // A kept draft that matches the saved profile is not "unsaved".
  const savedList = (k: string) => ((loaded[k] as string[] | undefined) ?? []).join("\n").trim();
  const differs =
    Object.entries(edits?.fields ?? {}).some(([k, v]) => JSON.stringify(v ?? "") !== JSON.stringify(loaded[k] ?? "")) ||
    Object.entries(edits?.lists ?? {}).some(([k, v]) => v.trim() !== savedList(k)) ||
    (edits?.examples ? edits.examples.map((e) => e.trim()).filter(Boolean).join("\u0000") !== sent.join("\u0000") : false);
  const setTyped = (k: string, value: string) => keep({ ...edits, lists: { ...edits?.lists, [k]: value } });
  const setExamples = (next: string[]) => keep({ ...edits, examples: next });
  const text = (key: string) => String(draft[key] ?? "");
  const set = (key: string) => (e: { target: { value: string } }) => keep({ ...edits, fields: { ...edits?.fields, [key]: e.target.value } });
  const privacy = privacyProblem(draft.privacy_url);
  const setList = (key: string, value: unknown) => keep({ ...edits, fields: { ...edits?.fields, [key]: value } });
  const { corporate, words: trackWords, quick } = useTrack();
  const avoid = avoidOf(draft.avoid_companies);
  const terms = termsOf(draft.private_terms);
  const aboutSuggestion = seeker
    ? aboutFromRoles(draft.narrative, Array.isArray(draft.roles_sought) ? (draft.roles_sought as string[]) : [], [...terms.map((t) => t.term), ...avoid.map((a) => a.name)])
    : null;
  // Kept on screen while the last term is removed and not yet saved.
  const hasTerms = termsOf(loaded.private_terms).length > 0 || terms.length > 0;
  // A job seeker ticks that it is all true before a save confirms it.
  const [sure, setSure] = useState(false);
  // Only country rules make a job seeker give a postal address: a country's footer prints it.
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")), enabled: seeker });
  const rulesOn = settings.data?.country_rules === "on";

  const save = useMutation({
    mutationFn: () => {
      if (privacy) return Promise.reject(new Error(privacy));
      const listed = Object.fromEntries(lists.map(([key]) => [key, lines(typed[key] ?? "")]));
      const years = text("years").trim() === "" ? null : Number(text("years"));
      const { avoid_proposals: _proposed, ...sendable } = draft;
      const body = {
        ...sendable,
        ...listed,
        ...(seeker ? { years: Number.isNaN(years) ? null : years } : {}),
        style_examples: examples.map((e) => e.trim()).filter(Boolean),
        ...("privacy_url" in draft ? { privacy_url: text("privacy_url").trim() } : {}),
      };
      return ok(client.PUT("/api/settings/sender-profile", { body: body as never }));
    },
    onError: (error) => {
      // What the server refused is not kept for the next visit (it would only be refused again).
      if (!(error instanceof ApiProblem) || error.status !== 422 || !edits) return;
      const refused = refusedKeys(error.fields);
      const fields = Object.fromEntries(Object.entries(edits.fields ?? {}).filter(([k]) => !refused.includes(k)));
      const lists = Object.fromEntries(Object.entries(edits.lists ?? {}).filter(([k]) => !refused.includes(k)));
      try {
        if (Object.keys(fields).length || Object.keys(lists).length || edits.examples) window.localStorage.setItem(storeKey, JSON.stringify({ ...edits, fields, lists }));
        else window.localStorage.removeItem(storeKey);
      } catch {
        // storage refused: nothing was kept anyway
      }
    },
    onSuccess: async () => {
      // the saved profile is read again first, so the old values never flash back
      await queryClient.invalidateQueries({ queryKey: ["sender"] });
      keep(null);
      for (const key of ["status", "setup"]) void queryClient.invalidateQueries({ queryKey: [key] });
      setSure(false);
      toast({ message: "Saved and confirmed." });
    },
  });

  if (query.isError) return <ErrorState onRetry={() => void query.refetch()} />;
  if (!query.data) return <Block className="h-96" />;
  const reviewed = (query.data as Draft).reviewed_at as string | undefined;
  const can = admin && !viewing;
  const off = !can;
  return (
    <>
      {!can && !embedded && <ReadOnly what="change the profile" />}
      {reviewed ? (
        <Notice tone="good" title={`Confirmed ${when(reviewed)}`}>
          Saving again confirms it again.
        </Notice>
      ) : (
        <Notice tone="warn" title="Not confirmed yet">
          {say("Emails", "Notes")} are not written until the profile is read and saved. Every statement here ends up in {say("emails", "notes")} under your name, so keep only what is true and can be shown.
        </Notice>
      )}
      {can && edits && differs && (
        <Notice tone="warn" title="Not saved yet">
          What you typed is kept in this browser until you save it.{" "}
          <Button size="sm" variant="tertiary" onClick={() => keep(null)}>
            Discard changes
          </Button>
        </Notice>
      )}
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (seeker && !sure) return;
          save.mutate();
        }}
      >
        <fieldset disabled={off || save.isPending} className="min-w-0 space-y-4">
          <Panel title={seeker ? "You" : "Who signs"} subtitle={seeker ? "Ends every note." : "Ends every email, and names the company."}>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Your name">{(p) => <Input {...p} value={text("signature_name")} onChange={set("signature_name")} />}</Field>
              <Field label={seeker ? "Your headline" : "Your title"}>{(p) => <Input {...p} value={text("signature_title")} onChange={set("signature_title")} />}</Field>
              {!seeker && (
                <>
                  <Field label="Company name">{(p) => <Input {...p} value={text("company_name")} onChange={set("company_name")} />}</Field>
                  <Field label="Website">{(p) => <Input {...p} value={text("domain")} onChange={set("domain")} />}</Field>
                  <Field label="Industry">{(p) => <Input {...p} value={text("industry")} onChange={set("industry")} />}</Field>
                  <Field label="Where you sell">{(p) => <Input {...p} value={text("geographic_focus")} onChange={set("geographic_focus")} />}</Field>
                </>
              )}
              {seeker && (
                <>
                  <Field label="Where you live">{(p) => <Input {...p} value={text("location")} onChange={set("location")} />}</Field>
                  <Field label="Years of experience" hint={text("years").trim() ? undefined : "Pick one, or type it."}>{(p) => <Input {...p} type="number" min={0} value={text("years")} onChange={set("years")} />}</Field>
                  {can && quick("years").length > 0 && (
                    <div className="flex flex-wrap gap-2 sm:col-span-2" role="group" aria-label="Years of experience: quick answers">
                      {quick("years").slice(0, 8).map((a) => <ChipToggle key={a.value} picked={text("years").trim() === a.value} onToggle={() => set("years")({ target: { value: a.value } })}>{a.label}</ChipToggle>)}
                    </div>
                  )}
                  <Field label="Notice period">{(p) => <Input {...p} value={text("notice_period")} onChange={set("notice_period")} />}</Field>
                  <Field label="Where you want to work" hint="In your words. Your notes say this.">{(p) => <Input {...p} value={text("geographic_focus")} onChange={set("geographic_focus")} />}</Field>
                  <Field label="Your field">{(p) => <Input {...p} value={text("industry")} onChange={set("industry")} />}</Field>
                  <Field label="The work you want, in one sentence" className="sm:col-span-2">{(p) => <Input {...p} value={text("mission")} onChange={set("mission")} />}</Field>
                  <TimezoneField value={text("timezone")} onChange={(z) => set("timezone")({ target: { value: z } })} />
                  <Field label={trackWords.overlapOffer}>{(p) => <Input {...p} value={text("overlap_hours")} onChange={set("overlap_hours")} />}</Field>
                  {(rulesOn || Boolean(text("postal_address"))) && (
                    <Field label="Postal address" hint="Printed in the footer where a country asks for it." className="sm:col-span-2">
                      {(p) => <Textarea {...p} rows={2} value={text("postal_address")} onChange={set("postal_address")} />}
                    </Field>
                  )}
                </>
              )}
            </div>
          </Panel>

          <Panel title="What the writer may use" subtitle="The writer draws only on these. Only true statements.">
            <div className="grid gap-3 sm:grid-cols-2">
              {!seeker && (
                <Field label="Mission" className="sm:col-span-2">
                  {(p) => <Input {...p} value={text("mission")} onChange={set("mission")} />}
                </Field>
              )}
              {lists.map(([key, label, hint]) => (
                <Field key={key} label={label} hint={hint}>
                  {(p) => <Textarea {...p} rows={4} value={typed[key] ?? ""} onChange={(e) => setTyped(key, e.target.value)} />}
                </Field>
              ))}
              {seeker && can && aboutSuggestion && (
                <div className="sm:col-span-2" data-testid="about-from-roles">
                  <Notice tone="warn" title="From your roles">
                    Your About text says &ldquo;{aboutSuggestion.was}&rdquo;, which does not match the roles you confirmed. Suggested: &ldquo;{aboutSuggestion.text}&rdquo; Nothing changes until you use it and save.{" "}
                    <Button size="sm" variant="tertiary" onClick={() => set("narrative")({ target: { value: aboutSuggestion.text } })}>
                      Use this
                    </Button>
                  </Notice>
                </div>
              )}
              <Field label={seeker ? "About you" : "About you and the company"} hint="Background, voice and what sets you apart. The writer reads all of it." className="sm:col-span-2">
                {(p) => <Textarea {...p} rows={5} value={text("narrative")} onChange={set("narrative")} />}
              </Field>
            </div>
          </Panel>

          {seeker && (corporate || avoid.length > 0 || hasTerms) && (
            <Panel title="Private" subtitle="Who not to write to, and what not to name.">
              <div className="space-y-4">
                {(corporate || avoid.length > 0) && <DontContact values={avoid} proposals={avoidOf(loaded.avoid_proposals)} onChange={(v) => setList("avoid_companies", v)} />}
                {(corporate || hasTerms) && <KeepPrivate values={terms} onChange={(v) => setList("private_terms", v)} />}
              </div>
            </Panel>
          )}

          <Panel title="How you write" subtitle={`How the ${say("emails", "notes")} sound and what you want from them.`}>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Greeting" hint="Added by code, so every message opens the same way.">
                {(p) => (
                  <Select {...p} value={text("greeting") || "Hi"} onChange={set("greeting")}>
                    <option value="Hi">Hi Jane,</option>
                    <option value="Hello">Hello Jane,</option>
                    <option value="Dear">Dear Jane,</option>
                  </Select>
                )}
              </Field>
              <Field label={`What you want from these ${say("emails", "notes")}`} hint="For example: a short call to explore working together. The closing ask follows it.">
                {(p) => <Textarea {...p} rows={2} value={text("outreach_goal")} onChange={set("outreach_goal")} />}
              </Field>
            </div>
            <Details summary={`${say("Emails", "Notes")} you have written before (optional, up to four)`} className="mt-4">
              <p className="text-small text-muted">The writer reads these for what you offer and how direct you are. They are a reference, not a template. Corrections you make while approving teach it more.</p>
              <div className="grid gap-3 sm:grid-cols-2">
                {examples.map((example, i) => (
                  <Textarea key={i} rows={5} aria-label={`Past message ${i + 1}`} value={example} placeholder={`Past message ${i + 1}`} onChange={(e) => setExamples(examples.map((old, j) => (j === i ? e.target.value : old)))} />
                ))}
              </div>
            </Details>
          </Panel>

          {!seeker && (
            <Panel title="Legal footer" subtitle="Printed at the bottom of every email, where the law of a country asks for it.">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Legal name" hint="Your company name is used when this is blank.">
                  {(p) => <Input {...p} value={text("legal_name")} onChange={set("legal_name")} />}
                </Field>
                <Field label="Contact details" hint="A way to reach you.">
                  {(p) => <Input {...p} value={text("contact_info")} onChange={set("contact_info")} />}
                </Field>
                <Field label="Postal address" hint="Optional. The US, EU and Canada expect one in cold email.">
                  {(p) => <Textarea {...p} rows={2} value={text("postal_address")} onChange={set("postal_address")} />}
                </Field>
                <Field label="Registration details" hint="Company number and where registered, for the UK footer.">
                  {(p) => <Textarea {...p} rows={2} value={text("registration_details")} onChange={set("registration_details")} />}
                </Field>
                <Field label="Privacy policy link" hint="Optional. Shown in the footer." error={privacy} className="sm:col-span-2">
                  {(p) => <Input {...p} type="url" inputMode="url" maxLength={300} placeholder="https://example.com/privacy" value={text("privacy_url")} onChange={set("privacy_url")} />}
                </Field>
              </div>
              <div className="mt-4 rounded-xl border border-line bg-surface-2 p-4">
                <div className="text-label font-semibold text-muted uppercase">Footer preview</div>
                <p className="text-small text-muted">From this profile. The server builds the real one.</p>
                <p className="mt-2 text-small whitespace-pre-wrap text-ink-2">
                  {[text("legal_name") || text("company_name"), text("contact_info"), text("postal_address"), text("registration_details"), text("privacy_url")].map((v) => v.trim()).filter(Boolean).join("\n") || "Nothing to show yet."}
                </p>
              </div>
            </Panel>
          )}
        </fieldset>
        <Problem error={save.error instanceof ApiProblem && save.error.status === 422 ? new Error(refusedFields(save.error.fields) ?? "Some of what you typed could not be saved. Check the fields and try again.") : save.error} />
        {can && (
          <div className="sticky bottom-0 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface/95 px-4 py-3 backdrop-blur">
            {seeker && <TrueCheck checked={sure} onChange={setSure} about="Saving confirms every part." />}
            <Button type="submit" variant={embedded ? "secondary" : "primary"} busy={save.isPending} disabled={Boolean(privacy) || (seeker && !sure)} disabledReason="Fix the privacy list or tick the confirmation first." aria-describedby={seeker && !sure ? "save-needs-tick" : undefined}>
              Confirm and save
            </Button>
            {seeker && !sure && (
              <p id="save-needs-tick" className="basis-full text-small text-muted">
                Tick “Everything here is true” to save.
              </p>
            )}
            {!seeker && <span className="text-small text-muted">Saving confirms that everything above is true.</span>}
          </div>
        )}
      </form>
      {can && <ProfileFile />}
    </>
  );
}

/** Fill the whole profile from a file: download the template, fill it in, upload it back. */
function ProfileFile() {
  const input = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const queryClient = useQueryClient();
  const download = useMutation({
    mutationFn: async (current: boolean) => {
      const body = await ok(client.GET("/api/settings/sender-profile/template", { params: { query: { current } } }));
      const blob = new Blob([JSON.stringify(body, null, 2) + "\n"], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = current ? "sender-profile.json" : "sender-profile-template.json";
      link.click();
      URL.revokeObjectURL(link.href);
    },
  });
  const upload = useMutation({
    mutationFn: async (file: File) => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(await file.text());
      } catch {
        throw new Error("That file is not valid JSON. Start from the downloaded template and keep its quotes and commas.");
      }
      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) throw new Error("The file must be one JSON object, like the template.");
      return ok(client.PUT("/api/settings/sender-profile", { body: parsed as never }));
    },
    onSuccess: () => {
      for (const key of ["sender", "status", "setup"]) void queryClient.invalidateQueries({ queryKey: [key] });
      toast({ message: "Profile filled in from the file and confirmed. Check each part above." });
    },
  });
  return (
    <Details summary="Fill the profile in from a file">
      <p className="text-small text-muted">Download the file, fill in every value in any editor, and upload it back. Keep the keys exactly as they are. Uploading replaces what is saved and counts as confirming the profile.</p>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" busy={download.isPending && download.variables === false} onClick={() => download.mutate(false)}>
          <Download className="size-4" aria-hidden /> Empty file
        </Button>
        <Button variant="secondary" busy={download.isPending && download.variables === true} onClick={() => download.mutate(true)}>
          <Download className="size-4" aria-hidden /> My current profile
        </Button>
        <Button variant="secondary" busy={upload.isPending} onClick={() => input.current?.click()}>
          <Upload className="size-4" aria-hidden /> Upload a file
        </Button>
        <input
          ref={input}
          type="file"
          accept="application/json,.json"
          aria-label="Profile file"
          className="sr-only"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) upload.mutate(file);
          }}
        />
      </div>
      <Problem error={download.error ?? upload.error} />
    </Details>
  );
}
