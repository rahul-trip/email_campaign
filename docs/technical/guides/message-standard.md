---
type: reference
status: approved
owner: "@rahul-trip"
last_verified: 2026-12-04 (phase-6/message-standards)
applies_to: every message the product writes or sends
---

# Outbound message standard

Version 1.0, written 2026-12-04. Covers every message Outbound writes or sends:

| Channel | Who writes | Who sends | Section |
|---|---|---|---|
| Cold first email (seller) | engine, approved by a person | the customer, from their own mailbox | §2 |
| Job seeker's first email | engine, approved by a person | the customer, from their own mailbox | §3 |
| LinkedIn connection note and first message | engine | the customer, pasted by hand | §4 |
| Outbound's own email to customers and staff | Outbound | Outbound's transactional sender | §5 |
| WhatsApp message to a customer | Outbound staff | staff, by hand, opted-in customers only | §6 |

§7 has the one-page checklists (prompt rules and lint rules). §8 has before/after examples. §1 says how strong each source is; read it before treating any number as a law.

All people, companies and addresses in examples are invented. `example.com`/`.test` domains only.

---

## 1. Evidence and how to read the numbers

Two kinds of source sit under this standard, and they carry different weight.

**Binding or near-binding (law, mailbox-provider rules, platform terms).** These are the floor. Breaking them risks fines, blocked mail or a banned account.

- Google, *Email sender guidelines* (support.google.com/a/answer/81126) and *FAQ* (support.google.com/a/answer/14229414).
- Yahoo, *Sender best practices* (senders.yahooinc.com/best-practices).
- RFC 8058, *One-Click Unsubscribe* (rfc-editor.org/rfc/rfc8058).
- FTC, *CAN-SPAM Act: A Compliance Guide for Business* (ftc.gov).
- ICO, *Electronic mail marketing* and *Business-to-business marketing* (ico.org.uk).
- German UWG §7 (gesetze-im-internet.de, official English translation).
- India, Digital Personal Data Protection Rules 2025 (via Baker Botts and SCC Online summaries; the Gazette PDF could not be read in this research).
- LinkedIn Help 46662 and a550555, LinkedIn User Agreement §8.2.
- WhatsApp Business Messaging Policy (whatsappbusiness.com/policy).
- OWASP *Forgot Password Cheat Sheet* (security practice, not law, but the reference everyone audits against).

**Style references (well-known, not vendor-interested).** Microsoft Writing Style Guide (*Top 10 tips*), GOV.UK content guidance (*Use clear language*, and the GDS post *Sentence length: why 25 words is our limit*), GOV.UK Notify formatting guidance, Mailchimp *Voice and tone*.

**Cold-email performance data (all vendor data, every one sells outreach software or services).** Treat as directional; methods are not peer-reviewed, samples are the vendor's own customers, and several results conflict.

| Source | Sample | What it found (that this standard uses) |
|---|---|---|
| Boomerang (2016 blog, *7 tips for getting more responses*) | 40M+ emails, **not only cold**: person-to-person business email | 50–125 words best (>50% response); subject 3–4 words; 3rd-grade reading level 53% vs college 39%; 1–3 questions ~50% more replies than none |
| Gong (*Do execs really reply to cold email?*) | 1M+ executive sales cycles | C-level 30.2% less likely to reply than others; execs decide to open in <3 s, read ≤9 s; subject 1–4 words best; best emails 50–100 words, sharp drop above 100 |
| Gong (*cold email stats*) | "millions" of customer emails | interest CTA ("interested in…?") is the top CTA; ROI language −15% success; "thoughts?" lifts replies but −20% meetings; guilt follow-up ("I never heard back") −14% meetings; "Hope all is well" *correlates* with +24% meetings |
| Instantly (*Cold email benchmark 2026*) | platform-wide, 2025 | average reply 3.43%, top quartile 5.5%+, elite 10%+; elite first emails <80 words; 58% of replies come from step 1, 42% from follow-ups; 3–4 days between touches; bounce rate <2% |
| Hunter (*cold email word count*) | ~34M Hunter Sequences emails 2022–24 | 20–39 words had the highest reply rate (4.5%), but all buckets were 3.4–4.5%; the author says length is not a major lever |
| Belkins (*B2B cold email subject line statistics*, 2025) | 5.5M client emails, 2024 | subject 2–4 words best (46% open vs 34% at 10 words); personalised subject 7% reply vs 3%; capitalisation differences marginal (25–30% opens); urgency words push opens below 36% |
| Belkins (*cold email response rates*, 2026) | 7.53M client emails, 2025 | average reply 0.45%; founders 0.57% vs VPs 0.32%; companies of 0–10 people 0.72% vs 10,000+ 0.22% |
| Lavender (*cold email benchmark*) | 231,818 recent cold emails | reply rates by persona (around 3–5%); "A-grade" (short, simple, personal) emails lift replies 58–79%. The widely quoted "3rd–5th grade gets 67% more replies" is second-hand (Autobound citing Lavender); not verified at source |
| Woodpecker (blog; seen in search summary only) | own platform | personalised campaigns roughly 2x reply rate; verified lists roughly 2x reply rate |
| Reply.io (research blog/PDF; seen in search summary only) | own platform | images and GIFs cut reply rate 12.7% and 25% (blog); all-lowercase subjects 11% lower reply rate. Its PDF reports the opposite for "interested" replies, so the image/link evidence is mixed |
| LinkedIn Sales Solutions (*Keep readability in mind*) | LinkedIn's own guidance, no figures | InMail 50–75 words; mobile cuts subjects at ~30–40 characters; ask for one thing |

**What the data agrees on, despite the noise:** short (about 50–100 words), simple words and short sentences, a short subject (1–4 words), a message clearly about the reader, one easy question, no jargon or ROI claims, and a clean, verified list. Where the data is weak or split (lowercase subjects, links, exact word bands), this standard picks the option that is safest for deliverability and reads as professional, and says so.

**Two corrections to common belief, found in this research:**

1. LinkedIn's own help pages say a connection note is **up to 200 characters** and non-Premium members get **a limited number of personalised invitations per month** — page 46662 says three, page a550555 says five. The often-quoted 300 characters is a Premium/Sales Navigator figure from third-party tools, not confirmed on a LinkedIn page. Design for 200.
2. Google's "Re:/Fwd:" rule is explicit: do not start a subject with "Re:" or "Fwd:" unless the message really is a reply or forward.

---

## 2. Cold first email from a seller

### 2.1 Purpose and shape

One email, one decision-maker, one company. Its only job is to earn a reply ("yes, tell me more", "not me, try X", or "no"). It is not a brochure.

Structure, in this order, as 2–3 short paragraphs separated by blank lines:

1. **Opener (1 sentence):** a verifiable, specific fact about *their* company from research, and why it caught the sender's attention. Must be checkable by the reader in a few seconds (a launch, a hire, a new market, a stated priority, a job post, a filing). Never about the sender.
2. **Relevance (1–2 sentences):** the problem that fact usually brings, in the reader's words, and what the sender does about it. One idea only.
3. **Proof (1 sentence, optional but preferred):** one concrete result for a comparable company — a number, a named type of customer, or a short before/after. No invented proof; if the sender profile has none, leave it out.
4. **Ask (1 sentence):** one low-friction question the reader can answer in a word ("Worth a short call?", "Is this on your list for Q1?", "Are you the right person, or is it someone in ops?"). Gong found the *interest* ask beats the *meeting* ask in cold email.

Then the signature (§2.8) and the footer (§2.9).

### 2.2 Length and readability

| Measure | Target | Hard limit (lint fails) | Basis |
|---|---|---|---|
| Body words (greeting to ask, excluding signature and footer) | 50–90 | < 35 or > 120 | Gong execs 50–100; Instantly elite < 80; Boomerang 50–125 |
| Sentences | 3–6 | > 8 | |
| Longest sentence | ≤ 20 words | > 25 words | GOV.UK: split sentences over 25 words; comprehension falls as sentences lengthen |
| Average sentence length | ≤ 15 words | > 18 | GDS post: ~14 words keeps comprehension above 90% |
| Flesch–Kincaid grade | 5–8 | > 9 | Boomerang: 3rd grade best of all emails; B2B readers tolerate grade 6–8 without losing replies |
| Paragraphs | 2–3 | > 4 | |
| Sentences per paragraph | 1–3 | > 3 | |
| Question marks | 1 (the ask) | > 2 | Boomerang: 1–3 questions; LinkedIn: ask for one thing |
| Words of 4+ syllables | ≤ 3 | > 6 | proxy for jargon |

Readers decide in seconds (Gong: < 3 s to open, ≤ 9 s reading). Most first reads happen on a phone; a body over ~120 words needs scrolling on a phone screen.

### 2.3 Subject line

- **1–4 words, ≤ 40 characters.** Hard limit: 6 words or 50 characters. (Gong, Boomerang, Belkins all put the best band at 1–4 or 2–4 words; mobile clients cut at ~30–40 characters.)
- **Sentence case** ("Hiring in Leeds", "Your Rotterdam launch"). Not Title Case, not ALL CAPS, no all-lowercase as a gimmick (Reply.io: lowercase −11% replies; Belkins: capitalisation effect is marginal, so the professional default wins).
- Specific to the company and true to the body (CAN-SPAM: the subject must reflect the content). Personalised subjects did better (Belkins: 7% vs 3% replies).
- **Banned:** "Re:", "Fwd:", "RE:", "FW:" or any fake thread marker (Google rule); questions that bait ("Quick question?", "Did you see this?"); the reader's first name alone; numbers or percentages as hooks; "free", "guarantee", "urgent", "act now", "limited time", "last chance"; emoji; "!"; brackets like "[Action required]"; the sender's company name as the whole subject.

### 2.4 Personalisation rules

- Every email has **one real fact** about the company from research, with a source the engine stored. No fact, no email (route the lead to "needs research", do not write a generic one).
- The fact is about the **company or the role**, never the person's private life (no family, health, holidays, location beyond city of office, age, appearance, personal social posts).
- Use the reader's **first name in the greeting only** ("Hi Priya,"). No name-dropping mid-sentence to fake intimacy.
- Never claim a relationship that does not exist ("as we discussed", "following up on our call", "I've been following you for years").
- Never claim to have used their product, read a report, or attended an event unless the sender profile says so.
- Tokens must all be filled. A leftover `{first_name}`, `[Company]`, `{{`, `}}`, `<`, `>`, `TODO`, `XX` fails lint.
- Company names exactly as the company writes them (case, spacing, "Ltd" removed in prose).

### 2.5 Banned patterns (seller and job-seeker email)

Lint treats these as **fail** unless marked *warn*. Match case-insensitively, on word boundaries.

**Stock openers and fillers:** "I hope this email finds you well", "I hope this finds you well", "I hope you're doing well", "Hope all is well" (*warn* only: Gong found it correlates with more meetings, but it may not be the first sentence), "I hope you are having a great week", "My name is", "I am reaching out", "I'm reaching out", "I wanted to reach out", "I came across your profile", "I just wanted to", "Just checking in", "Just following up", "touching base", "circle back", "I know you're busy", "Sorry to bother you", "I'll keep this short", "Allow me to introduce".

**Flattery:** "impressive", "I was blown away", "love what you're doing", "huge fan", "amazing", "incredible", "inspiring", "visionary", "rockstar", "ninja", "guru", "I'm sure you get a lot of these".

**Buzzwords and vague claims:** "synergy", "leverage" (as a verb), "game-changer", "game changing", "cutting-edge", "best-in-class", "world-class", "revolutionary", "disruptive", "innovative solution", "seamless", "robust", "holistic", "next-generation", "paradigm", "unlock", "supercharge", "skyrocket", "10x", "turnkey", "end-to-end solution", "move the needle", "low-hanging fruit", "value-add", "empower", "streamline your workflow", "in today's fast-paced world", "ROI" and "return on investment" (Gong: ROI language −15%).

**Pressure and fake urgency:** "act now", "limited time", "only a few spots", "before it's too late", "urgent", "ASAP", "last chance", "don't miss out", "final notice", "expires today" (in sales copy).

**Guilt and presumption:** "I never heard back", "you must have missed", "as per my last email", "I'm sure you'd agree", "obviously", "it's a no-brainer", "Thoughts?" as the whole ask (Gong: −20% meetings).

**AI tells (warn):** "delve", "tapestry", "navigate the complexities", "in the ever-evolving", "I trust this message", "rest assured", "furthermore", "moreover", "additionally" at the start of a sentence, em dash used more than once, three-item lists in every sentence.

**Typography:** any word of 3+ letters in ALL CAPS that is not an acronym on an allow-list (CEO, CTO, SaaS, API, UK, US, EU, B2B, AI, HR, IT, ERP, CRM, SEO, GDPR); any "!"; any emoji or emoticon; more than one "?" in a row; "..."; bold, italics, underline, colour, font changes; bullet lists (a first email is prose).

**Sales-speak words that also trip spam filters (warn):** "free", "guarantee", "risk-free", "no obligation", "100%", "cash", "discount", "% off", "click here", "buy now", "winner", "congratulations".

### 2.6 Links, images, attachments, tracking

- **Body: zero links.** The ask is a reply, not a click. Links raise phishing and spam scores on a cold, low-reputation thread, and a link invites "tell me more" to become a silent click. (Reply.io's link/image data conflicts; this standard picks deliverability.)
- **Signature: at most one URL**, the sender's own company domain written plainly (`northwind-analytics.example`), no URL shorteners (bit.ly etc.), no tracking parameters (`utm_`, redirect domains).
- **No images** (no logo, no headshot, no GIF, no inline screenshot), **no attachments**, **no calendar links** in a first email.
- **No open-tracking pixel and no click tracking.** Tracking pixels and rewritten links are a strong bulk-mail signal; the customer's mailbox is their reputation.

### 2.7 Plain text, layout and mobile

- **Plain text only** (or HTML that is visually identical to plain text, as a mail client produces for a typed message). No templates, no tables, no colours.
- Greeting on its own line ("Hi Priya,"), blank line, 2–3 paragraphs separated by one blank line, blank line, sign-off ("Best," / "Thanks," / "Regards,"), name.
- Let the mail client wrap lines; **do not hard-wrap** at 72 characters (hard wraps break on phones).
- No line over 2 sentences on a phone; a paragraph is 1–3 sentences, roughly ≤ 280 characters.
- Plain ASCII punctuation preferred; curly quotes are fine if consistent. No non-breaking spaces or zero-width characters (lint strips/flags U+00A0, U+200B–U+200D, U+FEFF).

### 2.8 Signature block

Four lines maximum, plain text:

```
Sam Okafor
Head of Partnerships, Northwind Analytics
northwind-analytics.example
```

- Full name, role, company (required). One plain domain (optional). Phone (optional).
- No quotes, slogans, badges, banners, social icons, "Sent from my iPhone", legal disclaimers longer than the footer below.

### 2.9 Opt-out line and legal footer

What the law asks, by where the **recipient** is (the engine decides from the company's country; country rules can be switched on per workspace):

| Recipient | Rule for unsolicited B2B email | What the email must carry |
|---|---|---|
| **United States** | CAN-SPAM: "no exception for business-to-business email". Opt-out honoured within 10 business days; opt-out must work for 30 days after sending; penalties up to $53,088 per email. | Accurate From/Reply-To; honest subject; a clear opt-out method (a reply works); **the sender's valid physical postal address**; identify the message as an ad (the law allows flexibility — a plainly commercial 1:1 email from a named seller generally meets this; check with counsel). |
| **United Kingdom** | PECR: you may email a **corporate body** without consent; sole traders and some partnerships count as individuals and need consent. UK GDPR still applies to a named employee's work address; legitimate interests is usually the basis, the right to object is absolute, and privacy information is due within a reasonable period and at the latest one month after you obtained the data. | Who is sending (never hidden); a valid address to opt out; honour opt-outs; a short privacy notice line or link (Art. 14). |
| **EU (general)** | ePrivacy Directive Art. 13 leaves the rule for legal persons (companies) to each member state, so it varies by country (the EUR-Lex text did not load in this research; the German row shows how strict a state can be). GDPR applies to named individuals as in the UK. | As UK, plus the member state's rule. Treat each EU country as unknown until counsel has classified it. |
| **Germany** | UWG §7(2): advertising by email **without prior express consent** is always an unacceptable nuisance — this covers B2B too; the only exception is an existing customer's address from a sale, for similar products, with an objection notice. | **Do not send cold seller email to German recipients.** The engine should hold them (country rules). |
| **India** | DPDP Act 2023; Rules notified November 2025 with phased start: Consent Manager rules after 12 months, notice/consent and other core duties after 18 months (around May 2027). Notices must be "independently understandable, in clear and plain language". The Act's grounds are consent and listed "legitimate uses", with no general legitimate-interests ground like GDPR's (from the Act's structure; not re-verified at source in this research). | Identify the sender and give an opt-out now; get legal advice before relying on cold email to named Indian individuals after the core duties start. |

**Mailbox providers (all recipients).** Gmail and Yahoo require, of every sender: SPF or DKIM, valid forward and reverse DNS, TLS, RFC 5322 format, and a user-reported spam rate below 0.3% (Google asks for below 0.1%). Bulk senders (5,000+ a day to Gmail, counted across the whole primary domain, and permanent once reached) also need SPF and DKIM and DMARC (`p=none` is enough), alignment, and RFC 8058 one-click unsubscribe for marketing mail, honoured within 2 days (Yahoo) / 48 hours (Google). Outbound's drafts go out from the customer's own mailbox one at a time, so the customer is very unlikely to be a bulk sender and **cannot add List-Unsubscribe headers to a hand-sent draft**. That makes the in-body opt-out line the working mechanism, and every opt-out reply must reach suppression (the 4a classifier) within 48 hours.

**The standard footer for a seller's first email** (always included; it costs a line and covers every jurisdiction above except Germany, which is blocked):

```
If this isn't relevant, reply "no" and I won't email again.
Northwind Analytics Ltd, 14 Example Street, Leeds LS1 4XX, UK · Privacy: northwind-analytics.example/privacy
```

- Line 1, the opt-out, is plain and polite. Banned versions: "unsubscribe here" links, "reply STOP", anything guilt-tripping ("if you don't care about growth…").
- Line 2, identity, postal address and privacy link, shown as small plain text after the signature. The postal address is required for US recipients and recommended everywhere; the privacy link is required for UK/EU recipients. If the sender has no privacy page, the line says "We found your work address on {source}. Reply and we'll delete it." instead.
- The footer does not count towards the body word limit.

### 2.10 Follow-ups (not in scope now — notes for later)

- Instantly: 42% of replies come after step 1; 3–4 days between touches. Belkins, Gong: guilt and "bumping" language hurts meetings.
- When built: same thread (a real "Re:" is honest then), ≤ 50 words, add one new piece of value each time, never "just bumping this", stop at 2–3 follow-ups, stop immediately on any reply, opt-out, bounce or out-of-office that names a leaving date.

---

## 3. Job seeker's first email

Same rules as §2 except where this section says otherwise. The writer is an engineer (or other professional) writing to a hiring manager or engineering lead, not a seller. It is a personal request, not advertising, so it reads as one human to another. (Whether CAN-SPAM's "commercial" test bites on a job enquiry is doubtful, but keep the identity line and a polite opt-out: it costs nothing and reads as courteous.)

### 3.1 What differs from a seller email

| Element | Seller | Job seeker |
|---|---|---|
| Length (body) | 50–90 words, max 120 | **50–125 words**, max 140 |
| Opener | fact about the company | fact about the company **or the specific role/team** (a job post, a team's public work, an engineering blog post, a release) |
| The offer | a problem and a result | **one named role** (or one team, if no role is posted) and **concrete proof of work**: shipped thing + number + stack ("cut p95 latency from 900 ms to 180 ms on a Go payments API serving 2M requests a day") |
| Proof | a customer result | 1–2 facts from the seeker's own record; never a list of skills |
| Link | none in body | **exactly one** link allowed: portfolio, GitHub, or a page about the project. Plain full URL (`https://github.com/example-dev/ledger`), no shortener, no tracking |
| Ask | interest question | **one direct question**: "Would you be open to a 15-minute chat about the platform role?" or "Is this role still open, and are you the right person to ask?" |
| Attachment | none | **none**. CV only when asked; say "Happy to send my CV" if needed |
| Subject | 1–4 words about them | 2–6 words naming the role: "Backend engineer role", "Platform role – Go and Postgres". Never "Job application" alone, never "Opportunity" |
| Footer | opt-out + address + privacy | opt-out line + the seeker's name, city and LinkedIn URL as plain text; no postal address needed |

### 3.2 Banned in job-seeker notes (on top of §2.5)

"I am writing to express my interest", "I would like to apply", "To whom it may concern", "Dear Sir/Madam", "Dear Hiring Manager" (use a name; the engine found one), "passionate", "hard-working", "team player", "fast learner", "detail-oriented", "results-driven", "self-starter", "go-getter", "I believe I would be a great fit", "I am confident that", "any opportunity", "any role", "please find attached", "kindly", "do the needful", "revert back", "I look forward to hearing from you at your earliest convenience", begging or pressure ("I really need this", "please give me a chance").

### 3.3 Rules

- **One role.** If the company lists several roles, pick the best fit; never ask "do you have anything?".
- **Specific proof beats adjectives.** Each proof sentence has a verb of doing (built, shipped, cut, migrated, led), an object and, where possible, a number.
- **Honest.** No claimed referrals, no inflated titles, no "I have used your product for years" unless true.
- **Respect the stated process.** If the job post says "apply via the portal only", the note says the seeker has applied (or will) and asks one question; it does not ask to bypass the process.
- Seniority: Gong shows C-level reply less; for a job note, prefer the hiring manager or team lead over the CEO unless the company is under ~20 people (Belkins: smallest companies reply most).

---

## 4. LinkedIn: connection note and first message

Outbound writes the text; the customer pastes it by hand. Outbound must never automate LinkedIn: the User Agreement §8.2 bans "bots or other unauthorized automated methods to access the Services, add or download contacts" and to "send or redirect messages", and circumventing "use limits". The UI must say "paste by hand" and never offer a browser extension, auto-send or auto-connect.

### 4.1 Platform limits (verified on LinkedIn Help, 2026-12-04)

| Limit | Value | Source |
|---|---|---|
| Connection note length | **200 characters**, spaces and line breaks included | LinkedIn Help 46662 |
| Personalised invitations, free account | **3 per month** (Help 46662) or **5 per month** (Help a550555); the pages disagree, so plan for 3 | LinkedIn Help |
| Personalised invitations, Premium | unlimited notes, general invitation limits still apply | LinkedIn Help 46662 |
| Hitting the limit | invitations restricted, typically for about a week; LinkedIn won't shorten it | LinkedIn Help a550555 |
| InMail | subject up to 200 characters; body about 1,900 characters (LinkedIn Sales Solutions page; third parties say 2,000) | LinkedIn Sales Solutions, *Keep readability in mind* |
| 300-character notes | reported by third-party tools for Premium/Sales Navigator; **not confirmed on a LinkedIn page** | Reply.io help (vendor) |

Consequence for the product: because a free user has only ~3 notes a month, **the default is a connection request without a note, followed by the first message after they accept**. Outbound writes the note only for the hottest leads, and always writes a version that fits 200 characters.

### 4.2 Connection note (≤ 200 characters; target 120–180)

- Format: one or two sentences. Optional greeting with first name ("Hi Priya —" counts towards the 200).
- Content: **why this person, specifically**, tied to one verifiable fact (their company's news, their post topic, a shared field), and a reason to connect that is not a pitch ("I write about warehouse automation and follow Ferro's Rotterdam build").
- **No pitch, no ask for a meeting, no link, no email address, no phone number, no product name.** A note is a handshake.
- No emoji, no "!", no hashtags, no @mentions, no markdown (LinkedIn shows `*` and `**` literally).
- Banned: "I'd like to add you to my professional network" (the old default), "I came across your profile", "Let's connect!", "I have an opportunity for you", "Quick question", "Would love to pick your brain".
- Lint: character count ≤ 200 (count line breaks as 1); fail at 201.

### 4.3 First message after they accept

- Send only after acceptance; Outbound shows it as "after they accept".
- **40–90 words**, target 60; hard max 120 words / 700 characters (LinkedIn's own InMail guidance is 50–75 words because most are read on phones).
- Structure: thank them in **at most 4 words** or not at all ("Thanks for connecting."), then the fact and the relevance (as §2.1, steps 1–2) in 1–2 sentences, then **one question** about *their* situation, not a meeting request in the first message ("How are you handling picker hiring for the new site?").
- **No pitch-slapping:** no product pitch, price, deck, calendar link or "book a demo" in the first message. A second message (if they reply) may offer the call.
- Links: none in the first message. Job seekers may include the one portfolio link if the person replied positively or the role is posted.
- Line breaks: one blank line between 2–3 short paragraphs; no bullets, no bold (LinkedIn messages are plain text; markdown shows as symbols).
- Same banned list as §2.5 and §3.2.

### 4.4 InMail (if a customer uses it)

- InMail is a cold message (no connection), so it follows §2 more than §4.3: subject ≤ 40 characters (mobile cuts at ~30–40), body 50–75 words per LinkedIn's own guidance, one ask, one fact.
- InMail is a paid credit; Outbound never asks a customer to buy InMail.

---

## 5. Outbound's own emails to customers and staff

These are **transactional**: they facilitate the service a customer signed up to. CAN-SPAM exempts transactional or relationship messages from most rules but still demands accurate routing; Google excludes transactional mail (password resets, confirmations) from one-click unsubscribe. A transactional email must stay transactional: if a promotion appears in the subject or the top of the body, CAN-SPAM treats it as commercial. **Rule: no marketing, upsell or "you might also like" in any email in this section.**

### 5.1 Sender, headers and infrastructure

- **From name:** "Outbound" for system mail. Staff-originated mail (e.g. a granted credit with a note) may use "Asha at Outbound". Never a person's name for automated mail, never the customer's company name.
- **From address:** a monitored address on a dedicated sending subdomain, e.g. `notify@mail.outbound.example`. Prefer a monitored address over `no-reply@`; if `no-reply@` is used, set `Reply-To` to `support@outbound.example` and say "Reply to this email if you need help."
- **Authentication:** SPF and DKIM (2048-bit key) and DMARC on the sending domain, aligned with the From domain, TLS, valid PTR (Google and Yahoo all-sender rules, and the bulk-sender rules in case Outbound's volume grows; the 5,000/day threshold counts across the whole primary domain and is permanent once crossed).
- **Separate streams:** transactional mail goes from its own subdomain and IP pool, separate from any marketing newsletter Outbound may ever send, so a marketing complaint never delays a password reset.
- **Multipart:** every email is `multipart/alternative` with a **plain-text part that says everything the HTML says**, including the full action URL.
- **Size:** HTML under 100 KB (Gmail clips messages over ~102 KB, hiding the end of the email).
- **No open-tracking pixels and no click-tracking/link rewriting** in security email (invitation, password reset, sign-in alert, MCP/OAuth connection, token created). The real URL must be visible on hover, must go straight to `outbound.example`, and a token must never pass through a third-party tracking domain. Recommended for all transactional email.
- Links built from configured `APP_BASE_URL`, never from the request Host header (OWASP: host-header injection).

### 5.2 Writing rules (all transactional email)

- **Subject:** says what happened or what to do, ≤ 50 characters, sentence case, product name only if it helps: "Reset your Outbound password", "You're invited to Ferro Logistics on Outbound", "Your AI credits are running low". No "!", no emoji, no "Important:" or "[Action required]" prefixes, no "Re:".
- **Preheader** (hidden preview text, HTML only): the next most useful fact, ≤ 90 characters ("This link works for 60 minutes.").
- **First line says what and why:** "Someone asked to reset the password for maya@example.com." / "Priya Shah invited you to join Ferro Logistics on Outbound." Nothing before it — no "Hello and welcome to…" paragraph.
- **One primary action**, as a button in HTML with a verb label ("Reset password", "Accept invitation", "Add credits") and the **full plain URL underneath** ("Or paste this link into your browser: https://…"). No second button.
- **State expiry** whenever a link expires, in plain time: "This link expires in 60 minutes (at 14:30 UTC)." / "This invitation expires on 11 December 2026."
- **Security line** on every security email: "Didn't ask for this? You can ignore this email — your password won't change." plus where to get help.
- **Length:** 40–120 words of body. Sentences ≤ 20 words. Reading grade ≤ 8 (GOV.UK: plain English, split sentences over 25 words, paragraphs ≤ 5 sentences).
- **Tone:** calm, plain, second person, contractions OK, positive contractions only ("you'll", not "won't" where avoidable — GOV.UK notes negative contractions are misread). No humour in security or billing mail (Mailchimp: consider the reader's state; "when in doubt, keep a straight face"). Microsoft: lead with what matters, be brief, sentence-case headings.
- **Never include:** a password, a one-time code together with the link it unlocks, a full API token, the customer's prospects' email text or addresses, internal error messages or stack traces.
- **Footer (2–3 lines, plain):** "Outbound · [company legal name and postal address]" / "You're getting this because you have an Outbound account at maya@example.com." (or "because Priya Shah invited you") / "Help: support@outbound.example". Security email has no unsubscribe link (it is not optional); alert and digest email has a "Change email settings" link.

### 5.3 Accessible HTML

- `<html lang="en">` and `dir="ltr"`; a `<title>` equal to the subject.
- Layout tables carry `role="presentation"`; one `<h1>` at most; real `<p>` paragraphs.
- Body text ≥ 16 px (practitioner floor is 14 px), line height ≥ 1.4, single column, max width ~600 px.
- Colour contrast ≥ 4.5:1 for body text, 3:1 for large text and the button (WCAG 2.x AA).
- Button is a real link (`<a>`), ≥ 44 × 44 px tap target, label makes sense out of context; never "click here".
- Logo image (if any) has `alt="Outbound"`; decorative images `alt=""`. The email must make sense with images off.
- Dark mode: no text baked into images; test that the logo and button survive inverted colours.

### 5.4 Checklist per email type

| Type | Subject pattern | First line | Primary action | Expiry | Security line | Other must-haves |
|---|---|---|---|---|---|---|
| **Invitation** | "{inviter} invited you to {workspace} on Outbound" (≤ 60 chars; drop inviter if long) | "{inviter full name} ({inviter email}) invited you to join {workspace} on Outbound as {role}." | Accept invitation | yes, date and time | "Not expecting this? Ignore it — no account is created unless you accept." | One sentence on what Outbound is, for people who have never heard of it. No tracking. |
| **Password reset** | "Reset your Outbound password" | "Someone asked to reset the password for {email}." | Reset password | yes, minutes, single use | "Didn't ask? Ignore this email. Your password stays the same." | Same email text whether or not the account exists, or send nothing for unknown addresses while the web page says the same thing either way (OWASP). No password in the email. |
| **Password changed** (follow-up, OWASP) | "Your Outbound password was changed" | "The password for {email} was changed on {date time UTC}." | none, or "Secure your account" if it wasn't them | no | "If this wasn't you, reset your password now and contact support@…" | Sent after every reset or change. |
| **Access ending** (seat removed, workspace suspended, plan ending) | "Your access to {workspace} ends on {date}" | "Your access to {workspace} on Outbound ends on {date} because {reason in plain words}." | the one thing they can do (e.g. "Download your data" or "Contact your admin") | the end date | n/a | What happens to their data and when; who to contact. No guilt, no upsell. |
| **AI credits low** | "Your AI credits are running low" | "{workspace} has {n} AI credits left ({p}% of this month's {total})." | Add credits (admins) / "Ask your admin" (members) | when credits reset: "They reset on {date}." | n/a | What stops when credits run out (in plain words). Sent once per threshold, not daily. "Change email settings" link. |
| **Alerts to staff** (worker down, vendor errors, failed deploy) | "[{severity}] {what} – {where}" e.g. "[High] Worker stopped – prod" (staff mail may use a severity tag) | One line: what is wrong, since when, what it affects. | link to the admin console page or runbook | n/a | n/a | No customer names or email addresses; workspace ids only. Include the time in UTC, counts, and the runbook link. Group repeats; never send more than one per incident per hour. |

---

## 6. WhatsApp messages sent by staff by hand

### 6.1 Consent and when WhatsApp is allowed

- **Only to customers who opted in to WhatsApp from Outbound** and whose consent is recorded (who, when, which number, for what kind of message). The WhatsApp Business Messaging Policy requires opt-in permission "confirming that they wish to receive subsequent messages", leaves the method to the business, recommends separate opt-ins per message category, and requires respecting "all requests (either on or off WhatsApp) by a person to block, discontinue, or otherwise opt out". Users "should expect the messages and calls they receive"; never "surprise people".
- Opt-in wording Outbound uses: "Outbound may message you on WhatsApp at {number} about your account and support requests. Reply STOP any time to stop."
- Stop immediately, and record it, on "stop", "unsubscribe", "don't message me", a block, or a request made by email or phone.
- WhatsApp is for **short, time-sensitive, human** things: a support follow-up the customer started, a reminder about something they asked for, a quick scheduling question. Not for marketing, announcements, or anything a customer would want on record.
- Business-profile rules: a verified business profile named "Outbound", with support email and website filled in; never impersonate anyone; don't use WhatsApp for regulated categories the policy restricts or for anyone under 18.
- If staff later use the WhatsApp Business **Platform (API)** rather than the app: outside the 24-hour customer-service window only approved Message Templates may be sent, and every automated flow needs a clear path to a human.

### 6.2 Writing rules

- **First line identifies you and the company**, every time a conversation starts or resumes after more than a few days: "Hi Maya, it's Asha from Outbound."
- **Why now, in one sentence**, then **one ask** (a yes/no or a choice). Example ask: "Does 3pm or 5pm (UK) work for a 10-minute call?"
- **Length:** ≤ 60 words per message; one message, not a burst of three. Hard max 100 words. If it needs more, it belongs in email.
- **Formatting:** WhatsApp uses `*bold*`, `_italic_`, `~strike~`, ``` ```mono``` ```. Use *bold* at most once (a date, a deadline), never italics for emphasis, no ALL CAPS. Line breaks between the greeting, the point and the ask. Lists only if the customer asked for options (max 3 items).
- **Emoji:** none by default; one 🙂 or 👍 is acceptable only if the customer used emoji first. Never in apologies, billing, security or bad news.
- **Links and attachments:** none unless the customer asked for that exact thing. Links only to `outbound.example` (no shorteners). Never send passwords, reset links, codes, API tokens, invoices with card data, or prospects' personal data over WhatsApp.
- **Hours:** Monday–Friday, 09:00–18:00 in the **customer's** time zone, unless they asked for an answer outside it or an outage affects them. No messages on public holidays in their country.
- **Response expectation:** reply within one business hour during hours; if you can't solve it, say when you will come back.
- **Tone:** warm, plain, first person ("I"), contractions fine, no sales language (§2.5 banned list applies).
- **Voice notes:** never initiate one; reply in text.

### 6.3 Switch to email or a call when

- the message needs a record (billing, contract, data deletion, security, access changes);
- it would exceed ~100 words or needs a link the customer didn't ask for;
- the customer is upset, or the topic is a complaint or an incident;
- there are more than two back-and-forth questions — offer a call: "Easier to talk? I can call at {time}.";
- anyone other than the opted-in person needs to be involved.
Say so in one line: "I'll email you the details now so you have them on record."

### 6.4 Reusable templates (staff copy-paste, fill the braces)

- **Follow-up on a support request:** "Hi {first}, it's {staff} from Outbound. I've fixed the mailbox sync you reported this morning — new replies are showing again. Can you check one lead and tell me if it looks right?"
- **Scheduling:** "Hi {first}, it's {staff} from Outbound, following up on your email about onboarding. Would *Thursday 3pm* or Friday 11am (UK) suit you for a 15-minute call?"
- **Waiting on the customer:** "Hi {first}, {staff} from Outbound here. To finish setting up your Google mailbox I need you to click 'Allow' on the Google screen in Settings → Mailboxes. Shall I stay on WhatsApp while you do it?"
- **Closing:** "Thanks {first} — that's all sorted. If anything else comes up, just message here or email support@outbound.example."

---

## 7. One-page checklists (prompt rules + lint rules)

Conventions: **MUST** = lint fails, draft cannot be approved without an edit. **SHOULD** = lint warns, shown to the reviewer. Counts: *words* = whitespace-separated tokens after removing the signature and footer; *characters* = Unicode code points including spaces and line breaks; *FK grade* = Flesch–Kincaid grade level; *sentence* = split on `. ? !` followed by space or end.

### 7.1 Seller cold first email

| # | Rule | Level | Check |
|---|---|---|---|
| S1 | Body 50–90 words | SHOULD | `35 ≤ words ≤ 120` MUST, `50–90` SHOULD |
| S2 | Longest sentence ≤ 25 words; average ≤ 15 | MUST / SHOULD | sentence word counts |
| S3 | FK grade ≤ 8 | SHOULD (MUST ≤ 10) | textstat-style formula |
| S4 | 2–3 paragraphs, ≤ 3 sentences each, blank line between | MUST ≤ 4 paragraphs | split on `\n\s*\n` |
| S5 | Exactly one ask; ≤ 2 `?` in body; last body sentence is a question | MUST | count `?`; last sentence ends `?` |
| S6 | Opener (first sentence after greeting) contains a company-specific fact from research | MUST | the copy graph returns `fact_id`; first sentence contains company name or a token from the fact; first sentence does not start with "I " or "My " |
| S7 | Subject 1–4 words (≤ 6), ≤ 40 chars (≤ 50) | MUST at 6/50 | count |
| S8 | Subject: sentence case, no `Re:`/`Fwd:`/`RE:`/`FW:`/`Fw:` prefix, no `!`, no emoji, no `?` bait list, no ALL CAPS word | MUST | regex `^(re\|fwd?\|fw)\s*:` (i) |
| S9 | No banned phrase (§2.5 lists) | MUST (AI-tells and spam words SHOULD) | phrase list, word boundaries, case-insensitive |
| S10 | No `!`, no emoji (Unicode `Extended_Pictographic`), no `...`, no ALL CAPS word ≥ 3 letters outside the acronym allow-list | MUST | regex |
| S11 | Zero URLs in body; ≤ 1 URL in signature; no shorteners or `utm_`/redirect params | MUST | URL regex; shortener domain list |
| S12 | No images, attachments, HTML formatting, bullets, tracking | MUST | MIME/HTML check |
| S13 | No unfilled tokens: `{`, `}`, `[`, `]`, `{{`, `<`, `>`, `TODO`, `XX`, `Lorem` | MUST | regex |
| S14 | Greeting "Hi {first_name}," on its own line; sign-off + name | MUST | first/last lines |
| S15 | Signature: name, role, company; ≤ 4 lines | MUST | |
| S16 | Footer: opt-out line + legal name + postal address (+ privacy link for UK/EU) | MUST | footer template present, address non-empty |
| S17 | Recipient country allowed by country rules (blocks Germany and unclassified EU by default) | MUST | `stages/policy.py::country_rules` |
| S18 | No claim of prior contact ("as discussed", "following up", "our call") in a first email | MUST | phrase list |
| S19 | No personal (non-work) facts about the reader | MUST (prompt) / SHOULD (lint: list of words such as "wife", "husband", "kids", "vacation", "holiday", "birthday", "illness") | |
| S20 | Proof sentence uses only facts in the sender profile | MUST (prompt) | the copy graph cites the profile field |

### 7.2 Job seeker's first email

Everything in 7.1 except:

| # | Rule | Level | Check |
|---|---|---|---|
| J1 | Body 50–125 words | MUST 40–140 | count |
| J2 | Names exactly one role or team | MUST | role title from the brief appears once; no "any role/opportunity" |
| J3 | ≥ 1 proof sentence with a doing verb and a number or named system | SHOULD | verb list + digit/proper noun |
| J4 | Exactly 0–1 URL, full `https://`, on an allow-list type (GitHub, GitLab, personal domain, portfolio host); no shortener | MUST | |
| J5 | No attachment; may offer the CV | MUST | |
| J6 | Subject 2–6 words, names the role | MUST ≤ 8 words / 60 chars | |
| J7 | No §3.2 banned phrase | MUST | |
| J8 | Footer: opt-out line + name, city, LinkedIn URL (counts as the signature URL) | MUST | |
| J9 | FK grade ≤ 9 (owner's exception to S3, 2026-12-04: stack and product names push the grade up) | SHOULD | textstat-style formula |
| J10 | Subject 2–6 words, at most 60 characters (owner's exception to S7, 2026-12-04: a role title needs the room) | SHOULD | count |
| J11 | Ask fits the reader: an individual contributor is asked who the right person is (or whether their team is hiring), never "are you hiring?" | MUST (prompt) | recipient title |

The two exceptions (J9, J10) were decided by the owner on 2026-12-04; the product's job-seeker lint uses them. The job seeker's footer shows their name, city and LinkedIn profile from the confirmed profile, never invented; the LinkedIn URL is the note's one allowed link besides the proof page.

### 7.3 LinkedIn

| # | Rule | Level | Check |
|---|---|---|---|
| L1 | Connection note ≤ 200 characters (line break = 1) | MUST | `len(text) ≤ 200` |
| L2 | Note: no URL, email address, phone number, product name, meeting ask, price | MUST | regex + product-name list from the sender profile |
| L3 | Note: one company- or role-specific fact | MUST | as S6 |
| L4 | First message 40–90 words (MUST ≤ 120 words and ≤ 700 chars) | SHOULD/MUST | count |
| L5 | First message: exactly one `?`; no calendar link, deck, "demo", price | MUST | |
| L6 | No markdown symbols (`*`, `**`, `#`, `_text_`, backticks), no hashtags, no @mentions | MUST | regex |
| L7 | No emoji, no `!` | MUST | |
| L8 | §2.5 (and §3.2 for job seekers) banned lists | MUST | |
| L9 | UI labels: "Paste by hand"; no automation offered | MUST (product) | |
| L10 | Thank-you, if any, ≤ 4 words | SHOULD | |

### 7.4 Outbound transactional email

| # | Rule | Level | Check |
|---|---|---|---|
| T1 | From name "Outbound" (or "{staff} at Outbound"); From domain aligned with SPF/DKIM; DMARC published | MUST | config + DNS check in deploy |
| T2 | Reply-To is a monitored address | MUST | |
| T3 | multipart/alternative with plain-text part containing every URL and fact | MUST | MIME test: every `href` appears in text part |
| T4 | Subject ≤ 50 chars (staff alerts ≤ 70), sentence case, no `!`, emoji, `Re:` | MUST | |
| T5 | First sentence states what happened and why the reader gets it | MUST (template review) | |
| T6 | Exactly one primary button/link; full URL also shown in plain text | MUST | count `<a class="button">` = 1 |
| T7 | Expiry stated with a date/time or duration when the link expires | MUST for invitation, reset | template variable present |
| T8 | Security emails: "didn't ask for this" line; no tracking pixel, no click-tracking, no third-party link domains | MUST | HTML has no `<img width="1"`, all `href` hosts = app host |
| T9 | Never contains a password, full token, prospect email text or address | MUST | redaction test |
| T10 | Body 40–120 words; longest sentence ≤ 25 words; FK grade ≤ 8 | SHOULD | |
| T11 | Footer: company name + postal address, why they got it, help address; settings link on non-security mail | MUST | |
| T12 | HTML: `lang`, `role="presentation"`, body ≥ 16px, contrast ≥ 4.5:1, alt text, < 100 KB | MUST | snapshot test |
| T13 | Built from `APP_BASE_URL`, never the Host header | MUST | code review/test |
| T14 | No marketing or upsell content | MUST | review |
| T15 | Staff alerts: no customer names or emails; UTC time; runbook link; ≤ 1 per incident per hour | MUST | |

### 7.5 WhatsApp (by hand)

| # | Rule | Level | Check |
|---|---|---|---|
| W1 | Recorded WhatsApp opt-in for this number and purpose; no opt-out on record | MUST | staff tool shows consent before showing the number |
| W2 | First line: "Hi {first}, it's {staff} from Outbound." when starting or resuming after > 3 days | MUST | |
| W3 | ≤ 60 words (MUST ≤ 100); one message, not a burst | SHOULD/MUST | |
| W4 | Exactly one ask | SHOULD | |
| W5 | Mon–Fri 09:00–18:00 customer local time, no public holidays, unless they asked or an outage | MUST | staff tool shows local time |
| W6 | No links/attachments unless requested; links only to the app domain | MUST | |
| W7 | Never passwords, codes, reset links, tokens, card data, prospects' personal data | MUST | |
| W8 | `*bold*` at most once; no italics for emphasis; no ALL CAPS; no emoji unless the customer used it first | SHOULD | |
| W9 | Switch to email/call for records, complaints, > 100 words, > 2 back-and-forths | MUST | |
| W10 | Stop and record immediately on any opt-out, on or off WhatsApp | MUST | |

### 7.6 Shared banned-phrase list (machine-readable seed)

```yaml
fail:
  openers: ["i hope this email finds you well", "i hope this finds you well", "i hope you're doing well",
            "i hope you are doing well", "i hope you are having a great", "my name is", "i am reaching out",
            "i'm reaching out", "i wanted to reach out", "i came across your profile", "i just wanted to",
            "just checking in", "just following up", "touching base", "circle back", "i know you're busy",
            "sorry to bother you", "i'll keep this short", "allow me to introduce", "to whom it may concern",
            "dear sir/madam", "dear sir or madam", "dear hiring manager", "i am writing to express"]
  flattery: ["blown away", "love what you're doing", "huge fan", "amazing", "incredible", "inspiring",
             "visionary", "rockstar", "ninja", "guru", "impressive"]
  buzzwords: ["synergy", "game-changer", "game changer", "game-changing", "cutting-edge", "best-in-class",
              "world-class", "revolutionary", "disruptive", "innovative solution", "seamless", "robust",
              "holistic", "next-generation", "paradigm", "unlock", "supercharge", "skyrocket", "10x",
              "turnkey", "end-to-end solution", "move the needle", "low-hanging fruit", "value-add",
              "empower", "in today's fast-paced", "roi", "return on investment"]
  pressure: ["act now", "limited time", "only a few spots", "before it's too late", "urgent", "asap",
             "last chance", "don't miss out", "final notice"]
  presumption: ["i never heard back", "you must have missed", "as per my last email", "i'm sure you'd agree",
                "no-brainer", "as we discussed", "following up on our", "per our conversation"]
  job_seeker: ["passionate", "hard-working", "hardworking", "team player", "fast learner", "detail-oriented",
               "results-driven", "self-starter", "go-getter", "great fit", "any opportunity", "any role",
               "please find attached", "kindly", "do the needful", "revert back"]
warn:
  courtesy_not_first_sentence: ["hope all is well"]
  ai_tells: ["delve", "tapestry", "navigate the complexities", "ever-evolving", "i trust this message",
             "rest assured", "furthermore", "moreover"]
  spammy: ["free", "guarantee", "risk-free", "no obligation", "100%", "discount", "% off", "click here",
           "buy now", "winner", "congratulations"]
  weak_asks: ["thoughts?", "any thoughts?"]
caps_allowlist: [CEO, CTO, CFO, COO, VP, SaaS, API, UK, US, USA, EU, B2B, B2C, AI, ML, HR, IT, ERP, CRM, SEO,
                 GDPR, SQL, AWS, GCP, iOS, SDK, KPI, OKR, QA, UX, UI, PhD, MBA]
url_shorteners: [bit.ly, tinyurl.com, t.co, goo.gl, ow.ly, buff.ly, rebrand.ly, cutt.ly, is.gd, lnkd.in]
```

Notes for the implementer: "impressive", "amazing", "free" and "robust" have innocent uses; keep them fail in cold email (they almost always read as flattery or sales) but warn-only in transactional mail. Phrase matching must normalise curly apostrophes (’ → ').

---

## 8. Before and after examples

All companies, people, numbers and addresses are invented.

### 8.1 Seller cold first email

Sender: Sam Okafor, Head of Partnerships, Northwind Analytics (UK). Recipient: Priya Shah, Head of Operations, Ferro Logistics (Netherlands — assume counsel has cleared NL for B2B).
Research fact: Ferro posted 40 picker roles for a new Rotterdam warehouse on 24 November.

**Before** (fails S1, S6, S8, S9, S10, S11, S12, S16):

```
Subject: RE: Quick question!!

Hi Priya,

I hope this email finds you well! My name is Sam and I'm reaching out from Northwind Analytics,
the world-class, AI-powered workforce platform that empowers logistics leaders to unlock
seamless efficiency. I've been really impressed by everything Ferro is doing — truly inspiring!

Our cutting-edge solution leverages machine learning to deliver 10x ROI, and companies like
yours are seeing game-changing results. We're offering a FREE pilot but only for a LIMITED TIME.

Book a demo here: https://bit.ly/nw-demo?utm_source=cold
[Northwind logo]

Thoughts?
Sam
```

**After** (73 body words, FK grade ≈ 8, one fact, one ask, no links):

```
Subject: Your Rotterdam site

Hi Priya,

Ferro Logistics posted 40 picker roles for the new Rotterdam warehouse last week. Hiring at that
pace usually means the first months run on overtime and guesses about shift sizes.

We forecast daily pick volumes per site, so managers staff to demand instead of last year's
numbers. Brava Foods cut overtime by 18% in their first quarter with us.

Is staffing the new site on your plate, or is that someone in operations?

Best,
Sam Okafor
Head of Partnerships, Northwind Analytics
northwind-analytics.example

If this isn't relevant, reply "no" and I won't email again.
Northwind Analytics Ltd, 14 Example Street, Leeds LS1 4XX, UK · Privacy: northwind-analytics.example/privacy
```

(The code blocks above wrap lines for display only; the real email is not hard-wrapped.)

### 8.2 Job seeker's first email

Sender: Dev Raman, backend engineer. Recipient: Tomás Reyes, Engineering Manager, Quillpay (US). Facts: Quillpay lists "Backend Engineer, Payments"; Tomás wrote a public post on moving settlement to event sourcing.

**Before** (fails J2, J3, J5, J7, S9):

```
Subject: Job Application

Dear Hiring Manager,

I am writing to express my interest in any suitable opportunity at your esteemed organisation.
I am a passionate, hard-working, results-driven software engineer and a fast learner with
experience in Java, Go, Python, Kafka, Postgres, AWS, Docker, Kubernetes and React. I believe I
would be a great fit for your team.

Please find attached my CV. Kindly revert back at your earliest convenience.

Regards,
Dev
[CV_Dev_Raman_final_v3.pdf]
```

**After** (74 body words, FK grade ≈ 6, one role, one proof, one link, one question):

```
Subject: Backend engineer, payments

Hi Tomás,

I saw Quillpay's opening for a Backend Engineer on payments, and your post on moving settlement
to event sourcing.

I did similar work at Tallyline. I moved our ledger from nightly batches to Kafka events, in Go
and Postgres. That cut p95 settlement time from 900 ms to 180 ms at 2 million requests a day.
A small version is on GitHub: https://github.com/example-dev/ledger-demo

Would you be open to a 15-minute chat about the role?

Thanks,
Dev Raman

If now isn't a good time, just say so and I won't follow up.
Dev Raman · Manchester, UK · linkedin.com/in/example-dev-raman
```

### 8.3 LinkedIn

**Connection note — before** (fails L1 at 234 characters, L2, L7, L8):

```
Hi Priya!! I came across your profile and was blown away by your amazing experience. I'd love
to connect and show you how Northwind's AI platform can 10x your warehouse efficiency. Can we
book 15 mins this week? https://bit.ly/nw-demo
```

**Connection note — after** (162 characters):

```
Hi Priya, I work on warehouse staffing and saw Ferro is opening Rotterdam with 40 picker roles.
I'd be glad to connect and follow how the new site comes together.
```

**First message after accepting — before** (pitch-slap; fails L4 intent, L5, L6, L7):

```
Thanks for connecting!! 🚀 **Northwind** helps logistics leaders like you cut costs by 30%.
Here's our deck: https://northwind-analytics.example/deck and my calendar:
https://cal.example/sam — grab any slot! #logistics #AI
```

**First message after accepting — after** (47 words, one question, no pitch):

```
Thanks for connecting, Priya.

Opening Rotterdam with 40 pickers at once is a big ramp. Most teams I speak to find the first
weeks hardest, because there's no history to size shifts from.

How are you planning shift sizes before the site has data of its own?
```

**Job seeker's connection note — after** (132 characters):

```
Hi Tomás, I read your post on event-sourced settlement. I've built the same pattern in Go at
Tallyline and would be glad to connect.
```

### 8.4 Outbound transactional email

**Password reset — before** (fails T4, T5, T7, T8, T9, T14):

```
Subject: Important!!! Account Action Required

Hello valued user,

Welcome to Outbound, the #1 AI outreach engine! We received a request regarding your account.
Click here to proceed. Your temporary password is Xk29!pq.

PS: Upgrade to Pro today and get 20% off!
[tracking pixel] [link via click.tracker.example]
```

**Password reset — after:**

```
From: Outbound <notify@mail.outbound.example>
Reply-To: support@outbound.example
Subject: Reset your Outbound password
Preheader: This link works once and expires in 60 minutes.

Someone asked to reset the password for maya@example.com.

[ Reset password ]

Or paste this link into your browser:
https://app.outbound.example/reset/3f9c…(token)

This link works once and expires in 60 minutes, at 14:30 UTC.

Didn't ask for this? You can ignore this email. Your password stays the same.

—
Outbound · Outbound Labs Ltd, 1 Example Lane, London EC1A 1XX, UK
You're getting this because someone entered your address on the Outbound sign-in page.
Help: support@outbound.example
```

**Invitation — after:**

```
Subject: Priya Shah invited you to Ferro Logistics on Outbound

Priya Shah (priya@ferro.example) invited you to join Ferro Logistics on Outbound as a member.

Outbound researches companies, finds the right person and drafts a short first email that your
team reviews before anything is sent.

[ Accept invitation ]

Or paste this link: https://app.outbound.example/invite/…(token)

This invitation expires on 11 December 2026.

Not expecting this? Ignore it. No account is created unless you accept.

—
Outbound · Outbound Labs Ltd, 1 Example Lane, London EC1A 1XX, UK
You're getting this because Priya Shah invited this address. Help: support@outbound.example
```

**AI credits low — after:**

```
Subject: Your AI credits are running low

Ferro Logistics has 180 AI credits left, 9% of this month's 2,000.

When they run out, research and drafting pause until the credits reset on 1 January 2027 or an
admin adds more. Leads already in Review are not affected.

[ Add credits ]

—
Outbound · Outbound Labs Ltd, 1 Example Lane, London EC1A 1XX, UK
You're getting this because you're an admin of Ferro Logistics. Change email settings · Help: support@outbound.example
```

**Access ending — after:**

```
Subject: Your access to Ferro Logistics ends on 18 December

Your access to Ferro Logistics on Outbound ends on 18 December 2026 because an admin removed you
from the workspace.

Your own account stays open, and you keep access to any other workspaces. Leads and drafts belong
to Ferro Logistics and stay with them.

Questions about this? Contact Priya Shah at priya@ferro.example.

—
Outbound · Outbound Labs Ltd, 1 Example Lane, London EC1A 1XX, UK
You're getting this because you're a member of Ferro Logistics. Help: support@outbound.example
```

**Staff alert — after:**

```
Subject: [High] Worker stopped – prod

The worker has not reported worker_status since 09:42 UTC (18 minutes). No leads are moving in
any workspace.

Last error: database connection refused (pool exhausted), 3 times.
Runbook: https://app.outbound.example/admin → Worker card, and docs/technical/operations/runbooks.

You'll get one more alert if it is still down at 10:42 UTC.
```

### 8.5 WhatsApp

**Before** (fails W2, W3, W4, W6, W8):

```
HELLO!!! 😀😀 Hope you are doing great!!! Just wanted to check if everything is fine with your
account and also wanted to tell you about our new LinkedIn features and also our Pro plan which
is now 20% off for a limited time, see https://bit.ly/pro-offer, and also can you send me
screenshots of your settings page and tell me which mailbox you use and when you're free for a
call this week or next week?
```

**After** (38 words):

```
Hi Maya, it's Asha from Outbound.

You mentioned this morning that replies weren't showing. I've reconnected your Microsoft mailbox
and the last two days have synced.

Could you check one lead and tell me if it looks right?
```

**Moving to email — after:**

```
Thanks Maya. Since this is about removing a colleague's data, I'll email you the steps now so
you have them on record.
```

---

## 9. Open questions for the team

1. **EU country list.** Which EU/EEA countries the country rules allow for cold seller email by default (Germany is out; others need counsel). Currently country rules are off unless staff switch them on; this standard assumes the footer and the Germany block apply regardless.
2. **India after May 2027.** Whether cold email to named individuals in India continues once DPDP's notice and consent duties start; get Indian counsel's view before then.
3. **Postal address.** Customers must supply a postal address in the sender profile for the footer (US recipients require it). Setup should ask for it.
4. **LinkedIn notes.** Free accounts get only 3–5 personalised notes a month; the product should default to "connect without a note, message after they accept".
5. **Tracking.** This standard bans open/click tracking in drafts and security mail. If the product ever wants tracking for reports, decide it explicitly (deliverability and privacy cost).
6. **Measurement.** Track, per workspace, replies, positive replies, opt-outs and spam complaints per 100 sent, so these rules can be tuned on Outbound's own data rather than vendor benchmarks.

---

## Sources (opened during this research, 2026-12-04)

Binding / platform:
- Google, Email sender guidelines — https://support.google.com/a/answer/81126
- Google, Email sender guidelines FAQ — https://support.google.com/a/answer/14229414
- Yahoo, Sender best practices — https://senders.yahooinc.com/best-practices/
- RFC 8058, Signaling One-Click Functionality for List Email Headers — https://www.rfc-editor.org/rfc/rfc8058
- FTC, CAN-SPAM Act: A Compliance Guide for Business — https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business
- ICO, Electronic mail marketing (PECR) — https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guide-to-pecr/electronic-and-telephone-marketing/electronic-mail-marketing/
- ICO, Business-to-business marketing — https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/business-to-business-marketing/
- German Act against Unfair Competition (UWG), §7, official English translation — https://www.gesetze-im-internet.de/englisch_uwg/englisch_uwg.html
- Baker Botts, India notifies final rules for the DPDP Act (secondary; Gazette PDF unreadable here) — https://ourtake.bakerbotts.com/post/102lund/india-notifies-final-rules-for-digital-data-protection-act
- LinkedIn Help, Personalize invitations to connect — https://www.linkedin.com/help/linkedin/answer/46662
- LinkedIn Help, Invitation limit reached — https://www.linkedin.com/help/billing/answer/a550555
- LinkedIn User Agreement §8.2 — https://www.linkedin.com/legal/user-agreement
- LinkedIn Sales Solutions, Keep readability in mind (InMail) — https://business.linkedin.com/sales-solutions/resources/improve-inmail-response-rates/keep-readability-in-mind
- WhatsApp Business Messaging Policy — https://whatsappbusiness.com/policy/
- WhatsApp Help, Text formatting — https://faq.whatsapp.com/539178204879377
- OWASP, Forgot Password Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html

Style:
- Microsoft Writing Style Guide, Top 10 tips — https://learn.microsoft.com/en-us/style-guide/top-10-tips-style-voice
- GOV.UK, Use clear language — https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/
- GDS, Sentence length: why 25 words is our limit (2014) — https://insidegovuk.blog.gov.uk/2014/08/04/sentence-length-why-25-words-is-our-limit/
- GOV.UK Notify, Edit and format messages — https://www.notifications.service.gov.uk/using-notify/guidance/edit-and-format-messages
- Mailchimp Content Style Guide, Voice and tone — https://styleguide.mailchimp.com/voice-and-tone/

Cold-email data (vendor data):
- Boomerang, 7 tips for getting more responses to your emails (2016) — https://blog.boomerangapp.com/2016/02/7-tips-for-getting-more-responses-to-your-emails-with-data/
- Gong, Do execs really reply to cold email? — https://www.gong.io/blog/do-execs-really-reply-to-cold-email-here-s-what-the-data-says
- Gong, Cold email stats — https://www.gong.io/blog/cold-email-stats
- Instantly, Cold Email Benchmark Report 2026 — https://instantly.ai/cold-email-benchmark-report-2026
- Hunter, Cold email word count — https://hunter.io/blog/cold-email-word-count
- Belkins, B2B cold email subject line statistics (2025) — https://belkins.io/blog/b2b-cold-email-subject-line-statistics
- Belkins, Cold email response rates (2026) — https://belkins.io/blog/cold-email-response-rates
- Lavender, The cold email benchmark report — https://lavender.ai/blog/the-cold-email-benchmark-report

Seen only in search summaries, not opened (treat as unverified): Woodpecker personalisation figures; Reply.io image/GIF and lowercase-subject figures; Autobound's "3rd–5th grade, 67% more replies" attributed to Lavender; Gmail's ~102 KB clipping threshold (vendor help pages, no Google page); email accessibility practitioner guides (14 px floor); German UWG commentary beyond the statute text.
