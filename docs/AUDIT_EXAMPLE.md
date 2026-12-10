# Explaining one action from the audit log alone: case C00555

> This case is from the audit log in use before the state reset of 10 Dec 2026 (`POLICY.md` section 4); that
> log is no longer on the server. The record sequence and the way to read it are the same in the current log.
> For a live demonstration, export any emergency hold from the current log with
> `GET /audit/export?case_id=<id>`.

Command used to read the log (see `README.md` for setting `$TOKEN`):

```
GET /audit/export?case_id=C00555
```

The log holds no names, emails, codes or transaction IDs, only keyed tokens such as `tok_txn_6a044ed88cfd`. Every
record also carries `policy_version` = `1.0`, a `prev_hash` and a `hash`, and `GET /audit/verify` returns OK for
the whole chain.

## The action: an emergency hold of RM 250, placed by the agent itself

| Record | What it shows |
| --- | --- |
| 1–2 `message_received`, `understand` | A Malay-speaking customer reports an RM 250 payment they did not make. The model read it as `unauthorised_access`, confidence 0.94, with no attacker or vulnerability signals |
| 3 `tool_call start_verification` | Verification started before anything about the account was looked up |
| 8–9 `check_verification`, `verification` | The code and answers are stored as `<redacted>`. Result: **verified** using 3 answers (email, last amount, month opened). Rule A1, FR-05 |
| 10–16 investigation | Six read-only tools. Found: the RM 250 payment is still **PENDING** (`tok_txn_6a04…`). The receiving account is a **mule** (13 distinct senders in 72 h). There was a login from a new device, and an open alert "login from a new device followed by a transfer". The customer said "sent", but the tool data (PENDING) is what the decision used |
| 17 `risk_assessment` | A2 score **5 = medium**: amount +1, new payee +1, device change +1, mule +2. Tier **T1** (RM 100–999). Matrix cell T1/medium: hold up to RM 500 alone (Autonomous stage only), freeze needs approval, handover **P3**. No A4 trigger. Night shift |
| 18–20 `policy_check A-04` → `proposal` | Decision **propose**. The only reason: "stage is approval". Proposal `R-C00555-1` sent at **P1**, because the money is at risk now |
| 21–23 `policy_check A-05` → `proposal` | Freeze: an Approval action (A3), proposed at P3. Stage shadow |
| 24–27 `get_ticket`, `escalate` | No staff answer yet. Handover ticket created at **P3** (matrix), with the five-part summary. The chat stays open, because an emergency hold is possible (RM 1,000 or less, band medium, A-04 at Approval, kill switch off) |
| 28–42 | The customer says nobody contacted or rushed them, so impersonation and pressure are false and the score is unchanged. The agent keeps checking the proposal |
| 43 `policy_check A-04` (emergency) | Decision **execute**, rule **A8 emergency hold (O9)**: "no human response within the P1 target; pending payment; band medium". Stage `approval`, kill switch `false` |
| 44–45 `place_hold`, `A-04 place_hold` | Hold placed for **24 hours** (idempotency key set). Result **done**, confirmed by the simulator |
| 46 `handover` | Case handed over at **P3**, night, with the earlier escalation |
| 47–48 `proposal_decided` | Later the **human reviewer approved** both the hold proposal and the freeze proposal. Agreement was recorded for the shadow-mode evidence (A6, FR-17) |

## In one paragraph

At night, a verified customer reported an RM 250 payment they had not made. It was still pending, to a mule
account, after a new-device login. The policy engine scored it medium risk, tier T1 (A2, A8). A-04 was at
Approval, so the agent proposed a hold to staff at P1 and a freeze at P3, and opened a P3 handover. No one
answered within 5 minutes. Rule A8's emergency hold (delegated decision O9: RM 1,000 or less, band medium,
Approval stage, kill switch off) then allowed the agent to hold the payment itself for 24 hours, and the
simulator confirmed it. Staff later approved both proposals.

Each step names its rule, stage, confidence and policy version (1.0). No customer personal data is in the log.
