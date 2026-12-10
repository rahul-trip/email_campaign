/**
 * Job step 5: reached from "Approve & save to drafts". Connect a personal mailbox, then the note that
 * was approved is saved there as a draft. Outbound only creates drafts; it never sends. "Not now"
 * keeps the note in Outbound, and a person can finish without a mailbox.
 */
import { useNavigate } from "@tanstack/react-router";
import { Check } from "lucide-react";
import { ApiProblem } from "../../../api/client";
import { useCurrent } from "../../../app/session";
import { Button } from "../../../ui/core";
import { useToast } from "../../../ui/overlay";
import { SaveError, StepFooter, StepTitle } from "../Frame";
import { MailboxConnect, senderOf, useMailboxes } from "../Mailbox";
import { getPending, SeePageFirst, setPending, useApprove, useSamples } from "../Preview";
import { PagePreview, usePageGate } from "../../review/ProofPane";

export function JobMailbox({ go, finish }: { go: (n: number) => void; finish: () => void }) {
  const { workspace } = useCurrent();
  const navigate = useNavigate();
  const toast = useToast();
  const boxes = useMailboxes();
  const sender = senderOf(boxes.data);
  const { items } = useSamples(10, false);
  const pendingId = getPending(workspace.id);
  const item = items.find((i) => i.message.id === pendingId);
  const approve = useApprove();
  const gate = usePageGate(item?.message.id ?? "", item?.proof_page, item?.message.generated_body ?? "");

  const save = () => {
    if (!item) return finish();
    approve.mutate(item, {
      onSuccess: (r) => {
        if (r.needsReading) return void navigate({ to: "/review", search: { message: r.id } as never });
        setPending(workspace.id, null);
        toast({ message: `Note saved as a draft in ${sender?.address}. Nothing was sent.` });
        finish();
      },
    });
  };

  return (
    <div className="space-y-5">
      <StepTitle title={item ? "Where should we save this note?" : "Where should notes be saved?"}>
        Connect your mailbox. We only create drafts; we never send for you. You can disconnect any time.
      </StepTitle>
      <MailboxConnect />
      <ul className="space-y-1.5 text-small text-ink-2" aria-label="What connecting allows">
        <li className="flex items-center gap-2">
          <Check className="size-4 text-good" aria-hidden /> Create drafts in your mailbox
        </li>
        <li className="flex items-center gap-2">
          <Check className="size-4 text-good" aria-hidden /> Read sent mail to avoid writing twice
        </li>
        <li className="flex items-center gap-2">
          <Check className="size-4 text-good" aria-hidden /> Never sends email on its own
        </li>
      </ul>
      <SaveError message={approve.error instanceof ApiProblem ? approve.error.message : null} />
      {gate.unseen && <SeePageFirst onSee={gate.openPreview} />}
      {item?.proof_page && <PagePreview page={item.proof_page} open={gate.previewOpen} onClose={gate.closePreview} />}
      <StepFooter stack onBack={() => go(4)} note="Your choice of Job Search is kept; you won't be asked again.">
        <Button variant="tertiary" onClick={finish}>
          Not now: keep it in Outbound
        </Button>
        {sender ? (
          <Button variant="primary" busy={approve.isPending} disabled={gate.unseen} disabledReason="Read the note first." onClick={save}>
            {item ? (
              <span>
                Approve &amp; save draft to <span className="whitespace-nowrap">{sender.address}</span>
              </span>
            ) : (
              "Finish setup"
            )}
          </Button>
        ) : (
          <Button variant="primary" disabled title="Connect a mailbox first">
            Connect a mailbox to save
          </Button>
        )}
      </StepFooter>
    </div>
  );
}
