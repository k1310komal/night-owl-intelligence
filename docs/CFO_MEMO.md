# Zippto Night Owl — 1-Page CFO Decision Memo

**To:** Chief Financial Officer & Leadership Team  
**From:** Analytics & Experimentation Team  
**Date:** December 25, 2026  
**Subject:** Night Owl (00:00–04:00 IST) Profitability & Free-Delivery Experiment Decision  
**Data Window:** Post-launch Sep 28 – Nov 22, 2026 IST (56 complete nights; 316,981 delivered orders across 16 weeks)

---

## Decision: Conditional Continue — Restructure Before Scaling

**Do not shut down Night Owl, and do not expand to new stores or keep unconditional ₹0 delivery.** Night deliveries currently burn **₹631,513.38 (`-₹21.52/order`)** over 8 weeks, and unconditional free delivery destroyed **₹12.48/user** in pre-store contribution margin while its order lift faded to zero by Week 8. However, **Bengaluru is near breakeven (`-₹1.77/order`)**, **00:00–01:00 IST is already profitable (`+₹6.90/order`)**, and **85.72% of night buyers repeat**, justifying targeted restructuring instead of a blanket shutdown.

---

## Three Pieces of Evidence

### 1. Losses Are Concentrated in Late Hours & Low-Density Cities
- Post-launch night orders (**29,343**, `16.89%` share) generated **₹13,940,154.26 GMV** (AOV **₹475.08** vs Day **₹575.30**) and **₹3,336,581.62** net revenue against **₹3,968,095.00** total cost (`₹2,060,800` fixed store cost, `₹1,701,894` rider payouts, `₹205,401` packaging) → **CM `-₹21.52/order`** (vs Day **`+₹97.17/order`**).
- **By City (CM/order):** Bengaluru **`-₹1.77`** (44.96 ord/store-night) · Mumbai **`-₹9.41`** (40.06) · Gurugram **`-₹50.65`** (23.39) · Hyderabad **`-₹52.14`** (22.59). Hyderabad & Gurugram drive **83.8%** of total losses on **35.1%** of orders.
- **By Hour (equal 25% fixed-cost split):** `00:00–01:00` **`+₹6.90/order`** (`+₹84,758`) · `01:00–02:00` **`-₹10.38`** · `02:00–03:00` **`-₹48.22`** · `03:00–04:00` **`-₹124.64`** (`-₹369,294`). Breakeven throughput is **~47.22 orders/store-night**.

### 2. Free Delivery Lifted Volume Briefly, Faded by Week 8, and Cut Margin
- **Randomisation verified (`n=42,000` assigned users):** `21,098` free-delivery vs `20,902` control (SRM `χ²=0.9147`, `p=0.3389`; pre-treatment orders SMD `-0.0021`, GMV SMD `-0.0061`).
- **Volume vs Margin:** Orders/user rose **`+14.85%`** (`0.7467` vs `0.6501`, 95% CI `[0.0670, 0.1262]`, `p=0.0`), but pre-store CM/user **fell `-₹12.48`** (`₹27.82` vs `₹40.30`, bootstrap 95% CI `[-14.21, -10.79]`, `p=0.0`).
- **Novelty Fade:** Lift dropped from **`+22.37%` in W1–W4** to **`+7.46%` in W5–W8** — **`W1: +36.57%` → `W8: -0.03%`**. Free delivery subsidized existing demand instead of building a durable habit.

### 3. Strong Repeat Habit Exists, but No Daytime Halo & Soft Demand Trend
- **85.72%** of night buyers placed `2+` orders (driving **95.71%** of night GMV), and **86.31%** also ordered during the day.
- **No daytime lift:** Night users averaged **3.44** post-launch day orders vs **3.62** for day-only users (`6.89` vs `7.20` across all 16 weeks); experiment daytime orders were nearly flat (`3.45` free-delivery vs `3.42` control).
- **4-week forecast (Holt-Winters ETS, MAPE `3.27%`):** Next 28 days projected at **13,926 orders** (`~497/day`, 90% CI `12,371–15,480`), down from W1 peak (`3,946`) to W8 (`3,538`, `-10.34%`).

---

## Key Risks & Mitigations

| Risk | Quantified Exposure | Mitigation |
| --- | --- | --- |
| **Fee-removal churn** | Static removal of ₹0 delivery improves CM to `-₹8.10/order` (`-₹237,663`), assuming zero order loss. | Test a **₹599–₹699 minimum-order free-delivery threshold** rather than removing discounts abruptly. |
| **Rider cost inflation** | `+20%` rider payout shock worsens night CM by **`-₹340,378.80`** (`-₹33.12/order`). | Pilot multi-order batching during `00:00–02:00 IST` and cap night surge guarantees. |
| **Elevated night refunds** | Refund rate is **`2.72%` vs Day `1.81%`** despite stronger on-time SLA (`80.31%` vs `66.58%`). | Audit late-night picking/inventory errors (reason codes unavailable in current data). |
| **Short observation window** | 8 weeks cannot prove multi-season habit or rule out holiday/weather shifts. | Re-evaluate cohort retention after 90 days of restructured pricing before any expansion. |

---

## Recommended 30-Day Action Plan
1. **End unconditional ₹0 delivery** → replace with a `₹599–₹699` MOV threshold (A/B test first).
2. **Right-size footprint & hours** → consolidate Hyderabad & Gurugram from 4 stores to 2 high-density hubs; pilot **02:00 IST close** in low-volume stores (eliminating the `-₹369k` `03:00–04:00` drag).
3. **Freeze new night launches** until surviving stores consistently clear **~47 orders/store-night**.
