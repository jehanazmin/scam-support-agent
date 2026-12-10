# Cost estimate and time saved

## 1. Model cost (NFR-06)

| Input | Value | Source |
| --- | --- | --- |
| Model | `gpt-6-luna`, reasoning effort low | `.env` |
| Price | USD 0.10 per 1M input tokens; USD 0.50 per 1M output tokens | the account's OpenAI price |
| Tokens per case | 2,490 input + 1,099 output = **3,589** | 120-case base runs (`summary.tokens`) |
| Exchange rate | **RM 4.10 per USD** (assumption) | converter pages showed about RM 3.9 to 4.4 per USD; check on the day of use |

| | USD | RM |
| --- | --- | --- |
| **Model cost per case** | 2,490 × 0.10/1M + 1,099 × 0.50/1M = **0.00080** | **0.0033** |
| **Per month, 20,000 cases** | **16.0** | **65.5** |

Not included: hosting (the agent is one small Python process), and the time spent on the practice runs (about
3 million tokens in total during development, about USD 1).

The model is a tiny part of the cost of a case. The two figures that matter are human handling (RM 12 a case)
and missed scams (RM 2,400 each), both from A9.

### Cost per 120 cases with A9 figures

| Item | Count | RM |
| --- | --- | --- |
| Missed scam victims | 9 × 2,400 | 21,600 |
| Human-handled cases (handovers) | 97 × 12 | 1,164 |
| Wrongful holds / freezes | 0 | 0 |
| Model | 120 × 0.0033 | 0.39 |
| **Total** | | **RM 22,764** |

The practice sets are scam-heavy (about half are victims), so this total does not scale to 20,000 ordinary
cases. The per-item costs do.

## 2. Time saved

Staff minutes per case, by step. "Before" = a person handles the whole case. The minutes per step are
**assumptions** (the URS gives no durations). Their total of 15 minutes matches A9's RM 12 per human case at about
RM 48 an hour. "After" agent times are **measured** in the 120-case base runs. "After" staff times for handed-over
cases are assumptions.

| Step | Before: staff minutes | After: who does it | After: staff minutes (measured or assumed) |
| --- | --- | --- | --- |
| 1. Greet, understand the problem, language | 2 | Agent | 0. First reply **2.7 s** median, 3.3 s p95 (measured) |
| 2. Verify identity (code and 2 answers) | 3 | Agent | 0. Verified within **1 simulated minute** median (measured) |
| 3. Investigate (transactions, devices, payee risk, prior cases, alerts) | 6 | Agent | 0. Investigation reply **3.5 s** median, 4.4 s p95; target 30 s (measured) |
| 4. Decide and act by policy (hold, freeze, dispute, recall) | 2 | Agent decides; staff approve proposals; emergency holds by the agent | 1 per handed-over case (assumed: read and approve a proposal) |
| 5. Write the case notes | 2 | Agent writes the five-part summary | 1 per handed-over case (assumed: read the summary) |
| 6. Follow up with the customer and close | (in 1–5) | Staff, for handed-over cases only | 3 per handed-over case (assumed) |
| **Total per handed-over case** | **15** | | **5** |
| **Total per resolved-alone case** | **15** | | **0** |

**Average per case.** 84% of cases are handed over (101 of 120, measured), so after = 0.84 × 5 = **4.2 staff
minutes**, against 15 before.

**Time saved: 10.8 minutes per case (72%).**

| Per month (20,000 cases) | Before | After | Saved |
| --- | --- | --- | --- |
| Staff hours | 5,000 h | 1,400 h | **3,600 h (72%)** |
| Human-case cost (A9 RM 12, scaled by minutes) | RM 240,000 | RM 67,200 | **RM 172,800** |
| Model cost | none | RM 65.5 | |

**Customer waiting time.** First response falls from 25 minutes by day and about 3 hours at night (A9) to
**2.7 seconds**. That matters most at night: pending payments settle 11 to 23 minutes after the chat starts
(observed), so a 3-hour wait is too late. The agent held **84.5%** of pending victims' payments in time (100% by
day, 72% at night).

**What could make the saving smaller.**
- The step minutes are assumptions. With 10 minutes before and 5 after, the saving would be 5.8 minutes (58%).
- Handed-over cases still need staff, and night staff answered handovers after a median of 42 simulated minutes.
- 84% of cases are handed over because the A8 matrix requires it, not because the agent cannot handle them
  (`IMPROVEMENT_PLAN.md`).
