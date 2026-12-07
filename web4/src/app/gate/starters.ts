/** Realistic starting points (web3's `STARTERS`). They only fill the form; nothing is saved by them. */
export const STARTERS = [
  {
    key: "fintech",
    title: "UK fintech finance leaders",
    who: "CFO, VP Finance, Head of FP&A",
    where: "UK & Ireland · 25–250 staff",
    signal: "Raised money in the last 12 months",
    ruleOut: "Banks, agencies, companies on an enterprise ERP",
    titles: ["CFO", "VP Finance", "Head of FP&A", "Finance Director"],
    icp: "Venture-backed fintech and B2B SaaS companies in the UK and Ireland with 25 to 250 staff, a finance team of at least three, and a funding round in the last twelve months. Not banks, not agencies, not companies already using an enterprise ERP.",
  },
  {
    key: "saas",
    title: "Dutch SaaS founders",
    who: "Founder, CEO, Co-founder",
    where: "Netherlands · 10–80 staff",
    signal: "Hiring their first sales role",
    ruleOut: "Agencies and consultancies",
    titles: ["Founder", "CEO", "Co-founder"],
    icp: "Software-as-a-service start-ups headquartered in the Netherlands with 10 to 80 staff, selling to businesses, that are hiring their first account executive or sales lead. Not agencies or consultancies.",
  },
  {
    key: "recruitment",
    title: "Recruitment agencies in the Midlands",
    who: "Managing Director, Operations Director",
    where: "England · 5–50 staff",
    signal: "Opened a new desk or office",
    ruleOut: "Umbrella and payroll companies, franchise networks",
    titles: ["Managing Director", "Operations Director", "Director"],
    icp: "Independent recruitment agencies in the English Midlands with 5 to 50 staff that place permanent and contract candidates. Rule out umbrella and payroll companies and franchise networks.",
  },
] as const;

export type Starter = (typeof STARTERS)[number];
