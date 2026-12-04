# Agentic job applications: research

Date: 2026-12-04. Method: public docs, terms, reviews, and live GETs of public apply pages
(1 request/second, UA `outbound-research`; no form submitted, no account created).
Status: COMPLETE. Read section 5 (recommendation) first; section 1 holds the evidence.

## 0. Reused from the earlier (stopped) agent

Its notes file was empty apart from the header; its raw sample (`sample.json`, `sample.log`, `pages/`) covered
13 Greenhouse postings and 1 Lever posting. Reused (I re-read the saved HTML to check what the flags matched):

- Greenhouse, 13 postings (airbnb, figma, discord, robinhood, gitlab, cloudflare, datadog, anthropic, dropbox,
  pinterest, instacart, twilio, elastic). 7 stayed on `job-boards.greenhouse.io`; 6 redirected to the company's own
  careers site (airbnb, datadog, dropbox, pinterest, instacart, elastic), where the form is a Greenhouse iframe/embed.
- All 7 hosted pages carry the same Greenhouse-wide invisible reCAPTCHA Enterprise key
  (`GOOGLE_RECAPTCHA_INVISIBLE_KEY: <site key>`) and a Turnstile site key
  (`<site key>`) with a per-board switch `use_cloudflare_turnstile` (false on figma).
- Every posting's questions came back as structured JSON from the Job Board API (`?questions=true`): 11–21 questions,
  types `input_text`, `input_file`, `textarea`, `multi_value_single_select`, `multi_value_multi_select`; `data_compliance` (GDPR) present.
- Lever/palantir apply page: hCaptcha site key `<site key>`.

(Everything below is my own work.)

## 1. Per ATS (working notes — live sample of 2026-12-04; raw data `s1.json`, `s2.json`, pages in `pages2/`)

### Greenhouse
- Submit API: `POST https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs/{id}` — "Only the application submission endpoint" requires Basic Auth with the employer's Job Board API key;
  "Any form posts should be proxied by your own servers"; "the HTTP Basic Auth API token is a secret key"; "Greenhouse will not reject applications that are missing required fields."
  (https://docs.greenhouse.io/job-board.html). => company key only; not usable by us.
- Structured questions: YES, public, no key. `GET .../jobs/{id}?questions=true` returns `questions`, `location_questions`, `compliance` (EEOC), `demographic_questions`, `data_compliance`;
  field types `input_file`, `input_text`, `input_hidden`, `textarea`, `multi_value_single_select`, `multi_value_multi_select`. Sample: 13/13 postings returned 11–21 questions.
- Form: React app (Remix) at `job-boards.greenhouse.io/{co}/jobs/{id}`, single page; 6/13 companies redirect to their own careers site, where the form is the same app in an iframe
  (`job-boards.greenhouse.io/embed/job_app?for={co}&token={id}` — fetched for all 13, all 200).
- Anti-bot (13/13 embed pages): invisible reCAPTCHA Enterprise, one Greenhouse-wide key `<site key>`, `"disable_captcha":false` on all 13;
  a Turnstile site key is shipped but `"use_cloudflare_turnstile":false` on all 13. So: 100% score-based invisible captcha, 0% visible puzzle by default (a low score can raise a challenge).
- Emailed code: a third-party automation guide says a reCAPTCHA Enterprise token and an emailed "security code" check sit in the submit path of hosted boards; NBC reports "some employers require e-confirmation codes". I could not observe it (it only appears on submit). Treat as: happens sometimes, must be a handover.
- Fraud scoring after submit: Greenhouse "analyzes a candidate's phone number, email address, location, and IP address"; a high-risk signal is "the IP address being linked to a data center"; weak signal "a mismatch between their timezone and reported location"; flagged candidates are "marked with an icon next to their name" and recruiters can "Exclude potential fraud" (https://support.greenhouse.io/hc/en-us/articles/42738009117467-Fraud-Detection). THIS IS THE STRONGEST ARGUMENT AGAINST A SERVER-SIDE BROWSER: an application sent from our datacentre IP can be accepted and still be silently marked as likely fraud.
- Terms: no candidate terms found for no-account applications on hosted boards. The My Greenhouse (candidate account) User Agreement, effective January 29, 2025, s.3(z): may not "use automated means, including spiders, robots, crawlers, or similar means or processes to access or use the Services"; may not "create an account for anyone other than yourself" (https://my.greenhouse.io/users/agreement). So: never touch My Greenhouse accounts.

### Lever
- Submit API: `POST /v0/postings/SITE/POSTING-ID?key=APIKEY`; "To use the POST API, you need an API key, which a Super Admin of your account can generate"; limited to 2 application POSTs/second (429);
  the README tells customers to "Implement spam mitigations such as captchas and session or IP based rate limits" (https://github.com/lever/postings-api). => company key only.
- Structured questions: NOT in the API ("The API does not ... Expose custom questions built into your job postings"). But the hosted apply page is server-rendered static HTML
  (`<form id="application-form" enctype="multipart/form-data" method="POST">`), so one GET of `jobs.lever.co/{co}/{id}/apply` gives every field: `name, email, phone, org, location, resume, urls[...]`,
  `cards[{uuid}][...]` custom questions (0–7 cards in the sample), `eeo[...]` (6/12), `consent[...]` (4/12), `pronouns`, `surveysResponses`.
- Anti-bot (12/12 postings: palantir, spotify, ro, zoox, wealthfront, veeva, binance, outreach, matchgroup, cred, meesho, paytm): hCaptcha, same site key `<site key>`,
  rendered as a visible widget (`.h-captcha-spacing {width:304px;height:78px}`) and executed on Submit; Cloudflare `__cf_bm` bot-management cookie on every response.
  => 100% hCaptcha; whether it shows a puzzle depends on hCaptcha's risk score (a datacentre browser is far more likely to get one).

### Ashby
- Submit API: `applicationForm.submit` "Requires the candidatesWrite permission"; form spec from `jobPosting.info` (jobsRead). Keys are created by the employer's admin
  (https://developers.ashbyhq.com/reference/applicationformsubmit, https://developers.ashbyhq.com/docs/creating-a-custom-careers-page). The response carries `formMessages.blocked`. => company key only.
- Structured questions: YES without a key, through the hosted page's own read query (`jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting`, `applicationForm.sections[].fieldEntries[].field`):
  12/12 returned 5–22 typed fields (`String, Email, Phone, File, Location, LongText, Boolean, ValueSelect, MultiValueSelect, Date, Url`); 5/12 also have a survey form (EEO-style). This is an undocumented
  endpoint (the documented `posting-api/job-board/{co}` gives only the list) — treat as best-effort, fall back to reading the DOM.
- Form: React SPA, single page (`/application` tab), optional survey section.
- Anti-bot (12/12: openai, notion, ramp, linear, replit, supabase, posthog, cohere, perplexity, elevenlabs, zapier, runway): reCAPTCHA v3-style invisible key
  `recaptchaUniversalPublicSiteKey: <site key>` on every page. 100% invisible score, no puzzle seen in HTML.
- Seen in the wild: employers add their own bot traps in the questions — ramp's form asks the applicant to decode a base64 puzzle; airbnb (Greenhouse) has a "Candidate AI Usage Attestation";
  zapier says AI-shaped applications are fine; openai requires certifying "I ... have personally completed this application".

### Workable (live)
- Structured questions: YES, public, no key: `GET https://apply.workable.com/api/v1/jobs/{shortcode}/form` returns sections of typed fields
  (`text, email, paragraph, file, dropdown (options, singleOption), boolean`, ids like `CA_10626` "Expected salary", `CA_10627` "Notice period / availability", `QA_...`); job list by the page's read query
  `POST /api/v3/accounts/{account}/jobs`. Seen on huggingface (saved `pages2/workable_form_hf.json`).
- Form: React SPA at `apply.workable.com/{account}/j/{shortcode}/apply/`, single page, optional survey/EEOC step (`/api/v1/eeoc/`, `/api/v1/candidates/surveys/` in the bundle).
- Anti-bot (10/10 valid accounts: huggingface, blueground, persado, netdata, orfium, epignosis, novibet, welcome-pickups, skroutz, plum-fintech): `window.careers.features`
  has `"recaptcha":false`, `"wjb_acp_turnstile_captcha_enabled":true`, site key `<site key>` => Cloudflare Turnstile 100%. Bundle text: "We couldn't process your request.
  Please access the application from a different browser and try again." (turnstileError).
- Rate limiting observed first-hand: two 404s from this IP were enough for `429 Too many requests for resources that do not exist (404). You are temporarily throttled.`
- Workable tells employers it runs "Web Application Firewall (WAF)", "IP reputation checks and browser integrity validation", "Rate limiting, bot management, and CAPTCHA for suspicious traffic";
  it detects automated tools by "analyzing application metadata and identifying patterns commonly associated with automated application tools" and "The candidate is tagged as AI-assisted"
  (filter in Pipeline view) — https://help.workable.com/hc/en-us/articles/35293126257815
- Submit API: `POST /spi/v3/jobs/{shortcode}/candidates`, scope `w_candidates`, employer/partner token (https://workable.readme.io/reference/job-candidates-create). Company key only.

### SmartRecruiters (live)
- 11/11 companies (BoschGroup, Ubisoft2, Canva, Experian, NielsenIQ, Devoteam, SIXT, DeliveryHero, Wise, AveryDennison, McDonaldsCorporation): the public posting list
  (`api.smartrecruiters.com/v1/companies/{co}/postings`) answers, but both the job-ad page and the apply app (`jobs.smartrecruiters.com/oneclick-ui/company/{co}/publication/{uuid}`)
  answered `403` with `X-DataDome: protected` and a `datadome` cookie to our plain client => DataDome bot protection in front of 100% of apply pages. A real browser passes or gets a DataDome
  slider captcha; a datacentre headless browser is DataDome's core target.
- Unauthenticated `GET /v1/postings/{uuid}/configuration` (screening questions) => 404 here; docs: "X-SmartToken HTTP header must be present in each request".

### Workday (live)
- 14 tenants tried (salesforce, adobe, mastercard, intel, paypal, redhat, dell, hp, workday, zoom, crowdstrike, walmart, nvidia, capitalone): 13 answered the first read request with
  `429` + `Cf-Mitigated: challenge` ("Security Check — Enable JavaScript and cookies to continue"), paypal let the list through and challenged the `/apply` page.
  => Cloudflare managed challenge in front of 100% of sampled tenants for a non-browser client. No form content can be read without a real browser.
- No form definition before sign-in: Workday shows the application only after "Create Account / Sign In" per tenant (email + password, optional verification email — Workday admin guide:
  employers can require Candidate Home accounts and "Enable Candidate Verification Email"), then 4–7 pages (My Information, My Experience, Application Questions, Voluntary Disclosures, Self Identify, Review).

### Keka (live, thin sample: one tenant)
- Form: server-rendered ASP.NET page with jQuery (`/careers/applyjob/{id}`), single page; fields `firstName, middleName, lastName, email, mobilePhone.{countryCode,number}, gender, resume,
  additionalDocuments, workExperience.{years,months}, currentSalary.{amount,currency}, expectedSalary.{amount,currency}, standardFields.availability (notice), currentLocation, locationPreference,
  candidateConsent`, then an optional EEO survey form. Success is a redirect to `/careers/.../success/{jobId}`; it also has a duplicate-application check (`duplicateDetectionUrl`).
- Anti-bot: Keka's OWN typed image captcha (`<img id="imgCaptcha" src="Captcha">`, input `captcha`, checked by `/careers/iscaptchavalid`) — in 3/3 open forms (ids 129177, 84857, 90253; 10 other ids were closed)
  and in the shared `app.min.js`, so it is platform-wide. No reCAPTCHA/hCaptcha/Turnstile. => 100% of Keka applications need a person (or OCR, which we should not do) for the captcha.
- No public API docs for candidate submit found; Keka Hire API is customer-key only.

### LinkedIn Easy Apply (docs only; nothing fetched behind login)
- API: none for third parties. LinkedIn's Talent docs: Easy Apply APIs are deprecated/removed; "Apply Connect" lets a certified ATS partner receive applications into the ATS; private APIs need a partner programme
  (https://learn.microsoft.com/en-us/linkedin/talent/apply-connect). Nothing lets an outside product submit for a member.
- Form: modal inside linkedin.com, logged-in only, multi-step, questions not available as public structured data.
- Terms: User Agreement 8.2: do not "Use bots or other unauthorized automated methods to access the Services"; do not "Develop, support or use software, devices, scripts, robots or any other means or processes
  (such as crawlers, browser plugins and add-ons or any other technology) to scrape or copy the Services"; do not "use or attempt to use another's account (such as sharing log-in credentials or copying cookies)"
  (https://www.linkedin.com/legal/user-agreement). Help page: "we don't permit the use of any third party software, including "crawlers", bots, browser plug-ins, or browser extensions ... that scrape,
  modify the appearance of, or automate activity on LinkedIn's website"; members "risk having their accounts restricted or shut down" (https://www.linkedin.com/help/linkedin/answer/a1341387).
- Verdict: do not build. Extension or server, both breach the terms and the candidate's account is what gets banned.

### Other terms found
- Lever: no candidate-facing terms for `jobs.lever.co` found; Lever's own API README assumes customers add "captchas and session or IP based rate limits". Unknown = treat like the others.
- Ashby: only Customer Terms (Sept 29, 2025) found; s.5.1(f) bars attempts to "circumvent or disable any security or other technological features of the Service" — written for customers, not candidates
  (https://www.ashbyhq.com/terms). No candidate terms located.
- SmartRecruiters Candidate Terms of Use ("Last modified on 14th May 2019"): may not "Use automatic means to access content or data from other users", nor use the portal in a way that "could damage, disable,
  overburden or impair any SmartRecruiters server"; credentials: "shall not share them with anyone else"; "the information You provide is complete and accurate" (https://www.smartrecruiters.com/legal/terms-of-use/).
- Workday Online Terms of Service ("Last Updated: 08/13/2026"): may not "Use any data mining, robots or similar data gathering or extraction methods", nor "Develop or use any applications that interact with
  our Sites without our prior written consent", nor "Bypass or ignore instructions contained in our robots.txt file" (https://www.workday.com/en-us/legal/site-terms.html). "Sites" is defined around workday.com;
  whether a customer tenant on myworkdayjobs.com is covered is not stated — each employer's own careers terms apply there.
- Workable: no candidate ban found; it labels suspected tool-made applications "AI-assisted" for recruiters (above).
- Common thread: nobody licenses third-party automated submission; no ATS offers a candidate-side submit API. The practical risk is not a lawsuit but (a) blocked submits and (b) the candidate being
  labelled bot/fraud/"AI-assisted" in the recruiter's view.

### Summary table (sample of 2026-12-04; "n" = postings or accounts actually loaded)

| ATS | Submit API for us? | Form definition before a browser? | Anti-bot seen (share of sample) | Pages | Account needed |
|---|---|---|---|---|---|
| Greenhouse | No — employer's Job Board API key | Yes, public JSON `?questions=true` (13/13) | invisible reCAPTCHA Enterprise 13/13; Turnstile switch off 13/13; fraud scoring on IP/email after submit; emailed code reported, not observed | 1 | No |
| Lever | No — employer key, 2 POST/s | No API; apply page is static HTML, parse it (12/12) | hCaptcha 12/12 (same site key) + Cloudflare bot cookie | 1 | No |
| Ashby | No — key with `candidatesWrite` | Yes, undocumented read query the page uses (12/12); 5/12 add a survey | invisible reCAPTCHA (v3-style) 12/12 | 1 (+survey) | No |
| Workable | No — employer/partner token | Yes, public `GET /api/v1/jobs/{shortcode}/form` | Cloudflare Turnstile 10/10 accounts; WAF + throttling (we were throttled after two 404s); "AI-assisted" tag | 1 (+survey) | No |
| SmartRecruiters | No — partner/customer token | No (config endpoint needs token; pages behind DataDome) | DataDome 11/11 (403 to a plain client) | 2–4 | No (optional SmartProfile) |
| Workday | No | No (form only after sign-in) | Cloudflare managed challenge 14/14 tenants; per-tenant account + optional verification email | 4–7 | Yes, per employer |
| Keka | No (customer key) | No API; static HTML form, parse it | Keka's own typed image captcha 3/3 open forms (one tenant; code is platform-wide) | 1 (+EEO form) | No |
| LinkedIn Easy Apply | No (partner ATS only) | No | logged-in only; automation banned by terms; account restrictions | multi-step modal | Yes (member) |

What the forms ask (from the structured definitions): Greenhouse 13 postings — 11–21 questions (mean 15); work authorisation/sponsorship in 12/13; location/office in 9/13; free-text "why" questions in 5/13;
an attestation/acknowledgement in 5/13; AI-use wording in 3/13; EEOC `compliance` block in 10/13; salary 0/13; notice/start 2/13. Ashby 12 postings — 5–22 fields (mean 13); work authorisation in 6/12;
location in 10/12; free-text essays in 9/12; survey form in 5/12; salary 1/12; notice/start 2/12. Typical fixed fields everywhere: name, email, phone, résumé file, LinkedIn/GitHub URL, optional cover letter.
Keka (India) always asks current and expected salary, notice/availability, experience in years/months and consent.

## 2. Existing products

| Product | Where it runs | Who sends | What is reported |
|---|---|---|---|
| Simplify Copilot | Browser extension | The candidate ("Choose the employer's final Submit button and check for its confirmation") | Free; 100+ ATS incl. Workday, Greenhouse, Lever, SmartRecruiters. The reference design for "fill, person submits". https://help.simplify.jobs/articles/2415391 |
| Simplify Autopilot | Simplify's servers (paid, Simplify+) | The bot, no review step; the person picks each job | Vendor figures, 30 days to 2026-11-24: "1,669 people used Autopilot to send 31,207 applications"; "About 91% of runs ended with a submitted application"; median 3.2 min; "About 2% of runs stopped on purpose"; "If your profile is missing something the form needs, the run fails and you're told why"; works on Workday, Greenhouse, Ashby, Workable, Recruitee, Rippling; not LinkedIn/Indeed. https://simplify.jobs/blog/best-ai-auto-apply-tools-2026 |
| Jobright | Extension autofill ("You make the final submission"); a server "Agent" in beta/waitlist | Person (autofill) / bot (agent) | Trustpilot: "the auto-apply feature did not work reliably for me ... the application process often failed or didn't seem to complete properly"; autofill "can occasionally enter random information" |
| LazyApply | Extension driving LinkedIn/Indeed/ZipRecruiter in the user's browser | The bot, "No review step before the agent starts" | Trustpilot about 2/5 (c. 105–110 reviews, 56% one-star in one snapshot); "filled out various parts of the applications with completely wrong info"; one user 14,000 applications, hundreds of mismatch rejections; a blogger reports a 30-day LinkedIn ban after 500 applications in a week (anecdote); refunds hard |
| AIApply | Server agent | Three modes: "I'll review every application" / approve the rest / automatic | Applications needing "ID uploads, video or other verification steps" fail; reports of wrong language/location/seniority and an acknowledged exclusion-filter bug; BBB F; billing complaints |
| Massive | Servers ("nothing happens in your own browser") | Bot | Trustpilot about 1.7; "for $300, I got 107 applications and a single interview"; wrong jobs, failed submissions. "Human review" is only a competitor's claim |
| Sonara | Servers | Bot | Original company shut down 1 Feb 2024 — "unable to secure the funding it needed"; users lost queues and history; brand bought by BOLD and relaunched mid-2024. It died of money, not of an ATS ban |
| JobCopilot | Server agent on company career pages | Autopilot or "review mode" | 20–50 a day; complaints: billing, ghost/scam listings ("nearly submitted a W-4 and ID to a fake company"), under 2% callback in one test |
| LoopCV | Server; mass apply + emails | Bot | Little independent data found; not researched further |
| Jobscan Auto Apply | Extension | "The Submit button is always yours" | Closest to the owner's decision |
| Skyvern, browser-use, Browserless skills | LLM browser agents (server) | Bot | Vendor claims only ("2FA & CAPTCHA Handling"); no independent success rates found. Browserless publishes a skill titled "Prepare an Ashby job application without submitting" |

Caveat: most review write-ups are by competitors (scale.jobs, LoopCV, Scoutify, Jobscan) — I used them only where they quote users or the vendor. No Hacker News/Reddit thread surfaced in search; press
(Fast Company, NBC, CBS, ERE) reports recruiters getting about three times the applications, bots detectable "based on what's in their ATS", and "some employers require e-confirmation codes".

Lessons: (1) the best-run server bot, by its own numbers, does not finish about 9% of runs — "every time" is not achievable as "always submitted"; (2) the complaints that kill trust are wrong answers
and applications to the wrong jobs, both prevented by a review step; (3) the products with the fewest complaints leave Submit with the person; (4) LinkedIn automation is what gets accounts banned.

## 3. Technical options

### A. Extension fills in the candidate's own browser
- Reliability: highest pass rate through anti-bot, because it IS the candidate's browser: home IP, real fingerprint, real cookies. Invisible reCAPTCHA/Turnstile score it as a person; an hCaptcha/DataDome
  puzzle, Keka's image captcha, an emailed code or a Workday sign-in appear in front of the person who can do them at once. No fraud flag for a datacentre IP.
- Works for iframes (Greenhouse embeds on company sites: inject into `job-boards.greenhouse.io/embed/job_app` frames) and for sites that need the candidate's login.
- Cost: no per-application infrastructure. Costs are build and upkeep: one adapter per ATS, Chrome Web Store review (Manifest V3, narrow host permissions), Firefox/Edge later. No phone support
  (mobile Chrome has no extensions) — desktop only.
- Risks: the candidate must be at the computer; résumé upload must be done by the extension setting the file input from a file we send (works on standard `<input type=file>`; custom uploaders need
  per-ATS care); DOM changes break selectors (mitigated by read-back, below).
- Terms: an assistive autofill run by the applicant, like a password manager — the least exposed position, and what Simplify Copilot has done for years on these ATS.

### B. Browser on our server (Playwright), screenshots, approval, captcha handoff
- How a person solves a captcha in a remote browser: a live, interactive view of the session embedded in our review page. Browserbase: `bb.sessions.debug(session.id).debuggerFullscreenUrl` in an
  iframe; the person can "watch, click, type, and scroll in real-time"; "Human in the loop - instantly take control or provide input"; "Mobile keyboards aren't officially supported"
  (https://docs.browserbase.com/features/session-live-view). Cloudflare Browser Run added a human-in-the-loop Live View hand-off (changelog 2026-07-28). Self-hosted equivalent: Playwright + CDP screencast or noVNC.
- Cost (third-party summaries of Browserbase's pricing; confirm on browserbase.com/pricing): Developer $20/month incl. 100 browser-hours then $0.12/hour; Startup $99/month incl. 500 hours then $0.10/hour.
  A 3–5 minute application is about $0.005–0.01 of browser time; waiting for a person with the session open costs more (10 minutes idle ≈ $0.02). Self-hosting: roughly 1 GB RAM per live Chromium.
  The real cost is not compute.
- Reliability problems, all observed or documented above: datacentre IP → DataDome 403 (SmartRecruiters 11/11), Cloudflare challenge (Workday 14/14), Workable throttling, lower invisible-captcha scores
  (Greenhouse, Ashby), more hCaptcha puzzles (Lever), and Greenhouse's fraud signal "the IP address being linked to a data center". Captcha tokens expire in about two minutes, so the person has to be
  reachable at the moment the bot reaches Submit — a timing problem an extension does not have. Workday needs the candidate's password inside our server browser.
- Getting round these (residential proxies, captcha-solving services, fingerprint spoofing) is evasion: it turns an assistive tool into circumvention of technical barriers, raises legal exposure, and makes the
  candidate look MORE like fraud when it fails. Do not.
- Good for: phone users, and as a preparer that never submits (open the form, check the live questions still match the definition, take a screenshot).

### C. Hybrid (recommended): server prepares, candidate approves, extension fills and sends
1. Server fetches the form definition (Greenhouse JSON, Ashby query, Workable form API, Lever/Keka static HTML) — no browser.
2. Server maps each field to a confirmed profile fact, a saved answer, or a drafted free-text answer; anything it cannot ground is marked "needs you".
3. Review page shows every question and answer exactly as it will be sent. The candidate edits, answers the "needs you" items, approves. New answers are saved for next time.
4. Extension opens the posting, fills from the approved answer set only, reads every field back, and compares with what was approved.
5. If all match: submit (or highlight Submit for the candidate, by setting). If a captcha puzzle, emailed code or sign-in appears: stop, say exactly what is needed, resume after.
6. Verify, record, report (below).
- SmartRecruiters and Workday, with no definition up front: the extension reads the live form page by page and sends the questions to the server for the same review loop.

### Deterministic per-ATS fillers vs an LLM browser agent
- Deterministic (field id → selector, from the structured definition) is right wherever one vendor serves the same form to every employer: Greenhouse, Ashby, Workable, Lever, Keka — single-page,
  stable field ids (`question_{id}`, `cards[{uuid}][field0]`, `CA_{id}`), about 5–22 fields. It is testable against saved fixtures, costs nothing per run, and fails loudly (a selector is missing) not quietly.
- LLM belongs before the browser: matching question wording to profile facts ("Will you now or in the future require sponsorship" → sponsorship fact), choosing the option in a select, drafting essays.
  Its output is shown to the candidate, so an error is caught at review, not sent.
- LLM browser/computer-use agents are right only for the long tail (custom career sites, Workday's page variety), and only in "fill, then the candidate checks and submits" mode. They are non-deterministic,
  slow (minutes), cost real money per run (my estimate: $0.10–$1 in model calls for a multi-page form) and can mis-click; never let one press Submit unverified.
- Either way the safety net is the same and is deterministic: read back every field from the DOM and compare with the approved answers before Submit; any difference blocks the send.

### Knowing a submission really succeeded
- Signal 1 (in page, immediately): the ATS's own confirmation — a confirmation view/URL after the POST (Keka: redirect to `/success/{jobId}`, seen in its code; Lever: `/thanks`; Greenhouse/Ashby/Workable:
  in-app "application submitted" view — exact markers to be fixed during the build from real candidate runs), plus the submit request's 2xx response and no validation errors on the page.
- Signal 2 (minutes later): the employer's confirmation email, matched in the candidate's mailbox if they connect it (the product already syncs mailboxes); not every employer sends one, so its absence
  is "unconfirmed by email", not failure.
- Rule: no signal 1 → the application is NOT marked sent; it goes to the candidate as "we could not confirm; check the page / your inbox", and the agent never re-submits on its own (duplicate
  applications are a fraud signal; Keka even checks duplicates).
- Evidence kept: the confirmation page HTML/screenshot, time, URL, the field values read back just before Submit, résumé file hash.

## 4. Legal and consent (not legal advice; have counsel confirm before launch)
- Authorisation: the candidate is the applicant; we are their tool. Get an explicit, recorded mandate: once for the feature (what we do, what we store, which sites) and once per application
  (the approval of the exact answer set). Keep who approved, when, and the answers approved.
- Answers that must be true and never invented: work authorisation, visa sponsorship, salary (current/expected), notice period, years of experience, location/relocation, age, criminal history,
  previous employment at the company, and every EEO/diversity item (gender, race, veteran, disability). The agent may only copy these from facts the candidate confirmed; no fact → ask. For EEO the only safe
  default is the one the candidate chose (for example "decline to self-identify"), never a guess.
- Declarations the agent cannot truthfully tick for the candidate: sampled forms contain "I ... certify that I, the undersigned applicant, have personally completed this application" (OpenAI, Ashby),
  a "Candidate AI Usage Attestation" (Airbnb, Greenhouse), arbitration acknowledgements, and Hugging Face's "Can you confirm that everything in this application is true". These must always be shown to
  and ticked by the candidate — and where a form says the applicant personally completed it, the honest product position is that the candidate reviewed and approved every answer; flag those postings.
- A false answer on an application can be grounds for withdrawal of an offer or dismissal; if our tool invented it, that is our liability and reputation. This is the reason for "never a wrong answer sent".
- GDPR (EU/UK candidates): we are the controller of the profile, answers and résumé; basis is the contract with the candidate (Art. 6(1)(b)). EEO answers (ethnicity, health/disability) and some
  others are special-category data (Art. 9): store only with explicit consent, or do not store them and ask each time. Minimise and set retention (Art. 5); deletion and export on request (Arts. 15, 17, 20);
  processors under contract (Art. 28) — the LLM provider sees the résumé, any browser vendor sees everything; transfers outside the EU need SCCs; a DPIA is advisable. Encrypt résumé files and answers
  at rest (the app already has `SECRETS_KEYS` sealing) and keep them tenant-scoped.
- India DPDP Act 2023: consent must be free, specific, informed, unconditional and unambiguous, with a notice of what is processed and why (ss. 5–6); withdrawal as easy as giving; reasonable security
  safeguards and breach notification (s. 8); erase when the purpose is served or consent is withdrawn (s. 8(7)). The DPDP Rules were notified in November 2025 with phased commencement — from memory;
  confirm dates with counsel.
- Terms risk to the candidate: a blocked application; a "potential fraud" or "AI-assisted" label in the recruiter's view; on LinkedIn, account restriction. Lowest with an extension on their own machine
  with their approval; highest with unattended server bots and LinkedIn.
- Terms risk to us: breach-of-terms claims and blocking where terms ban automated access (My Greenhouse accounts, LinkedIn, Workday sites, SmartRecruiters portal); extension store takedown if we automate
  sites that forbid it. Keep away from: logged-in candidate portals driven from our servers, captcha solvers, proxy rotation, storing ATS passwords.
- Record of what was sent: immutable snapshot per application — form definition as fetched, the approved answers, the values read back before Submit, résumé file version/hash, approval (who, when),
  confirmation evidence. The candidate can open it (they will need it at interview). Retain while the account lives; delete with the account; EEO values excluded unless consented.

## 5. Recommendation

### Architecture
Hybrid C: answers prepared on the server from the structured form definition; a review page where the candidate approves the exact answer set; a browser extension that fills, reads back, submits and
verifies in the candidate's own browser. Deterministic adapter per ATS; LLM only for mapping/drafting before review and for the long tail in fill-only mode. No server-side submitting in the first
release; a server browser only prepares/validates, and later may serve phone users with a live-view hand-off on the ATS where the sample shows it can work (Greenhouse, Ashby), with the fraud-flag caveat stated.

Why this meets the reliability definition:
- "Never a wrong answer sent": answers come only from confirmed facts or candidate-approved text; read-back equality is a hard gate before Submit.
- "Never a silent failure": each application is a small state machine — prepared → needs you / approved → filling → submitted and confirmed, or handed over with a named reason and the list of what is left
  (captcha, emailed code, sign-in, unanswered question, field we could not set, confirmation not seen). There is no "unknown" end state: unknown becomes a handover.
- "Bot checks go to the person": in the extension they simply appear in front of the person.

### Per ATS (percentages are my estimates from the sample and from Simplify's 91% server-side figure; they are what phase 1 must measure, not promises)

| ATS | Filled completely by the agent (after one-time answers) | Always goes to the candidate | Expected end state "submitted and confirmed" without the candidate touching the form (extension) |
|---|---|---|---|
| Greenhouse | ~95% of fields; every field is in the JSON | approval; declarations/AI attestations (5/13 forms); EEO choices first time; emailed code when asked | est. 85–95% |
| Ashby | ~95%; essays are drafted (9/12 forms have them) and need a real read | approval; essays; "personally completed" certifications; employer puzzles (Ramp's base64 task) | est. 80–90% |
| Workable | ~95% | approval; truth confirmation box; Turnstile if it turns interactive | est. 85–95% |
| Lever | ~95% | approval; hCaptcha puzzle when shown (unknown share for a real browser — measure) | est. 70–90% |
| Keka | ~95% (salary, notice, experience from profile) | approval; the image captcha on EVERY application | 0% untouched; ~95% with one typed captcha |
| SmartRecruiters | est. 80–90%, read live page by page | approval; DataDome challenge when shown; consent boxes | est. 60–80% (phase 3) |
| Workday | est. 60–80%; per-employer variation | account creation/sign-in and email verification per employer; approval; voluntary disclosures | assisted fill only; the candidate submits (phase 3–4) |
| LinkedIn Easy Apply | not offered | — | not offered (terms; account bans) |

### Phases
0. Prepare-only (no extension): for Greenhouse, Ashby, Workable (structured) and Lever (parsed HTML), build the review page with every question answered or marked "needs you"; the candidate applies
   by hand with copy buttons. Measure: share of questions answered from the profile with no edit; edits per application; "needs you" per application; definition-vs-live-form mismatches. Zero terms exposure.
1. Extension fill on Greenhouse and Ashby (the feeds the product already reads); the candidate presses the ATS's Submit. Measure: fields set correctly (read-back mismatch rate, target 0 sent wrong);
   handover reasons; confirmation detected; time per application.
2. Send after approval (extension submits when read-back is clean), add Workable and Lever; confirmation-email matching through the connected mailbox. Measure per ATS: submitted-and-confirmed rate,
   handover rate by reason, captcha puzzle rate, unknown-outcome rate (must be 0), duplicate rate (must be 0), recruiter-side signals where known (replies/interviews versus manual applications).
3. Keka (India; captcha typed by the candidate), SmartRecruiters (live-read), Workday assisted fill. Custom career sites through an LLM fill-only mode.
4. Optional: server browser with live view for phone users, only on ATS and only if phase 2 data show no penalty; never with proxies or solvers.
Gate for each phase: 200 real applications per ATS with zero wrong answers sent and zero unknown outcomes.

### Honest limits and what the premium promise can say
- Cannot promise: that every application is sent without the candidate; that it works on a phone; LinkedIn Easy Apply; that an employer will not see the application as tool-assisted
  (Workable tags, Greenhouse scores); that forms never change (adapters will break and must fail into a handover).
- Can promise, and should word it so: "We fill in every field for you and show you exactly what will be sent. Nothing goes until you approve it. Every application ends one of two ways: sent and confirmed,
  or handed back to you with exactly what is left to do. We never guess an answer about your right to work, pay, notice or identity."
- "Works every time" is true as "always ends in a known, correct state", not as "always submits by itself". Even the market leader's own figure is about 91% submitted, with no review step.
- Volume limits belong in the product: a sensible daily cap per candidate protects them from the mass-apply pattern that recruiters and ATS now screen for.

## Sources
- Greenhouse Job Board API: https://docs.greenhouse.io/job-board.html — Fraud Detection: https://support.greenhouse.io/hc/en-us/articles/42738009117467-Fraud-Detection — My Greenhouse User Agreement: https://my.greenhouse.io/users/agreement
- Lever Postings API: https://github.com/lever/postings-api
- Ashby: https://developers.ashbyhq.com/reference/applicationformsubmit , https://developers.ashbyhq.com/docs/creating-a-custom-careers-page , https://www.ashbyhq.com/terms
- Workable: https://workable.readme.io/reference/job-candidates-create , https://help.workable.com/hc/en-us/articles/35293126257815-Managing-AI-generated-and-automated-job-applications
- SmartRecruiters: https://developers.smartrecruiters.com/docs/application-api , https://developers.smartrecruiters.com/docs/post-an-application , https://www.smartrecruiters.com/legal/terms-of-use/
- Workday: https://www.workday.com/en-us/legal/site-terms.html , admin guide (candidate accounts, verification email) https://doc.workday.com/admin-guide/en-us/human-capital-management/recruiting/career-sites/gtv1538650489786.html
- LinkedIn: https://www.linkedin.com/legal/user-agreement , https://www.linkedin.com/help/linkedin/answer/a1341387 , https://learn.microsoft.com/en-us/linkedin/talent/apply-connect
- Simplify: https://simplify.jobs/blog/best-ai-auto-apply-tools-2026 , https://help.simplify.jobs/articles/2415391
- Reviews: https://www.trustpilot.com/review/jobright.ai , https://ca.trustpilot.com/review/lazyapply.com?page=3 , https://ca.trustpilot.com/review/usemassive.com , https://nz.trustpilot.com/review/aiapply.co , https://uk.trustpilot.com/review/jobcopilot.com , Sonara: https://blog.loopcv.pro/what-happened-to-sonara/ (competitor blog)
- Press: https://www.nbcnews.com/tech/innovation/ai-making-job-applications-easier-creating-another-problem-rcna179683 , https://fastcompany.com/91547078/how-ai-keeps-both-jobseekers-and-employers-from-filling-roles
- Remote browsers: https://docs.browserbase.com/features/session-live-view , https://developers.cloudflare.com/changelog/post/2026-07-28-human-in-the-loop/ , pricing summaries https://www.withorb.com/pricing-atlas/browserbase
- Live sample: raw results `s1.json` (Greenhouse embeds, Lever, Ashby), `s2.json` (SmartRecruiters, Workday, Keka), `s3_workable.json`, `s3_keka.json`, earlier agent's `sample.json`; saved pages in `pages/` and `pages2/`; fetch scripts in `tools/`.

## What was not verified
- Anything that only appears on Submit (Greenhouse emailed code, captcha puzzles, confirmation pages) — nothing was submitted. Confirmation markers for Greenhouse/Ashby/Workable/Lever are from general knowledge.
- How often a real browser gets a visible hCaptcha/DataDome/Turnstile challenge — the sample used a plain HTTP client, which shows what is deployed, not how often a person is challenged.
- Keka across tenants (one tenant, three open forms). Workday forms (blocked before any content). LinkedIn (docs only).
- Browserbase prices (third-party summaries). DPDP Rules commencement dates (from memory). LoopCV and Massive mechanics (thin, competitor-sourced).
- Per-ATS percentages in section 5 are estimates.
