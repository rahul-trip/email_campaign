# 0046 · An open must-have does not cap the fit score, and hot starts above 75

- **Status:** accepted, 2026-12-03 (supersedes the hot rule, decisions 1 and 2, of [0043](0043-hot-needs-every-must-have.md))
- **Context:** since 0043 a must-have that was not met or not known stopped the score at 80, the hot line. Research often cannot establish one of several must-haves, so on 2026-12-03 87 of the 94 live leads scoring 76 to 80 had one open, the operator's own workspace had 1 hot lead, and very different leads all sat at the same 80. The operator expects that few companies match everything and wants to judge an open must-have themselves.
- **Decision:**
  1. **No cap.** A must-have costs its weighted share of the 80 points when not met, half of it when not known, and nothing more. The reason still names what is missing and what is not known, and the lead page lists every answer.
  2. **Hot is above 75** (`HOT_ABOVE`).
  3. **Scores stopped at 80 are worked out again** from their stored answers (migration 0043, data only; scores only go up).
- **Consequences:**
  - **Good:** hot leads are ranked by how well they match; a near miss is not hidden.
  - **Bad:** a lead can be hot while a must-have is clearly not met (5 of 6 met plus two signs is 87), which is what 0043 set out to stop. More leads count as hot, so more emails always wait in Review and fewer can be approved automatically.
  - **Not changed:** discovery's `core` choice (0043, decision 3), the gate's minimum, a met rule-out giving 0.
- **Alternatives rejected:** keeping the cap and only moving the hot line (the leads stay tied at 80); lowering the weight of must-haves (it would let poor matches pass the gate).
- **Evidence:** `outbound/domain/qualification.py::qualify`, `outbound/db/migrations/versions/0043_unmet_must_haves_do_not_cap.py`; `tests/domain/test_open_must_haves.py`, `tests/db/test_migration_0043.py`.
