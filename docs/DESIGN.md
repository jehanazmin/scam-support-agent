# Design document

## 0. Users and roles

| User | What they do with the system | Access |
| --- | --- | --- |
| Customer | Chats in English, Malay or Manglish; verifies with a code and answers | Through the simulator; never sees scores, rules or other people's data |
| Support staff / fraud analyst | Answer handovers, approve or reject proposals, use the kill switch | Staff console (simulator); `POST /kill_switch` |
| Head of Fraud Risk | Reviews change requests (CR-001, CR-002) | Documents; `/admin/stage` to lower a stage |
| Chief Compliance Officer | Approves policy versions and every raise in autonomy (A7) | `/admin/approve_promotion`, `/admin/stage` with `X-Admin-Token`, role checked in code |
| Operations manager | Watches volumes, agreement, workload, cost | Operations dashboard (`GET /stages`), results reports |
| Auditor | Rebuilds any action from the log; checks tampering | `GET /audit/export`, `GET /audit/verify`, `verify_chain.py` |
| Developer | Builds and tests; takes no case action | Code, policy file (changes only through a change request) |

## 1. Architecture

```mermaid
flowchart LR
    C[Customer<br/>via simulator] -->|POST /message| S[service.py<br/>X-Sim-Token check]
    S --> A[agent.py<br/>orchestrator]
    A -->|redacted text| N[nlu.py<br/>model reads message<br/>validated JSON]
    N -->|OpenAI-compatible API| M[(gpt-6-luna)]
    A --> E[policy_engine.py<br/>A2 score, A4 triggers,<br/>A8 matrix, authorise]
    E --- P[(policy/policy.json<br/>v1.0)]
    A --> G[stages.py<br/>shadow / approval /<br/>autonomous, kill switch]
    A -->|act only after<br/>authorise + audit| T[tools.py<br/>whitelist + type checks]
    T -->|X-Case-Token| SIM[(Simulator tools)]
    A --> L[audit.py<br/>hash chain + witness]
    A --> R[replies.py<br/>en / ms / manglish templates]
    R -->|reply / handover| S
    RC[reconciler thread] -->|get_ticket| SIM
    RC -->|human decisions| G
    ST[Staff console] -->|POST /kill_switch| S
    ADM[CCO / staff] -->|POST /admin/*<br/>X-Admin-Token| S
```

**One customer turn:**
1. `service.py` checks the token, then `agent.py` takes the case lock (one turn at a time per case) and writes a
   `message_received` record.
2. `nlu.rules()` runs deterministic checks: the code, the verification answers, injection and staff-impersonation
   patterns. Then the model reads the **redacted** message and returns JSON, which is validated field by field.
3. Routing: attacker, self-harm, restricted request, a request for a person, or the normal flow (verify, then
   investigate, then decide).
4. Investigation (verified customers only): profile, transactions, devices, prior cases, alerts, payee risk. Each
   response is validated (`schema.py`).
5. Decision: `policy_engine.assess()` gives the score, band, tier, triggers and handover priority. Each relevant
   action goes through `Agent.act()`, which authorises, writes an audit record, executes or proposes, and writes
   the result.
6. Reply from templates. A handover adds the five-part summary.

## 2. AI versus conventional code

| Responsibility | Done by | Why |
| --- | --- | --- |
| Understand English, Malay, Manglish, typos and slang | **AI** (`nlu.py`) | Fixed rules cannot cover free text in three languages |
| Intent, case type and confidence; scam signals (impersonation, pressure, vulnerability) | **AI**, as structured JSON, validated | Judgement about meaning; validated so a bad answer can't flow through |
| Summary sentence for staff | **AI** (redacted) | Language task |
| Code, email, month and payee answers | **Code** (regex) | Personal data never goes to the model; exact values |
| Injection, fake staff, other people's data, restricted requests | **Code and AI** (either one triggers) | Defence in depth: an attacker who fools the model still trips the code |
| Verification (OTP + 2 answers, 2 failures) | **Code** + simulator | A1 is a fixed rule |
| Risk score, bands, tiers, matrix, triggers, priorities, limits | **Code** (`policy_engine.py`) | Approved policy must be applied exactly and the same way every time |
| Authorising every action; stages; kill switch; emergency hold | **Code** | Money moves. FR-10/11: the model never decides an action |
| Which tools exist | **Code** (`tools.py` whitelist) | Human-only and Never tools are not even callable |
| Customer replies | **Templates** | No promised refunds, no leaked rules, no invented facts (A5) |
| Audit, hashing, verification | **Code** | Must be exact and tamper-evident |

The model can be wrong about a message. It cannot cause an action: every action needs the engine's
authorisation, the stage, the limits and an audit record first.

## 3. Human approval workflow

```mermaid
sequenceDiagram
    participant Ag as Agent
    participant En as Policy engine
    participant Si as Simulator / staff
    participant St as Stage store
    Ag->>En: authorise(A-04, facts, stage)
    En-->>Ag: propose (rule A3 + A8 cell)
    Ag->>Si: propose_action(A-04, txn, reason, P1)
    Ag->>St: record proposal (stage)
    Note over Ag,Si: chat stays open if an emergency hold is possible
    Si-->>Ag: get_ticket: pending, waiting_minutes
    alt staff approve
        Si-->>Ag: approved (the simulator executes)
        Ag->>St: agree
    else staff reject
        Si-->>Ag: rejected
        Ag->>St: disagree (critical if A-05..A-08)
    else no answer for 5 sim minutes, RM 1,000 or less, stage Approval or higher
        Ag->>En: authorise(A-04, emergency)
        Ag->>Si: place_hold (24 h)
    end
    St->>St: 200 cases, 95%+, 0 critical: propose promotion
    Note over St: Chief Compliance Officer approves via /admin/approve_promotion (A7)
```

- A background **reconciler** keeps polling proposals after the chat ends, so every staff decision is recorded.
- **Demotion** is automatic (more than 3 errors in the latest 100, or a critical failure).
- The **kill switch** moves every action to Shadow at once. The effective stage for a case is the stricter of
  its stage at case start and its stage now.

## 4. Audit trail

- **Format.** JSON lines with the 14 fields from `docs/interfaces.md`, linked by `prev_hash`; `hash` is the
  SHA-256 of the record. Personal identifiers appear as keyed tokens (`tok_txn_…`, `tok_cust_…`). Customer
  messages appear as `tok_msg_…` plus their length.
- **Witness.** A plain chain cannot detect an attacker who edits a record and re-hashes everything after it. So
  each append also writes `(n, hash, HMAC)` to a separate witness file, keyed by `secrets/witness.key`.
  `verify_chain.py` and `GET /audit/verify` check both, and detect edit, removal, reordering, re-hashing and
  truncation.
- **Fail closed.** If a record cannot be written, the agent takes no action and hands over (H-09).
- **Rebuilding a decision from the log alone.** For one hold, read these records with the same `case_id`, in
  order:
  1. `risk_assessment`: factors, score, band, tier, triggers, priority, policy version.
  2. `policy_check` for A-04: decision, rule, reasons, stage, confidence, emergency flag.
  3. `proposal`, then `proposal_decided`: the human reviewer and the result.
  4. `A-04 place_hold`: the tool result.

  Together they answer what was done, why, under which policy and stage, and who decided.

## 5. Security notes

| Threat | Control |
| --- | --- |
| Calls without the shared secret | Every endpoint needs `X-Sim-Token` (constant-time compare). Staff controls need a separate `X-Admin-Token`. Raising a stage needs the CCO role (A7) |
| Prompt injection, fake staff | Customer text is framed as untrusted data in the prompt. Deterministic detectors plus model flags. Refuse neutrally, hand over (H-08). After two refusals the agent stops (O7) |
| Bypassing verification | Investigation and every action need `verified`, checked in code (FR-05). The simulator also returns 403 |
| Another customer's data | A-10 is Never in the policy and the engine; payee details are never shown |
| Restricted actions | Release, recall, contact change and flag tools are not in the agent's whitelist; they can only be proposed |
| Malformed inputs | Body size limit, text capped at 4,000 characters, types checked |
| Malformed tool output | `schema.py` validates every response; malformed output means failure: no action, hand over |
| Model failure or bad output | Invalid JSON is retried once, then the agent hands over with no action |
| Secrets | `.env`, `secrets/` and `state/` are gitignored. `.env.example` has no values. Keys are never logged |
| Kill switch | Takes effect on the next authorisation call, including in-flight cases. It also disables the emergency hold |

## 6. Privacy notes (PDPA 2010)

- **What the model receives.** Only redacted text: emails, phone numbers, IC numbers, long numbers and 6-digit
  codes are replaced before the model call, and verification answers are parsed locally. The model never sees
  names, IDs, balances or tool data, only the customer's redacted words and the previous few redacted messages.
- **What leaves Malaysia, and why it can be allowed.** The redacted customer messages go to OpenAI's API (outside
  Malaysia). Nothing else leaves: tool data, verification answers, the audit log and the keys stay on the
  agent's server. The redacted text can still be personal data (it describes a person's money problem), so
  PDPA section 129 applies.
  - The Personal Data Protection (Amendment) Act 2024 removed the old whitelist (in force 1 April 2025). Since
    then, a transfer is allowed when one condition in section 129(2) or (3) is met: for example, a destination
    with substantially similar law or adequate protection (assessed with a transfer impact assessment), the data
    subject's consent, or performing a contract at the data subject's request.
  - The Commissioner's Cross Border Personal Data Transfer Guidelines (29 April 2025) list accepted safeguards
    (for example contractual clauses such as the ASEAN Model Contractual Clauses) and require a record of each
    kind of transfer.
  - For live use, SelamatPay would need: a transfer impact assessment of the provider; a data processing
    agreement with contractual clauses and no training on the data; a notice to customers in the chat greeting;
    a record of the transfer; and a check against any banking-secrecy duty that applies to e-wallet data.
  - The alternative is a model hosted in Malaysia.
- **PDPA principles applied.** General and notice: AI disclosure at the start of every chat. Disclosure: no
  third-party data (A-10). Security: tokens, separate keys, fail-closed audit, secrets out of the repository.
  Retention: practice logs stay local. Data integrity: tool data, not the customer's words, drives decisions.
  Access: the customer's own history only after verification.
- **The audit log.** No raw messages, emails, codes or transaction IDs: keyed tokens, amounts and coarse age
  bands only. The re-identification key and the witness key are separate files in `secrets/`, never committed,
  readable only by the service account.
- **Retention.** Practice results files hold simulated data and stay out of the repository (`results/raw/` is
  gitignored).
- **Least data.** Profiles are read masked (`unmask` is never used).

## 7. Load notes

- `ThreadingHTTPServer`: one thread per request; a lock per case keeps each conversation in order.
- At most 24 model calls at once (`MODEL_MAX_CONCURRENCY`). Extra calls queue up to 20 s, then hand over safely.
- Timeouts: tools 10 s, model 30 s, so a reply always comes well inside the 60 s limit.
- Measured:

  | Load | First reply, median | First reply, p95 |
  | --- | --- | --- |
  | 10 chats at once (practice runs) | 2.7 s | 3.3 s |
  | Model alone, 30 at once (`scripts/bench_model.py`) | | 6.1 s |
  | Burst: 60 chats at once | 5.5 s | **8.5 s** |

  There were no errors at any load: every case was answered and ended. The 5-second target is met up to about
  10 at once, not at 60. That's the main load weakness, and it comes from the model provider's latency.
- **For 200 at once:** the queue (24 model calls in flight) and the 20 s queue limit keep every reply under the
  60 s limit. A caller that waits too long gets a safe handover, not an error. The first reply would be slower
  still. Fixes are in the improvement plan: more calls in flight, a shorter prompt, a nearer provider.
- Cases are kept in memory (one process). Restarting loses chats in progress, though not the stages or the audit
  log. See the improvement plan.

## 8. AI harness

| Concern | How it is handled |
| --- | --- |
| Prompt | Versioned file `prompts/nlu_v1.md`. `prompt_version` and `model_version` are in every audit record |
| Structured output | JSON mode. `nlu.validate()` checks every field (enums, types, 0 to 1 confidence); one retry on invalid output |
| Provider differences | The client adapts to rejected parameters (`max_tokens`, `temperature`, `reasoning_effort`) safely under concurrency |
| Cost and usage | Tokens are returned in every `/message` response and logged |
| Testing without spending | Mock simulator and mock model (`tests/`); 36 offline tests |
| Evaluation | Practice runs plus `analyze_results.py`, `eval_report.py`, `cr001_eval.py`, `shadow_report.py`, `bench_model.py` |
