import assert from "node:assert/strict";
import { test } from "node:test";
import { approveBlockers, failsChecks, REASON_CHECKS, REASON_MAILBOX } from "./approve.ts";

const open = { readOnly: false, failingChecks: false, skipsUnread: false, pageUnseen: false, needsMailbox: false };

test("a clean note can be approved and a flagged one cannot", () => {
  assert.deepEqual(approveBlockers(open), []);
  assert.equal(failsChecks({ flagged: false, edited: false, flagRead: false, issues: [], editFails: false }), false);
  // a blocking rule: never, even once read
  for (const rule of ["reading_level", "weak_opener", "check_unmet", "current_employer", "too_short"]) {
    assert.equal(failsChecks({ flagged: true, edited: false, flagRead: true, issues: [{ rule }], editFails: false }), true, rule);
  }
  // flagged, not blocking: read first
  assert.equal(failsChecks({ flagged: true, edited: false, flagRead: false, issues: [{ rule: "links" }], editFails: false }), true);
  assert.equal(failsChecks({ flagged: true, edited: false, flagRead: true, issues: [{ rule: "links" }], editFails: false }), false);
});

test("each reason is said separately, and both when both apply", () => {
  assert.deepEqual(approveBlockers({ ...open, failingChecks: true }), [REASON_CHECKS]);
  assert.deepEqual(approveBlockers({ ...open, needsMailbox: true }), [REASON_MAILBOX]);
  assert.deepEqual(approveBlockers({ ...open, failingChecks: true, needsMailbox: true }), [REASON_CHECKS, REASON_MAILBOX]);
});
