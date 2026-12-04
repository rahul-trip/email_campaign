/**
 * Review: the queue on the left, the email as it will be drafted in the middle (the focal point),
 * and why this lead on the right as folding sections. Everything web2's Review did is here:
 * hot leads first, J/K, Ctrl+Enter, edit with a word diff, ask for changes, write again, reject
 * with a reason, acknowledge skipped checks, the 14 copy checks, history, notes, country rule.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";
import { diffWords } from "diff";
import { AlertTriangle, Check, CheckCircle2, ChevronLeft, ChevronRight, ExternalLink, Flag, Flame, Keyboard, Newspaper, RotateCcw, Wand2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { cx } from "../lib/cx";
import { ago, words } from "../lib/format";
import { useNoCountryRules, useSetup } from "../lib/setup";
import { SEEKER_NO_MAILBOX, useKind, useSay, useWhen } from "../lib/words";
import { Button, buttonClass, Callout, Card, Checkbox, Chip, Empty, Field, Input, Kbd, Label, Mono, PageHeader, Problem, Skeleton, Textarea } from "../ui/core";
import { AddressGone, approveHint, pageOf, ProofPanel, type NotePage } from "../components/ProofPage";
import { BestRole } from "../components/OpenRoles";
import { EmailChip, FitBreakdown, LeadIcon, qualificationOf } from "../ui/lead";
import { Dialog, Tabs, useToast } from "../ui/overlay";
import { Section, SectionGroup } from "../ui/sections";
import { FitRing } from "../ui/viz";
import { ReviewGuide } from "./SeekerGuides";

type Item = Schemas["ReviewItemOut"];
type Lint = { word_count?: number; reading_grade?: number; issues?: { rule: string; message: string }[] };

const SUGGESTIONS = ["More formal.", "Warmer and more personal.", "Shorter.", "More specific about what we offer.", "Softer ask."];

const SEEKER_SUGGESTIONS = ["More formal.", "Warmer and more personal.", "Shorter.", "More specific about my work.", "Softer ask."];

/** The checks a job seeker reads in their own words. */
const SEEKER_CHECK: Record<string, string> = { links: "No links, except to your page", grounded: "Every fact is in the research notes or your profile", footer: "Says how to ask you not to write again" };

const checksFor = (low: number, high: number): [string, string][] => [
  ["length", `Length ${low}–${high} words, greeting, sign-off and footer excluded`],
  ["subject", "Subject 2–6 words, lower case"],
  ["reading_level", "Reading grade 12 or lower"],
  ["call_to_action", "One or two questions, with a clear ask at the end"],
  ["bullets", "Paragraphs, no bullet lists"],
  ["dashes", "At most one em dash"],
  ["links", "No links in the first email"],
  ["address_in_body", "No email address in the body"],
  ["banned_phrase", "No stock or machine-sounding phrases"],
  ["source", "The news it opens with is a real source from the research"],
  ["opening", "Opens with the recent news about them when there is some"],
  ["borrowed_opener", "Opens about them, not another company's news"],
  ["grounded", "Every fact is in the research notes or your facts"],
  ["human", "Reads like a person wrote it"],
  ["footer", "Country footer present"],
];

/** A job seeker with no working mailbox: approved notes wait until one is connected. A seller's answer is always false. */
function useNoMailbox(): boolean {
  const seeker = useKind() === "job_seeker";
  const setup = useSetup();
  return seeker && (setup.data?.items.some((i) => i.key === "mailbox" && i.status !== "ok") ?? false);
}

/** Where a job seeker connects a mailbox, from Notes ready. */
function ConnectMailbox({ inline }: { inline?: boolean }) {
  const { workspace } = useCurrent();
  if (isViewing(workspace)) return inline ? <>Connect a mailbox</> : null;
  return (
    <Link to="/settings" search={{ tab: "mailboxes" }} className={inline ? "font-semibold text-primary underline underline-offset-4" : buttonClass("secondary", "sm")}>
      Connect a mailbox
    </Link>
  );
}

export function ReviewPage() {
  const say = useSay();
  const tour = useKind() === "job_seeker" ? "seeker-notes" : undefined; // the job seeker's tour points at the list, or at the empty card
  const queue = useQuery({ queryKey: ["review"], queryFn: () => ok(client.GET("/api/review")), refetchInterval: 10000 });
  const daily = useQuery({ queryKey: ["daily", 14], queryFn: () => ok(client.GET("/api/reports/daily", { params: { query: { days: 14 } } })) });
  const { message } = useSearch({ from: "/review" });
  const [selected, setSelected] = useState<string | null>(message ?? null);
  const [showKeys, setShowKeys] = useState(false);
  const status = useQuery({ queryKey: ["status"], queryFn: () => ok(client.GET("/api/status")), refetchInterval: 5000 });
  const approved = status.data?.by_status?.approved ?? 0;
  const noMailbox = useNoMailbox();
  // Hot leads first, so the emails that always need you are not buried; the rest keep their order.
  const items = [...(queue.data ?? [])].sort((a, b) => Number(b.company.hot) - Number(a.company.hot));
  const index = Math.max(0, items.findIndex((item) => item.message.id === selected));
  const current = items[index] as Item | undefined;
  const reviewedToday = daily.data?.days.at(-1)?.reviewed ?? 0;
  const best = Math.max(0, ...(daily.data?.days ?? []).map((d) => d.reviewed));

  const go = useCallback(
    (step: number) => {
      if (items.length === 0) return;
      setSelected(items[(index + step + items.length) % items.length]!.message.id);
    },
    [items, index],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.closest("input, textarea, select, [contenteditable]") || event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key === "j") go(1);
      if (event.key === "k") go(-1);
      if (event.key === "?") setShowKeys(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  return (
    <>
      <PageHeader
        title={say("Emails ready", "Notes ready")}
        subtitle={say(queue.isSuccess ? (items.length ? `${items.length} email${items.length === 1 ? "" : "s"} waiting. Nothing reaches your mailbox until you approve it.` : "Nothing is waiting for you.") : "Loading…", "Read it, then approve.")}
        actions={
          items.length > 0 && (
            <>
              <Chip tone="good" className={say(undefined, "max-sm:hidden")} title={`Best day in the last two weeks: ${best}`}>
                {reviewedToday} reviewed today{best > reviewedToday ? ` · best ${best}` : ""}
              </Chip>
              <span className="tnum text-small text-muted">
                {index + 1} of {items.length}
              </span>
              <Button variant="secondary" size="sm" aria-label={say("Previous email (K)", "Previous note (K)")} onClick={() => go(-1)}>
                <ChevronLeft className="size-4" />
              </Button>
              <Button variant="secondary" size="sm" aria-label={say("Next email (J)", "Next note (J)")} onClick={() => go(1)}>
                <ChevronRight className="size-4" />
              </Button>
              <Button variant="ghost" size="sm" className={say(undefined, "max-lg:hidden")} onClick={() => setShowKeys(true)}>
                <Keyboard className="size-4" aria-hidden /> Shortcuts
              </Button>
            </>
          )
        }
      />
      <ReviewGuide waiting={queue.data?.length} />

      {queue.isPending && <Skeleton rows={8} />}
      {queue.isError && <Problem error={queue.error} />}
      {queue.isSuccess && items.length === 0 && (
        <Card data-tour={tour}>
          <Empty art={<CheckCircle2 className="size-12 text-good-dot" />} title={say("The queue is clear ✨", "No note waits for you")} action={<Link to="/runs" className="text-body font-semibold text-primary hover:underline">See discovery runs →</Link>}>
            {say("New emails appear here as runs write them.", "New notes appear here as they are written.")}
            {noMailbox ? (
              <span className="mt-3 flex flex-wrap items-center justify-center gap-2" data-testid="no-mailbox">
                {approved > 0 && `${approved} approved ${approved === 1 ? "note waits" : "notes wait"}.`} {SEEKER_NO_MAILBOX} <ConnectMailbox />
              </span>
            ) : approved > 0 && (
              <span className="mt-3 flex flex-wrap items-center justify-center gap-2">
                {approved} approved {say("email", "note")}{approved === 1 ? " is" : "s are"} saved as drafts within 15 minutes, or now: <StartNow />
              </span>
            )}
          </Empty>
        </Card>
      )}

      {current && <QueueStrip items={items} current={current.message.id} onPick={setSelected} />}
      {current && (
        <div data-tour={tour} className={cx("mt-4 grid grid-cols-1 gap-5 lg:mt-0", say("lg:grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[296px_minmax(0,1fr)_360px]", "lg:grid-cols-[220px_minmax(0,1fr)] xl:grid-cols-[220px_minmax(0,1.1fr)_minmax(0,1fr)]"))}>
          <Queue items={items} current={current.message.id} onPick={setSelected} />
          <Reader
            key={current.message.id}
            item={current}
            onDone={(company) => {
              const next = items[index + 1] ?? items[index - 1];
              setSelected(next ? next.message.id : null);
              return next ? next.company.name ?? next.company.domain : company;
            }}
          />
        </div>
      )}

      {showKeys && (
        <Dialog title="Keyboard shortcuts" onClose={() => setShowKeys(false)}>
          <dl className="grid grid-cols-[7rem_1fr] gap-y-3 text-body">
            {[
              ["J", say("Next email", "Next note")],
              ["K", say("Previous email", "Previous note")],
              ["Ctrl ↵", "Approve (in the editor too)"],
              ["?", "This list"],
            ].map(([key, text]) => (
              <div key={key} className="contents">
                <dt>
                  <Kbd>{key}</Kbd>
                </dt>
                <dd className="text-ink-2">{text}</dd>
              </div>
            ))}
          </dl>
        </Dialog>
      )}
    </>
  );
}

function StartNow() {
  const { workspace } = useCurrent();
  const queryClient = useQueryClient();
  const runs = useQuery({ queryKey: ["runs"], queryFn: () => ok(client.GET("/api/runs")) });
  const start = useMutation({
    mutationFn: () => ok(client.POST("/api/runs", { body: { mode: "manual" } })),
    onSuccess: () => ["runs", "status"].forEach((key) => void queryClient.invalidateQueries({ queryKey: [key] })),
  });
  if (isViewing(workspace)) return null;
  if (start.data)
    return (
      <span className="text-small text-good" role="status">
        Started.{" "}
        <Link to="/runs/$runId" params={{ runId: start.data.id }} className="font-semibold underline">
          Follow it
        </Link>
      </span>
    );
  if (runs.data?.some((r) => r.status === "queued" || r.status === "running")) return <span className="text-small text-muted">A run is already working; it picks this up.</span>;
  return (
    <>
      <Button size="sm" variant="secondary" busy={start.isPending} onClick={() => start.mutate()}>
        Start now
      </Button>
      <Problem error={start.error} />
    </>
  );
}

/** One waiting email, as a card the person can pick. The list and the phone's strip share it. */
function QueueCard({ item, active, onPick, className }: { item: Item; active: boolean; onPick: (id: string) => void; className?: string }) {
  const say = useSay();
  const when = useWhen();
  return (
    <button
      type="button"
      onClick={() => onPick(item.message.id)}
      aria-current={active ? "true" : undefined}
      className={cx("press w-full rounded-card border p-3.5 text-left transition", active ? "border-primary bg-primary-soft" : "border-line bg-surface hover:border-line-strong hover:bg-surface-2", className)}
    >
      <div className="flex items-start gap-3">
        <LeadIcon domain={item.company.domain} name={item.company.name ?? item.company.domain} />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 truncate text-body font-semibold text-ink">
            {item.company.hot && <Flame className="size-3.5 shrink-0 text-attention-dot" aria-label={say("Hot lead", "Best match")} />}
            <span className="truncate">{item.company.name ?? item.company.domain}</span>
          </div>
          <div className="truncate text-small text-ink-2">
            {item.contact.full_name ?? "Name unknown"}
            {item.contact.title && <span className="text-muted"> · {item.contact.title}</span>}
          </div>
          <div className="mt-1 flex items-center gap-2 text-label text-muted">
            {item.message.created_at && say(true, false) && <span title={when(item.message.created_at)}>waited {ago(item.message.created_at).replace(" ago", "")}</span>}
            {item.flagged && (
              <span className="inline-flex items-center gap-1 font-semibold text-attention">
                <Flag className="size-3" aria-hidden /> Flagged
              </span>
            )}
          </div>
        </div>
        <FitRing score={item.company.fit_score} size={34} />
      </div>
    </button>
  );
}

function Queue({ items, current, onPick }: { items: Item[]; current: string; onPick: (id: string) => void }) {
  const say = useSay();
  return (
    <nav aria-label={say("Emails waiting", "Notes waiting")} data-tour="review-queue" className="hidden flex-col gap-2 lg:flex">
      <Label className="px-1">Waiting ({items.length})</Label>
      <ul className="flex max-h-[calc(100vh-190px)] flex-col gap-2 overflow-y-auto pr-1 pb-2">
        {items.map((item) => (
          <li key={item.message.id}>
            <QueueCard item={item} active={item.message.id === current} onPick={onPick} />
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** On a phone and a tablet the waiting emails are a row to swipe through, with the chosen one kept in view. */
function QueueStrip({ items, current, onPick }: { items: Item[]; current: string; onPick: (id: string) => void }) {
  const say = useSay();
  const ref = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const card = ref.current?.querySelector<HTMLElement>('[aria-current="true"]')?.parentElement;
    const strip = ref.current;
    if (!card || !strip) return;
    // Scroll the strip itself, not the page: the person is reading the email below.
    strip.scrollTo({ left: card.offsetLeft - strip.offsetLeft - 16, behavior: "smooth" });
  }, [current]);
  return (
    <nav aria-label={say("Emails waiting", "Notes waiting")} data-tour="review-strip" className="min-w-0 lg:hidden">
      <Label className="px-1">Waiting ({items.length}) · swipe to pick</Label>
      <ul ref={ref} className="-mx-4 mt-2 flex snap-x snap-mandatory gap-2 overflow-x-auto scroll-px-4 px-4 pb-2 sm:-mx-6 sm:px-6 sm:scroll-px-6 [&>li]:w-64 [&>li]:shrink-0 [&>li]:snap-start">
        {items.map((item) => (
          <li key={item.message.id}>
            <QueueCard item={item} active={item.message.id === current} onPick={onPick} className="h-full" />
          </li>
        ))}
      </ul>
    </nav>
  );
}

/** Notes whose page was opened on a screen too narrow to show both. Kept while the app is open. */
const pagesSeen = new Set<string>();

/** Room for the note and its page side by side (Tailwind's `xl`). */
function useSideBySide() {
  const query = "(min-width: 80rem)";
  const [wide, setWide] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const media = window.matchMedia(query);
    const change = () => setWide(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  return wide;
}

function Reader({ item, onDone }: { item: Item; onDone: (company: string) => string }) {
  const say = useSay();
  const seeker = useKind() === "job_seeker";
  const noMailbox = useNoMailbox();
  const queryClient = useQueryClient();
  const toast = useToast();
  const messageId = item.message.id;
  const detail = useQuery({ queryKey: ["review", messageId], queryFn: () => ok(client.GET("/api/review/{message_id}", { params: { path: { message_id: messageId } } })) });
  const [text, setText] = useState(item.message.generated_body);
  const [rejecting, setRejecting] = useState(false);
  const [acknowledged, setAcknowledged] = useState(false);
  const [flagRead, setFlagRead] = useState(false);
  const edited = text !== item.message.generated_body;
  const hasFooter = /\n\n-- ?\n/.test(item.message.generated_body); // the footer mark (domain/footer.py::split_footer)
  const page = pageOf(item, text);
  // A job seeker sees the page before approving makes it public: beside the note, or under its tab.
  const wide = useSideBySide();
  const [view, setView] = useState<"note" | "page">("note");
  const [seen, setSeen] = useState(pagesSeen.has(messageId));
  const unseen = seeker && !wide && page.publishes && !seen;
  const tabbed = seeker && !wide && Boolean(page.page);
  const onPage = tabbed && view === "page";
  const openPage = () => {
    pagesSeen.add(messageId);
    setSeen(true);
    setView("page");
  };
  const [changing, setChanging] = useState(false);
  const [more, setMore] = useState(false);
  const skips = item.skips ?? [];
  const opening = (item.message.snippets as { opening?: { headline: string; date?: string; url: string } | null } | null)?.opening;
  const blockedBySkips = skips.length > 0 && !acknowledged;
  // A flagged email is approved only after the flag is read: editing it counts as reading it.
  const flagIssues = ((item.message.lint_report ?? {}) as Lint).issues ?? [];
  const blockedByFlag = item.flagged && !edited && !flagRead;
  const company = item.company;
  const name = company.name ?? company.domain;

  const finished = (what: string) => {
    for (const key of ["review", "status", "companies", "lead", "daily"]) void queryClient.invalidateQueries({ queryKey: [key] });
    const next = onDone(name);
    toast({ tone: "good", title: `${what} · ${name}`, body: next !== name ? `Next: ${next}` : "That was the last one." });
  };
  const [instructions, setInstructions] = useState("");
  const [revisedLint, setRevisedLint] = useState<Lint | null>(null);
  const revise = useMutation({
    mutationFn: () => ok(client.POST("/api/review/{message_id}/revise", { params: { path: { message_id: messageId } }, body: { instructions: instructions.trim(), current_body: text } })),
    onSuccess: (revision) => {
      setText(revision.body);
      setRevisedLint(revision.lint_report as Lint);
      setInstructions("");
    },
  });
  const rewrite = useMutation({ mutationFn: () => ok(client.POST("/api/review/{message_id}/rewrite", { params: { path: { message_id: messageId } } })), onSuccess: () => finished("Sent back to be written again") });
  const approve = useMutation({
    mutationFn: () =>
      ok(client.POST("/api/review/{message_id}/approve", { params: { path: { message_id: messageId } }, body: { edited_body: edited ? text : null, row_version: item.message.row_version, acknowledge_skips: acknowledged, acknowledge_flag: flagRead } })),
    onSuccess: () => finished(page.publishes ? "Approved, and its page is live" : edited ? "Approved with your edit" : "Approved"),
  });

  const lint = (item.message.lint_report ?? {}) as Lint;
  const address = item.contact.emails.find((e) => e.is_primary) ?? item.contact.emails[0];

  // What must be read before approving: above the note for a job seeker, under it for a seller.
  const warnings = (
    <>
      {item.flagged && !edited && (
        <Callout tone="attention" className="mt-4 seeker:mt-0 seeker:mb-3" title={say("The checker flagged this email", "The checker flagged this note")} icon={<Flag className="size-5 text-attention-dot" />}>
          <ul className="mt-1 list-disc space-y-0.5 pl-4" data-testid="flag-issues">
            {flagIssues.map((issue) => (
              <li key={issue.rule + issue.message}>{issue.message}</li>
            ))}
          </ul>
          <div className="mt-2">
            <Checkbox checked={flagRead} onChange={setFlagRead} label={say("I read what the checker flagged, and I approve this email anyway", "I read what the checker flagged, and I approve this note anyway")} />
          </div>
          <p className="mt-1 text-small text-muted">{say("Editing the email yourself also counts as reading it.", "Editing the note yourself also counts as reading it.")}</p>
        </Callout>
      )}
      {skips.length > 0 && (
        <Callout tone="attention" className="mt-4 seeker:mt-0 seeker:mb-3" title={say("This email relies on checks you skipped", "This note relies on checks you skipped")} icon={<AlertTriangle className="size-5 text-attention-dot" />}>
          <ul className="mt-1 list-disc space-y-0.5 pl-4" data-tour="review-skips">
            {skips.map((skip) => (
              <li key={skip.kind}>{skip.text.charAt(0).toUpperCase() + skip.text.slice(1)}.</li>
            ))}
          </ul>
          <div className="mt-2">
            <Checkbox checked={acknowledged} onChange={setAcknowledged} label={say("I know these checks were skipped, and I approve this email anyway", "I know these checks were skipped, and I approve this note anyway")} />
          </div>
        </Callout>
      )}
    </>
  );
  return (
    <>
      <div className="flex min-w-0 flex-col gap-4">
        {tabbed && (
          <Tabs
            label="The note and its page"
            value={view}
            onChange={(next) => (next === "page" ? openPage() : setView(next))}
            tabs={[
              { key: "note", label: "Note" },
              { key: "page", label: "Page" },
            ]}
          />
        )}
        <Card className={say("overflow-hidden", "overflow-clip")} data-tour="review-editor">
          {/* Below 1280 px the page takes the note's place; the bar with Approve stays under both. */}
          {onPage && <PagePane note={page} bare />}
          <div hidden={onPage} className="flex flex-wrap items-start justify-between gap-3 border-b border-line bg-surface-2 px-6 py-4 seeker:px-4 seeker:py-3">
            <div className="flex min-w-0 items-start gap-3">
              <LeadIcon domain={item.company.domain} name={name} />
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="truncate text-heading font-semibold text-ink">{item.contact.full_name ?? "Name unknown"}</span>
                  <EmailChip address={address} />
                  {address?.verification_skipped && <Chip tone="attention">Not verified: you skipped the check</Chip>}
                </div>
                <div className="truncate text-small text-muted">
                  {item.contact.title ?? "Title unknown"} at{" "}
                  <Link to="/leads/$companyId" params={{ companyId: company.id }} className="font-medium text-ink-2 underline decoration-line-strong underline-offset-2 hover:text-primary hover:decoration-primary">
                    {name}
                  </Link>{" "}
                  · <Mono>{address?.email ?? "no address"}</Mono>
                </div>
                {address && !seeker && (
                  <div className="mt-0.5 text-label text-faint">
                    {words(address.provenance)}
                    {address.found_by && `, found by ${address.found_by}`}
                    {address.verified_by && `, checked by ${address.verified_by}`}
                    {address.verified_at && ` ${ago(address.verified_at)}`}
                  </div>
                )}
              </div>
            </div>
            {!seeker && (
              <Link to="/leads/$companyId" params={{ companyId: company.id }} className="inline-flex items-center gap-1 text-small font-semibold text-primary hover:underline">
                Open lead <ExternalLink className="size-3.5" aria-hidden />
              </Link>
            )}
          </div>

          <div hidden={onPage} className="px-6 py-5 seeker:p-4">
            {seeker && warnings}
            {(opening || !seeker) && <div data-tour="review-opening" className={cx("mb-4 flex items-start gap-2 rounded-xl px-3.5 py-2.5 text-small", opening ? "bg-primary-soft text-ink-2" : "bg-surface-2 text-muted")}>
              <Newspaper className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
              {opening ? (
                <span>
                  <strong className="text-ink">Opens with:</strong>{" "}
                  <a href={opening.url} target="_blank" rel="noreferrer" className="font-medium text-primary hover:underline">
                    {opening.headline}
                  </a>
                  {opening.date && <span className="ml-1 text-muted">({opening.date})</span>} · check it is right before you approve
                </span>
              ) : (
                <span>Opens with a fact from their own site: research found no dated news about them.</span>
              )}
            </div>}

            {seeker && item.best_role && <BestRole role={item.best_role} />}
            <div className="text-label font-semibold tracking-wide text-faint uppercase">Subject</div>
            <div className="mt-0.5 mb-4 text-title font-semibold text-ink seeker:mb-3 seeker:text-heading">{item.message.subject}</div>

            <label className="block">
              <span className={cx("mb-1.5 flex items-center justify-between text-label font-semibold tracking-wide text-faint uppercase", seeker && !edited && "sr-only")}>
                {say("Email, exactly as it will be drafted", "Note, exactly as it will be drafted")}
                {edited && <Chip tone="attention">edited by you</Chip>}
              </span>
              <textarea
                aria-label={say("Email text", "Note text")}
                rows={say(16, Math.max(8, text.split("\n").reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 62)), 0)))}
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !approve.isPending && !blockedBySkips && !blockedByFlag && !unseen) approve.mutate();
                }}
                className="email-paper w-full resize-y rounded-card border border-line bg-surface p-5 text-ink seeker:max-w-none seeker:[field-sizing:content] seeker:p-4 shadow-[inset_0_1px_2px_rgb(0_0_0/0.03)] outline-none focus:border-primary focus:shadow-[0_0_0_3px_var(--primary-soft)]"
              />
            </label>
            <p className="mt-1.5 text-small text-muted">
              {lint.word_count != null ? `${lint.word_count} words as written · reading grade ${lint.reading_grade}. ` : ""}{say("The legal footer for the country is part of the text; an edit that removes it is refused.", hasFooter ? "The last line lets the reader ask you not to write again; an edit that removes it is refused." : "")}
            </p>
            {seeker && <AddressGone note={page} item={item} text={text} setText={setText} />}

            {edited && (
              <div className="mt-4 animate-rise">
                <Label className="mb-1.5">Your changes</Label>
                <pre aria-label="Changes" className={cx("email-paper rounded-xl border border-line bg-surface-2 p-4 font-sans whitespace-pre-wrap text-ink-2", seeker && "[overflow-wrap:anywhere]")}>
                  {diffWords(item.message.generated_body, text).map((part, i) => (
                    <span key={i} className={part.added ? "rounded bg-good-soft text-good" : part.removed ? "rounded bg-error-soft text-error line-through" : undefined}>
                      {part.value}
                    </span>
                  ))}
                </pre>
              </div>
            )}

            {(!seeker || changing) && <div data-tour="review-revise" className="mt-5 rounded-card border border-line bg-surface-2 p-4">
              <div className="flex items-center gap-2 font-semibold text-ink">
                <Wand2 className="size-4 text-primary" aria-hidden /> Ask for changes
              </div>
              <p className="mt-0.5 mb-3 text-small text-muted">The text above, with your own edits, is rewritten as you say. Nothing is saved until you approve.</p>
              <div className="mb-2 flex flex-wrap gap-1.5">
                {say(SUGGESTIONS, SEEKER_SUGGESTIONS).map((s) => (
                  <button key={s} type="button" onClick={() => setInstructions(instructions.trim() ? `${instructions.trim()} ${s}` : s)} className="press rounded-full border border-line-strong bg-surface px-3 py-1 text-small text-ink-2 hover:border-primary hover:text-primary">
                    {s}
                  </button>
                ))}
              </div>
              <Textarea aria-label="Instructions for the rewrite" rows={2} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder={say("For example: more formal; mention we already work with two Nordic grid operators; ask for a call in December", "For example: more formal; mention my payments project; ask for a short call")} />
              <div className="mt-2 flex flex-wrap items-center gap-3">
                <Button size="sm" variant="soft" busy={revise.isPending} disabled={!instructions.trim()} onClick={() => revise.mutate()}>
                  <Wand2 className="size-3.5" aria-hidden /> Rewrite with these changes
                </Button>
                {revise.isPending && <span className="text-small text-muted">Rewriting… this can take a few seconds.</span>}
              </div>
              <Problem error={revise.error} className="mt-2" />
              {revisedLint && (revisedLint.issues ?? []).length > 0 && (
                <Callout tone="attention" className="mt-3" title="The rewrite does not pass every check">
                  <ul className="list-disc space-y-0.5 pl-4">
                    {revisedLint.issues?.map((issue) => (
                      <li key={issue.rule + issue.message}>{issue.message}</li>
                    ))}
                  </ul>
                  <p className="mt-1">You can still approve it: your instructions come first.</p>
                </Callout>
              )}
            </div>}

            {!seeker && warnings}
          </div>

          {/* The action bar stays in view at the bottom of the email. */}
          <div className="sticky bottom-0 flex flex-wrap items-center justify-between gap-3 border-t border-line bg-surface/95 px-4 py-3 backdrop-blur sm:px-6 sm:py-4 seeker:gap-x-2 seeker:gap-y-1 seeker:px-4 seeker:py-2.5">
            <div className="flex w-full flex-wrap items-center gap-2 seeker:w-auto seeker:max-sm:flex-1 sm:w-auto">
              <Button size="lg" className="flex-1 sm:flex-none" busy={approve.isPending} disabled={blockedBySkips || blockedByFlag || unseen} onClick={() => approve.mutate()}>
                <Check className="size-4" aria-hidden /> {edited ? "Approve with my edit" : "Approve"}
                <span className="hidden sm:inline-flex"><Kbd>Ctrl ↵</Kbd></span>
              </Button>
              {(!seeker || edited) && <Button variant="secondary" className="flex-1 sm:flex-none" disabled={!edited} onClick={() => setText(item.message.generated_body)}>
                <RotateCcw className="size-4" aria-hidden /> Undo my edits
              </Button>}
            </div>
            {seeker ? (
              <div className="flex flex-wrap items-center gap-1">
                <Button variant="ghost" aria-expanded={changing} onClick={() => {
                    setView("note");
                    setChanging(onPage || !changing);
                  }}>
                  Change it
                </Button>
                <Button variant="ghost" aria-expanded={more} onClick={() => setMore(!more)}>
                  More
                </Button>
                {more && (
                  <>
                    <Button variant="ghost" busy={rewrite.isPending} onClick={() => rewrite.mutate()}>
                      Write it again
                    </Button>
                    <Button variant="ghost" className="text-error hover:text-error" onClick={() => setRejecting(true)}>
                      Reject…
                    </Button>
                  </>
                )}
              </div>
            ) : <div className="flex w-full items-center gap-1 sm:w-auto">
              <Button variant="ghost" className="flex-1 sm:flex-none" busy={rewrite.isPending} onClick={() => rewrite.mutate()} title={say("Cancel this email and have the next run write a new one to the same person", "Cancel this note and have the next run write a new one to the same person")}>
                <RotateCcw className="size-4" aria-hidden /> Write it again
              </Button>
              <Button variant="danger" className="flex-1 sm:flex-none" onClick={() => setRejecting(true)}>
                <X className="size-4" aria-hidden /> Reject…
              </Button>
            </div>}
            {seeker ? (
              <p className="basis-full text-small text-muted">
                {unseen ? (
                  <button type="button" onClick={openPage} className="font-semibold text-primary underline underline-offset-4">
                    See the page first
                  </button>
                ) : onPage && (blockedByFlag || blockedBySkips) ? (
                  <button type="button" onClick={() => setView("note")} className="font-semibold text-primary underline underline-offset-4">
                    Tick the box on the note first
                  </button>
                ) : noMailbox ? (
                  <span data-testid="no-mailbox">
                    <ConnectMailbox inline />
                    {SEEKER_NO_MAILBOX.slice("Connect a mailbox".length)}
                    {page.publishes ? " Approving makes the page public." : ""}
                  </span>
                ) : (
                  approveHint(page)
                )}
              </p>
            ) : (
              <p className="hidden basis-full text-small text-muted sm:block">Approving sends nothing: within 15 minutes it is saved as a draft in your mailbox.</p>
            )}
            <Problem error={approve.error ?? rewrite.error} className="basis-full" />
          </div>
        </Card>
        <div className="xl:hidden">
          <Context item={item} detail={detail.data} lint={lint} />
        </div>
      </div>
      <div className="hidden xl:block">
        {seeker ? wide && <PagePane note={page} /> : <Context item={item} detail={detail.data} lint={lint} />}
      </div>
      {seeker && (
        <div className="hidden xl:col-span-2 xl:col-start-2 xl:block">
          <Context item={item} detail={detail.data} lint={lint} />
        </div>
      )}
      {rejecting && <RejectDialog messageId={messageId} company={name} onClose={() => setRejecting(false)} onDone={() => finished("Rejected")} />}
    </>
  );
}

/** The proof-of-work page, as its reader will see it. */
function PagePane({ note, bare }: { note: NotePage; /** Inside the note's card, so without one of its own. */ bare?: boolean }) {
  const { workspace } = useCurrent();
  return (
    <Card as="section" className={cx("p-4", bare && "!rounded-none !border-0")} data-tour="review-page" aria-label="Your proof-of-work page">
      <h2 className="mb-2 text-heading font-semibold text-ink">Your page</h2>
      <ProofPanel note={note} readOnly={isViewing(workspace)} />
    </Card>
  );
}

function Context({ item, detail, lint }: { item: Item; detail?: Schemas["ReviewDetailOut"]; lint: Lint }) {
  const when = useWhen();
  const noRules = useNoCountryRules();
  const say = useSay();
  const seeker = useKind() === "job_seeker";
  const company = item.company;
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const checks = checksFor(Number(settings.data?.email_min_words ?? 50), Number(settings.data?.email_max_words ?? (seeker ? 125 : 90)));
  const failing = new Set((lint.issues ?? []).map((i) => i.rule));
  const research = (company.research ?? {}) as Record<string, unknown>;
  const hooks = (research.hooks as string[] | undefined) ?? [];
  const answers = Object.entries(company.research_answers ?? {});
  const decision = (company.policy_decision ?? {}) as { outcome?: string; rule?: string; policy_version?: number };
  const qualification = qualificationOf(company);
  const met = qualification?.criteria?.filter((c) => c.kind === "must_have" && c.verdict === "met").length ?? 0;
  const musts = qualification?.criteria?.filter((c) => c.kind === "must_have").length ?? 0;
  const notes = detail?.notes ?? [];
  const history = detail?.history ?? [];

  return (
    <div data-tour="review-checks">
      <SectionGroup storageKey={say("review-context", "seeker-review")} toolbar={false} closed={seeker} className={say("space-y-3", "grid items-start gap-3 !space-y-0 xl:grid-cols-2")}>
        <Section
          id="why"
          title={say("Why this lead", "Why this company")}
          summary={musts ? `${met} of ${musts} must-haves met${company.hot ? say(" · hot", " · best match") : ""}` : (company.fit_reason ?? "Not scored yet")}
          chip={<FitRing score={company.fit_score} size={38} />}
        >
          {company.fit_reason && <p className="mb-3 text-small text-muted">{company.fit_reason}</p>}
          {Boolean(research.summary) && <p className="mb-4 text-body text-ink-2">{String(research.summary)}</p>}
          {qualification && <FitBreakdown data={qualification} />}
          {notes.map((note) => (
            <Callout key={note} tone={say("attention", "neutral")} className={say("mt-3", "mt-3 [overflow-wrap:anywhere]")}>
              <strong>{say("Your note:", "Also known:")}</strong> {note}
            </Callout>
          ))}
        </Section>
        <Section id="found" title="What research found" summary={hooks.length ? `${hooks.length} talking point${hooks.length === 1 ? "" : "s"}${answers.length ? ` · ${answers.length} ${say("answers", answers.length === 1 ? "answer" : "answers")}` : ""}` : "Nothing notable"}>
          {hooks.length > 0 && (
            <ul className="list-disc space-y-1 pl-4 text-body text-ink-2">
              {hooks.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          )}
          {answers.length > 0 && (
            <dl className="mt-3 space-y-2 text-body">
              {answers.map(([q, a]) => (
                <div key={q}>
                  <dt className="text-small text-muted">{q}</dt>
                  <dd className="text-ink-2">{String(a)}</dd>
                </div>
              ))}
            </dl>
          )}
          {!hooks.length && !answers.length && <p className="text-small text-muted">Research found nothing worth opening with.</p>}
        </Section>
        <Section
          id="checks"
          title="Checks"
          summary={failing.size ? `${failing.size} to look at` : "All 15 pass"}
          chip={item.flagged ? <Chip tone="attention">Flagged</Chip> : <Chip tone="good">Passed</Chip>}
        >
          <ul className="space-y-1.5 text-body">
            {checks.map(([rule, label]) => {
              const bad = failing.has(rule);
              return (
                <li key={rule} className="flex items-start gap-2">
                  {bad ? <AlertTriangle className="mt-0.5 size-4 shrink-0 text-attention-dot" aria-label="Problem" /> : <Check className="mt-0.5 size-4 shrink-0 text-good-dot" aria-label="Passed" />}
                  <span className={bad ? "font-medium text-ink" : "text-ink-2"}>{say(label, SEEKER_CHECK[rule] ?? label.replace("sign-off and footer excluded", "sign-off and last line excluded"))}</span>
                </li>
              );
            })}
          </ul>
          {(lint.issues ?? []).length > 0 && (
            <Callout tone="attention" className="mt-3">
              <ul className="list-disc space-y-0.5 pl-4">
                {lint.issues?.map((i) => (
                  <li key={i.rule + i.message}>{i.message}</li>
                ))}
              </ul>
            </Callout>
          )}
          <dl className="mt-3 space-y-1 border-t border-line pt-3 text-small">
            <div className="flex justify-between gap-2">
              <dt className="text-muted">Country</dt>
              <dd className="font-mono">{company.country_code ?? "unknown"}</dd>
            </div>
            {!seeker && (
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Company type</dt>
                <dd>{words(company.legal_entity_type)}</dd>
              </div>
            )}
            {decision.outcome && !noRules && (
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Country rule</dt>
                <dd className="text-right">
                  {words(decision.rule ?? decision.outcome)}
                  {decision.policy_version != null && <span className="text-muted"> · v{decision.policy_version}</span>}
                </dd>
              </div>
            )}
          </dl>
        </Section>
        {history.length > 0 && (
          <Section id="history" tour="review-history" title={say("History of this email", "History of this note")} summary={`${history.length} step${history.length === 1 ? "" : "s"} · last ${ago(history.at(-1)!.at)}`}>
            <ol className="space-y-2.5 text-body">
              {history.map((h, i) => (
                <li key={i}>
                  <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                    <span className="font-medium text-ink">{h.what}</span>
                    <span className="text-small text-muted" title={when(h.at)}>
                      {ago(h.at)} · {h.actor === "system" ? "the engine" : h.actor === "operator" ? "you" : h.actor.replace(":", " ")}
                    </span>
                  </div>
                  {h.detail && <div className="text-small text-muted">{h.detail}</div>}
                </li>
              ))}
            </ol>
          </Section>
        )}
      </SectionGroup>
    </div>
  );
}

function RejectDialog({ messageId, company, onClose, onDone }: { messageId: string; company: string; onClose: () => void; onDone: () => void }) {
  const say = useSay();
  const [reason, setReason] = useState("");
  const reject = useMutation({
    mutationFn: () => ok(client.POST("/api/review/{message_id}/reject", { params: { path: { message_id: messageId } }, body: { reason: reason.trim() } })),
    onSuccess: () => {
      onClose();
      onDone();
    },
  });
  return (
    <Dialog
      title={`Reject ${company}?`}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" busy={reject.isPending} disabled={!reason.trim()} onClick={() => reject.mutate()}>
            Reject
          </Button>
        </>
      }
    >
      <p className="mb-4 text-body text-muted">{say("Rejecting ends work on this company: no email is drafted and it leaves the queue. The reason is kept with the lead.", "Rejecting ends work on this company: no note is drafted and it leaves the list. The reason is kept with the company.")}</p>
      <Field label="Reason">
        <Input autoFocus value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: wrong person, or not a fit" />
      </Field>
      <Problem error={reject.error} className="mt-3" />
    </Dialog>
  );
}
