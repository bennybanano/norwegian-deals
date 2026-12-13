# When should a price drop alert?

Data: 120 popular products in 12 categories with full multi-year Prisjakt history (`../validation_histories.json`);
86–90 had enough history to replay, about 235 product-years. Every day is replayed: a rule only sees the past,
the outcome looks 180 days ahead. Alerts fire when a rule turns true, then stay quiet for 30 days unless the price
falls another 5% (as in the app).

**Worth it** (hindsight): in the next 180 days the price never went more than 3% lower, and was at or below
today's price (+2%) on at most 10% of days. Only 4.5% of product-days qualify.

## Findings

| Rule | Alerts per product-year | Worth it | Median saving vs waiting | Big chances caught |
|---|---|---|---|---|
| ≥10% below usual, rarely this low (close to the old rule) | 1.7–2.2 | 25–31% | 10–12% | 51–53% |
| ≥30% below usual, nothing else | 0.68 | 36% | 21% | 26% |
| **≥25% below usual, seen ≤5% of days, routine deep-sale products must beat the year's low** | **0.63** | **40%** | **18%** | **27%** |
| same at 20% (More) | 0.77 | 34% | 15% | 28% |
| same at 30% (Fewer) | 0.43 | 38% | 20% | 17% |

- Size of the drop and rarity matter most. Beating the past-year low on its own misses too many good chances.
- Products that go on deep sale routinely (running shoes: 65% of days had 2+ dips of 25%+ in the past year) flood a
  percentage rule: 7 alerts a year, 20% worth it. Requiring them to beat their past-year low: 3.3 a year, 42%.
- Requiring the low to be beaten by 2% or more made results slightly worse.
- With only 90–180 days of history (most products in the app), the chosen rule holds: 42–46% worth it.
- Results differ between the two halves of products (46% vs 33%): treat precision as roughly 1 in 3 to 1 in 2.

Scripts: `alerts_study.py` (grid), `alerts_study2.py` (frontier, halves, categories), `alerts_study3.py`
(routine-aware variants), `alerts_study4.py` (final rule).
