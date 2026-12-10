/**
 * Customer step 5, Mailbox & safety: connect the work mailbox the drafts are saved in, see in plain
 * words whether the domain is set up to be trusted, and approve the first draft to it. A person may
 * finish without a mailbox ("Not now"): approved drafts then wait in Outbound.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Lock } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "@tanstack/react-router";
import { ApiProblem, client, ok } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { Block, Button, Card } from "../../../ui/core";
import { StatusBadge, type StatusKind } from "../../../ui/badges";
import { Notice } from "../../../ui/Notice";
import { useToast } from "../../../ui/overlay";
import { SaveError, StepFooter, StepTitle } from "../Frame";
import { MailboxConnect, senderOf, useMailboxes } from "../Mailbox";
import { getPending, setPending, useApprove, useSamples } from "../Preview";
import { ago } from "../../../lib/format";

type Check = { ok: boolean; detail: string };
const PLAIN: Record<string, { word: string; fix: string }> = {
  mx: { word: "Mail for this domain is delivered", fix: "Ask your IT admin to check the domain's MX records." },
  spf: { word: "Sending is authorised for this domain", fix: "Ask your IT admin to add an SPF record that includes your mail provider." },
  dkim: { word: "Messages are signed", fix: "Ask your IT admin to turn on DKIM signing in your mail provider." },
  dmarc: { word: "A policy for spoofed mail exists", fix: "Ask your IT admin to add a DMARC policy." },
};
const FREE_MAIL = /^((gmail|googlemail|outlook|hotmail|live|icloud|yahoo)\.com|proton\.me|gmx\.[a-z.]+)$/i;

export function Safety({ go, finish }: { go: (n: number) => void; finish: () => void }) {
  const { workspace } = useCurrent();
  const navigate = useNavigate();
  const toast = useToast();
  const queryClient = useQueryClient();
  const boxes = useMailboxes();
  const sender = senderOf(boxes.data);
  const { items } = useSamples(10, false);
  const pendingId = getPending(workspace.id);
  const item = items.find((i) => i.message.id === pendingId);
  const approve = useApprove();
  const [details, setDetails] = useState(false);
  const dns = useMutation({
    mutationFn: (id: string) => ok(client.POST("/api/settings/mailboxes/{mailbox_id}/dns-check", { params: { path: { mailbox_id: id } } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["mailboxes"] }),
  });
  const report = (sender?.dns_check ?? null) as Record<string, Check> | null;

  const email = item?.contact.emails.find((e) => e.is_primary) ?? item?.contact.emails[0];
  const verified: StatusKind = !email ? "unknown" : email.status === "valid" || email.status === "catch_all_resolved" ? "pass" : email.status === "invalid" ? "fail" : "check";

  const onApprove = () => {
    if (!item) return finish();
    approve.mutate(item, {
      onSuccess: (r) => {
        if (r.needsReading) return void navigate({ to: "/review", search: { message: r.id } as never });
        setPending(workspace.id, null);
        toast({ message: `Draft saved to ${sender?.address}. Nothing was sent.` });
        finish();
      },
    });
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="space-y-4">
        <StepTitle title="Mailbox & domain safety">
          {item ? <>Your first draft ({item.company.name ?? item.company.domain}) is not approved yet. Connect the mailbox it should be saved to, then approve it.</> : "Connect the mailbox your approved drafts are saved to."}
        </StepTitle>
        <Card className="p-5" as="section" aria-label="Connect a work mailbox">
          <h2 className="mb-3 text-heading font-semibold text-ink">Connect a work mailbox</h2>
          <MailboxConnect />
        </Card>
        <Card className="space-y-4 p-5" as="section" aria-label="Daily caps">
          <h2 className="text-heading font-semibold text-ink">Daily caps</h2>
          <div className="flex items-center justify-between gap-4">
            <div>
              <div className="text-body font-semibold text-ink">New drafts per day</div>
              <p className="text-small text-muted">Start low; raise after two clean weeks. {sender ? "Set per mailbox by your plan; it cannot be changed here yet." : "Shown once a mailbox is connected."}</p>
            </div>
            <span className="tnum min-w-16 whitespace-nowrap rounded-control border border-line bg-surface-2 px-3 py-2 text-center text-body font-semibold text-ink">{sender ? sender.daily_cap : "Set after you connect"}</span>
          </div>
          <div className="flex items-center justify-between gap-4 border-t border-line pt-4">
            <div>
              <div className="inline-flex items-center gap-1.5 text-body font-semibold text-ink">Drafts only: sending stays off</div>
              <p className="text-small text-muted">Human approval is on. Outbound saves drafts; you press Send.</p>
            </div>
            <span className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-surface-2 px-2.5 py-1 text-small font-semibold text-ink-2"><Lock className="size-3.5" aria-hidden /> Always on: you press Send</span>
          </div>
        </Card>
        <Card className="p-5" as="section" aria-label="Is this domain safe to send from">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-heading font-semibold text-ink">Is this domain safe to send from?</h2>
            {report && (
              <button type="button" aria-expanded={details} onClick={() => setDetails(!details)} className="inline-flex min-h-8 items-center gap-1 rounded-control px-2 text-small font-semibold text-primary hover:bg-surface-2">
                Show technical details <ChevronDown className="size-4" aria-hidden />
              </button>
            )}
          </div>
          {boxes.isPending ? (
            <Block className="h-24" />
          ) : !sender ? (
            <p className="text-body text-muted">Connect a mailbox to check its domain.</p>
          ) : FREE_MAIL.test(sender.sending_domain) ? (
            <p className="text-body text-muted">Nothing to set up for {sender.sending_domain}: your mail provider looks after it.</p>
          ) : !report ? (
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-body text-muted">Not checked yet for {sender.sending_domain}.</p>
              <Button busy={dns.isPending} onClick={() => dns.mutate(sender.id)}>Check now</Button>
            </div>
          ) : (
            <>
              <ul className="divide-y divide-line">
                {(["spf", "dkim", "dmarc", "mx"] as const).filter((k) => report[k]).map((k) => (
                  <li key={k} className="py-2.5">
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-body text-ink">{PLAIN[k].word}</span>
                      <StatusBadge kind={report[k].ok ? "pass" : "check"} />
                    </div>
                    {!report[k].ok && <p className="mt-1 text-small text-muted">{PLAIN[k].fix}</p>}
                    {details && <p className="mt-1 text-small break-words text-muted">{report[k].detail}</p>}
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex items-center gap-3 text-small text-muted">
                <Button size="sm" busy={dns.isPending} onClick={() => dns.mutate(sender.id)}>Check again</Button>
                {sender.last_checked_at && <span>Checked {ago(sender.last_checked_at)}.</span>}
              </div>
            </>
          )}
          <SaveError message={dns.error instanceof ApiProblem ? dns.error.message : null} />
        </Card>
      </div>

      <aside aria-label="Before your first draft lands" className="min-w-0 lg:sticky lg:top-32 lg:self-start">
        <Card className="space-y-3 p-5">
          <h2 className="text-heading font-semibold text-ink">Before your first draft lands</h2>
          {item ? (
            <ul className="divide-y divide-line">
              <li className="flex items-center justify-between py-2.5"><span className="text-body text-ink">Verified email</span><StatusBadge kind={verified === "pass" ? "pass" : verified === "fail" ? "fail" : verified === "unknown" ? "unknown" : "check"} /></li>
              <li className="flex items-center justify-between py-2.5"><span className="text-body text-ink">Not suppressed</span><StatusBadge kind="unknown" label="Checked when saved" /></li>
              <li className="flex items-center justify-between py-2.5"><span className="text-body text-ink">Opt-out line present</span><StatusBadge kind="pass" /></li>
            </ul>
          ) : (
            <p className="text-small text-muted">You have not approved a draft yet. When you do, its checks appear here. You can approve one later from Approve.</p>
          )}
          {boxes.isError && <Notice tone="error" title="We could not read your mailboxes">Try again in a moment.</Notice>}
          <SaveError message={approve.error instanceof ApiProblem ? approve.error.message : approve.error ? "We could not approve that just now. Open it in Approve to see why." : null} />
          {item ? (
            <Button variant="primary" className="w-full" busy={approve.isPending} disabled={!sender} disabledReason="Choose who the email is from." onClick={onApprove}>
              {sender ? (
                <span>
                  Approve &amp; save draft to <span className="whitespace-nowrap">{sender.address}</span>
                </span>
              ) : (
                "Connect a mailbox to approve"
              )}
            </Button>
          ) : null}
          {item && <Button variant="tertiary" className="w-full" onClick={finish}>Not now</Button>}
          {!item && <Link to="/review" className="block text-center text-small font-semibold text-primary hover:underline">Open Approve</Link>}
          {!sender && <p className="text-small text-muted">Without a mailbox, approved drafts wait in Outbound until you connect one in Settings.</p>}
        </Card>
      </aside>
      <StepFooter onBack={() => go(4)}>
        {!item && (
          <Button variant={sender ? "primary" : "tertiary"} onClick={finish}>
            {sender ? <span>Finish: drafts save to <span className="whitespace-nowrap">{sender.address}</span></span> : "Not now: finish without a mailbox"}
          </Button>
        )}
      </StepFooter>
    </div>
  );
}
