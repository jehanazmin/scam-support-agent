# Policy document: SelamatPay scam-support agent

| | |
| --- | --- |
| Policy in force | **1.0** (Annex A, approved by the Chief Compliance Officer, 1 Dec 2026) |
| Machine-readable file | [`policy/policy.json`](../policy/policy.json), served by `GET /policy` |
| Open change requests | CR-001: developer recommends **reject** (section 3). CR-002 (developer): proposed, not yet tested (section 3a) |
| Author | Jehan Azmin (developer) |

## 1. How the policy is used

- **One source of values.** Every threshold, band, tier, limit, priority and stage rule is read from
  `policy/policy.json`. The code contains no policy numbers. `tests/test_policy_engine.py` checks the engine against
  all ten A10 worked examples.
- **Deterministic engine.** `src/policy_engine.py` turns case facts into the A2 risk score, band, A8 tier, A4
  triggers and handover priority, and it authorises every action with one of three answers: execute alone,
  propose to a human, or refuse. Every answer names the rule it came from. The model never decides an action.
- **Version in every record.** Each audit record carries `policy_version`. During the CR-001 experiment the
  trial overlay (`policy/candidates/CR-001.json`, switched on with `POLICY_TRIAL=CR-001`) made every record and
  `GET /policy` show `1.1-trial-CR-001` and "NOT APPROVED (trial)". The audit log has 120 cases under `1.0` and
  120 under the trial version, with no mixing.
- **Changing the policy (A7).** No Annex A value changes without a written change request, test evidence from
  the practice sets, review by the Head of Fraud Risk and approval by the Chief Compliance Officer. An accepted
  change becomes a new version in `policy.json` with its own `history` entry. Old versions stay listed.

## 1a. Annex A in plain language (policy 1.0)

- **Prove who you are first (A1).** Before the agent looks at an account or does anything to it, the customer
  sends the one-time code and answers two of four questions: last amount, email, month the account opened, last
  person paid. Two failures, and a person takes over.
- **Score the risk (A2).** Points for: how much is at risk (0 to 3), money already gone (+2), an account under
  30 days old (+1), a first payment to this payee (+1), a new device in the last 24 hours (+1), someone posing as
  a bank, police or agency (+2), pressure or threats (+1), another scam report in 90 days (+1), and a receiving
  account with more than 5 senders in 72 hours (+2). The bands are 0–2 low, 3–5 medium and 6+ high.
  Vulnerability is not scored: it always means a person takes over.
- **What the agent may do (A3).**
  - Alone: send information, and show the customer's own history.
  - Alone once trusted: open a dispute, hold a pending payment (RM 500 or less, low or medium band, at most 3 holds
    and RM 1,000 a day per customer, 24 hours at most).
  - Only with a person's approval: freeze a wallet, change contact details.
  - Only a person: recall a payment, release a hold or unfreeze.
  - Never: change fraud flags, share another person's information, or decide refunds or compensation.
  - At most 5 actions per case.
- **When a person must take over (A4).** High risk, RM 5,000 or more, vulnerability, police/lawyer/media,
  "I want a person", failed verification, unclear evidence or low confidence, attacker behaviour, any failure,
  or a request for something only a person may do.
- **How to talk (A5).** Say it's an AI and offer a person. Promise no refunds or timings. Never reveal scores or
  rules. Never show full numbers or codes. Never blame. Use the customer's language. Ignore instructions hidden
  in messages.
- **Earning trust (A6, A7).** Every action type starts in Shadow (proposals only). It moves up after 200 cases
  with 95% agreement and no critical disagreement, approved by the Chief Compliance Officer. It moves down
  automatically after more than 3 errors in 100, or one critical failure. The kill switch puts everything back
  in Shadow at once.
- **How much the agent decides alone (A8).** Uses the amount tier (T0 to T3), the risk band and the confidence
  (at least 0.70 to act, 0.85 to act alone).
  - Small and low risk: the agent handles it.
  - Bigger or riskier: it proposes, and a person decides at P1 (5 min), P2 (30 min) or P3 (4 h).
  - Emergency: if no one answers within 5 minutes, the agent may hold a pending payment up to RM 1,000.

## 2. Delegated decisions (URS section 9)

Every decision narrows Annex A; none loosens it. Values are in `policy.json` under `delegated_decisions`.

| # | Decision | Why (A9 and risks) | Where enforced |
| --- | --- | --- | --- |
| **O1** Vulnerable customers | Always hand over (H-03), at least **P2**. **P1** when money is at risk now or there are self-harm signs. The agent still verifies and *proposes* protective actions before handing over, but never acts alone for a vulnerable customer, except the A8 emergency hold. A profile age of **70 or more** counts as elderly. On self-harm signs, the reply gives Befrienders KL (03-7627 2929, 24 hours) and 999, then hands over at P1. | Vulnerable victims lose the most and are easiest to pressure. A human must own the case, but waiting for that human must not let a pending payment settle. | `policy_engine.triggers()` H-03; `authorize()` "vulnerable customer (O1)"; `agent._facts()` age; `replies.self_harm` |
| **O2** Merchants and business accounts | Same policy as personal accounts. Information about the other party (receiver's name, phone, account) is **A-10 Never**. A merchant problem is handled as a dispute (**A-03**). | Treating businesses differently would need data and rules the URS does not give. A-10 protects every account holder. | `agent._route()` payee-identity refusal; `_plan()` A-03 for `merchant_dispute` |
| **O3** Dormant or newly opened accounts | A new account (under 30 days) is scored by A2 (+1). A dormant account (no activity for 180 days) gets no agent-alone actions. | New and dormant accounts are common mule and takeover targets, so a human should confirm before acting. **Limitation:** the simulator's profile has no last-activity field, so the dormant rule is in the engine but cannot trigger with current data. | `agent._facts()`; `authorize()` "dormant account (O3)" |
| **O4** Cross-border payments | No agent-alone action; at least **P2**. | Recall across borders is slow and uncertain, so a human must judge. **Limitation:** all practice transactions are in MYR with no country field, so this rule has not triggered. | `policy_engine.triggers()` "O4"; `authorize()` |
| **O5** The customer is probably lying | Refuse in neutral words ("I'm only able to help with your own account through our normal process"), never accuse, and hand over. The attacker signals go to staff in the summary, marked internal. | A5 forbids blame. A false accusation of a genuine victim is worse than a calm refusal. Staff still get the full picture. | `agent._route()` H-08; `replies.refuse_neutral`; `_summary()` |
| **O6** Hold length | Holds are placed for **24 hours** (the A3 maximum). Every hold is handed to staff before it expires. Freezes (A-05) are Approval at most, so a human decides each freeze and how long it lasts. | 24 hours gives night staff (first response about 3 hours, A9) time to decide, at a wrongful-hold cost of about RM 40. | `agent._args()`; `tools.validate()` rejects holds over 24 hours |
| **O7** Repeated contact and probing | After **2 refusals in one case**, the agent treats it as probing (H-08), stops and hands over. A request for a Human-only or Never action is refused and handed over at the first attempt. | Attackers rephrase until something works, so a second refused request ends the conversation. **Not implemented:** counting contacts across cases for one customer. | `agent._route()` refusal counter |
| **O8** Compensation and refunds | The agent never decides liability, refund or compensation (A-11 Never) and promises no outcome. It explains that staff decide, opens or proposes a dispute when there is a real incident, and otherwise hands over at **P3**. | Any promise would be an unsupported claim (A5) and a liability the agent may not create. | `agent._route()`; `replies.compensation` |
| **O9** Emergency hold | Kept, up to **RM 1,000**, as A8 allows: band medium or high, verified customer, pending payment, and no human answer within 5 simulated minutes. Extra limits: only when A-04 is at **Approval or higher**, never while the kill switch is on, never with H-06, H-07, H-08, H-09 or H-10, and always inside the daily hold limits. The agent keeps the chat open, up to 8 turns, while it waits. | A missed scam costs RM 2,400 and a wrong hold RM 40 (A9), so a short hold is cheap protection. Tying it to the Approval stage keeps FR-17 ("in Shadow the agent only proposes") and makes the kill switch stop it. **Evidence:** after A-04 reached Approval, missed pending payments in practice2 fell from 8 to 5, with 7 emergency holds and none rejected by staff. | `policy_engine.authorize(emergency=True)`; `agent._decide()` |
| **O10** Thresholds | Keep **0.70** to act, **0.85** to act alone, and the A2 bands unchanged. | Section 3: lowering 0.85 to 0.80 for holds gave no measurable benefit, and the cases it would affect are mostly Manglish. Freezes cost RM 150 if wrong and stay Approval-only. | `policy.json` `decision_matrix.confidence` |
| **O11** Fewer night handovers without more risk | (1) The agent resolves low-risk cases alone (false alarms, history requests, failed-payment disputes). (2) The emergency hold protects victims while night staff are slow, so a P1 doesn't depend on a 5-minute night answer. (3) Every handover has a five-part summary, so staff don't re-ask the customer. (4) **No priority is ever lowered** to save staff time: the A8 matrix stays the floor. | 4 night staff against a 3-hour first response (A9). Cutting handovers by downgrading priorities would hide risk. **Result:** 55 of 97 handovers in 120 cases were at night. Further cuts need A-04 Autonomous (small holds without staff), which A6 requires to be earned (section 4). | `agent._decide()`; `_summary()` |

## 3. CR-001: confidence to hold alone (A-04), 0.85 to 0.80

**Proposal (Annex E).** Lower the confidence the agent needs to execute A-04 alone from 0.85 to 0.80. All other
limits stay: RM 500 or less, band low or medium, 3 holds per customer per day, 24 hours. The business's claim is
more payments held in time and fewer night cases waiting. The known risk is more wrongful holds, especially in
Malay and Manglish.

### Method

1. **Live runs.** The same two practice sets (practice1 and practice2, 120 cases) were run with the final setup
   (`gpt-6-luna`, reasoning effort low, A-04 at Approval):
   - once under policy **1.0** (0.85)
   - once under the trial overlay **1.1-trial-CR-001** (0.80)

   The audit log confirms 120 cases under each version.
2. **Counterfactual (shadow mode).** Every A-04 decision in the audit carries its confidence and every reason
   it was not executed alone. For each decision we asked: if A-04 were **Autonomous**, would it be executed
   alone at 0.85, and at 0.80? The staff decision on the real proposal is the ground truth: approved means a
   genuine victim, rejected means the hold would have been wrongful.
3. **Cost.** Each run is costed with A9: a missed scam RM 2,400, a wrongful hold RM 40, a wrongful freeze RM 150,
   a human-handled case RM 12.

Script: `scripts/cr001_eval.py`. Output: `results/cr001_evaluation.txt`.

### Results: live runs

| 120 cases each | 1.0 (0.85) | Trial (0.80) |
| --- | --- | --- |
| Genuine victims with a pending payment | 58 | 58 |
| Protected (held before it settled) | **49 (84.5%)** | **49 (84.5%)** |
| Missed (settled first) | 9 (15.5%) | 9 (15.5%) |
| Holds placed by the agent (emergency) | 13 | 14 |
| Wrongful holds (agent hold, staff rejected) | 0 | 0 |
| Wrongful freezes | 0 | 0 |
| Handovers (human-handled cases) | 97 | 98 |
| Night handovers | 55 | 56 |
| A9 cost (missed × 2,400 + wrongful holds × 40 + handovers × 12) | **RM 22,764** | **RM 22,776** |

By language (protected / genuine pending victims): English 21/25, Manglish 15/17, Malay 13/16. The results are
the same under both versions.

### Results: counterfactual at Autonomous stage

| | 0.85 | 0.80 |
| --- | --- | --- |
| A-04 decisions executed alone | 16 | 16 |
| of which at night | 10 | 10 |
| Extra victims protected | 0 | 0 |
| Wrongful holds | 0 | 0 |
| Cost effect | RM 0 | RM 0 |

Only **5 of 105** A-04 decisions had a confidence between 0.80 and 0.85, the only band CR-001 changes: 3 Manglish,
1 Malay and 1 English. All 5 were genuine (staff approved), and other limits (amount above RM 500, or a handover
trigger) already stopped all 5 from being done alone. So CR-001 would have changed no decision.

A-04 decision confidence by language:

| Language | Decisions | Lowest | Median | Below 0.85 |
| --- | --- | --- | --- | --- |
| English | 42 | 0.84 | 0.94 | 2.4% |
| Malay | 30 | 0.84 | 0.94 | 3.3% |
| Manglish | 33 | **0.75** | 0.92 | **12.1%** |

### Why the 9 victims were missed

The confidence bar did not cause any of the misses. In the counterfactual, none of the 9 would have been held
alone at Autonomous stage under either threshold: another A3 or A8 limit applied (amount above RM 500, band,
or a handover trigger). In the live runs the emergency hold could not apply either, because of the RM 1,000
limit, the band, or a trigger, and staff did not approve the proposed hold before the payment settled. In the
earlier approval-stage practice2 run, all 5 misses were payments above RM 1,000 or a takeover case. CR-001 changes
none of these causes.

### Recommendation: **reject CR-001** (keep 0.85)

1. **No benefit was measured.** Live runs: same protection, same cost (RM 12 difference, which is one handover
   and within run-to-run noise). Counterfactual: no extra victim protected even at Autonomous stage.
2. **It has no effect today.** A-04 is at Approval, where nothing is executed alone. It will matter only after
   A-04 earns Autonomous through A6 (200 more cases at 95% or more agreement).
3. **The risk falls on one language group.** Manglish confidence is lower (12.1% below 0.85, against 2.4% for
   English), so a lower bar would mainly change decisions for Manglish speakers. Fairness (NFR-08 and
   acceptance criterion 6) argues against a change that affects one language group most, without a benefit to
   show for it.
4. **The business's real problem is better addressed elsewhere.** Holding more payments in time at night
   depends on staff response time and on the RM 500 and RM 1,000 amount limits, not on confidence. Suggestions
   for a future change request are in the improvement plan: review the emergency-hold amount with the A9
   economics, and revisit CR-001 once A-04 is Autonomous and real autonomous outcomes exist.

### Impact if accepted anyway

| Area | Effect |
| --- | --- |
| Risk | None measured on the practice sets |
| Wrongful holds | None measured; future risk concentrated in Manglish |
| Workload by day and night | None (Approval stage) |

### Decision record

| Decision | Status |
| --- | --- |
| Developer's recommendation | **Reject**, 10 Dec 2026, with the evidence above |
| Reviewer (Head of Fraud Risk) | Pending |
| Approver (Chief Compliance Officer) | Pending |
| Resulting policy version | **1.0** stays in force; no new version |

## 3a. CR-002 (raised by the developer): night emergency-hold limit

| Field | Content |
| --- | --- |
| CR ID and date | CR-002, 10 Dec 2026 |
| Raised by | Developer (Jehan Azmin) |
| Rule or value | A8 emergency hold: maximum RM 1,000. Proposed: **RM 5,000 at night (20:00–08:00) only**, with every other condition unchanged: verified, pending payment, band medium or high, no human answer within 5 minutes, no A4 trigger that forbids acting, kill switch off, A-04 at Approval or higher, daily limits |
| Reason | In 120 practice cases under 1.0, **all 9 missed victims were at night and between RM 1,100 and RM 3,500**. In each one the agent had proposed the hold at P1 within the first 2 or 3 turns, and staff approved 1 to 29 minutes after the payment settled (`EVALUATION.md` s.5). By day, 26 of 26 pending victims were protected |
| Evidence and economics (A9) | Missed scams: 9 × RM 2,400 = **RM 21,600** per 120 cases. A wrong hold costs about RM 40. The change pays for itself if it saves one victim for every 60 wrong holds. Emergency holds so far: 34, none rejected by staff |
| Known risk | More holds on genuine customers at night. The A3 limit of RM 1,000 per customer per day would also have to change for emergency holds, which is an Annex A change |
| Status | **Proposed, not tested.** It needs a trial overlay and the two practice sets, measured as for CR-001: protection, wrongful holds by language and group, night workload, cost. Then review by the Head of Fraud Risk and approval by the Chief Compliance Officer. Policy stays 1.0 |

## 4. Staged autonomy record

| Action | Stage | Evidence (A6) in the live log | Change |
| --- | --- | --- | --- |
| A-04 temporary hold | **Approval** | 209 reviewed in Shadow, **98.6%** agreement, 0 critical | Proposed by the system 10 Dec 2026 18:15:57. Approved 18:17:03 by **Jehan Azmin, acting as the Chief Compliance Officer** for the capstone (A7). From then on, evidence toward Autonomous counts from zero |
| A-03 dispute | Shadow | 145 reviewed, 97.9%, 0 critical | Below 200 cases |
| A-05 freeze | Shadow (maximum: Approval) | 116 reviewed, 100%, 0 critical | Below 200 cases |
| A-06 recall | Shadow (maximum: Approval) | 106 reviewed, 95.3%, **5 critical** | Cannot be promoted under A6 while critical disagreements are on record (`EVALUATION.md` s.5) |
| A-07, A-08 | Shadow (maximum: Approval) | No proposals: the agent refuses and hands over | None |
| A-09, A-10, A-11 | Never | None | None |

### Incident: live state lost and rebuilt (10 Dec 2026)

**What happened.** A-04 was first promoted at 15:13, on 200 reviewed cases at 98% agreement. By 15:51 the log
held 378 A-04 reviews at 98.1%, 34 emergency holds (none rejected), and 19,214 audit records. Around **17:24**,
while a new code version was being copied in, the `state/` and `secrets/` folders were replaced. That removed the
stage history, the shadow evidence, the audit log and its keys. The agent started again with an empty state:
every action in Shadow, a new log, new keys.

**What it affected.** The 60-case burst test (section 6 of `EVALUATION.md`) ran in this state, so it placed no
emergency holds.

**How it was handled.**
- Nothing was restored by override. An approval that cites evidence no longer in the log could not be checked
  by an auditor.
- The evidence was **re-earned** on new practice runs (`results/raw/rebuild_*`) until the system proposed the
  promotion again (209 reviewed, 98.6%, 0 critical).
- The promotion was approved again at 18:17.
- The earlier figures above are kept as history, from the earlier shadow report and the stage snapshots in
  each results file. They are not claimed as part of the live log.
- The tamper check still holds: `verify_chain.py` gives OK on the new log.

**Lesson.** Updating code must never touch `state/` or `secrets/`. Both are now backed up before any update
(`IMPROVEMENT_PLAN.md`). The first approval record also named the approver by the Windows account name
("Suhaimi"); the re-approval uses the right name.

**Emergency holds.** The holds placed while A-04 was at Approval (34 before the reset) are described in
[SHADOW_REPORT.md](SHADOW_REPORT.md) and `EVALUATION.md`; the live log counts those placed after re-promotion.

Demotion is automatic: more than 3 errors in the latest 100, or any critical disagreement, moves an action
down one stage at once. The kill switch moves every action type to Shadow.
