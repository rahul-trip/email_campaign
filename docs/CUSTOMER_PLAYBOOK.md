# Customer playbook: the first five days

For platform staff (in the alpha, the founder) helping a new customer get going. The messages are
sent **by hand**, on WhatsApp or wherever the customer asked, and **only to customers who agreed
to be messaged there**. The app never sends them and has no WhatsApp connection.

## Where the numbers come from

Admin console → **Customers** → the customer → **Overview** tab → **Getting started**. The card
shows, as counts only: setup steps done (x of y), the first run (when, and how it went),
companies found, leads, emails waiting in Emails ready, emails approved, when they were last
active and the AI credits they have left. **Suggested next message** picks the message for the
day (you can pick another); **Copy message** fills in the names and counts and copies it. Read it
before you send it. The wording lives in `web3/src/admin/whatsapp.ts`; this page mirrors it.

Which message the card suggests: **Day 0** on the day the workspace was made, **Day 1** on days
1 and 2, **Day 3** on days 3 and 4, and **Day 5** from the fifth day on. If they replied earlier,
answer them instead of sending the next message.

## How every message is written

The rules come from the [message standard](technical/guides/message-standard.md) (WhatsApp section):

- Three short paragraphs separated by a blank line: the greeting, what happened, one question.
- The greeting names both people: "Hi {first}, it's {staff} from Outbound." (the customer's admin's
  first name and yours; "Hi, it's {staff} from Outbound." when their name is unknown, "Hi {first},
  it's the Outbound team." when your account has no name).
- 60 words at most, one question, *bold* at most once (a screen's name), no emoji, links, files,
  semicolons or exclamation marks. Counts are digits; a count of zero is never said: the sentence
  says what has happened instead.
- Weekdays 09:00 to 18:00 in the customer's time zone, and only to customers who agreed. Move to
  email or a call for anything that needs a record, a complaint, or more than 100 words.

## Messages for a seller

Braces are filled in by the card. Each day has variants; the card picks the first that fits.

**Day 0: welcome**
> Your workspace is ready. It has found {companies} companies that may fit, and you have {leads} leads so far.
>
> Does your campaign describe the kind of companies you want to reach?

(No companies yet: "Your workspace is ready. The first search for companies hasn't run yet." or "…ran but hasn't found companies that fit yet.")

**Day 1: progress**
> A quick update: you have {leads} leads, and {in_review} emails are waiting for you in *Emails ready*.
>
> Do the first ones read like something you'd send?

(No emails yet: "…new emails will show up in *Emails ready* as they're written." and "Are these the kind of companies you hoped for?"; nothing yet: "Would it help if I looked over your campaign with you?")

**Day 3: one tip**
> One tip: approve your first five emails in *Emails ready*. Each one you approve is saved as a draft in your mailbox, and you send it yourself.
>
> Would it help if I went through the first one with you?

(Some approved: "You've approved {approved} emails so far. Each one is saved as a draft in your mailbox, and you send it yourself." and "Have the drafts shown up in your mailbox?")

**Day 5: offer a call**
> A quick check-in on how Outbound is going. You've approved {approved} emails, and {in_review} more are waiting in *Emails ready*.
>
> Would a 15-minute call help? I can do any time that suits you.

## Messages for a job seeker

The same four days. The card picks these by itself for a customer of kind *Job seeker*, and also
shows their **Next step** in the setup and how many of their **Pages** are **live**. They see
**Notes ready**, **Companies** and **Job search** where a seller sees Emails ready, Leads and
Campaigns.

**Day 0: where to start**
> Your workspace is ready. The best start is to add two of these: your résumé, website, LinkedIn or GitHub. Then check your profile and set what you want under *Job search*.
>
> Which two would be easiest for you to add?

(Setup done: "Your workspace is ready and your setup is done, with {leads} companies picked so far." and "Does your job search describe the roles you want?")

**Day 1: progress**
> A quick update: you have {leads} companies, and {in_review} notes are waiting for you in *Notes ready*.
>
> Do the first ones sound like you?

**Day 3: one tip**
> One tip: read your first notes in *Notes ready*, each with its page beside it. Approving a note saves it as a draft in your mailbox and makes its page public. You send the note yourself.
>
> Would it help if I went through the first one with you?

(Some approved: "You've approved {approved} notes so far, and {pages_live} pages are live. Each note is saved as a draft in your mailbox, and you send it yourself." and "Have the drafts shown up in your mailbox?")

**Day 5: offer a call**
> A quick check-in on how your job search is going. You've approved {approved} notes, and {in_review} more are waiting in *Notes ready*.
>
> Would a 15-minute call help? I can do any time that suits you.

Every message starts with the greeting line above it.

## Recipes for the Day 3 tip

For sellers. Pick one. Each names the screen as the app names it.

1. **Approve your first five emails.** Open **Emails ready** (in the app), read each
   email, edit it if you like and approve it. An approved email is saved as a draft in your
   connected mailbox; you send it from there.
2. **LinkedIn ready.** For some leads the app writes a LinkedIn message as well as, or instead
   of, an email. Open **LinkedIn ready** (in the app), copy a message, send it on
   LinkedIn yourself and press **Mark sent on LinkedIn**.
3. **"What needs me today?" from a chat app.** Workspace admins can connect Claude or ChatGPT to
   Outbound (account menu → **Connect a chat app**, or the guide at `/help/chat-apps`) and ask
   "what needs me today?". Only workspace admins can connect; approving and sending stay in the
   web app.
4. **Tune who we look for.** Open **Campaigns** (in the app) and edit **Who we look
   for**: the must-haves, signs they may buy now and rule-outs that decide which companies become leads.
   Better words there mean better leads on the next discovery.
