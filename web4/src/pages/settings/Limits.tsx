/** Settings → Sending limits: what the engine may do by itself, and how long and how safe the messages are. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { client, ok } from "../../api/client";
import { useSay } from "../../lib/words";
import { Block, Button, ErrorState } from "../../ui/core";
import { Field, Input, Switch } from "../../ui/form";
import { useToast } from "../../ui/overlay";
import { Panel, Problem, ReadOnly, SettingRow, useAdmin } from "./parts";

const num = (v: unknown, fallback: number) => (typeof v === "number" ? v : fallback);

export function LimitsTab() {
  const say = useSay();
  const seeker = say(false, true);
  const admin = useAdmin();
  const toast = useToast();
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const [safe, setSafe] = useState(true);
  const [guess, setGuess] = useState(true);
  const [footer, setFooter] = useState(true);
  const [autoFind, setAutoFind] = useState(true);
  const [autoCold, setAutoCold] = useState(false);
  const [budget, setBudget] = useState("");
  const [examples, setExamples] = useState(5);
  const [perDay, setPerDay] = useState(4);
  const [reviewLimit, setReviewLimit] = useState(50);
  const [minWords, setMinWords] = useState(50);
  const [maxWords, setMaxWords] = useState(seeker ? 125 : 90);
  useEffect(() => {
    const s = settings.data;
    if (!s) return;
    setSafe(Boolean(s.safe_to_send_only));
    setGuess(s.guess_verified_addresses !== false);
    setFooter(s.footer_enabled !== false);
    setAutoFind(s.auto_discovery !== false);
    setAutoCold(s.auto_approve_cold === true);
    // No stored ceiling means "no limit", which is a blank box, not zero.
    setBudget(s.budget_per_prospect_credits == null ? "" : String(s.budget_per_prospect_credits));
    setExamples(num(s.few_shot_examples, 5));
    setPerDay(num(s.auto_discovery_per_day, 4));
    setReviewLimit(num(s.auto_discovery_review_limit, 50));
    setMinWords(num(s.email_min_words, 50));
    setMaxWords(num(s.email_max_words, seeker ? 125 : 90));
  }, [settings.data, seeker]);

  const badDiscovery = perDay < 1 || perDay > 6 || reviewLimit < 1 || reviewLimit > 500;
  const badLength = minWords < 40 || maxWords > 600 || minWords > maxWords;
  const badBudget = budget.trim() !== "" && (Number.isNaN(Number(budget)) || Number(budget) < 0);
  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PUT("/api/settings/workspace", {
          body: {
            safe_to_send_only: safe,
            guess_verified_addresses: guess,
            footer_enabled: footer,
            budget_per_prospect_credits: budget.trim() === "" ? null : Math.round(Number(budget)),
            few_shot_examples: examples,
            auto_approve_cold: seeker ? false : autoCold, // a job seeker's notes always wait for them
            auto_discovery: autoFind,
            auto_discovery_per_day: perDay,
            auto_discovery_review_limit: reviewLimit,
            email_min_words: minWords,
            email_max_words: maxWords,
          },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["workspace-settings"] });
      toast({ message: "Limits saved." });
    },
  });

  if (settings.isError) return <ErrorState onRetry={() => void settings.refetch()} />;
  if (!settings.data) return <Block className="h-96" />;
  const off = !admin || save.isPending;
  const msg = say("email", "note");
  return (
    <>
      {!admin && <ReadOnly what="change these limits" />}
      <Panel title="Safety" subtitle={`Rules every ${msg} follows before it is drafted.`}>
        <SettingRow title="Only use proven addresses" hint={say("Catch-all addresses that could not be proven are held instead of drafted, because they bounce more often. Recommended.", "An address on a server that accepts everything, and could not be proven, is held, because the note may come back. Recommended.")}>
          <Switch checked={safe} onChange={setSafe} label="Only use proven addresses" disabled={off} />
        </SettingRow>
        <SettingRow title="Try common address formats first" hint="When a company's format is not known, try first.last@, first@ and similar before paying a finder. An address is used only if a verifier proves the mailbox exists.">
          <Switch checked={guess} onChange={setGuess} label="Try common address formats first" disabled={off} />
        </SettingRow>
        <SettingRow title={`End every ${msg} with a way to say no`} hint={say("Your company, your postal address when given, and a plain way to say no. Recommended: the US, UK, EU and Canada expect it.", "One last line that lets the reader ask you not to write again. Recommended.")}>
          <Switch checked={footer} onChange={setFooter} label="End every message with a way to say no" disabled={off} />
        </SettingRow>
      </Panel>

      <Panel title="Writing" subtitle={`How long a first ${msg} is, and what the writer learns from.`}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Shortest (words)" hint="Allowed 40-600 · we suggest 50">{(p) => <Input {...p} type="number" min={40} max={600} value={minWords} disabled={off} onChange={(e) => setMinWords(Number(e.target.value))} />}</Field>
          <Field label="Longest (words)" hint={seeker ? "Allowed 40-600 · we suggest 100. Greeting, sign-off and last line are not counted." : "Allowed 40-600 · we suggest 70. Greeting, sign-off and footer are not counted."}>
            {(p) => <Input {...p} type="number" min={40} max={600} value={maxWords} disabled={off} onChange={(e) => setMaxWords(Number(e.target.value))} />}
          </Field>
          <Field label="Your edits it learns from" hint={`Your last corrected ${msg}s teach the writer your style. 0 to 20.`}>
            {(p) => <Input {...p} type="number" min={0} max={20} value={examples} disabled={off} onChange={(e) => setExamples(Number(e.target.value))} />}
          </Field>
        </div>
        {badLength && <p role="alert" className="mt-2 text-small text-error">The shortest must be at least 40 words, the longest at most 600, and the shortest cannot be longer than the longest.</p>}
      </Panel>

      <Panel title="Budget" subtitle="A guardrail on AI credits for one account or company at a time.">
        <Field label={say("Most AI credits for one account", "Most AI credits for one company")} hint="Once reached, no more paid calls for it. Blank means no limit; 0 means no paid calls at all." className="max-w-xs">
          {(p) => <Input {...p} type="number" step="1" min="0" placeholder="No limit" value={budget} disabled={off} aria-invalid={badBudget || undefined} onChange={(e) => setBudget(e.target.value)} />}
        </Field>
      </Panel>

      <Panel title="Automatic work" subtitle="What the engine does without being asked. It only ever saves drafts; nothing is sent.">
        <SettingRow title={say("Search for new companies by itself", "Search for new companies by itself")} hint={say("The worker looks for companies that fit the active campaign and adds the best as accounts.", "Outbound looks for companies that fit your job search and adds the best.")}>
          <Switch checked={autoFind} onChange={setAutoFind} label="Search for new companies by itself" disabled={off} />
        </SettingRow>
        {autoFind && (
          <div className="grid gap-4 border-t border-line py-3 sm:grid-cols-2">
            <Field label="Searches a day" hint="1 to 6. Four is about every six hours.">{(p) => <Input {...p} type="number" min={1} max={6} value={perDay} disabled={off} onChange={(e) => setPerDay(Number(e.target.value))} />}</Field>
            <Field label={`Pause while this many ${msg}s wait`} hint="No search while this many wait for you. 1 to 500.">{(p) => <Input {...p} type="number" min={1} max={500} value={reviewLimit} disabled={off} onChange={(e) => setReviewLimit(Number(e.target.value))} />}</Field>
          </div>
        )}
        {seeker ? (
          <SettingRow title="Approving" hint="Your notes always wait for you. None is approved by itself.">
            <span className="text-small font-semibold text-ink-2">Always by you</span>
          </SettingRow>
        ) : (
          <SettingRow title="Approve cold companies' emails automatically" hint="A company with a fit score of 75 or lower is cold. With this on, its email skips approval and is saved as a draft on the next pass, even if the writing check flagged it. Hot companies, companies without a score and emails that rely on a skipped check still wait for you.">
            <Switch checked={autoCold} onChange={setAutoCold} label="Approve cold companies' emails automatically" disabled={off} />
          </SettingRow>
        )}
      </Panel>

      <Problem error={save.error} />
      {admin && (
        <div className="sticky bottom-0 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface/95 px-4 py-3 backdrop-blur">
          <Button variant="primary" busy={save.isPending} disabled={badBudget || badLength || badDiscovery} disabledReason="Fix the highlighted values first." onClick={() => save.mutate()}>
            Save limits
          </Button>
          <span className="text-small text-muted">Automatic sending is off. Approved {msg}s are saved as drafts.</span>
        </div>
      )}
    </>
  );
}
