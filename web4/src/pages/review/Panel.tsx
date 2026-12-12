import { Tooltip } from "../../ui/Tooltip";
import { hint, ruleHint } from "../../lib/hints";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { saidIn, useTrack } from "../../lib/track";
import { PRIVACY_WORDS } from "../../lib/words";
import { Link } from "@tanstack/react-router";
import { AlertTriangle, ArrowRight, Check as CheckIcon, Cloud, CloudOff, Coins, Pencil, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { tallyOf, type ReviewItem } from "../../lib/cards";
import { criteriaOf, tallyWords } from "../../lib/criteria";
import { useMode } from "../../mode/ModeContext";
import { CriteriaList } from "../../ui/Criteria";
import { approveBlockers, failsChecks, hasBlockingIssue, REASON_MAILBOX } from "./approve";
import { Notice } from "../../ui/Notice";
import { StatusBadge } from "../../ui/badges";
import { LeadIcon } from "../../ui/LeadIcon";
import { Block, Button, buttonClass, Card, ErrorState } from "../../ui/core";
import { ChipToggle, Field, Input, Segmented, Textarea } from "../../ui/form";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { ago, when, plainError } from "../../lib/format";
import { serviceName } from "../../lib/status";
import { RULE_OUT_EFFECT, RULE_OUT_MAX, ruleOutProblem, useRuleOut, useRuleOutWords } from "../records/ruleOut";
import { diffCount, namedIn, readDraft, namesFor, removeSentence, scoreParts, splitFooter, splitTerms, wordDiff, writeDraft, type Term } from "./local";
import { EmailBadge, emailOf } from "./Queue";
import { ChecksFold, Fold, Kbd, ResearchFold, RoleLine } from "./Parts";
import { CompanyLinks, PersonLinks } from "../../ui/Connections";
import { addressTrouble, linkedIn, PagePreview, pageHint, ProofPane, usePageGate } from "./ProofPane";

type Lint = { word_count?: number; reading_grade?: number; issues?: { rule: string; message: string }[] };

const TONES = {
  job: ["More formal.", "Warmer and more personal.", "Shorter.", "More specific about my work.", "Softer ask."],
  customer: ["More formal.", "Warmer and more personal.", "Shorter.", "More specific about what we offer.", "Softer ask."],
};
const SELLER_PEER = "More peer to peer: one business person talking to another, with no sales language.";
const REASONS = { job: ["Not the kind of company I want", "Wrong person", "Not hiring for my role"], customer: ["Not our kind of company", "Wrong person", "Already in touch"] };

const PROVENANCE = { operator_given: "Given by you", publicly_published: "Published publicly", api_database: "From a data vendor", pattern_inferred: "Guessed from a pattern", referral: "Referral" } as const;

const wordCount = (text: string) => (text.trim() ? text.trim().split(/\s+/).length : 0);

/** Why a control is off for a viewer: a tooltip, and the bar's read-only line read out with it. */
export const READ_ONLY = "Read-only access";
const READ_ONLY_NOTE = "review-read-only";
const off = (readOnly: boolean) => (readOnly ? { title: READ_ONLY, "aria-describedby": READ_ONLY_NOTE } : {});

/** Anything open over the page: a dialog, the palette, the tour, the bell, a menu. */
const OVER_THE_PAGE = 'dialog[open], [role="dialog"], [role="menu"], nav details[open]';

/** Is the review screen what a key press is meant for? Nothing is open over it, and the focus is on it (or nowhere). */
// Shell's `<main id="main" tabIndex={-1}>` receives focus on clicks to non-focusable review elements and Skip-to-content.
function inReview(target: HTMLElement): boolean {
  if (document.querySelector(OVER_THE_PAGE)) return false;
  if (target === document.body || target === document.documentElement || target.id === "main") return true;
  return !target.closest("input, textarea, select, [contenteditable]") && Boolean(target.closest("[data-review-context]"));
}

/** The refresh-and-queue effects every decision needs. */
function useFinish() {
  const queryClient = useQueryClient();
  return () => {
    for (const key of ["review", "status", "companies", "lead", "daily", "connections"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
}

export function DraftPanel({
  item,
  sender,
  readOnly,
  compact,
  mailboxes,
  onAdvance,
  onRewrite,
  onSkip,
}: {
  item: ReviewItem;
  /** The connected mailbox the draft will be saved in, or null when none is working. */
  sender: string | null;
  /** Whether the mailbox list is still loading or failed, so "no mailbox" is not said too early. */
  mailboxes: { pending: boolean; error: boolean; retry: () => void };
  readOnly: boolean;
  /** Narrow screen: one card at a time, with the action bar fixed to the bottom. */
  compact: boolean;
  /** The draft has left the queue (approved, rejected or sent back): move on. */
  onAdvance: () => void;
  /** Sent back to be written again: the list keeps the note, saying it is being rewritten. */
  onRewrite?: () => void;
  onSkip: () => void;
}) {
  const { mode, words } = useMode();
  const job = mode === "job";
  const toast = useToast();
  const finish = useFinish();
  const id = item.message.id;
  const original = item.message.generated_body;

  // Whether country rules apply now (read-only answer of the settings), for the Checks facts.
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const rulesOn = (settings.data as { country_rules?: string } | undefined)?.country_rules === "on";
  const detail = useQuery({ queryKey: ["review", id], queryFn: () => ok(client.GET("/api/review/{message_id}", { params: { path: { message_id: id } } })) });
  // The queue arrives without each lead's research record; the chosen draft's own read brings it.
  const { contact } = item;
  const company = detail.data?.item.company ?? item.company;
  const name = company.name ?? company.domain;

  // ---- the text: kept on this device as it is typed, so nothing is lost on reload or offline
  const [text, setText] = useState(() => readDraft(id) ?? original);
  const [restored] = useState(() => readDraft(id) !== null && readDraft(id) !== original);
  const [saved, setSaved] = useState<"saved" | "failed" | null>(null);
  const edited = text !== original;
  useEffect(() => {
    const timer = window.setTimeout(() => setSaved(writeDraft(id, edited ? text : null) ? "saved" : "failed"), 400);
    return () => window.clearTimeout(timer);
  }, [id, text, edited]);
  const [offline, setOffline] = useState(() => !navigator.onLine);
  // A few seconds of "Back online" after the connection returns. Edits live on this device only
  // (nothing is sent until approve), so it never says "synced".
  const [backOnline, setBackOnline] = useState(false);
  useEffect(() => {
    let timer = 0;
    const on = () => {
      setOffline(false);
      setBackOnline(true);
      window.clearTimeout(timer);
      timer = window.setTimeout(() => setBackOnline(false), 4000);
    };
    const down = () => {
      window.clearTimeout(timer);
      setBackOnline(false);
      setOffline(true);
    };
    window.addEventListener("online", on);
    window.addEventListener("offline", down);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("online", on);
      window.removeEventListener("offline", down);
    };
  }, []);
  const ro = off(readOnly);

  const lint = (item.message.lint_report ?? {}) as Lint;
  const issues = lint.issues ?? [];
  const skips = item.skips ?? [];
  const [flagRead, setFlagRead] = useState(false);
  const [skipsRead, setSkipsRead] = useState(false);
  const blocking = hasBlockingIssue(issues);
  // Edited words (a job seeker's or a seller's) are checked again by the server; Approve waits for it to say they pass.
  const [settled, setSettled] = useState(text);
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(text), 500);
    return () => window.clearTimeout(timer);
  }, [text]);
  const recheck = useQuery({
    queryKey: ["review-check", id, settled],
    enabled: edited && !readOnly,
    queryFn: () => ok(client.POST("/api/review/{message_id}/check", { params: { path: { message_id: id } }, body: { body: settled } })),
  });
  const editFails = edited && (settled !== text || recheck.isPending || recheck.data?.passes === false);
  const blockedByFlag = failsChecks({ flagged: item.flagged, edited, flagRead, issues, editFails });
  const blockedBySkips = skips.length > 0 && !skipsRead;
  const hasFooter = /\n\n-- ?\n/.test(original);
  const criteria = useMemo(() => criteriaOf(company.research), [company.research]);
  const tally = tallyOf(company);
  const address = emailOf(item);
  const page = item.proof_page ?? null;
  const linked = linkedIn(page, text);
  // A page that goes public on approve is seen first (decision: no page goes live unseen).
  const { unseen, previewOpen, openPreview, closePreview } = usePageGate(id, page, text);
  // A job seeker may approve with no mailbox: the note waits and is saved once one is connected.
  const waitsForMailbox = job && !sender && !mailboxes.pending;

  // ---- decisions
  const approve = useMutation({
    mutationFn: () =>
      ok(client.POST("/api/review/{message_id}/approve", { params: { path: { message_id: id } }, body: { edited_body: edited ? text : null, row_version: item.message.row_version, acknowledge_skips: skipsRead, acknowledge_flag: flagRead } })),
    onSuccess: () => {
      writeDraft(id, null);
      finish();
      toast({ message: `Approved · ${name}. ${sender ? `Saved as a draft in ${sender} within 15 minutes.` : job ? "It waits until you connect a mailbox." : "Saved as a draft within 15 minutes."}` });
      onAdvance();
    },
  });
  const rewrite = useMutation({
    mutationFn: () => ok(client.POST("/api/review/{message_id}/rewrite", { params: { path: { message_id: id } } })),
    onSuccess: () => {
      writeDraft(id, null);
      finish();
      toast({ message: `Sent back to be written again · ${name}` });
      if (onRewrite) onRewrite();
      else onAdvance();
    },
  });
  const [instructions, setInstructions] = useState("");
  const [revisedLint, setRevisedLint] = useState<Lint | null>(null);
  const revise = useMutation({
    mutationFn: (what: string) => ok(client.POST("/api/review/{message_id}/revise", { params: { path: { message_id: id } }, body: { instructions: what, current_body: text } })),
    onSuccess: (r) => {
      setText(r.body);
      setRevisedLint(r.lint_report as Lint);
      setInstructions("");
    },
  });
  // Opened straight from a card's "Not a fit" (Today): `?notafit=1` in the address.
  const [notFit, setNotFit] = useState(() => new URLSearchParams(window.location.search).get("notafit") === "1");
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);
  // The optional second step: teach the brief. It goes first, so a refusal leaves everything as it was.
  const ruleOut = useRuleOut(company.id);
  const ruleOutWords = useRuleOutWords();
  const [teach, setTeach] = useState(false);
  const [ruleText, setRuleText] = useState<string | null>(null);
  const rule = ruleText ?? reason.slice(0, RULE_OUT_MAX);
  const [ruleAdded, setRuleAdded] = useState<string | null>(null);
  const addRule = useMutation({
    mutationFn: () => ruleOut.add(rule),
    onSuccess: (text) => {
      setRuleAdded(text);
      ruleOut.added(text);
      reject.mutate();
    },
  });
  const reject = useMutation({
    mutationFn: () => ok(client.POST("/api/review/{message_id}/reject", { params: { path: { message_id: id } }, body: { reason: reason.trim() } })),
    onSuccess: () => {
      writeDraft(id, null);
      setNotFit(false);
      finish();
      // The server has no way to bring a rejected lead back, so this toast is honest and has no Undo.
      toast({ message: `Marked ${name} as not a fit. It has left the queue for good.` });
      onAdvance();
    },
  });

  const blockers = approveBlockers({ readOnly, failingChecks: blockedByFlag, skipsUnread: blockedBySkips, pageUnseen: unseen, pageDown: job && addressTrouble(page, text) === "dead", needsMailbox: !job && !sender && !mailboxes.pending });
  const canApprove = !approve.isPending && blockers.length === 0 && (job || Boolean(sender));
  // Said next to the button and in its tooltip: a flagged note and a clean one must not look the same. A job seeker's
  // note can still be approved with no mailbox, but when something else blocks it the mailbox is named too.
  const why = readOnly || canApprove || approve.isPending ? [] : !job || sender || mailboxes.pending ? blockers : [...blockers, REASON_MAILBOX];
  const whyText = why.length ? `Approve is off: ${why.join(". ")}.` : undefined;
  const approveNow = () => {
    if (canApprove) approve.mutate();
  };
  // A approves from the review screen itself; Ctrl or Cmd + Enter approves from the editor too.
  const latest = useRef(approveNow);
  latest.current = approveNow;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      // A held key must not run on into the next, unread draft.
      if (e.key !== "a" || e.repeat || e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return;
      if (inReview(e.target as HTMLElement)) latest.current();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // ---- what the note cites (Job Search) and which claims the profile does not back
  const cites = useMemo(
    () => (page ? [...page.content.done.map((d) => ({ text: d.title, note: d.source_kind === "code" ? "code" : d.source_kind === "write_up" ? "write-up" : "" })), ...page.content.links.map((l) => ({ text: l.label, note: "link" }))] : []),
    [page],
  );
  const unsupported = useMemo(() => {
    // Claims about the person first. A quoted phrase may hold an apostrophe ("I'm based in Pune").
    const quoted: string[] = [];
    for (const i of [...issues].sort((a, b) => Number(b.rule === "sender_claim") - Number(a.rule === "sender_claim")))
      for (const m of i.message.matchAll(/“([^”]{2,})”|"([^"]{4,})"|‘([^’]{4,})’|(?<![A-Za-z])'([^']{4,})'(?![A-Za-z])/g)) quoted.push((m[1] ?? m[2] ?? m[3] ?? m[4])!);
    return quoted;
  }, [issues]);
  const terms: Term[] = useMemo(() => [...cites.flatMap((c) => namesFor(c.text).map((text) => ({ text, kind: "cited" as const }))), ...unsupported.map((t) => ({ text: t, kind: "unsupported" as const }))], [cites, unsupported]);
  const { head, tail } = splitFooter(text);
  const parts = useMemo(() => splitTerms(head, terms), [head, terms]);
  const citedHere = cites.filter((c) => namedIn(head, c.text));
  const flagged = job && item.flagged;
  const claims = issues.filter((i) => i.rule === "sender_claim").length;
  /** The first quoted phrase that is really in the note, with the note as it reads without its sentence. */
  const removable = unsupported.map((claim) => ({ claim, without: removeSentence(head, claim) })).find((x) => x.without !== null);
  const editText = () => {
    setEditing(true);
    window.setTimeout(() => document.querySelector<HTMLTextAreaElement>("[data-review-editor]")?.focus(), 0);
  };
  /** Take the sentence that makes the claim out of the note; with no sentence to point at, open the editor. */
  const removeClaim = () => (removable ? setText(removable.without! + tail) : editText());

  const [editing, setEditing] = useState(!compact && !job);
  const [tone, setTone] = useState("");
  const { words: trackWords, privateTerms } = useTrack();
  // A warning, never a block: a person's own words are theirs to send.
  const said = saidIn(`${item.message.subject ?? ""}\n${text}`, privateTerms);
  // A tone already applied to this draft is not asked for again: clicking it twice must not rewrite twice.
  const pickTone = (value: string) => {
    if (value === tone || readOnly || revise.isPending) return;
    const text = { peer: job ? trackWords.peerAsk : SELLER_PEER, warm: "Warmer and more personal.", short: "Shorter." }[value];
    if (!text) return;
    setTone(value);
    revise.mutate(text, { onError: () => setTone("") });
  };
  const score = scoreParts(company.research);

  const opening = (item.message.snippets as { opening?: { headline: string; url: string; date?: string | null } | null } | null)?.opening;
  // Where the address came from and who checked it (seller only, b-daily:224).
  const provenance = !job && address && (
    <p className="mt-0.5 text-label text-muted">
      {PROVENANCE[address.provenance]}
      {address.found_by && `, found by: ${serviceName(address.found_by)}`}
      {address.verified_by && `, checked by: ${serviceName(address.verified_by)}`}
      {address.verified_at && ` ${ago(address.verified_at)}`}
    </p>
  );
  const title = `${job ? "Intro note" : "Outreach draft"} to ${contact.full_name ?? words.contact}${contact.title ? `, ${contact.title}` : ""}`;

  const preflight = (
    <ul className="flex flex-wrap items-center gap-2" aria-label="Checks before approving">
      <li>{address?.status === "valid" || address?.status === "catch_all_resolved" || address?.verification_skipped ? <StatusBadge kind="verified" label={address.verification_skipped ? "Email not verified" : "Email verified"} /> : <EmailBadge item={item} />}</li>
      {!compact && (
        <li>
          <StatusBadge kind="unknown" label="Suppression: checked on approve" />
        </li>
      )}
      <li>{hasFooter ? <StatusBadge kind="verified" label="Opt-out line present" /> : <StatusBadge kind="check" label="Opt-out line missing" />}</li>
      {!compact && (
        <>
          <li>
            <StatusBadge kind="unknown" label="Domain history: not known" />
          </li>
          <li className="inline-flex min-h-6 items-center gap-1 rounded-full border border-line-strong bg-surface-2 px-2.5 text-label font-semibold text-ink-2">
            <Coins className="size-3.5" aria-hidden /> Cost so far: not known
          </li>
        </>
      )}
    </ul>
  );

  const flagBox = (item.flagged || skips.length > 0) && !(job && skips.length === 0) && (
    <div className="space-y-3">
      {item.flagged && !job && (
        <Notice tone="warn" title="The checker flagged this draft">
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {issues.map((i) => (
              <FlagReason key={i.rule + i.message} text={plainError(i.message)} rule={i.rule} />
            ))}
          </ul>
          {edited ? (
            recheck.data?.passes === false ? null : <p className="mt-2">You edited the text, which counts as reading this.</p>
          ) : (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              {issues.length > 0 && (
                <Button size="sm" variant="primary" ai busy={rewrite.isPending} disabled={readOnly} {...ro} onClick={() => rewrite.mutate()}>
                  Rewrite this {words.message.toLowerCase()}
                </Button>
              )}
              <Button size="sm" variant="secondary" onClick={editText}>
                Remove: edit the text
              </Button>
              <Button size="sm" variant="secondary" aria-pressed={flagRead} onClick={() => setFlagRead(!flagRead)}>
                {flagRead ? (
                  <>
                    <CheckIcon className="size-4" aria-hidden /> Kept: I read this
                  </>
                ) : (
                  "Keep as written"
                )}
              </Button>
            </div>
          )}
        </Notice>
      )}
      {skips.length > 0 && (
        <Notice tone="warn" title={`This ${words.message.toLowerCase()} relies on checks you skipped`}>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {skips.map((s) => (
              <li key={s.kind}>{s.text.charAt(0).toUpperCase() + s.text.slice(1)}.</li>
            ))}
          </ul>
          <label className="mt-2 flex min-h-6 items-start gap-2 text-small text-ink">
            <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={skipsRead} onChange={(e) => setSkipsRead(e.target.checked)} />I know these checks were skipped, and I approve anyway
          </label>
        </Notice>
      )}
    </div>
  );

  // Only say an edit is kept when this device really kept it (storage can be refused).
  const pill = "inline-flex min-h-6 items-center gap-1.5 rounded-full px-2.5 text-label font-semibold";
  const status = (
    <span role="status" className="inline-flex items-center gap-1.5">
      {offline ? (
        saved === "failed" && edited ? (
          <span className={`${pill} bg-attention-soft text-attention`}>
            <CloudOff className="size-3.5" aria-hidden /> Offline — this browser can't keep your edits
          </span>
        ) : (
          <span className={`${pill} bg-attention-soft text-attention`}>
            <CloudOff className="size-3.5" aria-hidden /> Offline — your edits are saved on this device
          </span>
        )
      ) : backOnline ? (
        <span className={`${pill} bg-good-soft text-good`}>
          <Cloud className="size-3.5" aria-hidden /> Back online
        </span>
      ) : saved === "failed" && edited ? (
        "Not kept on this device: approve to save it"
      ) : saved === "saved" && edited ? (
        "Saved on this device"
      ) : restored ? (
        "Restored your unsaved edit"
      ) : null}
    </span>
  );

  const noteBody = editing ? (
    <Field label={job ? "Note, exactly as it will be drafted" : "Message"}>
      {(p) => (
        <Textarea
          {...p}
          data-review-editor
          rows={Math.max(6, Math.min(20, head.split("\n").reduce((n, l) => n + Math.max(1, Math.ceil(l.length / 70)), 0)))}
          value={head}
          onChange={(e) => setText(e.target.value + tail)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !e.repeat) approveNow();
          }}
          readOnly={readOnly}
          className="w-full resize-y"
        />
      )}
    </Field>
  ) : (
    <p className="text-body leading-relaxed whitespace-pre-wrap text-ink">
      {parts.map((p, i) =>
        p.kind === "cited" ? (
          <mark key={i} className="rounded bg-accent-mode-soft px-0.5 text-ink underline decoration-accent-mode decoration-2 underline-offset-4">
            {p.text}
          </mark>
        ) : p.kind === "unsupported" ? (
          <mark key={i} className="rounded bg-attention-soft px-0.5 text-attention underline decoration-attention-dot decoration-2 underline-offset-4">
            {p.text}
          </mark>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </p>
  );

  // Both kinds of workspace: one tap asks for a rewrite in that tone, once per draft.
  const toneRow = (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <fieldset disabled={readOnly} {...ro} className="min-w-0">
      <Segmented
        label="Tone"
        value={tone}
        onChange={pickTone}
        options={[
          { value: "peer", label: "Peer-to-peer" },
          { value: "warm", label: "Warmer" },
          { value: "short", label: "Shorter" },
        ]}
      />
      </fieldset>
      <span className="flex items-center gap-2 text-small text-muted">
        {revise.isPending && "Rewriting…"}
        <span className="tnum">{wordCount(head)} words</span>
      </span>
    </div>
  );

  // Job Search on a phone (screen 6e): one card holds who it is for, the note, what it cites, the
  // claim check and the tone, under the mode's accent edge.
  const compactJob = compact && job;
  // The same person's LinkedIn message, their place on the company's page, and its roles or signals.
  // Then the lead's own: the search that found it, its campaign and the person's plan for it.
  const links = (
    <>
      <PersonLinks companyId={company.id} contactId={contact.id} here="email" className="mt-1" />
      <CompanyLinks companyId={company.id} here="email" />
    </>
  );
  const cardHead = compactJob && (
    <div className="mb-4">
      <div className="flex items-start justify-between gap-3">
        <LeadIcon domain={company.domain} name={name} />
        <h2 className="min-w-0 flex-1 text-heading font-semibold break-words text-ink">
          <Link to="/leads/$companyId" params={{ companyId: company.id }} className="hover:underline">
            {name}
          </Link>
          {item.best_role && <span> — {item.best_role.title}</span>}
        </h2>
        <span className="shrink-0 rounded-full bg-accent-mode-soft px-3 py-1 text-label font-semibold whitespace-nowrap text-ink">
          {words.score} <span className="tnum">{company.fit_score ?? "—"}</span>
        </span>
      </div>
      <p className="mt-1 text-small text-ink-2">
        To {contact.full_name ?? words.contact}
        {contact.title && `, ${contact.title}`}
      </p>
      {item.best_role && <RoleLine role={item.best_role} className="mt-1 text-small" />}
      <p className="mt-1 flex flex-wrap items-center gap-2 text-small text-muted">
        <EmailBadge item={item} /> <span className="break-all">{address?.email ?? ""}</span>
      </p>
      {links}
    </div>
  );

  const editorCard = (
    <Card className={compactJob ? "border-t-4 border-t-accent-mode p-5" : "p-5"} aria-label={`${words.message} editor`}>
      {cardHead}
      {!job && (
        <div className="mb-3">
          <div className="text-label font-semibold text-muted uppercase">Subject</div>
          <div className="mt-1 flex items-start justify-between gap-3">
            <div className="min-w-0 flex-1 rounded-control bg-surface-2 px-3 py-2 text-body font-semibold text-ink lg:border lg:border-line">{item.message.subject}</div>
            {compact && (
              <Button variant="tertiary" size="sm" disabled={readOnly} {...ro} onClick={() => setEditing(!editing)} aria-pressed={editing}>
                <Pencil className="size-4" aria-hidden /> {editing ? "Done" : "Edit"}
              </Button>
            )}
          </div>
        </div>
      )}
      {job && (
        <div className={compactJob ? "mb-3 flex items-start justify-between gap-3 border-t border-line pt-3" : "mb-3 flex items-start justify-between gap-3"}>
          <div className="min-w-0">
            <div className="text-label font-semibold text-muted uppercase">Subject</div>
            <div className="text-body font-semibold break-words text-ink">{item.message.subject}</div>
          </div>
          <Button variant="tertiary" size="sm" disabled={readOnly} {...ro} onClick={() => setEditing(!editing)} aria-pressed={editing}>
            <Pencil className="size-4" aria-hidden /> {editing ? "Done" : "Edit"}
          </Button>
        </div>
      )}
      <div className={job && !compact ? "grid gap-5 lg:grid-cols-[minmax(0,1fr)_13rem]" : undefined}>
        <div className="min-w-0">
          {noteBody}
          {tail && (
            <p className="mt-3 rounded-control bg-surface-2 px-3 py-2 text-small whitespace-pre-wrap text-muted lg:border lg:border-line">{tail.replace(/^\n\n-- ?\n/, "")}</p>
          )}
        </div>
        {compactJob && (
          <p aria-label="Cited from your profile" className="mt-3 text-small text-ink-2">
            {citedHere.length ? (
              <>
                Cited: {citedHere.map((c, i) => (
                  <span key={c.text}>
                    {i > 0 && " · "}
                    {c.text}
                    {c.note && <span className="text-muted"> ({c.note})</span>}
                  </span>
                ))}
              </>
            ) : (
              <span className="text-muted">We did not spot a name from your page in this note.</span>
            )}
          </p>
        )}
        {job && !compact && (
          <aside aria-label="Cited from your profile" className="border-l border-line pl-5">
            <h3 className="mb-2 text-label font-semibold text-muted uppercase">Cited from your profile</h3>
            {citedHere.length ? (
              <ul className="space-y-2">
                {citedHere.map((c) => (
                  <li key={c.text} className="flex items-start gap-2 text-small text-ink">
                    <span aria-hidden className="mt-1.5 size-2 shrink-0 rounded-full bg-accent-mode" />
                    <span>
                      {c.text} {c.note && <span className="text-muted">({c.note})</span>}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-small text-muted">We did not spot a project or link from your page in this note.</p>
            )}
          </aside>
        )}
      </div>
      {flagged && (
        <div className={compactJob ? "mt-4 rounded-control bg-attention-soft px-3 py-2" : "mt-4 border-t border-line pt-3"}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className={compactJob ? "inline-flex min-w-0 items-start gap-2 text-small font-semibold text-attention" : "inline-flex min-h-8 items-center gap-2 rounded-full bg-attention-soft px-3 text-small font-semibold text-attention"}>
              <AlertTriangle className="size-4 shrink-0" aria-hidden />
              {claims ? `${claims} ${claims === 1 ? "claim" : "claims"} not in your profile` : "The checker flagged this note"}
            </span>
            {!edited && (
              <span className="flex gap-1">
                {issues.length > 0 && (
                  <Button size="sm" variant="primary" ai busy={rewrite.isPending} disabled={readOnly} {...ro} onClick={() => rewrite.mutate()}>
                    Rewrite this note
                  </Button>
                )}
                <Button size="sm" variant="secondary" disabled={readOnly} {...ro} onClick={removeClaim}>
                  {removable ? "Remove" : "Remove: edit the text"}
                </Button>
                <Button size="sm" variant="tertiary" aria-pressed={flagRead} onClick={() => setFlagRead(!flagRead)}>
                  {flagRead ? (
                    <>
                      <CheckIcon className="size-4" aria-hidden /> Kept
                    </>
                  ) : (
                    "Keep"
                  )}
                </Button>
              </span>
            )}
          </div>
          <ul aria-label="What the checker flagged" className="mt-2 list-disc space-y-0.5 pl-5 text-small text-ink-2 [overflow-wrap:anywhere]">
            {issues.map((i) => (
              <FlagReason key={i.rule + i.message} text={plainError(i.message)} rule={i.rule} />
            ))}
          </ul>
          {edited && recheck.data?.passes !== false && <p className="mt-2 text-small text-muted">You edited the text, which counts as reading this.</p>}
          {edited && job && recheck.data?.passes === false && (
            <ul aria-label="What your edit still fails" className="mt-2 list-disc space-y-0.5 pl-5 text-small text-ink-2 [overflow-wrap:anywhere]">
              {recheck.data.reasons.map((r) => (
                <li key={r}>{plainError(r)}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {job && !item.flagged && (issues.length > 0 || item.proof_page_reason === "no_https") && (
        <div aria-label="To look at" className="mt-4 border-t border-line pt-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Tooltip text={hint("to.look.at")}><span tabIndex={0} className="text-small font-semibold text-attention">To look at</span></Tooltip>
            {!edited && issues.length > 0 && (
              <Button size="sm" variant="secondary" ai busy={rewrite.isPending} disabled={readOnly} {...ro} onClick={() => rewrite.mutate()}>
                Rewrite this note
              </Button>
            )}
          </div>
          <ul className="mt-2 list-disc space-y-0.5 pl-5 text-small text-ink-2 [overflow-wrap:anywhere]">
            {issues.map((i) => (
              <FlagReason key={i.rule + i.message} text={plainError(i.message)} rule={i.rule} />
            ))}
            {item.proof_page_reason === "no_https" && <li>No page link: the note stays private. Add your proof-of-work page link to cite it.</li>}
          </ul>
        </div>
      )}
      {compactJob && <div className="mt-4 border-t border-line pt-3">{toneRow}</div>}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-line pt-3 text-small text-muted">
        <span className="tnum">
          {compactJob ? "" : `${wordCount(head)} words`}
          {lint.reading_grade != null && (
            <Tooltip text={hint("note.grade")}>
              <span tabIndex={0} data-testid="note-grade">
                {compactJob ? "" : " · "}
                {compactJob ? `Grade ${lint.reading_grade}` : `grade ${lint.reading_grade}`}
              </span>
            </Tooltip>
          )}
          {edited && <span className="ml-2 font-semibold text-ink-2">Edited by you</span>}
        </span>
        <span className="flex items-center gap-3">
          {status}
          {!job && <span>{hasFooter ? "Plain text · personalized" : "Plain text"}</span>}
          {edited && (
            <Button variant="tertiary" size="sm" onClick={() => setText(original)}>
              <RotateCcw className="size-4" aria-hidden /> Undo my edits
            </Button>
          )}
        </span>
      </div>
    </Card>
  );


  const changes = (
    <Fold title="Ask for changes" summary="Rewrite, or write it again">
      <p className="mb-2 text-small text-muted">The text above, with your edits, is rewritten as you say. Nothing is saved until you approve.</p>
      <div className="mb-2 flex flex-wrap gap-1.5">
        {TONES[mode].map((s) => (
          <ChipToggle key={s} disabled={readOnly} picked={instructions.includes(s)} onToggle={() => setInstructions(instructions.includes(s) ? instructions.replace(s, "").trim() : `${instructions.trim()} ${s}`.trim())}>
            {s.replace(/\.$/, "")}
          </ChipToggle>
        ))}
      </div>
      <Field label="Instructions for the rewrite">{(p) => <Textarea {...p} rows={2} value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder={job ? "For example: mention my payments project; ask for a short call" : "For example: more formal; ask for a call in December"} />}</Field>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button variant="secondary" size="sm" busy={revise.isPending} ai disabled={!instructions.trim() || readOnly} {...ro} onClick={() => revise.mutate(instructions.trim())}>
          Rewrite with these changes
        </Button>
        <Button variant="tertiary" size="sm" busy={rewrite.isPending} ai disabled={readOnly} onClick={() => rewrite.mutate()} title={`Cancel this ${words.message.toLowerCase()} and have the next run write a new one`} {...ro}>
          Write it again
        </Button>
      </div>
      {(revise.isError || rewrite.isError) && (
        <Notice tone="error" title="That did not work" className="mt-2">
          Nothing was changed. Try again.
        </Notice>
      )}
      {revisedLint && (revisedLint.issues ?? []).length > 0 && (
        <Notice tone="warn" title="The rewrite does not pass every check" className="mt-2">
          <ul className="list-disc pl-4">
            {revisedLint.issues?.map((i) => (
              <FlagReason key={i.rule + i.message} text={plainError(i.message)} rule={i.rule} />
            ))}
          </ul>
          You can still approve it: your instructions come first.
        </Notice>
      )}
    </Fold>
  );

  const tallyText = tally ? tallyWords(criteria) : "Not scored against a brief";
  const evidence = (
    <>
      {opening ? (
        <p className="mb-3 text-small text-muted">
          Opens with:{" "}
          <a href={opening.url} target="_blank" rel="noreferrer" className="font-semibold text-primary hover:underline">
            {opening.headline}
          </a>
          {opening.date && ` (${opening.date})`}. Check it is right before you approve.
        </p>
      ) : (
        !job && <p className="mb-3 text-small text-muted">Opens with a fact from their own site: research found no dated news about them.</p>
      )}
      {company.fit_reason && !criteria.length && <p className="mb-3 text-body text-ink-2">{company.fit_reason}</p>}
      <CriteriaList criteria={criteria} domain={company.domain} />
      {(detail.data?.notes ?? []).map((n) => (
        <Notice key={n} tone="info" title={job ? "Also known" : "Your note"} className="mt-3">
          {n}
        </Notice>
      ))}
    </>
  );
  const whyCard = compact ? (
    <Fold title={job ? "Why this company" : "Why this account"} summary={tally ? `(${tallyText})` : undefined}>
      {evidence}
    </Fold>
  ) : (
    <Card className="p-5" aria-label={job ? "Why this company" : "Ideal Customer Profile (ICP) evidence"}>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-heading font-semibold text-ink">{job ? "Why this company" : "Ideal Customer Profile (ICP) evidence"}</h3>
        {!job && (
          <span className="flex items-center gap-3 text-small text-muted">
            {score && (
              <span className="tnum">
                Must-haves {score.must}/80 · Signals {score.signals}/20
              </span>
            )}
            {company.fit_score != null && <span className="tnum rounded-full bg-primary px-3 py-0.5 text-label font-semibold text-primary-ink">Fit {company.fit_score}</span>}
          </span>
        )}
      </div>
      {!job && score && (
        <div className="mb-3 flex h-2 overflow-hidden rounded-full bg-surface-3" role="img" aria-label={`Must-haves ${score.must} of 80, signals ${score.signals} of 20`}>
          <div className="bg-good-dot" style={{ width: `${score.must}%` }} />
          <div className="bg-primary" style={{ width: `${score.signals}%` }} />
        </div>
      )}
      {evidence}
    </Card>
  );

  const pipeline = job && !compact && (
    <ol aria-label="Where this note is" className="flex flex-wrap items-center gap-1.5 text-label font-semibold">
      <li className="inline-flex min-h-6 items-center gap-1 rounded-full bg-good-soft px-2.5 text-good">
        <CheckIcon className="size-3.5" aria-hidden /> Copy
      </li>
      <ArrowRight className="size-3.5 text-faint" aria-hidden />
      <li aria-current="step" className="inline-flex min-h-6 items-center rounded-full border border-primary bg-surface px-2.5 text-ink">
        Human review (current)
      </li>
      <ArrowRight className="size-3.5 text-faint" aria-hidden />
      <li className="inline-flex min-h-6 items-center rounded-full bg-stopped-soft px-2.5 text-stopped">Mailbox draft</li>
    </ol>
  );

  const header = compactJob ? null : compact ? (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <LeadIcon domain={company.domain} name={name} />
        <div className="min-w-0 flex-1">
          <h2 className="text-heading font-semibold break-words text-ink">
            <Link to="/leads/$companyId" params={{ companyId: company.id }} className="hover:underline">
              {name}
            </Link>
          </h2>
          <p className="text-small text-ink-2">
            {contact.full_name ?? words.contact}
            {contact.title && `, ${contact.title}`}
          </p>
        </div>
        <span className="shrink-0 rounded-full bg-surface-3 px-3 py-1 text-label font-semibold text-ink-2">
          {words.score} <span className="tnum text-primary">{company.fit_score ?? "—"}</span>
        </span>
      </div>
      {!job && address?.email && <p className="mt-1 text-small break-all text-muted">{address.email}</p>}
      {provenance}
      {!job && <div className="mt-3">{preflight}</div>}
      {job && item.best_role && <RoleLine role={item.best_role} className="mt-2 text-small" />}
      {job && (
        <p className="mt-2 text-small text-muted">
          <EmailBadge item={item} /> <span className="break-all">{address?.email ?? ""}</span>
        </p>
      )}
      {links}
    </Card>
  ) : (
    <div className="space-y-2">
      <div className="flex items-start gap-3">
        <LeadIcon domain={company.domain} name={name} size="lg" />
        <h2 className="min-w-0 text-title font-semibold break-words text-ink">
          {title} ·{" "}
          <Link to="/leads/$companyId" params={{ companyId: company.id }} className="hover:underline">
            {name}
          </Link>
        </h2>
      </div>
      {job ? (
        <p className="flex flex-wrap items-start gap-x-2 text-body text-ink-2">
          {item.best_role && (
            <>
              <RoleLine role={item.best_role} />
              <span aria-hidden>·</span>
            </>
          )}
          <span>
            {words.score} <span className="tnum font-semibold text-ink">{company.fit_score ?? "—"}</span>
          </span>
          {address?.email && <span className="text-muted">· {address.email}</span>}
        </p>
      ) : (
        <>
          {/* Who it goes to, before anything is approved (b-daily:223). */}
          <p className="flex flex-wrap items-center gap-x-2 text-body text-ink-2">
            <span>
              To {contact.full_name ?? words.contact}
              {contact.title && `, ${contact.title}`}
            </span>
            {address?.email && <span className="break-all text-muted">· {address.email}</span>}
          </p>
          {provenance}
          {preflight}
        </>
      )}
      {links}
      {pipeline}
    </div>
  );

  /** The one primary action: approve, worded for where the draft goes. */
  const primary = (className: string, lead: string, showSender = true) =>
    sender ? (
      <Button variant="primary" className={className} busy={approve.isPending} disabled={!canApprove} title={whyText} {...ro} onClick={approveNow}>
        <span className="min-w-0 text-center">
          {lead} {showSender && <span className="[overflow-wrap:anywhere]">{sender}</span>}
        </span>
      </Button>
    ) : mailboxes.pending ? (
      <Button variant="primary" className={className} busy disabled>
        Checking your mailbox…
      </Button>
    ) : job ? (
      <Button variant="primary" className={className} busy={approve.isPending} disabled={!canApprove} title={whyText} {...ro} onClick={approveNow}>
        <span className="text-center">Approve — saves when you connect a mailbox</span>
      </Button>
    ) : mailboxes.error ? (
      <Button variant="primary" className={className} disabled>
        Approve
      </Button>
    ) : (
      <Link to="/settings" search={{ tab: "mailboxes" }} className={buttonClass("primary", "md", className)}>
        Connect a mailbox to approve
      </Link>
    );

  const bar = (
    <div className={compact ? "sticky bottom-14 z-10 -mx-4 border-t border-line bg-surface px-4 py-3 lg:bottom-0" : "sticky bottom-0 z-10 -mx-1 border-t border-line bg-bg/95 px-1 pt-3 pb-1 backdrop-blur"}>
      {!compact && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <Button variant="tertiary" size="sm" disabled={readOnly} {...ro} onClick={() => setNotFit(true)}>
            Not a fit → add reason to {ruleOutWords.many}
          </Button>
          <span className="ml-auto flex items-center gap-1.5 text-label text-muted" aria-label="Keyboard shortcuts">
            <Kbd>A</Kbd> approve · <Kbd>J/K</Kbd> next
          </span>
          <Button variant="secondary" onClick={onSkip}>
            Skip
          </Button>
          {primary("max-w-full min-h-12", "Approve & save draft to")}
        </div>
      )}
      {compact && (
        <div className="flex flex-col gap-2">
          <div className="grid grid-cols-2 gap-2">
            <Button variant="secondary" onClick={onSkip}>
              Skip
            </Button>
            <Button variant="secondary" disabled={readOnly} {...ro} onClick={() => setNotFit(true)}>
              Not a fit
            </Button>
          </div>
          {address?.email && <p className="text-small text-muted [overflow-wrap:anywhere]">To {address.email}</p>}
          {primary("w-full", "Approve & save draft to")}
        </div>
      )}
      {whyText && (
        <p data-testid="approve-why" className="mt-2 text-small font-semibold text-ink-2">
          {whyText}
        </p>
      )}
      <p id={readOnly ? READ_ONLY_NOTE : undefined} className="mt-2 text-small text-muted">
        {readOnly ? (
          "You are viewing this workspace read-only."
        ) : blockedByFlag ? (
          editFails ? "Your edit still fails a check, or is being checked. Change what is listed to approve." : blocking ? "This note fails a check. Rewrite it or edit the text to approve." : "Read what was flagged, or edit the text, to approve."
        ) : blockedBySkips ? (
          "Tick the box about skipped checks to approve."
        ) : unseen ? (
          <>
            Approving makes your page public.{" "}
            <button type="button" onClick={openPreview} className="rounded font-semibold text-primary underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
              See the page first
            </button>
          </>
        ) : waitsForMailbox ? (
          <>
            Nothing is sent. The {words.message.toLowerCase()} waits here until a mailbox is connected.{page ? ` ${pageHint(page, linked)}` : ""}{" "}
            <Link to="/settings" search={{ tab: "mailboxes" }} className="rounded font-semibold text-primary hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
              Connect a mailbox
            </Link>
          </>
        ) : job && page ? (
          `Nothing is sent. ${pageHint(page, linked)}`
        ) : (
          "Approving sends nothing: it is saved as a draft in your mailbox."
        )}
      </p>
      {mailboxes.error && !sender && (
        <Notice tone="error" title="We couldn't check your mailboxes" className="mt-2" action={<Button variant="secondary" size="sm" onClick={mailboxes.retry}>Try again</Button>}>
          {job ? "You can still approve: the note waits until a mailbox is connected." : "Approving needs a connected mailbox."}
        </Notice>
      )}
      {approve.isError && (
        <Notice tone="error" title={offline ? "Offline — saved on this device" : "Not approved"} className="mt-2">
          {offline ? "Your edit is kept here. Approve again when you are back online." : approve.error instanceof Error ? approve.error.message : "Try again."}
        </Notice>
      )}
    </div>
  );

  const trouble = job ? addressTrouble(page, text) : null;
  const proof = job && page !== undefined && (
    <Fold title="Your proof-of-work page" summary={trouble ? "Check the address" : page ? page.state : "None"} defaultOpen={Boolean(trouble)}>
      <ProofPane messageId={id} companyId={company.id} page={page} text={text} original={original} setText={setText} onPreview={openPreview} readOnly={readOnly} />
    </Fold>
  );

  // ---- what the person changed, word by word, and what happened to this draft so far
  const diff = useMemo(() => (edited ? wordDiff(original, text) : []), [edited, original, text]);
  const counted = diffCount(diff);
  const yourChanges = edited && (
    <Fold title="Your changes" summary={<span className="tnum">{`${counted.added} added · ${counted.removed} removed`}</span>}>
      <p aria-label="Your changes, word by word" className="text-body leading-relaxed whitespace-pre-wrap text-ink-2 [overflow-wrap:anywhere]">
        {diff.map((part, i) =>
          part.kind === "added" ? (
            <ins key={i} className="rounded bg-good-soft text-good no-underline">
              <span className="sr-only">added: </span>
              {part.value}
            </ins>
          ) : part.kind === "removed" ? (
            <del key={i} className="rounded bg-error-soft text-error line-through">
              <span className="sr-only">removed: </span>
              {part.value}
            </del>
          ) : (
            <span key={i}>{part.value}</span>
          ),
        )}
      </p>
    </Fold>
  );
  const steps = detail.data?.history ?? [];
  const history = (
    <Fold
      title={`History of this ${words.message.toLowerCase()}`}
      summary={detail.isPending ? "Loading…" : detail.isError ? "Not loaded" : steps.length ? <span className="tnum">{`${steps.length} ${steps.length === 1 ? "step" : "steps"} · last ${ago(steps.at(-1)!.at)}`}</span> : "No steps yet"}
    >
      {detail.isPending ? (
        <div className="space-y-2" aria-busy="true" aria-label="Loading">
          <Block className="h-5" />
          <Block className="h-5" />
          <Block className="h-5" />
        </div>
      ) : detail.isError ? (
        <ErrorState title="The history did not load" onRetry={() => void detail.refetch()} />
      ) : steps.length ? (
        <ol className="space-y-2.5">
          {steps.map((h, i) => (
            <li key={i}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                <span className="text-body font-semibold text-ink">{h.what}</span>
                <time dateTime={h.at} title={when(h.at)} className="text-small text-muted">
                  {ago(h.at)} · {h.actor === "system" ? "the engine" : h.actor === "operator" ? "you" : h.actor.replace(":", " ")}
                </time>
              </div>
              {h.detail && <p className="text-small text-muted">{h.detail}</p>}
            </li>
          ))}
        </ol>
      ) : (
        <p className="text-small text-muted">Nothing has happened to it yet beyond being written.</p>
      )}
    </Fold>
  );

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {header}
      {flagBox}
      {!job && edited && recheck.data?.passes === false && (
        <Notice tone="warn" title="Your edit still fails a check">
          <ul aria-label="What your edit still fails" className="mt-1 list-disc space-y-0.5 pl-4 [overflow-wrap:anywhere]">
            {recheck.data.reasons.map((r) => (
              <li key={r}>{plainError(r)}</li>
            ))}
          </ul>
        </Notice>
      )}
      {said.length > 0 && (
        <Notice tone="warn" title={PRIVACY_WORDS.warnTitle}>
          {PRIVACY_WORDS.warn(said.map((t) => `“${t}”`).join(", "))}
        </Notice>
      )}
      {editorCard}
      {yourChanges}
      {!compactJob && toneRow}
      {whyCard}
      <ResearchFold research={company.research} answers={company.research_answers} />
      <ChecksFold job={job} lint={item.message.lint_report ? lint : null} flagged={item.flagged} company={company} rulesOn={rulesOn} />
      {proof}
      {changes}
      {history}
      {bar}
      {job && page && <PagePreview page={page} open={previewOpen} onClose={closePreview} />}
      <ConfirmDialog
        open={notFit && !readOnly}
        title={`Not a fit: ${name}?`}
        confirmLabel="Not a fit"
        danger
        busy={reject.isPending || addRule.isPending}
        onCancel={() => {
          setNotFit(false);
          setReasonError(null);
          addRule.reset();
        }}
        onConfirm={() => {
          if (!reason.trim()) return setReasonError("Say why: the reason is kept with the " + words.record.toLowerCase() + ".");
          if (teach && !ruleAdded && !rule.trim()) return setReasonError(`Write the ${ruleOutWords.one}, or untick it.`);
          setReasonError(null);
          if (teach && !ruleAdded) addRule.mutate();
          else reject.mutate();
        }}
      >
        <p className="mb-3 text-small text-muted">
          This ends work on {name}: nothing is drafted and it leaves the queue. It cannot be undone.
        </p>
        <div className="mb-2 flex flex-wrap gap-1.5">
          {REASONS[mode].map((r) => (
            <ChipToggle key={r} picked={reason === r} onToggle={() => setReason(reason === r ? "" : r)}>
              {r}
            </ChipToggle>
          ))}
        </div>
        <Field label="Why" error={reasonError}>
          {(p) => <Input {...p} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: wrong person, or not a fit" />}
        </Field>
        <div className="mt-3 border-t border-line pt-3">
          {ruleAdded ? (
            <p className="text-small text-ink-2">
              Added to your {ruleOutWords.many}: '{ruleAdded}'
            </p>
          ) : (
            <label className="flex min-h-6 items-start gap-2 text-small font-semibold text-ink">
              <input
                type="checkbox"
                className="mt-0.5 size-4 accent-primary"
                checked={teach}
                onChange={(e) => {
                  setTeach(e.target.checked);
                  addRule.reset();
                }}
              />
              Also add to {ruleOutWords.many} (optional)
            </label>
          )}
          {teach && !ruleAdded && (
            <div className="mt-2">
              <Field label={`New ${ruleOutWords.one}`} hint={`Goes into your ${ruleOutWords.brief}. ${RULE_OUT_EFFECT}`} error={addRule.isError ? `${ruleOutProblem(addRule.error)} Nothing was changed. Untick it to carry on without it.` : null}>
                {(p) => (
                  <Input
                    {...p}
                    value={rule}
                    maxLength={RULE_OUT_MAX}
                    onChange={(e) => {
                      setRuleText(e.target.value);
                      addRule.reset();
                    }}
                  />
                )}
              </Field>
            </div>
          )}
        </div>
        {reject.isError && (
          <p role="alert" className="mt-2 flex items-center gap-1 text-small text-error">
            <AlertTriangle className="size-4" aria-hidden /> It was not rejected. Try again.
          </p>
        )}
      </ConfirmDialog>
    </div>
  );
}

export type { Schemas };

/** One flagged reason: a long one shows its first line, with "More" for the rest. */
function FlagReason({ text, rule }: { text: string; rule?: string }) {
  const [open, setOpen] = useState(false);
  const tip = text.startsWith("Written under older writing rules") ? ruleHint("old_rules") : rule ? ruleHint(rule) : undefined;
  const long = text.length > 110;
  return (
    <li>
      {tip ? (
        <Tooltip text={tip}>
          <span tabIndex={0} className={long && !open ? "line-clamp-1" : undefined}>{text}</span>
        </Tooltip>
      ) : (
        <span className={long && !open ? "line-clamp-1" : undefined}>{text}</span>
      )}
      {long && (
        <button type="button" className="min-h-6 font-semibold underline" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Less" : "More"}
        </button>
      )}
    </li>
  );
}
