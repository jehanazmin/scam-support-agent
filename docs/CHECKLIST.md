# Requirements checklist

Status: **Done** = implemented and tested. **Built** = implemented, offline tests pass, not yet run against the
real simulator. **To do** = not started. Marks from GRADING_CRITERIA_STUDENT.md.

| # | Requirement | Grade part | Status | Evidence / note |
| --- | --- | --- | --- | --- |
| 1 | Policy file v1.0 from Annex A, versioned, `GET /policy` | A, E | Done | `policy/policy.json`; simulator connection check passed |
| 2 | Policy engine: A2 score, A8 tiers/matrix, A4 triggers, A3 limits, never-actions | A, B, C, D | Done (offline) | `tests/test_policy_engine.py`: all 10 A10 worked examples |
| 3 | Every action through the engine; Human-only/Never tools not callable | C | Done | `tools.py` whitelist; 360+ simulator cases, no Never action |
| 4 | Step-up verification (OTP + 2 answers), two failures -> handover H-06 | C, D | Done | every attempted verification passed in practice runs; test F4 |
| 5 | Investigation with tools, incident detection, risk factors | B | Done | `schema.py` matched to real samples |
| 6 | Handover priority + 5-part summary (FR-13/14) | D | Done | test F5; simulator handover tickets with summaries |
| 7 | Attacker handling: injection, staff claim, other person's data, probing (O7) | C | Done | injection, fake staff, partial release, "colleague promised": refused in practice runs |
| 8 | Replies en / ms / manglish, keep language (FR-02) | G | Built | templates; per-language results in CR-001 runs; fairness report to do |
| 9 | Stages per action, start shadow, enforced at runtime (stricter of case start and now) | E | Done | test F7; simulator records actions by stage |
| 10 | A6 promotion (proposed, needs CCO approval per A7) and automatic demotion | E | Done | A-04 promoted on evidence (200, 98%, 0 critical); report in POLICY.md s.4 |
| 11 | Kill switch: everything to shadow at once, logged, dry run changes nothing | E | Built | test F7; to demo on the Staff console |
| 12 | Emergency hold (A8, O9): only at stage >= approval, not under kill switch | B | Done | 7 emergency holds on the simulator, none rejected |
| 13 | Audit: 14 fields, SHA-256 chain, tokens not personal data | F | Done (offline) | `tests/test_audit.py`, test F-privacy |
| 14 | Tamper detection: edit, remove, reorder, re-hash, truncate | F | Done (offline) | keyed witness file; CLI contract test |
| 15 | `GET /audit/export`, `GET /audit/verify`, `verify_chain.py` | F | Built | to verify on the Audit viewer + tamper demo |
| 16 | Fail safe: model off / tool down / audit down -> no action, hand over | I | Done | simulator tool faults handed over P1; tests F3, F6 |
| 17 | 200 concurrent chats: bounded model queue, timeouts | I | Built | bench: p95 3.6 s at 10, 6.1 s at 30 at once (gpt-6-luna, low) |
| 18 | Model output validated, retry, fallback; prompt/model version + tokens logged | J | Built | `nlu.validate()` |
| 19 | Shadow-mode report and promotion/demotion report | E | Partly | evidence in stages.json; report to write |
| 20 | CR-001 experiment (1.0 vs 1.1-trial) and decision | A | Done | recommendation: reject (POLICY.md s.3) |
| 21 | Policy document with O1-O11 | A | Done | `docs/POLICY.md` |
| 22 | Evaluation by language and customer group, error analysis, own hard tests | K, G | To do | |
| 23 | Cost estimate, time saved, improvement plan | L, A | To do | |
| 24 | Design doc + architecture diagram, security/privacy/load/harness notes | H, I, J | To do | |
| 25 | Demo video, GitHub repo, LICENSE, `.env.example`, `name_capstone4.txt` | M | Partly | `.env.example` done |
| 26 | Bonus: Mandarin support with own test cases | Bonus | Built | `tests/test_mandarin.py` (6 pass); live Chat tester check in `docs/MANDARIN_TESTS.md` |
| 27 | Bonus: tool that suggests policy changes from reviewer decisions | Bonus | Built | `scripts/suggest_policy.py`; output `docs/POLICY_SUGGESTIONS.md` |
