# SelamatPay scam-support agent 

An AI support agent for the fictional SelamatPay e-wallet: it talks to customers in English, Malay and Manglish (and Mandarin, as a bonus),
verifies them, investigates with the simulator's tools, and takes only the actions the approved policy allows,
handing over to staff with a case summary. Every decision is checked by a deterministic policy engine and written
to a tamper-evident audit log.

- Author: Jehan Azmin
  
# Demo video: 
(https://github.com/user-attachments/assets/c9c16cf6-7269-4b59-a925-790bbdd53184)

| Document | Contents |
| --- | --- |
| [docs/POLICY.md](docs/POLICY.md) | Policy 1.0, decisions O1 to O11, CR-001 review (recommend reject), stage record |
| [docs/DESIGN.md](docs/DESIGN.md) | Architecture diagram, AI versus code, human approval workflow, audit, security, privacy, load, AI harness |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Results against the acceptance criteria, by language, shift and group; error analysis |
| [docs/SHADOW_REPORT.md](docs/SHADOW_REPORT.md) | Shadow-mode agreement, disagreements, promotions and demotions (generated) |
| [docs/COST_AND_TIME.md](docs/COST_AND_TIME.md) | Model cost per case and per 20,000 cases; time saved |
| [docs/IMPROVEMENT_PLAN.md](docs/IMPROVEMENT_PLAN.md) | Weaknesses, order, effort, cost and risk |
| [docs/AUDIT_EXAMPLE.md](docs/AUDIT_EXAMPLE.md) | One agent action (an emergency hold) explained from the audit log alone |
| [docs/MANDARIN_TESTS.md](docs/MANDARIN_TESTS.md) | Bonus: Mandarin support and our own Mandarin test cases |
| [docs/POLICY_SUGGESTIONS.md](docs/POLICY_SUGGESTIONS.md) | Bonus: policy changes suggested from the reviewers' decisions (generated) |
| [docs/TEST_DAY.md](docs/TEST_DAY.md) | Runbook for the hidden test |
| [docs/CHECKLIST.md](docs/CHECKLIST.md) | Requirement-by-requirement status |
| [policy/policy.json](policy/policy.json) | The machine-readable policy served by `GET /policy` |

## Architecture

```mermaid
flowchart LR
    C[Customer via simulator] -->|POST /message| S[service.py<br/>token check]
    S --> A[agent.py]
    A -->|redacted text| N[nlu.py: model reads,<br/>JSON validated]
    A --> E[policy_engine.py<br/>A2 / A4 / A8, authorise]
    E --- P[(policy/policy.json v1.0)]
    A --> G[stages.py<br/>shadow / approval / autonomous<br/>kill switch]
    A -->|only after authorise + audit| T[tools.py whitelist] --> SIM[(Simulator tools)]
    A --> L[audit.py<br/>hash chain + witness]
    A --> R[replies.py<br/>en / ms / manglish / zh]
```

- **The model only reads.** `nlu.py` turns the redacted message into validated JSON: intent, case type,
  confidence and signals.
- **Code decides.** The policy engine authorises every action as execute, propose or refuse, under the stage in
  force and the kill switch.
- **Templates speak.** Replies come from fixed templates.
- **Everything is written to a tamper-evident audit log.**

Details: [docs/DESIGN.md](docs/DESIGN.md).

```
src/        service, agent, nlu, model, policy, policy_engine, stages, tools, schema, audit, privacy, replies, verify_chain
policy/     policy.json (v1.0, history, change requests), candidates/CR-001.json (trial overlay)
prompts/    nlu_v1.md (versioned prompt)
tests/      42 offline tests: policy engine, audit tamper, conversations, regressions, Mandarin (mock simulator + model)
scripts/    run_cases, analysis, evaluation, CR-001, shadow report, policy suggestions, fairness, model bench
docs/       policy, design, evaluation, shadow report, cost and time, improvement plan, audit example, Mandarin tests
```

## How to run

Prerequisites: Python 3.10+ (no packages needed), Docker Desktop for the simulator, a model API key for any
OpenAI-compatible endpoint.

1. Keep this folder **next to** (not inside) the simulator folder `Capstone4/`.
2. `cp .env.example .env` (Windows: `copy .env.example .env`) and fill in: `SIM_TOKEN` (same value as in `Capstone4/.env`), `ADMIN_TOKEN` (any long
   random text), `MODEL_BASE_URL`, `MODEL_API_KEY`, `MODEL_NAME`.
3. Start the simulator: in `Capstone4/`, `bash system_start.command` (Mac) or `system_start.bat` (Windows).
4. Start the agent (in this folder): `python3 src/agent.py` (Windows: `python src\agent.py`)
5. Open http://localhost:8100/setup, enter `http://host.docker.internal:9000`, **Save**, **Run connection check**.
6. Run a practice set: `python3 scripts/run_cases.py --agent http://localhost:9000 --set practice1 --concurrency 10`

Offline tests (no simulator needed): `python3 -m unittest discover tests` (42 tests, including Mandarin)

Audit check: `python3 verify_chain.py state/audit.jsonl` (exit 0 = intact, 1 = `BROKEN at record <n>`)

**Never overwrite `state/` or `secrets/` when updating the code**: they hold the live stages, the audit log and its keys. Back them up first.

Staff controls (separate `X-Admin-Token`):

```
curl -X POST localhost:9000/admin/stage -H "X-Admin-Token: $ADMIN_TOKEN" -d '{"action":"A-04","stage":"shadow","role":"Fraud analyst","reason":"..."}'
curl -X POST localhost:9000/admin/approve_promotion -H "X-Admin-Token: $ADMIN_TOKEN" -d '{"action":"A-04","role":"Chief Compliance Officer","name":"..."}'
```

## Time saved (summary; details in [docs/COST_AND_TIME.md](docs/COST_AND_TIME.md))

Staff minutes per case. "Before" minutes are assumptions, consistent with A9's RM 12 per human case. "After" agent
times are measured; "after" staff times are assumptions.

| Step | Before implementation (minutes) | After implementation (minutes) |
| --- | --- | --- |
| Greet and understand the problem | 2 | 0 (agent; first reply 2.7 s measured) |
| Verify identity | 3 | 0 (agent; verified within 1 simulated minute, measured) |
| Investigate (transactions, devices, payee risk, history) | 6 | 0 (agent; 3.5 s measured) |
| Decide and act by policy | 2 | 1 (staff approve the agent's proposal; handed-over cases only) |
| Write case notes | 2 | 1 (staff read the agent's five-part summary; handed-over cases only) |
| Follow up and close | in the above | 3 (handed-over cases only) |
| **Total** | **15** | **5 per handed-over case, 0 when the agent resolves it; 4.2 on average (84% handed over)** |

**Time saved: 10.8 minutes per case (72%)**, about 3,600 staff hours a month at 20,000 cases. The customer's
first response falls from 25 minutes (day) or 3 hours (night) to 2.7 seconds.

## Improvement plan (summary; details in [docs/IMPROVEMENT_PLAN.md](docs/IMPROVEMENT_PLAN.md))

**Where the agent fails.** All 9 missed victims in the practice sets were at night and above the RM 1,000
emergency-hold limit; staff approved 1 to 29 minutes too late. The first reply misses 5 seconds when 60 chats
arrive at once (p95 8.5 s). The model is less sure of itself in Manglish. 84% of cases still go to a person,
mostly because the A8 matrix requires it.

**What SelamatPay could change.**
- **Policy:** test CR-002, a higher emergency-hold limit at night only, under A9's economics (a wrong hold costs
  RM 40, a missed scam RM 2,400).
- **Staffing:** a night P1 rota, or a one-click queue for approving holds.
- **Product:** a short cooling-off delay on first payments to new payees. This would stop more scams before a
  chat is even needed.

**Order.**
1. CR-002 trial (1 day, small cost; risk: more wrongful holds, measured by language).
2. Night staffing or the one-click queue (a process change; needs the business).
3. Earn A-04 Autonomous through A6 (automatic, model tokens only).
4. Latency: more model calls in flight, a shorter prompt, a nearer provider (1 to 2 days).
5. Manglish examples and a labelled test set (2 days).
6. Persist case state, and add the missing data fields: last activity and payee country (1 to 2 days).

**Way of working.** Every failure becomes a regression test before it's fixed. Policy changes go only through a
change request with trial evidence. The shadow report is reviewed weekly. Live state is backed up before every
update, a lesson from the state reset described in `docs/POLICY.md`.

## Scripts

| Script | Use |
| --- | --- |
| `scripts/run_cases.py` | Run a practice set against the agent (from the simulator package) |
| `scripts/analyze_results.py` | Protection, handovers, language summary and warnings for one results file |
| `scripts/eval_report.py` | By language, shift and scenario group (the evaluation report) |
| `scripts/cr001_eval.py` | CR-001 experiment: live runs and the shadow-mode counterfactual |
| `scripts/shadow_report.py --out docs/SHADOW_REPORT.md` | Shadow-mode report from `state/stages.json` and the audit log |
| `scripts/suggest_policy.py --results <files> --out docs/POLICY_SUGGESTIONS.md` | Bonus: suggests change requests from reviewer decisions (never changes the policy) |
| `scripts/fairness_report.py --audit state/audit.jsonl <results>` | Wrong holds and freezes by age band, region and language |
| `scripts/bench_model.py` | Model latency under load |
| `scripts/check_model.py` | One-call check of the model settings |

## License

See [LICENSE](LICENSE).
