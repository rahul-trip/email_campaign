/** Why Approve is off, in plain words, one reason each. Pure, so it is tested: an empty list means Approve is on. */
export type ApproveState = {
  readOnly: boolean;
  /** The note is flagged and has not been read, or still has a blocking issue, or an edit still fails. */
  failingChecks: boolean;
  skipsUnread: boolean;
  pageUnseen: boolean;
  /** A seller needs a connected mailbox; a job seeker's note waits for one. */
  needsMailbox: boolean;
  /** The note links a proof page that is taken down: take the address out first. */
  pageDown?: boolean;
};

export const REASON_CHECKS = "Fix the failing checks first";
export const REASON_MAILBOX = "Connect a mailbox first";

export function approveBlockers(s: ApproveState): string[] {
  if (s.readOnly) return ["You are viewing this workspace read-only"];
  const out: string[] = [];
  if (s.failingChecks) out.push(REASON_CHECKS);
  if (s.skipsUnread) out.push("Tick the box about skipped checks first");
  if (s.pageDown) out.push("Take the taken-down page's address out of the note first");
  if (s.pageUnseen) out.push("See the page first");
  if (s.needsMailbox) out.push(REASON_MAILBOX);
  return out;
}

/** Rules that keep Approve off until the note is rewritten or edited (the person cannot tick past them). */
export const BLOCKING = ["reading_level", "jargon", "weak_opener", "sender_claim", "check_unmet", "current_employer", "employer_named", "too_short", "proof_link_down"];

/** Whether a note's failing checks make Approve unavailable, however much the person has read. */
export const hasBlockingIssue = (issues: { rule: string }[]): boolean => issues.some((i) => BLOCKING.includes(i.rule));

/** The note's flag, as it stops Approve: flagged and unedited, and either unread or failing a blocking rule. */
export const failsChecks = (o: { flagged: boolean; edited: boolean; flagRead: boolean; issues: { rule: string }[]; editFails: boolean }): boolean =>
  (o.flagged && !o.edited && (!o.flagRead || hasBlockingIssue(o.issues))) || o.editFails;
