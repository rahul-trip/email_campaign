# Customer playbook: the first five days

For platform staff (in the alpha, the founder) helping a new customer get going. The messages are
sent **by hand**, on WhatsApp or wherever the customer asked, and **only to customers who agreed
to be messaged there**. The app never sends them and has no WhatsApp connection.

## Where the numbers come from

Admin console → **Customers** → the customer → **Overview** tab → **Getting started**. The card
shows, as counts only: setup steps done (x of y), the first run (when, and how it went),
companies found, leads, emails waiting in Emails ready, emails approved, when they were last
active and the AI credits they have left. **Suggested next message** picks the message for the
day (you can pick another); **Copy message** fills in the counts and the link to their workspace
and copies it. Read it before you send it, and add their first name yourself if you like: the
console never puts a person's name in a message.

The card fills these placeholders:

| Placeholder | What it is |
|---|---|
| `{app_link}` | Their workspace: `https://<the app>/w/<workspace slug>` |
| `{companies}` | Companies discovery found for them, kept or not |
| `{leads}` | Their leads |
| `{in_review}` | Emails written and waiting for them in **Emails ready** |
| `{approved}` | Emails they have approved |

Which message the card suggests: **Day 0** on the day the workspace was made, **Day 1** on days
1 and 2, **Day 3** on days 3 and 4, and **Day 5** from the fifth day on.

## Messages

Keep them short and plain. Say only what the numbers say; do not promise results.

**Day 0: welcome and first companies found**

> Hi, welcome to Outbound! Your workspace is ready: {app_link}. So far we have found {companies} companies that may fit and made {leads} leads. I will check in tomorrow with how it is going.

**Day 1: progress and the best leads**

> Hi, a quick update from Outbound: {leads} leads so far, and {in_review} emails are waiting for you in Emails ready. Today shows the best ones first: {app_link}

**Day 3: one tip** (the card's text is the first recipe below; send another recipe instead when it
fits them better)

> Hi, one tip for Outbound: approve your first five emails in Emails ready ({app_link}/review). Each one you approve is saved as a draft in your mailbox, and you send it yourself. {approved} approved so far.

**Day 5: no reply yet, offer a call**

> Hi, how is Outbound going for you? {approved} emails approved and {in_review} waiting so far. Would a 15-minute call help? Tell me a time that suits you and I will walk you through it.

If they replied earlier, answer them instead of sending the next message.

## Messages for a job seeker

The same four days. The card picks these by itself for a customer of kind *Job seeker*, and also
shows their **Next step** in the setup and how many of their **Pages** are **live**. They see
**Notes ready**, **Companies** and **Job search** where a seller sees Emails ready, Leads and
Campaigns.

**Day 0: welcome and where to start**

> Hi, welcome to Outbound! Your workspace is ready: {app_link}. Start with two of these: résumé, website, LinkedIn, GitHub. Then check your profile and say what you want under Job search. I will check in tomorrow with how it is going.

**Day 1: progress**

> Hi, a quick update from Outbound. Companies so far: {leads}; notes waiting for you in Notes ready: {in_review}. Today shows what to do next: {app_link}

**Day 3: one tip**

> Hi, one tip for Outbound: read your first notes in Notes ready ({app_link}/review), each with its page beside it. Approving a note saves it as a draft in your mailbox and makes its page public; you send the note yourself. {approved} approved so far.

**Day 5: no reply yet, offer a call**

> Hi, how is your job search going with Outbound? Notes approved so far: {approved}; waiting for you: {in_review}. Would a 15-minute call help? Tell me a time that suits you and I will walk you through it.

## Recipes for the Day 3 tip

For sellers. Pick one. Each names the screen as the app names it.

1. **Approve your first five emails.** Open **Emails ready** (`{app_link}/review`), read each
   email, edit it if you like and approve it. An approved email is saved as a draft in your
   connected mailbox; you send it from there.
2. **LinkedIn ready.** For some leads the app writes a LinkedIn message as well as, or instead
   of, an email. Open **LinkedIn ready** (`{app_link}/linkedin`), copy a message, send it on
   LinkedIn yourself and press **Mark sent on LinkedIn**.
3. **"What needs me today?" from a chat app.** Workspace admins can connect Claude or ChatGPT to
   Outbound (account menu → **Connect a chat app**, or the guide at `/help/chat-apps`) and ask
   "what needs me today?". Only workspace admins can connect; approving and sending stay in the
   web app.
4. **Tune who we look for.** Open **Campaigns** (`{app_link}/campaigns`) and edit **Who we look
   for**: the must-haves, signs they may buy now and rule-outs that decide which companies become leads.
   Better words there mean better leads on the next discovery.
