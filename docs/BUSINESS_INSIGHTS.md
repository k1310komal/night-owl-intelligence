# Zippto Night Owl — AI Business Insights & Scenarios (Phase 7)

All insights below are computed deterministically from verified Phase 2–4 outputs and the live database mirror (`database/zippto_mirror.sqlite`). Each insight separates **Finding**, **Supporting Evidence**, **Business Impact**, **Suggested Action**, and **Limitation**.

## Executive Verdict
**`CONDITIONAL CONTINUE — MODIFY UNIT ECONOMICS BEFORE SCALING`** (`Mixed Evidence`)

Night Owl loses **₹631,513.38 (`-₹21.52/order`)** across 29,343 delivered post-launch night orders and 896 store-nights. Unconditional free delivery boosted orders/user by `+14.85%` (p=0.0) but faded from `+22.37%` (W1–W4) to `+7.46%` (W5–W8) and lowered pre-store CM/assigned user by **`₹12.48` (p=0.0)**. Strong customer repeat (`85.72%`) and daytime overlap (`86.31%`), plus near-breakeven Bengaluru (`-₹1.77/order`) and profitable `00:00–01:00 IST` (`+₹6.90/order`), justify targeted restructuring over blind shutdown or expansion.

## 9 Structured Business Insights
1. **P7-INS-01 · City Profitability (Best):** Bengaluru is closest to breakeven at **`-₹1.77/order`** (`-₹17,815.80` across 10,070 orders), outperforming Hyderabad by `₹50.37/order`. *Action:* Prioritize Bengaluru (and Mumbai at `-₹9.41/order`). *Limitation:* All 4 cities remain negative after fixed store costs.
2. **P7-INS-02 · City Profitability (Worst):** Hyderabad loses **`-₹52.14/order`** (`-₹263,895.88`, 41.8% of total night losses on 17.2% of orders). *Action:* Consolidate Hyderabad/Gurugram hubs from 4 stores to 2 high-density hubs or shorten night hours. *Limitation:* Assumes manageable spillover SLA impact.
3. **P7-INS-03 · Night Demand Growth:** Post-launch demand moved **`-10.34%`** from W1 (`3,946`) to W8 (`3,538`), sitting **+44.2% below** the `47.22` orders/store-night breakeven level. *Action:* Freeze new night store launches until existing throughput nears ~47/night. *Limitation:* 8-week window excludes long-term seasonality.
4. **P7-INS-04 · Weakest Operating Hours:** `00:00–01:00 IST` is profitable (**`+₹6.90/order`**, `₹84,757.63`) while `03:00–04:00 IST` loses **`-₹124.64/order`** (`-₹369,294.38`). *Action:* Test closing low-density stores at `02:00 IST` or applying late-night MOV/surge fees. *Limitation:* Uses equal 25%/hour fixed-cost allocation.
5. **P7-INS-05 · Main Cost Drivers:** Fixed store costs (`₹2,060,800`, 51.9%) + rider payouts (`₹1,701,894`, 42.9%) = **~94.8%** of total operating cost (`₹3,968,095`); packaging is `5.2%` (`₹205,401`). *Action:* Pilot rider order batching and rationalize low-density store-nights. *Limitation:* Shift-level rider hours are not in the dataset.
6. **P7-INS-06 · Customer Repeat & Overlap:** **`85.72%`** night repeat rate, **`86.31%`** daytime overlap; repeat buyers drive **`95.71%`** of night GMV. *Action:* Cross-sell high-frequency daytime users in Bengaluru/Mumbai instead of broad subsidies. *Limitation:* Cannibalization of daytime baskets is unobserved.
7. **P7-INS-07 · Free-Delivery Experiment:** Volume lifted `+14.85%` (`0.7467` vs `0.6501`, `p=0.0`), CM/user fell **`-₹12.48`** (`p=0.0`), novelty faded W1–W4 (`+22.37%`) → W5–W8 (`+7.46%`). *Action:* Replace unconditional ₹0 delivery with a conditional `₹599–₹699` minimum order threshold. *Limitation:* Static fee-removal simulation ignores churn elasticity.
8. **P7-INS-08 · 4-Week Demand Forecast:** Next 28 days projected at **`13,926` orders** (Holt-Winters Seasonal ETS, holdout RMSE `22.29`, MAPE `3.27%`, 90% CI `12,371–15,480`). *Action:* Staff against ~497/day baseline plus weekend upper bound. *Limitation:* Assumes stable pricing and policy.
9. **P7-INS-09 · Profitability Risks:** Night refund rate is **`2.72%` vs Day `1.81%`** despite stronger on-time SLA (`80.31%` vs `66.58%`); `+20%` rider cost worsens CM by `₹340,378.80`. *Action:* Audit late-night packing/inventory errors and cap subsidies. *Limitation:* Refund reason codes are unavailable.

## Key Hypothetical Scenario Summary (NOT Actual Outcomes)
| Scenario | Orders | Exp. Revenue | Total Cost | Night CM | CM / Order |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Actual Baseline** | 29,343 | ₹3,336,582 | ₹3,968,095 | **-₹631,513** | **-₹21.52** |
| Rider Cost +10% | 29,343 | ₹3,336,582 | ₹4,138,284 | -₹801,703 | -₹27.32 |
| Rider Cost +15% | 29,343 | ₹3,336,582 | ₹4,223,379 | -₹886,797 | -₹30.22 |
| Rider Cost +20% | 29,343 | ₹3,336,582 | ₹4,308,474 | -₹971,892 | -₹33.12 |
| Night Orders +20% | 35,212 | ₹4,003,898 | ₹4,349,554 | -₹345,656 | -₹9.82 |
| Night Orders -20% | 23,474 | ₹2,669,265 | ₹3,586,636 | -₹917,371 | -₹39.08 |
| Eliminate Free Delivery (₹25 on 100%) | 29,343 | ₹3,730,432 | ₹3,968,095 | -₹237,663 | -₹8.10 |
| Full Free Delivery (₹0 on 100%) | 29,343 | ₹2,996,857 | ₹3,968,095 | -₹971,238 | -₹33.10 |

*Note:* Non-baseline rows are hypothetical simulations assuming zero demand elasticity for fee changes and proportional variable costs for volume changes.
