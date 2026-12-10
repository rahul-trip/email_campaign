import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileSpreadsheet, Plus, SearchCheck, Upload } from "lucide-react";
import { useState } from "react";
import { asUpload, client, multipart, ok, type Schemas } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { words as plain } from "../lib/format";
import { useUsage } from "../lib/usage";
import { useMode } from "../mode/ModeContext";
import { Block, Button, Card, Empty, ErrorState, PageHeader } from "../ui/core";
import { Field, Input, Select, Switch, Textarea } from "../ui/form";
import { Tabs } from "../ui/nav";
import { Notice } from "../ui/Notice";
import { useToast } from "../ui/overlay";
import { problemText } from "./finding/common";
import { Report } from "./finding/Report";
import { StartNow } from "./finding/StartNow";
import { useUrlParam } from "./finding/useUrlParam";

type Tab = "add" | "upload" | "confirm";
const TABS = ["add", "upload", "confirm"] as const;

/** What a person typed into the one field: an email, a LinkedIn profile, a website, or a company name. */
export function parseAnchor(text: string): Pick<Schemas["TargetIn"], "website" | "company" | "email" | "linkedin"> {
  const v = text.trim();
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) return { email: v };
  if (/linkedin\.com\//i.test(v)) return { linkedin: v };
  if (/^(https?:\/\/)?[^\s/]+\.[a-z]{2,}(\/\S*)?$/i.test(v)) return { website: v };
  return { company: v };
}

const invalidate = (queryClient: ReturnType<typeof useQueryClient>) => {
  for (const key of ["waiting", "companies", "status", "usage"]) void queryClient.invalidateQueries({ queryKey: [key] });
};

export function TargetsPage() {
  const { words } = useMode();
  const waiting = useQuery({ queryKey: ["waiting"], queryFn: () => ok(client.GET("/api/targets/waiting")) });
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  const [tab, setTab] = useUrlParam<Tab>("tab", "add", TABS);
  const n = waiting.data?.length ?? 0;
  const readOnly = isViewing(useCurrent().workspace);
  return (
    <>
      <PageHeader title={`Add ${words.records.toLowerCase()}`} subtitle={`One at a time from whatever you know, or a whole list. The ones you add are researched within 15 minutes.`} />
      <div className="space-y-5">
        {readOnly && <Notice tone="info" title="Read-only access">Nothing can be added or changed from here.</Notice>}
        <CreditWait readOnly={readOnly} />
        <Tabs label="Ways to add" value={tab} onChange={setTab} tabs={[{ value: "add", label: `Add one ${words.record.toLowerCase()}` }, { value: "upload", label: "Upload a list" }, { value: "confirm", label: "Websites to confirm", count: n || undefined }]} />
        {/* A disabled fieldset switches off every field and button inside it; the tabs stay usable. */}
        <fieldset disabled={readOnly} title={readOnly ? "Read-only access" : undefined} className="min-w-0">
          {tab === "add" && <AddOne campaigns={campaigns.data ?? []} />}
          {tab === "upload" && <UploadList campaigns={campaigns.data ?? []} />}
          {tab === "confirm" && <Confirm waiting={waiting} />}
        </fieldset>
      </div>
    </>
  );
}

function CampaignPick({ campaigns, value, onChange }: { campaigns: Schemas["CampaignOut"][]; value: string; onChange: (v: string) => void }) {
  const { words } = useMode();
  if (campaigns.length < 2) return null;
  return (
    <Field label={words.criteria}>
      {(p) => (
        <Select {...p} value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">The active one</option>
          {campaigns.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
      )}
    </Field>
  );
}

function AddOne({ campaigns }: { campaigns: Schemas["CampaignOut"][] }) {
  const { words } = useMode();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [text, setText] = useState("");
  const EMPTY = { website: "", email: "", company: "", person: "", title: "", country: "", notes: "", priority: "", campaign_id: "" };
  const [more, setMore] = useState(EMPTY);
  const ready = Boolean(text.trim() || more.website.trim() || more.email.trim() || more.company.trim());
  const [checkOnly, setCheckOnly] = useState(false);
  const add = useMutation({
    mutationFn: () => {
      const body: Schemas["TargetIn"] = { validate_only: checkOnly };
      // The website, email and name given apart go together; what the main field says wins over its own kind.
      for (const k of ["website", "email", "company", "person", "title", "country", "notes", "campaign_id"] as const) if (more[k].trim()) body[k] = more[k].trim();
      if (text.trim()) Object.assign(body, parseAnchor(text));
      if (more.priority) body.priority = Number(more.priority);
      return ok(client.POST("/api/targets", { body }));
    },
    onSuccess: (report) => {
      if (report.validate_only) return;
      setText("");
      setMore(EMPTY);
      toast({ message: `Added. It is researched within 15 minutes.` });
      invalidate(queryClient);
    },
  });
  const m = (k: keyof typeof more) => (e: { target: { value: string } }) => setMore({ ...more, [k]: e.target.value });
  return (
    <Card as="section" className="p-5" data-tour="add-target">
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) add.mutate();
        }}
      >
        <Field label={`${words.record}, website, work email or LinkedIn profile`} hint="One piece is enough. A name alone uses a web search to find the website, and asks you if it is not sure. A LinkedIn profile is never opened.">
          {(p) => <Input {...p} value={text} onChange={(e) => setText(e.target.value)} placeholder="acme.example or Acme Energy" autoFocus />}
        </Field>
        <details className="group rounded-xl border border-line">
          <summary className="flex min-h-10 cursor-pointer items-center px-4 text-small font-semibold text-ink-2 hover:text-ink">Add detail (optional)</summary>
          <div className="grid gap-4 border-t border-line p-4 sm:grid-cols-2">
            <Field label="Website">{(p) => <Input {...p} value={more.website} onChange={m("website")} placeholder="acme.example" />}</Field>
            <Field label="Work email">{(p) => <Input {...p} type="email" value={more.email} onChange={m("email")} />}</Field>
            <Field label={`${words.record} name`}>{(p) => <Input {...p} value={more.company} onChange={m("company")} />}</Field>
            <Field label={words.contact} hint="Tried first.">{(p) => <Input {...p} value={more.person} onChange={m("person")} placeholder="First and last name" />}</Field>
            <Field label="Their job title">{(p) => <Input {...p} value={more.title} onChange={m("title")} />}</Field>
            <Field label="Country" hint="For example GB, US or Germany. Blank means worked out for you.">{(p) => <Input {...p} value={more.country} onChange={m("country")} />}</Field>
            <Field label="Priority" hint="1 first, 9 last.">{(p) => <Input {...p} type="number" min={1} max={9} value={more.priority} onChange={m("priority")} />}</Field>
            <CampaignPick campaigns={campaigns} value={more.campaign_id} onChange={(v) => setMore({ ...more, campaign_id: v })} />
            <Field label="Notes" hint="Read when the message is written and the fit is judged." className="sm:col-span-2">{(p) => <Textarea {...p} rows={2} value={more.notes} onChange={m("notes")} />}</Field>
          </div>
        </details>
        <div className="flex items-center gap-3">
          <Switch checked={checkOnly} onChange={(on) => { setCheckOnly(on); add.reset(); }} label="Check only, don't save" />
          <span className="min-w-0">
            <span className="block text-small font-semibold text-ink">Check only, don&apos;t save</span>
            <span className="block text-small text-muted">See what would happen to it (new, already yours, on your do-not-contact list) without adding it.</span>
          </span>
        </div>
        {add.isError && <Notice tone="error" title={checkOnly ? "We could not check it" : "We could not add it"}>{problemText(add.error)}</Notice>}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="text-small text-muted">The same website is never added twice. Your do-not-contact list always wins.</span>
          <Button type="submit" variant="primary" busy={add.isPending} disabled={!ready} disabledReason="Fill in a website or name first.">
            {checkOnly ? (
              <>
                <SearchCheck className="size-4" aria-hidden /> Check {words.record.toLowerCase()}
              </>
            ) : (
              <>
                <Plus className="size-4" aria-hidden /> Add {words.record.toLowerCase()}
              </>
            )}
          </Button>
        </div>
      </form>
      {add.data && <Report report={add.data} />}
      {add.data && !add.data.validate_only && add.data.rows.some((r) => r.status === "accepted" || r.status === "merged") && (
        <div className="mt-3 space-y-2">
          <p className="text-small text-muted">Added. It is researched within 15 minutes, or now:</p>
          <StartNow />
        </div>
      )}
    </Card>
  );
}

function UploadList({ campaigns }: { campaigns: Schemas["CampaignOut"][] }) {
  const { words } = useMode();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [file, setFile] = useState<File | null>(null);
  const [campaign, setCampaign] = useState("");
  const send = useMutation({
    mutationFn: async (preview: boolean) => {
      const report = await ok(client.POST("/api/targets/upload", { body: { file: asUpload(file as File), preview, campaign_id: campaign || undefined }, bodySerializer: multipart }));
      return { report, preview, name: file?.name };
    },
    onSuccess: ({ preview }) => {
      if (preview) return;
      toast({ message: "Imported. The accepted rows are researched within 15 minutes." });
      invalidate(queryClient);
    },
  });
  const previewed = send.data?.preview && send.data.name === file?.name;
  const accepted = previewed ? send.data!.report.rows.filter((r) => r.status === "accepted" || r.status === "merged" || r.status === "needs_confirmation").length : 0;
  return (
    <Card as="section" className="p-5">
      <p className="mb-3 text-small text-muted">A .csv or .xlsx file, up to 2 MB. Columns are matched loosely: company, website, email, person, title, LinkedIn, country, notes, priority.</p>
      <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-line-strong bg-surface-2 px-4 py-8 text-center transition-colors duration-150 hover:border-ink-2 has-focus-visible:outline-2 has-focus-visible:outline-primary">
        <FileSpreadsheet className="size-9 text-muted" aria-hidden />
        <span className="mt-2 text-body font-semibold text-ink">{file ? file.name : "Choose a .csv or .xlsx file"}</span>
        <span className="mt-0.5 text-small text-muted">{file ? `${Math.ceil(file.size / 1024)} KB` : "Nothing is saved until you import after the preview."}</span>
        <input aria-label="List file" type="file" accept=".csv,.xlsx" className="sr-only" onChange={(e) => { setFile(e.target.files?.[0] ?? null); send.reset(); }} />
      </label>
      <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
        <CampaignPick campaigns={campaigns} value={campaign} onChange={setCampaign} />
        <div className="ml-auto flex items-center gap-2">
          {!previewed ? (
            <Button variant="primary" busy={send.isPending} disabled={!file} disabledReason="Choose a file first." onClick={() => send.mutate(true)}>
              Preview
            </Button>
          ) : (
            <>
              <span className="text-small text-muted">Preview ready</span>
              <Button variant="primary" busy={send.isPending} onClick={() => send.mutate(false)}>
                <Upload className="size-4" aria-hidden /> Import {accepted ? `${accepted} ${accepted === 1 ? words.record.toLowerCase() : words.records.toLowerCase()}` : "file"}
              </Button>
            </>
          )}
        </div>
      </div>
      {send.isError && <div className="mt-3"><Notice tone="error" title="We could not read that file">{problemText(send.error)}</Notice></div>}
      {send.data && !send.data.preview && send.data.report.rows.some((r) => r.status === "accepted" || r.status === "merged") && (
        <div className="mt-3 space-y-2">
          <p className="text-small text-muted">Imported. The accepted rows are researched within 15 minutes, or now:</p>
          <StartNow />
        </div>
      )}
      {send.data && <Report report={send.data.report} />}
    </Card>
  );
}

function Confirm({ waiting }: { waiting: ReturnType<typeof useWaiting> }) {
  if (waiting.isPending) return <Block className="h-40" />;
  if (waiting.isError) return <ErrorState onRetry={() => void waiting.refetch()} />;
  if (waiting.data.length === 0)
    return (
      <Empty title="Nothing to confirm">
        <span className="inline-flex items-center gap-2">
          <CheckCircle2 className="size-5 text-good" aria-hidden /> Every website you added is sure enough.
        </span>
      </Empty>
    );
  return (
    <Card as="section" className="p-5">
      <p className="mb-2 text-small text-muted">Added by name, and the website we found is not certain (below 80% sure). Confirm it or give the right one.</p>
      <ul className="divide-y divide-line">
        {waiting.data.map((row) => (
          <ConfirmRow key={row.id} row={row} />
        ))}
      </ul>
    </Card>
  );
}
const useWaiting = () => useQuery({ queryKey: ["waiting"], queryFn: () => ok(client.GET("/api/targets/waiting")) });

function ConfirmRow({ row }: { row: Schemas["WaitingRowOut"] }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [domain, setDomain] = useState(row.resolved_domain ?? "");
  const confirm = useMutation({
    mutationFn: () => ok(client.POST("/api/targets/{row_id}/confirm", { params: { path: { row_id: row.id } }, body: { domain: domain.trim() || row.resolved_domain || "" } })),
    onSuccess: () => {
      toast({ message: "Website confirmed." });
      invalidate(queryClient);
    },
  });
  const raw = row.raw as Record<string, unknown>;
  const given = ["company", "company_name", "name", "organization"].map((k) => raw[k]).find((v) => typeof v === "string" && v.trim()) as string | undefined;
  const typed = given ?? Object.entries(row.raw).filter(([, v]) => v).map(([k, v]) => `${plain(k)}: ${String(v)}`).join(" · ");
  const changed = domain.trim() !== "" && domain.trim() !== row.resolved_domain;
  return (
    <li className="flex flex-col gap-3 py-3.5 lg:flex-row lg:items-center lg:justify-between">
      <div className="min-w-0">
        <div className="text-body font-semibold text-ink">{typed || "A row without details"}</div>
        <div className="mt-0.5 text-small text-muted">
          {row.resolved_domain ? `We found ${row.resolved_domain} but could not confirm it${row.resolution_confidence != null ? ` (${Math.round(row.resolution_confidence * 100)}% sure)` : ""}` : "No website found"}
          {row.reason ? ` · ${row.reason}` : ""}
        </div>
        {confirm.isError && <p role="alert" className="mt-1 text-small text-error">{problemText(confirm.error)}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Input aria-label="Website for this row" placeholder="Company website" value={domain} onChange={(e) => setDomain(e.target.value)} className="w-60" />
        <Button variant="secondary" size="sm" busy={confirm.isPending} disabled={!(domain.trim() || row.resolved_domain)} onClick={() => confirm.mutate()}>
          {changed ? "Use this website" : row.resolved_domain ? `Yes, ${row.resolved_domain}` : "Confirm"}
        </Button>
      </div>
    </li>
  );
}

/** Rows that are good but over this month's credits: kept, and added as soon as credits are back. */
function CreditWait({ readOnly }: { readOnly: boolean }) {
  const { words } = useMode();
  const queryClient = useQueryClient();
  const toast = useToast();
  const usage = useUsage();
  const resume = useMutation({
    mutationFn: () => ok(client.POST("/api/targets/resume")),
    onSuccess: (r) => {
      toast({ message: r.rows ? `${r.rows} added.` : "No credits are back yet." });
      void queryClient.invalidateQueries({ queryKey: ["companies"] });
      void queryClient.invalidateQueries({ queryKey: ["usage"] });
    },
  });
  const n = usage.data?.waiting_rows ?? 0;
  if (n === 0) return null;
  return (
    <Notice tone="warn" title={`${n} ${n === 1 ? words.record.toLowerCase() : words.records.toLowerCase()} waiting for credits`} action={<Button size="sm" variant="secondary" busy={resume.isPending} disabled={readOnly} title={readOnly ? "Read-only access" : undefined} onClick={() => resume.mutate()}>Resume</Button>}>
      Your credits are used up this month. They are saved and added when credits are back, by themselves or when you press Resume.
    </Notice>
  );
}
