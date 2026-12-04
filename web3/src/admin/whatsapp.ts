/** The check-in messages staff copy from a customer's Getting started card and send by hand on
 * WhatsApp, only to customers who agreed to be messaged there (message standard §6, checklist
 * §7.5; the words are mirrored in docs/CUSTOMER_PLAYBOOK.md). Each message is three short
 * paragraphs: who is writing, what happened, and one question. It stays under 60 words, never
 * says "0 of" anything (it says what happened instead), carries no link, file or emoji, and uses
 * *bold* once at most: for the screen the customer should open. */
import type { Schemas } from "../api/client";

export type Progress = Schemas["CustomerProgressOut"];
export type Stage = Progress["stage"];

/** Who the message is from and to: first names, or null when the console does not know one. */
export type People = { customer: string | null; staff: string | null };

type Moment = { label: string; body: (p: Progress) => [string, string] };

/** "1 company", "3 companies". */
const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
/** "1 email is", "3 emails are". */
const waiting = (n: number, one: string, many: string) => `${count(n, one, many)} ${n === 1 ? "is" : "are"}`;

export const firstName = (name: string | null | undefined): string | null => name?.trim().split(/\s+/)[0] || null;

/** "Hi Maya, it's Asha from Outbound." Without the customer's name, "Hi, it's Asha from Outbound." */
export function greeting({ customer, staff }: People): string {
  const hi = customer ? `Hi ${customer},` : "Hi,";
  return staff ? `${hi} it's ${staff} from Outbound.` : `${hi} it's the Outbound team.`;
}

const hopedFor = (n: number) => (n === 1 ? "Is it the kind of company you hoped for?" : "Are these the kind of companies you hoped for?");

const CALL = "Would a 15-minute call help? I can do any time that suits you.";

export const SELLER_MESSAGES: Record<Stage, Moment> = {
  day0: {
    label: "Day 0",
    body: (p) => [
      p.candidates > 0 && p.leads > 0
        ? `Your workspace is ready. It has found ${count(p.candidates, "company", "companies")} that may fit, and you have ${count(p.leads, "lead", "leads")} so far.`
        : p.candidates > 0
          ? `Your workspace is ready, and it has already found ${count(p.candidates, "company", "companies")} that may fit.`
          : p.leads > 0
            ? `Your workspace is ready, and you have ${count(p.leads, "lead", "leads")} so far.`
              : p.first_run_at
              ? "Your workspace is ready. The first search ran but hasn't found companies that fit yet."
              : "Your workspace is ready. The first search for companies hasn't run yet.",
      "Does your campaign describe the kind of companies you want to reach?",
    ],
  },
  day1: {
    label: "Day 1",
    body: (p) =>
      p.in_review > 0
        ? [
            `A quick update: ${p.leads > 0 ? `you have ${count(p.leads, "lead", "leads")}, and ` : ""}${waiting(p.in_review, "email", "emails")} waiting for you in *Emails ready*.`,
            p.in_review === 1 ? "Does it read like something you'd send?" : "Do the first ones read like something you'd send?",
          ]
        : p.leads > 0
          ? [
              `A quick update: you have ${count(p.leads, "lead", "leads")} so far, and new emails will show up in *Emails ready* as they're written.`,
              hopedFor(p.leads),
            ]
          : p.candidates > 0
            ? [
                `A quick update: it has found ${count(p.candidates, "company", "companies")} that may fit. Emails will show up in *Emails ready* once some become leads.`,
                hopedFor(p.candidates),
              ]
            : [
                "A quick update: there are no companies yet. Emails will show up in *Emails ready* once the first leads come in.",
                "Would it help if I looked over your campaign with you?",
              ],
  },
  day3: {
    label: "Day 3",
    body: (p) =>
      p.approved > 0
        ? [
            `You've approved ${count(p.approved, "email", "emails")} so far. Each one is saved as a draft in your mailbox, and you send it yourself.`,
            p.approved === 1 ? "Has the draft shown up in your mailbox?" : "Have the drafts shown up in your mailbox?",
          ]
        : p.in_review > 0
          ? [
              "One tip: approve your first five emails in *Emails ready*. Each one you approve is saved as a draft in your mailbox, and you send it yourself.",
              "Would it help if I went through the first one with you?",
            ]
          : [
              "One tip: when emails reach *Emails ready*, each one you approve is saved as a draft in your mailbox, and you send it yourself.",
              "Would you like me to check your setup with you?",
            ],
  },
  day5: {
    label: "Day 5: offer a call",
    body: (p) => [
      [
        "A quick check-in on how Outbound is going.",
        p.approved > 0 && p.in_review > 0
          ? `You've approved ${count(p.approved, "email", "emails")}, and ${waiting(p.in_review, "more", "more")} waiting in *Emails ready*.`
          : p.approved > 0
            ? `You've approved ${count(p.approved, "email", "emails")} so far.`
            : p.in_review > 0
              ? `You have ${count(p.in_review, "email", "emails")} waiting in *Emails ready*.`
              : p.leads > 0
                ? `You have ${count(p.leads, "lead", "leads")} so far.`
                : "",
      ]
        .filter(Boolean)
        .join(" "),
      CALL,
    ],
  },
};

export const SEEKER_MESSAGES: Record<Stage, Moment> = {
  day0: {
    label: "Day 0",
    body: (p) =>
      p.setup_done < p.setup_total
        ? [
            "Your workspace is ready. The best start is to add two of these: your résumé, website, LinkedIn or GitHub. Then check your profile and set what you want under *Job search*.",
            "Which two would be easiest for you to add?",
          ]
        : [
            `Your workspace is ready and your setup is done${p.leads > 0 ? `, with ${count(p.leads, "company", "companies")} picked so far` : ""}.`,
            "Does your job search describe the roles you want?",
          ],
  },
  day1: {
    label: "Day 1",
    body: (p) =>
      p.in_review > 0
        ? [
            `A quick update: ${p.leads > 0 ? `you have ${count(p.leads, "company", "companies")}, and ` : ""}${waiting(p.in_review, "note", "notes")} waiting for you in *Notes ready*.`,
            p.in_review === 1 ? "Does it sound like you?" : "Do the first ones sound like you?",
          ]
        : p.leads > 0
          ? [
              `A quick update: you have ${count(p.leads, "company", "companies")} so far, and notes will show up in *Notes ready* as they're written.`,
              hopedFor(p.leads),
            ]
          : [
              "A quick update: there are no companies yet. Notes will show up in *Notes ready* once the first ones are added.",
              "Would it help if I looked over your job search with you?",
            ],
  },
  day3: {
    label: "Day 3",
    body: (p) =>
      p.approved > 0
        ? [
            `You've approved ${count(p.approved, "note", "notes")} so far${(p.pages_live ?? 0) > 0 ? `, and ${waiting(p.pages_live ?? 0, "page", "pages")} live` : ""}. Each note is saved as a draft in your mailbox, and you send it yourself.`,
            p.approved === 1 ? "Has the draft shown up in your mailbox?" : "Have the drafts shown up in your mailbox?",
          ]
        : p.in_review > 0
          ? [
              "One tip: read your first notes in *Notes ready*, each with its page beside it. Approving a note saves it as a draft in your mailbox and makes its page public. You send the note yourself.",
              "Would it help if I went through the first one with you?",
            ]
          : [
              "One tip: when notes reach *Notes ready*, read each one with its page beside it. Approving a note saves it as a draft in your mailbox and makes its page public.",
              "Would you like me to check your setup with you?",
            ],
  },
  day5: {
    label: "Day 5: offer a call",
    body: (p) => [
      [
        "A quick check-in on how your job search is going.",
        p.approved > 0 && p.in_review > 0
          ? `You've approved ${count(p.approved, "note", "notes")}, and ${waiting(p.in_review, "more", "more")} waiting in *Notes ready*.`
          : p.approved > 0
            ? `You've approved ${count(p.approved, "note", "notes")} so far.`
            : p.in_review > 0
              ? `You have ${count(p.in_review, "note", "notes")} waiting in *Notes ready*.`
              : p.leads > 0
                ? `You have ${count(p.leads, "company", "companies")} so far.`
                : "",
      ]
        .filter(Boolean)
        .join(" "),
      CALL,
    ],
  },
};

/** The message for one moment: greeting, what happened, one question, a blank line between. */
export function message(moment: Moment, p: Progress, people: People): string {
  return [greeting(people), ...moment.body(p)].join("\n\n");
}
