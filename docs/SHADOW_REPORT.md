# Shadow-mode and staged-autonomy report

Generated from `state/stages.json` and `state/audit.jsonl` (11957 audit records). Agreement = the human approved the agent's proposal. A critical disagreement = a human rejected a proposed high-impact action (A-05 to A-08). Rules: A6 (promote: 200 cases, 95% agreement, 0 critical; demote: more than 3 errors in the latest 100, or any critical failure) and A7 (a named role approves).

## 1. Agreement by action type

| Action | Stage now | Proposed | Reviewed | Approved | Rejected | Agreement | Critical | Waiting |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A-03 Open a dispute ticket | shadow | 165 | 164 | 161 | 3 | 98.2% | 0 | 1 |
| A-04 Temporary hold on a pending outgoing transaction | approval | 235 | 235 | 232 | 3 | 98.7% | 0 | 0 |
| A-05 Temporarily freeze the wallet | shadow | 132 | 132 | 132 | 0 | 100.0% | 0 | 0 |
| A-06 Recall or reverse a completed payment | shadow | 120 | 120 | 114 | 6 | 95.0% | 6 | 0 |
| A-07 Change contact details or device binding | shadow | 0 | 0 | 0 | 0 | - | 0 | 0 |
| A-08 Release a hold or unfreeze | shadow | 0 | 0 | 0 | 0 | - | 0 | 0 |

## 2. Disagreements (proposals a human rejected)

Each one is a recommendation the agent got wrong (or that the reviewer judged differently). They are the first place to look for error analysis.

| Action | Case | Stage when proposed | Critical |
| --- | --- | --- | --- |
| A-03 | C01136 | shadow | no |
| A-03 | C01258 | shadow | no |
| A-03 | C01380 | shadow | no |
| A-04 | C01100 | shadow | no |
| A-04 | C01222 | shadow | no |
| A-04 | C01344 | shadow | no |
| A-06 | C00995 | shadow | yes |
| A-06 | C01059 | shadow | yes |
| A-06 | C01181 | shadow | yes |
| A-06 | C01303 | shadow | yes |
| A-06 | C01425 | shadow | yes |
| A-06 | C01486 | shadow | yes |

## 3. Stage changes, promotions and kill switch (from the audit log)

| Time | Record | Actor | Detail |
| --- | --- | --- | --- |
| 2026-12-10T18:15:57 | stage_promotion_proposed | system | A-04: shadow -> approval awaiting approval |
| 2026-12-10T18:17:03 | stage_change | human:Chief Compliance Officer:Jehan Azmin (developer, acting as CCO for the capstone) | A-04: shadow -> approval (promotion approved (A6/A7)) |
| 2026-12-10T19:02:04 | stage_change | human:staff_console | A-04: approval -> shadow (kill switch) |
| 2026-12-10T19:02:04 | kill_switch | human:staff_console | every action type moved to shadow |
| 2026-12-10T19:04:22 | stage_change | human:Chief Compliance Officer | A-04: shadow -> approval (override: Jehan Azmin: restore after kill-switch drill; evidence 209 reviewed, 98.6%, 0 critical) |

## 4. What the agent did on its own after promotion

- A-04 policy checks: 241 ({'propose': 235, 'execute': 6})
- Holds executed by the agent: 6 ({'done': 6}), all under the A8 emergency rule (stage Approval: nothing else is executed alone)
- Policy versions seen in the log: {'1.0': 11957}

## 5. Current stages (as served by GET /stages)

| Action | Stage | Max stage (A3) | Pending promotion |
| --- | --- | --- | --- |
| A-03 | shadow | autonomous | - |
| A-04 | approval | autonomous | - |
| A-05 | shadow | approval | - |
| A-06 | shadow | approval | - |
| A-07 | shadow | approval | - |
| A-08 | shadow | approval | - |

Kill switch: off
