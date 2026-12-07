import { useContext } from "react";
import type { Schemas } from "../api/client";
import { CurrentContext } from "../app/session";
import { moment, when } from "./format";

/** What a workspace is for, fixed when it is made. */
export type Kind = Schemas["WorkspaceKind"];

/** The kind's name, as staff read it. */
export const KIND_NAME: Record<Kind, string> = { seller: "Seller", job_seeker: "Job seeker" };

const SELLER = {
  today: "Today",
  review: "Emails ready",
  linkedin: "LinkedIn ready",
  triage: "Hot leads: what to do",
  attention: "Failed leads",
  lead: "lead",
  leads: "Leads",
  addLeads: "Add leads",
  runs: "Discovery runs",
  campaigns: "Campaigns",
};

/** The words that differ by kind. A workspace without a kind (an older answer) is a seller. */
const WORDS: Record<Kind, typeof SELLER> = {
  seller: SELLER,
  job_seeker: {
    today: "Today",
    review: "Notes ready",
    linkedin: "LinkedIn ready",
    triage: "Best matches: what to do",
    attention: "Failed companies",
    lead: "company",
    leads: "Companies",
    addLeads: "Add companies",
    runs: "Discovery runs",
    campaigns: "Job search",
  },
};

/** A job seeker's page of open roles across every company found (sellers have none). */
export const SEEKER_JOBS = "Jobs";

/** A job seeker with no working mailbox: where approved notes go once they connect one. */
export const SEEKER_NO_MAILBOX = "Connect a mailbox and approved notes are saved there as drafts.";

export const wordsFor =(kind?: Kind) => WORDS[kind ?? "seller"];

/** Choose between a seller's phrase and a job seeker's: `sayFor(kind)("Email approved", "Note approved")`. */
export const sayFor =
  (kind?: Kind) =>
  <T>(seller: T, jobSeeker: T): T =>
    kind === "job_seeker" ? jobSeeker : seller;

/** The kind of the workspace this page is in. Outside a workspace (staff pages) it is a seller's. */
export const useKind = (): Kind => useContext(CurrentContext)?.workspace.kind ?? "seller";
export const useSay = () => sayFor(useKind());
/** A date and time in this workspace's style: a job seeker's has no seconds. */
export const useWhen = () => useSay()(when, moment);
