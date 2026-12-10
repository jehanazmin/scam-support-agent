# Improvement plan

Weaknesses found in testing, in the order I would fix them. Effort is for one developer. Every change to an Annex A
value goes through a change request with practice-set evidence, as CR-001 did.

| # | Weakness (evidence) | Change | Effort | Cost | Risk |
| --- | --- | --- | --- | --- | --- |
| 1 | **Night misses above RM 1,000:** all 9 missed victims were at night and above the emergency-hold limit; staff approved 1 to 29 min after settlement (`EVALUATION.md` s.5) | Raise **CR-002**: allow an emergency hold up to, say, RM 5,000 at night only when no human answers within 5 min. Evidence: rerun the practice sets with a trial overlay, as for CR-001. A9: a wrong hold costs RM 40, a miss RM 2,400 | 1 day | Some RM 40 wrongful holds | More holds on genuine customers; must stay below 2% and be checked by language |
| 2 | **Staff are the bottleneck at night:** 55 of 97 handovers at night | Ask operations for a night P1-only rota, or a "hold queue" that staff can approve in one click (the agent already sends complete summaries) | Process change | Staff time | Needs the business to agree |
| 3 | **A-04 only at Approval** | Keep collecting evidence. After 200 more cases at 95% or more agreement, propose Autonomous to the Chief Compliance Officer. Then revisit CR-001 with real autonomous outcomes | Runs automatically | Model tokens | Wrong holds alone; demotion is automatic (>3 errors in 100) |
| 4 | **Latency under bursts:** first reply p95 8.5 s with 60 chats at once (target 5 s); 6.1 s at 30 | Shorter prompt (now about 860 input tokens); run the first reply's verification step while the model reads the message; try a provider with lower latency in Malaysia or Singapore | 1 to 2 days | None or lower | A shorter prompt may lose understanding: retest by language |
| 5 | **Lower confidence in Manglish:** 12.1% below 0.85 | Add Manglish examples to the prompt; build a 100-message labelled Manglish test set; compare by language | 2 days | Small | Overfitting to the practice phrasing |
| 6 | **Handover rate 84%** (mostly required by A8) | Analyse which cells cause most handovers; propose evidence-based changes (for example a T1 medium case whose hold is already approved might be a P3 *notification* rather than a handover) | 2 days + CR | None | Hiding risk if done without evidence |
| 7 | **Fairness by age and region not measured** (not in the results files) | Age band and region are now in the audit log; produce the breakdown after the hidden test | 0.5 day | None | Small groups give noisy rates |
| 8 | **Rules that cannot fire:** dormant accounts and cross-border payments (the simulator has no last-activity or country field); repeat contact across cases (O7) not implemented | Ask for those fields from the core system; add per-customer contact counting keyed by the customer token | 1 to 2 days | None | Over-flagging repeat genuine victims |
| 9 | **Recall proposals rejected (A-06, 5 critical, likely one repeated case)** | Collect more evidence before proposing a large recall (police report, payee risk detail); propose a dispute and freeze first | 1 day | None | Slower recovery for genuine victims |
| 10 | **Chats in progress lost on restart** (cases kept in memory) | Persist case state (SQLite) | 1 day | None | Migration bugs |

## Changes to the way of working

- **Protect the live state.** `state/` and `secrets/` were lost once while copying a new code version
  (`POLICY.md` section 4). In future: back them up before every update, keep the code and the state in separate
  folders, and copy new code file by file. In production these would live in a database with backups, not in
  the code folder.

- **Regression tests from failures.** Every practice failure becomes a test before it is fixed. Run 1's "dan"
  false positive and the code loop are now tests.
- **Measure before tuning.** Use `analyze_results.py`, `eval_report.py` and `cr001_eval.py`, and keep the
  results files, so every claim in the reports can be reproduced.
- **Policy is governed, code is not.** Code changes need tests. Policy changes need a change request, a trial
  overlay, evidence and the named approvals.
- **Watch the shadow evidence weekly.** `scripts/shadow_report.py` lists every rejected proposal. A rising
  rejection rate is the earliest sign the agent is drifting.
