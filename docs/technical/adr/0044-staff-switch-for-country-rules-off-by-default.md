# 0044 · Platform staff switch the country rules, and they are off by default

- **Status:** accepted, 2026-12-02 (amends [0020](0020-policy-skip-is-a-tail-from-a-stage.md) and [0021](0021-skips-acknowledged-at-approval.md): rules the platform has off are not a skip to acknowledge)
- **Context:** country rules (consent, incorporated companies only, no cold email) held or ended leads by default in every workspace. Only each workspace's admins could switch them off, which then showed a red banner everywhere and asked for an acknowledgement at every approval. The operator does not want these rules in use for now, for any customer, and wants staff to decide. An earlier design (PR #121, closed) let staff only tighten the rules, the opposite of what was needed.
- **Decision:**
  1. **One platform setting**, `country_rules_enabled` in `platform_settings`, **off by default**. It applies to every workspace without a choice of its own.
  2. **One choice per workspace**, `workspaces.country_rules` (`on`, `off`, or null to follow the platform; migration 0041), set by staff with an audit row.
  3. Where the staff have the rules on, the workspace's own switch (`settings.country_policy_enabled`) and the skip for one lead work as before. Where the staff have them off, the workspace cannot switch them on.
  4. **Off by the platform is not a skip:** no banner, no acknowledgement at approval, no "Country rules reviewed" in the setup check. The decision is still ALLOW with `skipped` and its reason recorded.
  5. The rules stay in the code and each workspace keeps its rows, so switching back on is one tick.
- **Consequences:**
  - **Good:** no lead waits or ends because of its country; one place decides it, `stages/policy.py::country_rules`.
  - **Bad:** nothing in the engine stops a cold email to a country whose law needs consent (Germany, Austria, India). The sender carries that responsibility (risk R-61). With *Approve cold emails by themselves* on, such emails can also be approved without a person, since there is no skip left to acknowledge.
  - **Not changed:** suppression, opt-outs, bounces, safe-to-send and the footer (each country's own, else the default one). Leads already held stay held until someone presses *Release leads the rules no longer hold*, so a deploy never starts work or spends credits by itself.
- **Alternatives rejected:** deleting the rules (they will be needed again); switching every workspace's own setting off in a migration (loses each workspace's choice, keeps the banner and the acknowledgement, and new workspaces would start on); keeping each workspace's choice in `platform_settings` (that row is readable by every workspace).
- **Evidence:** `outbound/domain/policies.py::country_rules_state`, `outbound/stages/policy.py::country_rules`, `outbound/services/admin.py::AdminService.set_country_rules`, `outbound/db/migrations/versions/0041_country_rules_switch.py`; `tests/db/test_country_rules_switch.py`, `tests/api/test_country_rules_switch.py`, `web3/e2e/country-rules-switch.spec.ts`.
