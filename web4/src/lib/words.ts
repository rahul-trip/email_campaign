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

/** A job seeker's line of work, worked out by the server from their résumé. */
export type Track = "engineering" | "corporate";

/** Who to write to, in three groups. Recruiters and talent teams run most hiring, so they come first. */
const RECRUITING = ["Recruiter", "Technical Recruiter", "Senior Recruiter", "Talent Acquisition Partner", "Talent Acquisition Manager", "Recruiting Manager", "Sourcer", "Head of Talent Acquisition", "Head of Talent", "TA Lead"];
const HR_PEOPLE = ["HR Business Partner", "People Partner", "HR Manager", "People Operations", "Head of HR", "Head of People", "HR Head India"];
const ENGINEERING_LEADERS = ["CTO", "VP Engineering", "Head of Engineering", "Director of Engineering", "Engineering Manager", "Head of AI", "Tech Lead", "Founder", "Co-founder", "Hiring Manager"];
const CORPORATE_LEADERS = ["Head of HR India", "Chief Human Resources Officer", "Head of Total Rewards", "Head of HR Operations", "Head of Learning and Development", "Hiring Manager"];
/** Who hires in a start-up: offered to a corporate seeker who chose start-ups (`STARTUP_HIRERS` on the server). */
export const STARTUP_TITLES = ["Founder", "Co-founder", "CEO", "COO", "Head of People", "Chief of Staff"];
export type TitleGroup = { label: string; options: string[] };
const titleGroups = (leaders: string[]): TitleGroup[] => [
  { label: "Recruiting and talent", options: RECRUITING },
  { label: "HR and people", options: HR_PEOPLE },
  { label: "Leaders who hire", options: leaders },
];

const ENGINEERING = {
  roles: ["Backend Engineer", "Full-stack Engineer", "Frontend Engineer", "Senior Software Engineer", "Staff Software Engineer", "Platform Engineer", "DevOps Engineer", "Site Reliability Engineer", "AI/ML Engineer", "Data Engineer", "Engineering Manager", "Tech Lead"],
  gateRoles: ["Backend Engineer", "Full-stack Engineer", "Frontend Engineer", "Senior Software Engineer", "Staff Software Engineer", "Platform Engineer", "DevOps Engineer", "Site Reliability Engineer", "AI/ML Engineer", "LLM/GenAI Engineer", "Data Engineer", "Engineering Manager", "Tech Lead"],
  writeTo: ["CTO", "VP Engineering", "Head of Engineering", "Founder"],
  titleGroups: titleGroups(ENGINEERING_LEADERS),
  titleOptions: [...RECRUITING, ...ENGINEERING_LEADERS, ...HR_PEOPLE],
  questions: ["Are they hiring engineers now? For which roles?", "What is their technical stack?"],
  findRoles: ["Founder", "CEO", "CTO", "Head of Engineering", "Engineering Manager", "Recruiter", "Technical Recruiter", "Talent Acquisition Manager", "Head of Talent", "HR Manager"],
  recordRoles: ["Founder", "Co-founder", "CEO", "CTO", "Head of Engineering", "Engineering Manager", "Recruiter", "Technical Recruiter", "Talent Acquisition Manager", "Head of Talent", "HR Manager"],
  places: ["Remote", "India", "United States", "Europe", "Germany", "Netherlands", "Ireland", "United Kingdom", "France", "Spain", "Portugal", "Sweden", "Poland", "Switzerland"],
  mustExample: "e.g. Async-first engineering culture",
  skills: "Stack",
  yourSkills: "Your stack",
  overlapRow: "Timezone",
  overlapAsk: "Timezone overlap",
  overlapOffer: "Timezone overlap you offer",
  asksStage: true,
  previewLike: "and I like what your team is building.",
  previewAsk: "Worth a 15-minute chat next week to see if my background fits what you're building?",
  overlapExample: "e.g. UTC+0 / Europe/Lisbon",
  peerHelp: "Short, plain, like one engineer writing to another. No flattery.",
  peerAsk: "More peer to peer: one engineer talking to another.",
  someone: "an engineer",
  subjectRole: "Engineering",
  profileTask: { source: "github", title: "Add your GitHub", action: "Add GitHub", body: "Notes can point to your public work." },
};

/** A corporate seeker's lists with the start-up hirers added, when start-ups are chosen. */
export const withStartups = <T extends { titleOptions: string[]; titleGroups: TitleGroup[]; findRoles: string[]; recordRoles: string[] }>(words: T, startups: boolean, corporate: boolean): T =>
  startups && corporate
    ? {
        ...words,
        titleOptions: [...new Set([...words.titleOptions, ...STARTUP_TITLES])],
        titleGroups: words.titleGroups.map((g) => (g.label === "Leaders who hire" ? { ...g, options: [...new Set([...g.options, ...STARTUP_TITLES])] } : g)),
        findRoles: [...new Set([...words.findRoles, ...STARTUP_TITLES])],
        recordRoles: [...new Set([...words.recordRoles, ...STARTUP_TITLES])],
      }
    : words;

const CORPORATE_PEOPLE = [...RECRUITING, ...HR_PEOPLE, ...CORPORATE_LEADERS];
const CORPORATE_ROLES = ["Total Rewards Manager", "Compensation and Benefits Manager", "HR Operations Manager", "HRIS Manager", "HR Business Partner", "Process Excellence Manager", "Operational Excellence Lead", "Learning and Development Manager", "Training Manager", "Talent Development Manager"];

export const TRACK_WORDS: Record<Track, typeof ENGINEERING> = {
  engineering: ENGINEERING,
  corporate: {
    roles: CORPORATE_ROLES,
    gateRoles: CORPORATE_ROLES,
    writeTo: ["Talent Acquisition Manager", "Head of HR India", "Head of Talent Acquisition"],
    titleGroups: titleGroups(CORPORATE_LEADERS),
    titleOptions: CORPORATE_PEOPLE,
    questions: ["Are they hiring for roles like mine now? Which ones?", "Do they have a team where I want to work, or hire remotely?"],
    findRoles: CORPORATE_PEOPLE,
    recordRoles: CORPORATE_PEOPLE,
    places: ["Remote", "India", "Delhi NCR", "Bengaluru", "Mumbai", "Hyderabad", "Pune", "Chennai", ...ENGINEERING.places.slice(2)],
    mustExample: "e.g. A global capability centre in India",
    skills: "Skills",
    yourSkills: "Your skills",
    overlapRow: "Working hours",
    overlapAsk: "Working hours overlap",
    overlapOffer: "Working hours overlap you offer",
    asksStage: false,
    previewLike: "and I would like to learn what your team needs.",
    previewAsk: "Worth a 15-minute chat next week to see if my background fits your team?",
    overlapExample: "e.g. 4 hours with UK time",
    peerHelp: "Short, plain, like one professional writing to another. No flattery.",
    peerAsk: "More peer to peer: one professional talking to another.",
    someone: "a professional",
    subjectRole: "Open",
    profileTask: { source: "linkedin", title: "Add your LinkedIn", action: "Add LinkedIn", body: "Notes can draw on your experience." },
  },
};

/** The two lists a corporate job seeker checks, so no note reaches or reveals the wrong thing. */
export const PRIVACY_WORDS = {
  avoid: "Don't contact",
  avoidHint: "Ticked companies are never written to.",
  relation: { current: "current employer", former: "former employer" },
  terms: "Keep private",
  termsHint: "Names from inside an employer. The words beside each are used instead.",
  safeLabel: (term: string) => `Words to use instead of ${term}`,
  remove: (term: string) => `Remove ${term} from Keep private`,
  addName: "Company name",
  addSite: "Company website",
  siteFor: (name: string) => `Website of ${name}`,
  addRelation: "Is it a current or former employer",
  relationFor: (name: string) => `Current or former employer: ${name}`,
  addCompany: "Add company",
  addTermLabel: "Word or name",
  addPhrase: "Write this instead",
  addTerm: "Add word",
  warnTitle: "This says something you asked to keep private",
  warn: (terms: string) => `It says ${terms}. You can change it, or approve it as it is.`,
  warnLinkedIn: (terms: string) => `It says ${terms}. You can change it, or send it as it is.`,
};

/** The proof page's headings by track, as the public page says them (outbound/api/proof_html.py). */
export const PROOF_WORDS = {
  engineering: {
    theirs: (company: string) => `${company} is building`,
    theirsLong: "You are building",
    mine: "I have built",
    how: "How it was built",
    shared: "Named in their stack and in my own work.",
  },
  corporate: {
    theirs: (company: string) => `At ${company}`,
    theirsLong: "At your company",
    mine: "What I have done",
    how: "How I did it",
    shared: "Named by them and in my own work.",
  },
};
