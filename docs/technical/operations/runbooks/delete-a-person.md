---
type: how-to
status: draft
owner: "@rahul-trip"
last_verified: 2026-12-05
applies_to: Phase 6
---

# Delete a person and everything they own

| | |
|---|---|
| **Severity** | — (a request, not an incident; an erasure request has a one-month deadline) |
| **Impact** | A customer or job seeker asks for their account and data to be deleted, or the owner removes a test or abandoned account. |
| **Related** | [erasure request](erasure-request.md) (a lead asks to be forgotten, which is different), [identity and access](../../lld/identity-and-access.md), [plans, credits and admin](../../lld/plans-credits-and-admin.md) |

The tool is `scripts/delete_user.py`. It uses the same services as the web app: `AdminService.schedule_deletion(now_=True)` deletes each workspace the person is the **only member** of, with all its data (the same purge the worker runs after the grace period), and then `IdentityService.delete_account` deletes the account. Their mailboxes are disconnected; their sessions, MCP tokens, connected chat apps, pending join requests and the open invitations to their address go with the account; the audit log keeps only ids.

- From a workspace they **share** with others only their membership goes; the workspace and its data stay.
- If they are the **only admin** of a shared workspace, the tool refuses. Make someone else its admin first, or pass `--include-shared` to delete that whole workspace too (its other members keep their accounts and can ask for a new workspace).
- **Platform staff** (admin or superadmin) are refused; remove staff by hand.
- `--by` is your own staff account's email; its id is the actor in the audit log.

## 1. Confirm (dry run, changes nothing)

Use the person's real address in place of the placeholder, and type it in the terminal only, never in a ticket or chat.

```bash
ssh -i ~/.ssh/gcp_key2 -o IdentitiesOnly=yes jijianoagency@136.71.142.213 \
  'docker exec -it outbound-api-1 doppler run --fallback /doppler/api.json -- \
   python -m scripts.delete_user someone@example.com --by staff@example.com'
```

It prints the plan: each workspace with its slug, kind, status, the person's role, member and company counts and what will happen to it, then what the account holds (sessions, personal MCP tokens, chat apps, open invitations, pending join requests). "Not found" means there is no such account (already deleted, or a typo): nothing to do.

## 2. Fix (delete)

Run the same command with `--yes` (and `--include-shared` if the plan asked for it). It asks you to type the address again; anything else aborts with nothing changed.

```bash
ssh -i ~/.ssh/gcp_key2 -o IdentitiesOnly=yes jijianoagency@136.71.142.213 \
  'docker exec -it outbound-api-1 doppler run --fallback /doppler/api.json -- \
   python -m scripts.delete_user someone@example.com --by staff@example.com --yes'
```

Exit codes: `0` done, dry run or not found; `1` aborted (wrong confirmation) or the account could not be deleted; `2` refused (staff target, `--by` not staff, or the only admin of a shared workspace).

## 3. Verify

Run the dry run again: it says "Not found". In the admin console, each deleted workspace shows as *deleted*, and **Audit** shows `customer_deleted` and `user_deleted` by your account.

## 4. Follow up

Leads the person's workspaces had are gone with them. If the person also appears as a **lead** in someone else's workspace, or in the verified lead directory, that is a separate request: see [erasure request](erasure-request.md).
