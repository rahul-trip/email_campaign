import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { CheckCircle2, MessageSquare } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../api/client";
import { isViewing, useCurrent, useIsAdmin } from "../app/session";
import { useEngine } from "../lib/engine";
import { shortDay } from "../lib/format";
import { count } from "../mode/dictionary";
import { useMode } from "../mode/ModeContext";
import { Block, Button, buttonClass, Empty, ErrorState, PageHeader } from "../ui/core";
import { Tabs } from "../ui/nav";
import { ScrollTabs } from "../ui/phone";
import { usePhone } from "../ui/usePhone";
import { ConfirmDialog } from "../ui/overlay";
import { findEmailAgain, useAct } from "./needsyou/act";
import { apply, NeedsFilter, narrowFromLink, narrowToLink } from "./needsyou/Filter";
import { useLinkFilters } from "../lib/listState";
import { HeldCard, type Ask } from "./needsyou/HeldCard";
import { CreditCard, FailedCard, WebsiteRow } from "./needsyou/OtherRows";
import { useRefreshAll, type SearchBag } from "./records/data";
import { poll } from "../lib/poll";

type Tab = "held" | "failed" | "credits" | "website";
const STEP_WORD: Record<string, string> = { research: "research", gate: "the fit check", contacts: "finding people", email: "finding an address", copy: "writing", deliver: "the mailbox" };
/** Older links named the tab by cause. */
const OLD_TAB: Record<string, Tab> = { contact: "held", rule: "held", stopped: "failed" };
type Question = Parameters<Ask>[0];

/** Needs you: what the engine stopped on, held or failed, each with why and what to do. */
export function NeedsYouPage() {
  const { mode, words } = useMode();
  const records = words.records.toLowerCase();
  const record = words.record.toLowerCase();
  const readOnly = isViewing(useCurrent().workspace);
  const canSkip = useIsAdmin(); // admins hold compliance.write
  const engine = useEngine();
  const stopped = !engine.loading && !engine.running;
  const search = useSearch({ strict: false }) as SearchBag;
  const navigate = useNavigate();
  const phone = usePhone();
  const refresh = useRefreshAll();
  const act = useAct();
  const [question, setQuestion] = useState<Question | null>(null);
  // Which "Resume at" is open: one at a time, so there is one primary button. Undefined: the first.
  const [resumeId, setResumeId] = useState<string | null | undefined>(undefined);
  // The search, filters and sort live in the link, so a reload or a shared link keeps them.
  const [narrow, setNarrow] = useLinkFilters(narrowFromLink, narrowToLink);

  // Held and failed are read apart, so each tab's number is that list's real total (cards show up to 200).
  const decision = useQuery({
    queryKey: ["companies", "needs", "decision", "held"],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { bucket: "decision", status: "held", include: "summary", sort: "fit", limit: 200 } } })),
    ...poll.lists,
  });
  const failures = useQuery({
    queryKey: ["companies", "needs", "decision", "failed"],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { bucket: "decision", status: "failed", include: "summary", sort: "fit", limit: 200 } } })),
    ...poll.lists,
  });
  // An address being checked waits for the engine, not a person, so it is not in that bucket.
  const checking = useQuery({
    queryKey: ["companies", "needs", "checking"],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { status: "held", hold_reason: "catch_all_resolving", include: "summary", sort: "fit", limit: 200 } } })),
    ...poll.lists,
  });
  const parked = useQuery({
    queryKey: ["companies", "needs", "credits"],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { waiting_for_credits: true, include: "summary", sort: "fit", limit: 200 } } })),
    ...poll.lists,
  });
  const waiting = useQuery({ queryKey: ["waiting"], queryFn: () => ok(client.GET("/api/targets/waiting")) });
  const usage = useQuery({ queryKey: ["usage"], queryFn: () => ok(client.GET("/api/usage")) });
  const reads = [decision, failures, checking, parked, waiting];

  const allHeld = [...(decision.data?.items ?? []), ...(checking.data?.items ?? [])];
  const allFailed = failures.data?.items ?? [];
  const allCredits = parked.data?.items ?? [];
  // The tab counts stay whole; the search, filters and sort narrow and order the cards shown.
  const held = apply(allHeld, narrow);
  const failed = apply(allFailed, narrow);
  const credits = apply(allCredits, narrow);
  const sites = waiting.data ?? [];
  const addedWaiting = usage.data?.waiting_rows ?? 0;
  const counts: Record<Tab, number> = { held: (decision.data?.total ?? 0) + (checking.data?.total ?? 0), failed: failures.data?.total ?? 0, credits: (parked.data?.total ?? 0) + addedWaiting, website: sites.length };
  const total = Object.values(counts).reduce((sum, n) => sum + n, 0);
  const loading = reads.some((q) => q.isPending);
  const failedRead = reads.some((q) => q.isError);

  const asked = String(search.tab);
  const first = (Object.keys(counts) as Tab[]).find((t) => counts[t] > 0) ?? "held";
  const tab: Tab = asked in counts ? (asked as Tab) : (OLD_TAB[asked] ?? first);
  // No number until every list has arrived: a 0 would read as "none".
  const named = (label: string, n: number) => (loading || failedRead ? label : `${label} · ${n}`);
  // Held and Failed are always there; the other two only while they hold something.
  const tabs = (
    [
      { value: "held", label: named("Held", counts.held) },
      { value: "failed", label: named("Failed", counts.failed) },
      { value: "credits", label: named("Credits", counts.credits) },
      { value: "website", label: named("Websites", counts.website) },
    ] as const
  )
    .filter((t) => t.value === "held" || t.value === "failed" || counts[t.value] > 0 || tab === t.value)
    // Tabs with something in them come first; empty ones follow (a stable sort keeps the order otherwise).
    .sort((a, b) => Number(counts[b.value] > 0) - Number(counts[a.value] > 0));

  const ask: Ask = setQuestion;
  const firstResume = held.find((c) => c.hold_reason === "needs_operator")?.id ?? null;
  const openResume = resumeId === undefined ? firstResume : resumeId;

  const linkedin = held.filter((c) => c.hold_reason === "linkedin_contacted").slice(0, 200).map((c) => c.id);
  const unproven = held.filter((c) => c.hold_reason === "catch_all_unverified").slice(0, 200).map((c) => c.id);
  const retryable = failed.slice(0, 200).map((c) => c.id);
  const byStep = Object.entries(
    failed.reduce<Record<string, string[]>>((acc, c) => {
      if (c.failed_stage) (acc[c.failed_stage] ??= []).push(c.id);
      return acc;
    }, {}),
  );
  const renew = usage.data?.period_end ? shortDay(usage.data.period_end) : null;
  const address = mode === "job" ? "address" : "email";

  const releaseAll = () =>
    ask({
      title: `Release ${count(linkedin.length, record, records)}?`,
      body: `Only those you messaged on LinkedIn are released. Their ${address} step runs again, then writing starts and knows about your message.`,
      label: "Release all",
      done: "Released. They run now.",
      run: async () => {
        const answer = await ok(client.POST("/api/companies/release-holds", { body: { company_ids: linkedin } }));
        return answer.skipped ? `${answer.retried} released, ${answer.skipped} had already moved on.` : undefined;
      },
    });

  const bulk =
    readOnly
      ? null
      : tab === "held" && unproven.length > 1
        ? {
            label: `Find ${address} again for all unproven (${unproven.length})`,
            q: { title: `Look again for ${unproven.length} addresses?`, body: "Each is checked once more with fresh answers. This uses AI credits for every one.", label: "Find again", done: "Looking again. They run now.", run: () => findEmailAgain(unproven) },
          }
        : tab === "failed" && retryable.length > 1
          ? {
              label: `Try again for all (${retryable.length})`,
              q: { title: `Try ${retryable.length} ${records} again?`, body: "Each goes back to the step that stopped and runs now. Steps that use AI credits will use them again; what was already found is reused.", label: "Try again", done: "Started again.", run: () => ok(client.POST("/api/companies/retry", { body: { company_ids: retryable } })) },
            }
          : tab === "credits" && credits.length
            ? { label: "Resume all now", q: { title: "Resume everything that is waiting?", body: "They carry on from where they paused. If credits are still out they will wait again.", label: "Resume all", done: "Resumed.", run: () => ok(client.POST("/api/companies/resume")) } }
            : null;

  const list = "space-y-3";
  // A job seeker's contact problems that already have a LinkedIn message (has_linkedin, ADR 0036):
  // the one page-wide step is to send those (screen 66). Customer Search keeps 88's plain header.
  const withLinkedIn = mode === "job" ? [...failed, ...held].filter((c) => c.has_linkedin && (c.failure_kind === "no_email" || c.failure_kind === "no_person" || c.hold_reason === "catch_all_unverified")).length : 0;
  const subtitle =
    !loading && !failedRead
      ? total === 0
        ? `${words.records} the engine stopped on show up here, each with why and what you can do.`
        : `${count(total, `${record} waits`, `${records} wait`)} for you. Each says why and what you can do; nothing here is dropped.`
      : `${words.records} the engine stopped on. Each says why and what you can do.`;

  return (
    <>
      <PageHeader
        title={words.needsYou}
        subtitle={subtitle}
        actions={
          withLinkedIn > 0 && (
            <Link to="/linkedin" className={buttonClass("primary")}>
              <MessageSquare className="size-4" aria-hidden /> {words.linkedin} ({withLinkedIn})
            </Link>
          )
        }
      />
      {stopped && total > 0 && (
        <p className="mb-4 rounded-card border border-line bg-surface-2 px-4 py-3 text-body text-ink">
          The engine is stopped, so released and retried {records} wait until it starts.
        </p>
      )}
      {phone ? (
        <ScrollTabs label="Kind" value={tab} onChange={(t) => void navigate({ to: ".", search: ((p: SearchBag) => ({ ...p, tab: t })) as never, replace: true })} tabs={tabs} />
      ) : (
        <Tabs label="Kind" value={tab} onChange={(t) => void navigate({ to: ".", search: ((p: SearchBag) => ({ ...p, tab: t })) as never, replace: true })} tabs={tabs} />
      )}
      <div className="mt-6">
        {failedRead ? (
          <ErrorState onRetry={() => void Promise.all(reads.map((q) => q.refetch()))} />
        ) : loading ? (
          <div className={list}>{[0, 1, 2, 3].map((i) => <Block key={i} className="h-28" />)}</div>
        ) : total === 0 ? (
          <Empty title="Nothing waits on your call">
            <CheckCircle2 className="mr-1 inline size-4 text-good" aria-hidden />
            Holds, failed steps and websites to confirm show up here.
          </Empty>
        ) : (
          <>
            {tab === "held" && linkedin.length > 0 && (
              <div className="mb-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-surface-2 px-4 py-3 sm:px-6">
                  <p className="min-w-0 text-body text-ink">
                    {count(linkedin.length, `${record} waits`, `${records} wait`)} because you messaged them on LinkedIn
                  </p>
                  {!readOnly && <Button onClick={releaseAll}>Release all ({linkedin.length})</Button>}
                </div>
                <p className="mt-2 px-1 text-small text-muted">Their {address} step runs again at no cost, knowing about your message.</p>
              </div>
            )}
            {tab !== "website" && (tab === "held" ? allHeld : tab === "failed" ? allFailed : allCredits).length > 0 && (
              <NeedsFilter
                value={narrow}
                onChange={setNarrow}
                rows={tab === "held" ? allHeld : tab === "failed" ? allFailed : allCredits}
                shown={(tab === "held" ? held : tab === "failed" ? failed : credits).length}
                total={counts[tab]}
              />
            )}
            {bulk && (
              <div className="mb-3 flex justify-end">
                <Button size="sm" onClick={() => ask(bulk.q)}>
                  {bulk.label}
                </Button>
              </div>
            )}
            {(tab === "held" || tab === "failed") && counts[tab] > (tab === "held" ? allHeld : allFailed).length && (
              <p className="mb-3 text-small text-muted">
                Showing {(tab === "held" ? allHeld : allFailed).length} of {counts[tab]}.
              </p>
            )}
            {tab === "failed" && !readOnly && byStep.length > 1 && (
              <div className="mb-3 flex flex-wrap items-center justify-end gap-2">
                <span className="text-small text-muted">Try again by step:</span>
                {byStep.map(([step, ids]) => (
                  <Button
                    key={step}
                    size="sm"
                    variant="tertiary"
                    onClick={() =>
                      ask({
                        title: `Try ${count(ids.length, record, records)} at ${STEP_WORD[step] ?? step} again?`,
                        body: "Each goes back to that step and runs now. Steps that use AI credits will use them again; what was already found is reused.",
                        label: "Try again",
                        done: "Started again.",
                        run: () => ok(client.POST("/api/companies/retry", { body: { company_ids: ids } })),
                      })
                    }
                  >
                    {(STEP_WORD[step] ?? step).replace(/^./, (ch) => ch.toUpperCase())} ({ids.length})
                  </Button>
                ))}
              </div>
            )}
            {tab === "credits" && renew && (allCredits.length > 0 || addedWaiting > 0) && (
              <p className="mb-3 text-body text-ink-2">Paused where they are, losing nothing. Your AI credits renew {renew}.</p>
            )}
            {tab === "credits" && addedWaiting > 0 && (
              <p className="mb-3 text-body text-ink-2">
                {addedWaiting} you added {addedWaiting === 1 ? "is" : "are"} also waiting for credits.{" "}
                <Link to="/targets" className="font-semibold text-primary hover:underline">
                  See them under Add {records}
                </Link>
                .
              </p>
            )}
            {tab === "held" ? (
              held.length ? (
                <ul className={list}>
                  {held.map((c) => (
                    <HeldCard key={c.id} company={c} readOnly={readOnly} canSkip={canSkip} stopped={stopped} resumeOpen={openResume === c.id} onResume={(open) => setResumeId(open ? c.id : null)} ask={ask} />
                  ))}
                </ul>
              ) : (
                <Empty title={allHeld.length ? "Nothing matches" : "Nothing held"} />
              )
            ) : tab === "failed" ? (
              failed.length ? (
                <ul className={list}>
                  {failed.map((c) => (
                    <FailedCard key={c.id} company={c} readOnly={readOnly} stopped={stopped} />
                  ))}
                </ul>
              ) : (
                <Empty title={allFailed.length ? "Nothing matches" : "Nothing failed"} />
              )
            ) : tab === "credits" ? (
              credits.length ? (
                <ul className={list}>
                  {credits.map((c) => (
                    <CreditCard key={c.id} company={c} readOnly={readOnly} />
                  ))}
                </ul>
              ) : addedWaiting ? null : (
                <Empty title={allCredits.length ? "Nothing matches" : "Nothing waiting for credits"} />
              )
            ) : sites.length ? (
              <ul className={list}>
                {sites.map((r) => (
                  <WebsiteRow key={r.id} row={r} readOnly={readOnly} onDone={refresh} />
                ))}
              </ul>
            ) : (
              <Empty title="No websites to confirm" />
            )}
            {tab === "held" && held.length > 0 && (
              <p className="mt-6 text-small text-muted">
                {stopped ? "The engine is stopped: released ones wait until it starts." : `A released ${record} goes on by itself, usually within minutes.`}
              </p>
            )}
          </>
        )}
      </div>
      <ConfirmDialog
        open={!!question}
        title={question?.title ?? ""}
        confirmLabel={question?.label ?? "Confirm"}
        busy={act.isPending}
        onCancel={() => setQuestion(null)}
        onConfirm={() => question && act.mutate(question, { onSettled: () => setQuestion(null) })}
      >
        {question?.body}
      </ConfirmDialog>
    </>
  );
}
