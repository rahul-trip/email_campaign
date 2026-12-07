# 0050 · Sign-in by an emailed link, never for platform staff

- **Status:** accepted, 2026-12-07 (adds a way to sign in to [0026](0026-revocable-sessions-and-fixed-permission-model.md))
- **Context:** the new web app offers signing in from an email. Whoever reads the mailbox can already reset the password; a link must not widen that.
- **Decision:**
  1. A link is an `auth_tokens` row of purpose `sign_in` (migration 0054): 256 random bits, only the hash kept, 15 minutes, single use (claimed in one conditional update), earlier open links retired, retired too by a password change or reset.
  2. Only an existing, active account **without a platform role**; checked when asked for and again when used. Staff reach every workspace, so they keep to the password.
  3. Only `POST /api/auth/sign-in-link/use` uses a token, so a mail scanner that opens the link cannot.
  4. Asking answers the same 202 for everyone, before the lookup, and is limited per address and per client (3 and 10 in 15 minutes, in memory); password reset has the same limit. Over the limit nothing is sent.
  5. Each use is audited (`signed_in_by_link`). The session is the ordinary one; nothing else about the account changes and no session is revoked.
- **Consequences:**
  - **Good:** no password needed; no new secret kept.
  - **Bad:** the mailbox alone signs a person in, without ending their other sessions, so it is quieter than a password reset. The limit is per process and reset by a restart, and trusts the proxy's client address ([R-13](../tech-debt-and-risks.md#r-13--p2--security-session-and-login-hardening)). Someone who knows an address can use up its three links for 15 minutes.
- **Alternatives rejected:** a GET that signs in (scanners consume it); links for staff; answering 429 (a person learns nothing more useful than "check your mail", and every difference is one more to reason about).
- **Evidence:** `outbound/services/identity.py::IdentityService.sign_in_with_link`, `::LinkRequestLimit`, `outbound/api/routers/auth.py`; tests `tests/api/test_sign_in_link.py`.
