/**
 * Whether a phrase reads as a job title ("Backend Engineer", "Head of AI", "CTO") rather than a
 * service or a kind of work ("Architecture reviews and advisory"). Used to keep the profile's
 * drafted roles that are offered as roles to apply for. A small rule, not a model: a role noun,
 * at most six words, and none of the words that name a service.
 */
const ROLE_NOUNS = [
  "engineer", "developer", "architect", "lead", "manager", "scientist", "head", "director", "founder", "cofounder", "co-founder",
  "cto", "ceo", "coo", "cpo", "cio", "ciso", "vp", "president", "officer", "analyst", "designer", "researcher", "consultant",
  "specialist", "administrator", "admin", "programmer", "sre", "devops", "principal", "staff", "intern", "owner", "partner",
  "advocate", "evangelist", "strategist", "technologist", "fellow", "chief", "recruiter", "writer", "tester", "qa",
];
/** Words that name a service or an activity, not a job someone is hired into. */
const SERVICE_WORDS = ["and", "&", "reviews", "review", "advisory", "consulting", "services", "service", "audits", "audit", "training", "workshops", "implementation", "migration", "migrations", "coaching", "mentoring"];
const MAX_WORDS = 6;

const words = (text: string) => text.toLowerCase().split(/[\s/,()]+/).filter(Boolean);

export function looksLikeJobTitle(text: string): boolean {
  const all = words(text.trim());
  if (!all.length || all.length > MAX_WORDS) return false;
  if (all.some((w) => SERVICE_WORDS.includes(w))) return false;
  return all.some((w) => ROLE_NOUNS.includes(w) || ROLE_NOUNS.includes(w.replace(/s$/, "")));
}

/** The phrases that look like job titles, in order. */
export const jobTitles = (phrases: string[]) => phrases.filter(looksLikeJobTitle);
