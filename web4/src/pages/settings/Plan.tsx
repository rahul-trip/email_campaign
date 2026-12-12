/** Settings → Plan & credits: the plan, its AI credits and where they went, asking for more, allowances and access. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CircleAlert, CircleCheck, Lock } from "lucide-react";
import { useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { credits, wholeCredits } from "../../lib/format";
import { useUsage } from "../../lib/usage";
import { useSay } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { A, count } from "../../mode/dictionary";
import { Block, Button, ErrorState } from "../../ui/core";
import { Field, Input } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { cx } from "../../lib/cx";
import { Panel, Problem, Rows, useViewing } from "./parts";
import { AskMoreTime, RequestLine } from "./requests";
import { useToast } from "../../ui/overlay";
import { useMyRequest } from "../../lib/conversations";

type Usage = Schemas["UsageOut"];
const day = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "");
const shortDay = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "");

const STEP: { [step: string]: [string, string] } = {
  discovery: ["Companies found by search", "Companies found by search"],
  manual: ["Companies you add", "Companies you add"],
  research: ["Research", "Research"],
  email: ["Finding emails", "Finding work addresses"],
  copy: ["Writing", "Writing the note"],
  deliver: ["Drafts saved to the mailbox", "Drafts saved to the mailbox"],
  rewrite: ["Rewrites and changes", "Rewrites and changes"],
};

/** Admins and members read all of it and may ask for credits; staff looking in only read. */
export function PlanTab() {
  const viewing = useViewing();
  const usage = useUsage();
  if (usage.isError) return <ErrorState onRetry={() => void usage.refetch()} />;
  if (!usage.data)
    return (
      <div className="max-w-2xl space-y-4">
        <Block className="h-10 w-64" />
        <Block className="h-64" />
        <Block className="h-48" />
      </div>
    );
  return <Plan usage={usage.data} canAsk={!viewing} />;
}

function Plan({ usage, canAsk }: { usage: Usage; canAsk: boolean }) {
  const say = useSay();
  const { words } = useMode();
  const { allowance, used_milli, remaining_milli } = usage.credits;
  const share = allowance == null ? null : allowance > 0 ? Math.min(1, used_milli / 1000 / allowance) : 1;
  const out = remaining_milli != null && remaining_milli <= 0;
  const waiting = Object.entries(usage.waiting_leads);
  const waitingTotal = waiting.reduce((a, [, n]) => a + n, 0) + usage.waiting_rows;
  const record = words.record.toLowerCase();
  const records = words.records.toLowerCase();
  const groups = usage.breakdown ?? [];
  const price = usage.lead_price;
  const groupLabel = (g: Schemas["CreditGroupOut"]): string =>
    g.group === "reached" ? `Reached ${count(g.leads, record, records)}` : g.group === "researched" ? `Researched ${count(g.leads, record, records)}` : "Earlier per-call charges";
  const groupHint: { [group: string]: string } = {
    reached: say("An email or LinkedIn message was ready.", "A note or LinkedIn message was ready."),
    researched: "Researched, but no one to reach.",
    per_call: "Charged per call, before flat prices.",
  };
  return (
    <div className="max-w-2xl space-y-4">
      <header>
        <h2 className="text-title font-semibold text-ink">Plan & credits</h2>
        <p className="mt-1 text-body text-muted">
          {usage.plan_name} plan · renews {day(usage.period_end)}
        </p>
      </header>

      {usage.announcement && <Notice tone="info" title={usage.announcement} />}
      {usage.access === "read_only" && (
        <Notice tone="error" title="Access to this workspace has ended">
          It is read-only: everything is kept, and nothing can be added or run until access is extended. You can still ask for more.
        </Notice>
      )}

      <Panel title="AI credits this month">
        <p className="tnum text-stat font-semibold text-ink">{remaining_milli == null ? "No limit" : `${credits(remaining_milli, false)} left of ${(allowance ?? 0).toLocaleString()}`}</p>
        {share !== null && (
          <div className="mt-3 flex items-center gap-3" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(share * 100)} aria-label={`${Math.round(share * 100)}% of AI credits used`}>
            <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-3">
              <div className={cx("h-full rounded-full", share >= 1 ? "bg-error" : share >= 0.8 ? "bg-attention-dot" : "bg-primary")} style={{ width: `${share * 100}%` }} />
            </div>
            <span className={cx("tnum text-small", out ? "font-semibold text-error" : "text-muted")}>{out ? "All used" : `${Math.round(share * 100)}% used`}</span>
          </div>
        )}
        <p className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-body text-ink-2">
          <span className="tnum">Plan: {usage.credits.monthly == null ? "No limit" : `${usage.credits.monthly.toLocaleString()} a month`}</span>
          <span className="tnum">Extra granted: {usage.credits.granted.toLocaleString()}</span>
          <span className="tnum">Used: {credits(used_milli, false)}</span>
        </p>

        <div className="mt-4 border-t border-line pt-4">
          <h3 className="text-body font-semibold text-ink">Where they went</h3>
          {groups.length === 0 ? (
            <p className="mt-2 text-body text-muted">Nothing used yet this month.</p>
          ) : (
            <dl className="mt-2 grid gap-x-8 gap-y-3 sm:grid-cols-2">
              {groups.map((g) => (
                <div key={g.group} className="flex items-baseline justify-between gap-3">
                  <dt className="min-w-0">
                    <span className="text-body text-ink">{groupLabel(g)}</span>
                    <span className="block text-small text-muted">{groupHint[g.group]}</span>
                  </dt>
                  <dd className="tnum shrink-0 text-body font-semibold text-ink">{credits(g.credits_milli, false)}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>

        <p className="mt-2 text-small text-muted">
          {A(record)} costs {price.total} credits when it is reached, {price.researched} when researched but not reached. Screened-out ones cost nothing; retries and rewrites are included. A started step may finish a little past the allowance. Cap spending per {record} in{" "}
          <Link to="/settings" search={{ tab: "limits" }} className="font-semibold text-ink underline underline-offset-4 hover:text-primary">
            Sending limits
          </Link>
          .
        </p>
      </Panel>

      {waitingTotal > 0 && (
        <Panel title="Waiting for credits" subtitle="These continue by themselves once credits are back.">
          <ul className="space-y-1 text-body text-ink">
            {waiting.map(([step, n]) => (
              <li key={step}>
                {count(n, record, records)} waiting at <strong>{say(STEP[step]?.[0], STEP[step]?.[1]) ?? step}</strong>
              </li>
            ))}
            {usage.waiting_rows > 0 && (
              <li>
                {usage.waiting_rows} you added {usage.waiting_rows === 1 ? "is" : "are"} waiting to be added
              </li>
            )}
          </ul>
        </Panel>
      )}

      {canAsk && <AskForCredits out={out} />}

      <Allowances usage={usage} />

      <Panel title="Access">
        <AccessLine usage={usage} />
        <AskForTime usage={usage} canAsk={canAsk} />
      </Panel>

      {usage.grants.length > 0 && (
        <Panel title="Extra credits granted">
          <Rows>
            {usage.grants.map((g) => (
              <li key={g.id} className={cx("flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 text-body", g.revoked_at && "text-muted line-through")}>
                <span className="tnum font-semibold">+{wholeCredits(g.amount)}</span>
                <span className="text-small text-muted">given {day(g.created_at)}</span>
                <span className="text-small text-muted">{g.expires_at ? `until ${day(g.expires_at)}` : "no end"}</span>
                {g.note && <span className="min-w-0 flex-1 text-small text-ink-2">{g.note}</span>}
              </li>
            ))}
          </Rows>
        </Panel>
      )}
    </div>
  );
}

/**
 * Asking works for admins and members, also once access has ended (the server reads it as a read).
 * One request waits at a time: while it waits, its line shows here and the button is off.
 */
function AskForCredits({ out }: { out: boolean }) {
  const { request } = useMyRequest("credits");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const wanted = amount.trim() === "" ? null : Math.max(1, Math.round(Number(amount)));
  const ready = !!wanted || note.trim() !== "";
  const waiting = request?.status === "waiting";
  const queryClient = useQueryClient();
  const toast = useToast();
  // The credit route keeps its audit row and the staff's email, and also opens the conversation.
  const ask = useMutation({
    mutationFn: () => ok(client.POST("/api/usage/request-credits", { body: { amount: wanted, note: note.trim() } })),
    onSuccess: () => {
      toast({ message: "Sent. The team answers in Settings → Messages." });
      setAmount("");
      setNote("");
      void queryClient.invalidateQueries({ queryKey: ["my-conversations"] });
    },
  });
  return (
    <Panel title="Ask for more credits" className={cx(out && !waiting && "border-error")}>
      {request && <RequestLine request={request} className="mb-4 flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-line pb-4 text-body text-ink" />}
      {waiting ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="secondary" disabled disabledReason="One request at a time. Add to it in Messages.">
            Ask for more credits
          </Button>
          <span className="text-small text-muted">One request at a time. Add to it in Messages.</span>
        </div>
      ) : (
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (ready) ask.mutate();
          }}
        >
          <Field label="How many" hint="Leave blank if unsure." className="max-w-56">
            {(p) => <Input {...p} type="number" inputMode="numeric" min={1} placeholder="1,000" value={amount} onChange={(e) => setAmount(e.target.value)} />}
          </Field>
          <Field label="Note" hint="What you plan to run, or by when.">
            {(p) => <Input {...p} maxLength={500} placeholder="Launching a second campaign next week" value={note} onChange={(e) => setNote(e.target.value)} />}
          </Field>
          <Problem error={ask.error} />
          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" variant="primary" busy={ask.isPending} disabled={!ready} disabledReason="Fill in the request first.">
              Send request
            </Button>
            {!ready && <span className="text-small text-muted">Add an amount or a note.</span>}
          </div>
          <p className="text-small text-muted">The Outbound team reads every request and answers in Messages. Members can ask too.</p>
        </form>
      )}
    </Panel>
  );
}

/** More time: the waiting request's line, or the button that asks (when access has an end). */
function AskForTime({ usage, canAsk }: { usage: Usage; canAsk: boolean }) {
  const { request } = useMyRequest("more_time");
  const [asking, setAsking] = useState(false);
  if (request) return <RequestLine request={request} className="mt-4 flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-line pt-4 text-body text-ink" />;
  if (!canAsk || (usage.access === "full" && !usage.access_until)) return null;
  return (
    <div className="mt-4 border-t border-line pt-4">
      <Button variant="secondary" onClick={() => setAsking(true)}>
        Ask for more time
      </Button>
      <AskMoreTime open={asking} onClose={() => setAsking(false)} />
    </div>
  );
}

/** The plan's limits beside what the workspace has now; members can read both lists. */
function Allowances({ usage }: { usage: Usage }) {
  const team = useQuery({ queryKey: ["team"], queryFn: () => ok(client.GET("/api/team")) });
  const boxes = useQuery({ queryKey: ["mailboxes"], queryFn: () => ok(client.GET("/api/mailboxes")) });
  const people = team.data?.members.length;
  const mailboxes = boxes.data?.length;
  const limit = (n: number | null) => (n == null ? "No limit" : `up to ${n.toLocaleString()}`);
  // The database keeps one active campaign per workspace, whatever the plan says (uq_campaigns_one_active).
  const campaigns = usage.active_campaigns === 0 ? "None" : "1 at a time";
  return (
    <Panel title="Allowances">
      <dl className="divide-y divide-line">
        <Allowance label="People in the workspace" limit={limit(usage.seats)} now={people == null ? undefined : `${people} now`} />
        <Allowance label="Mailboxes" limit={limit(usage.mailboxes)} now={mailboxes == null ? undefined : `${mailboxes} connected`} />
        <Allowance label="Active campaigns" limit={campaigns} />
      </dl>
    </Panel>
  );
}

const Allowance = ({ label, limit, now }: { label: string; limit: string; now?: string }) => (
  <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3 first:pt-0 last:pb-0">
    <dt className="text-body text-ink">{label}</dt>
    <dd className="tnum flex items-baseline gap-3 text-body">
      <span className="font-semibold text-ink">{limit}</span>
      {now && <span className="text-muted">{now}</span>}
    </dd>
  </div>
);

function AccessLine({ usage }: { usage: Usage }) {
  const line = (icon: ReactNode, text: string, hint?: string) => (
    <div>
      <p className="flex items-center gap-2 text-body text-ink">
        {icon}
        {text}
      </p>
      {hint && <p className="mt-1 text-small text-muted">{hint}</p>}
    </div>
  );
  if (usage.access === "full")
    return line(<CircleCheck className="size-5 shrink-0 text-good" aria-hidden />, usage.access_until ? `Full access until ${day(usage.access_until)}` : "Full access · No end date");
  if (usage.access === "read_only")
    return line(
      <CircleAlert className="size-5 shrink-0 text-error" aria-hidden />,
      usage.access_until ? `Read-only since ${shortDay(usage.access_until)}` : "Read-only",
      "Everything is kept. Ask for more time below.",
    );
  return line(<Lock className="size-5 shrink-0 text-muted" aria-hidden />, "Locked", "Nobody can use this workspace until Outbound opens it again.");
}
