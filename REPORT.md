# Norwegian deal discovery: feasibility report

Investigation date: 30 November 2026. Nothing was bought, no paid calls were made, nothing was deployed.

## 1. Bottom line

**Feasible, cheap and fairly small, as long as you rent the data instead of building it.**

- The data problem is solved by Prisjakt's own data, reached through a reseller (ReefAPI). It offers full price history back to the product's launch (2016 for the Sony XM5), popularity ranks, categories and per-shop offers. Expected cost is roughly **3–7 USD a month**, and the free tier covers the validation phase.
- The analysis can be explained and runs on one small container. A first version is built and gives the right answers on every textbook case, including yours (6000/3000/6000/4000).
- **I have not proven it beats Prisjakt's own deal logic yet.** The only history I could legitimately pull covers 3 months, and Black Friday dominates it. Real validation needs 1–2 years of history, which needs a free ReefAPI key from you.

## 2. Challenging the premise

1. **Most "fake discounts" vanish once you use the market-wide lowest price.** A shop's inflated "before" price only fools you if you compare against that shop. Example: Power listed the Sony WH-1000XM5 "on sale" at 2,790 kr (from 3,790). Prisjakt's market-lowest price had sat around **2,550 kr for three months**, so Power's sale price was 9% *above* normal. Comparing against the market lowest price, not a shop's own price, already handles most of your core problem.
2. **The hard remaining problem is recurring sale cycles, and it needs at least 12 months of history.** With 3 months, every Black Friday price looks like a once-a-year event, because last year's Black Friday is out of view. That is the main failure mode seen in testing (section 6).
3. **You don't need to wait a year for history.** Prisjakt has it, and ReefAPI resells it.
4. **You don't need to invent a popularity metric.** Prisjakt publishes a site-wide and per-category popularity rank for every product. I verified this in its category pages.
5. **"Lowest price" is dirtier than it looks.** Three kinds of pollution showed up in real data:
   - **Mobile operators** (Telia, ICE) list phones and tablets at subscription-tied prices. A "4,990 kr Galaxy S26" or "2,990 kr iPad" set Prisjakt's lowest price for a day.
   - **One-day blips**: Forerunner 265 at 3,194 kr for 1 day, AirPods Max 2 at 4,990 kr for 1 day. They are real or erroneous, but rarely buyable.
   - **Marketplace and minor sellers** (CS MEGASTORE, CDON marketplace, inkClub) set the lowest price most days and jitter by 10–20 kr daily.

## 3. Data sources: what I actually verified

| Source | Verified how | Norwegian coverage | History | Popularity | Cost | Verdict |
|---|---|---|---|---|---|---|
| **Prisjakt (prisjakt.no) pages** | Fetched 28 product pages, the homepage and 1 category page (robots-allowed paths, honest User-Agent, 3 s apart) | Excellent: hundreds of shops, strong product matching | **3 months** embedded in each page. Longer ranges (up to "all", back to 2016) load from an internal endpoint I deliberately did not touch | Yes: `popularity.total` / `inCategory` on category pages | Free | Gold-standard data. Terms ban automated collection without a written agreement, except crawling "in line with robots.txt". Ambiguous at best |
| **ReefAPI (Prisjakt reseller)** | Docs read in full. **Not live-tested** (needs a free key on your account) | Same as Prisjakt (`country=no`) | **Full**: 3m / 6m / 1y / 2y / all. Docs cite the iPhone 16 in Sweden: 351 price changes since Sept 2024 | Category endpoint returns popularity rank | 1,000 free credits, no card. Then 0.67–1.50 USD per 1,000 credits. History 2 cr, category page (24 products) 1 cr, product 1 cr, search 2 cr | **Recommended primary source** |
| **Apify Norm Data scraper** | Listing read | Prisjakt.no supported | 2 years | popularityRank, categoryRank | ~0.028 USD per product incl. history (~10× ReefAPI); 13 users | Backup only |
| **Prisjakten.no** (independent, Bluebox AS) | Live-tested API, MCP server, ~20 product pages | 184 shops, 714k products | **Days to ~5 months** (deepest seen: July 2026). Most items since 23 Nov 2026 | None | Free, keyless, 100 req/min, explicitly allows retrieval with attribution | Legitimate and open, but **weak matching**: one Sony XM5 colour appears as 4–7 separate one-shop entries. Useful as a supplement |
| **Official Prisjakt APIs** | Portal reachable but content not readable here | — | Insights API (subscription) | — | Partner contract | Not realistic for a private person |
| **Affiliate feeds** (Awin, Adtraction etc.) | Not tested (needs a publisher account with a website) | Patchy; unclear for Elkjøp and Power | **None**: current prices only | None | Free | Not worth it: no history, and you'd rebuild product matching yourself |
| **Direct retailer scraping** | Not tested | Your choice | Only from day one | None | Free | Most maintenance, least value |

## 4. Recommended data approach

**ReefAPI for history and popularity, your own nightly snapshots on top.** Prisjakten.no is the free fallback.

- **One-off backfill**: full price history for each tracked product (2 credits each).
- **Nightly**: category pages (1 credit per 24 products) give today's lowest price plus popularity for the whole tracked catalogue. Append to your own database, so history is not re-pulled.
- **On demand**: search and history pulls for products you look up.

Cost for ~1,500 tracked products across ~40 categories:

| Item | Credits | USD |
|---|---|---|
| Backfill 1,500 full histories | 3,000 one-off | **~3** (first 1,000 credits free) |
| Nightly refresh, ~160 category pages | ~4,800 / month | **3–7 / month** |
| Lookups (~10/day) | ~600 / month | ~1 / month |

**Free alternative**, not recommended as the base: fetch Prisjakt category and product pages yourself within robots.txt. You'd get 3 months of history right away and build your own long history over time. The risks are Prisjakt's terms, possible blocking, and breakage whenever they change their pages.

## 5. The analysis method

Input: a daily series of the market-lowest price, after removing operator shops. Every number is shown to you, not just a score.

| Signal | What it answers |
|---|---|
| **Share of days at or below today's price** (past year, current sale excluded) | "How often has it been this cheap?" This is the core metric. A plain median over daily data is already time-weighted |
| **Typical price** (median) and **sale floor** (10th percentile) | Robust reference points. A 1-day blip cannot move them |
| **Recurrence**: how many separate times it reached this price, and how long ago | "Will this come around again?" |
| **Current run length** | Days the price has already held. **≥45 days counts as a permanent price cut**, not a sale |
| **Lifecycle drift** (robust trend) | For depreciating products, compare against the trend line, not a stale median |
| **Blip detection** | A record low that lasted ≤3 days and sits well below the sale floor is flagged as unrepresentative |
| **Confidence** | Low under 150 days, medium under 300, high from 300 days up. **A full year is needed to see seasonal sales** |

Verdicts: **EXCEPTIONAL** (below every previous price, ≥8% under typical) · **GOOD** (cheaper than ≥93% of days, ≥7% under typical) · **FAIR-SALE** (discounted, but a level it has hit before) · **NORMAL** · **ABOVE-NORMAL** · **INSUFFICIENT**.

## 6. Experiments

The exploratory and evaluation groups were separate. I designed the method on 12 products and synthetic cases, froze it, then ran the 15 held-back products once. The one exception is the operator filter, added after the held-back run exposed the problem. The verdicts did not change. Full output is in `experiment_output_final.txt`.

### Synthetic logic checks (constructed series, not real data)

| Scenario | Shop banner | Proposed verdict |
|---|---|---|
| Your example: 6000 regular, 3-week sales to 3000 twice a year, now 4000 | −33% | **FAIR-SALE**: "at or below this on 12% of days, reached 2× before, last 44 days ago" |
| Stable 6000 for two years, now 4000 | −33% | **EXCEPTIONAL**: "cheapest in 363 days" |
| Depreciating product, today on the trend line | −2% | **NORMAL** (30-day-low rule wrongly says +11% *more expensive*) |
| Same, today 15% below trend | −17% | **EXCEPTIONAL** |
| Stable 5000 with a one-day 2500 pricing error, now 4300 | −14% | **EXCEPTIONAL**: the 2500 blip did not spoil it |
| Raised to 6500 for 3 weeks, then "sale" back to normal 5000 | −23% | **NORMAL**: "at or below this on 94% of days" |

### Real products (Prisjakt market-lowest price, 90 days to 30 Nov 2026)

Where it works:
- **Sony WH-1000XM5 at 2,490 kr**: banner says −13%, verdict **NORMAL** (+3% vs typical 2,564 kr). Prisjakt's lowest price actually *rose* during Black Friday week.
- **AirPods 4 ANC at 1,549 kr**: banner says −11%, verdict **NORMAL** ("reached this level 2× before, last 1 day ago").
- **Sage Risotto Plus**: "held this price for 68 days: this is the regular price now".
- **Nintendo Switch 2 at 5,669 kr**: **NORMAL**, correctly ignoring a 10% banner.

Where it fails, or can't know:
- **10 of 15 held-back products came out EXCEPTIONAL on Black Friday** (Dreame X50/X60, Fenix 8, Galaxy S26, Roborock Saros 20, etc.). They are all correctly marked low confidence, but with 90 days the method cannot see whether last Black Friday was just as cheap. **This is the central open question, and only longer history settles it.**
- **Trend estimates from 70–80 days are noisy.** Dreame X60 showed a spurious "+24% per 90 days" drift that inflated its reference price. Fix planned: only apply the trend when it points down and at least 180 days exist.

### Backtest (each day flagged as a deal: was it beaten by >3% within 30 days?)

| Method | Design group (12) | Held-back group (15) |
|---|---|---|
| Shop banner ≥10% | 31% beaten | 56% |
| vs 30-day low ≥5% (EU-style) | 38% (8 days flagged) | 27% (11 days) |
| Prisjakt-like trend ≥5% | 51% | 58% |
| **Proposed (GOOD/EXCEPTIONAL)** | 58% | **20%** |

**Inconclusive.** Black Friday beat 73–80% of all days in the window, so this mostly measures "did a method flag days before Black Friday". It is a promising signal on the held-back group, not evidence.

## 6b. Data reliability and freshness test (30 Nov to 1 Dec 2026)

Ground truth: the shops' own product pages (Power, Elkjøp), read directly, compared with ReefAPI and Prisjakt's own pages.

| Test | Result |
|---|---|
| Current prices, ReefAPI vs shop page | 46 of 47 exact; the miss was a variant (colour/size) mismatch |
| Stock status | Agreed except one shop listing the same console twice |
| Prisjakt app screenshot vs ReefAPI 3 min earlier | Identical prices, shipping, "before" prices, rating, category rank |
| Price history vs Prisjakt pages | 440 of 451 points (97.6%); history back to launch (2022 for Sony XM5) |
| Popularity rank vs Prisjakt category page | Ranks 1 to 24 identical |
| API reliability | 350 of 350 calls succeeded, about 1 s each, always live (no cache) |
| 12 h with no price changes (46 listings, every 30 min) | Never a false difference |
| Midnight Cyber Monday reversal: 38 shop price rises | 37 of 38 reached Prisjakt; Power about 1 h, most Elkjøp about 1 to 1.5 h (bounds: 29 to 96 min) |
| ReefAPI vs Prisjakt page after catch-up | Identical; ReefAPI adds no delay of its own |

Findings the app must handle:
- **Delay of about 1 to 1.5 hours** behind the shops. Fine for deal discovery, not for flash sales measured in minutes.
- **ReefAPI's offer list shows one offer per shop**, normally the cheapest colour or size. Three "disagreements" were this, not stale data. Variant-exact prices need Prisjakt's own product page (robots-allowed, free).
- **Membership-club prices** (Elkjøp kundeklubb) appear as the shop's price; Prisjakt flags them, the app should label them.
- One duplicate shop listing (same console listed twice by Elkjøp) never matched cleanly.

Verdict: **the data is accurate and updates within about 1.5 hours.** ReefAPI is a sound primary source. Credits used for all testing: about 385 of the 1,000 free.

## 6c. Year-long validation on full histories (1 Dec 2026)

The 10 most popular products in 12 Prisjakt categories, full ReefAPI history (120 products, 240 credits). 85 had at least 400 days of history. The method was **frozen** on the earlier 3-month data, so this is a clean out-of-sample test. Every 2nd day from Jun 2025 to Oct 2026 was scored (16,125 product-days).

| Method | Days flagged as deal | Beaten >3% within 30 d | Within 90 d | Median overpay vs best price in next 90 d |
|---|---|---|---|---|
| Buying on a random day (base rate) | all | 39% | 61% | |
| Shop banner (>=10% off 30-day high) | 3,530 | 28% | 46% | 1.4% |
| EU 30-day-low rule (>=5%) | 132 | 24% | 40% | 0.3% |
| Prisjakt-like trend (>=5%) | 2,747 | 26% | 45% | 1.8% |
| **This method (GOOD or EXCEPTIONAL)** | 1,471 | **22%** | **36%** | **0.0%** |

- Product-level bootstrap: the method beats the base rate by 10 to 24 percentage points (95% interval).
- **Black Friday 2025:** days it flagged were beaten within 90 days only 16% of the time, against 36 to 38% for the banner and trend rules.
- **Weak spots:** seasonal products (advent calendars: 11 flagged days, 91% beaten, because prices collapse after December), and fast-depreciating categories like running shoes (43% beaten, though the base rate there is 77%). The app needs a seasonal-product rule.
- Excluding membership-only prices changes nothing (0.3% of history points).

## 6d. Version 1 built (1 Dec 2026)

The app is in `app/` (see its README for Unraid install). Tested: 6 logic tests pass; every page loads in the Docker
image running as Unraid's user 99:100; a live refresh of one category fetched 2 pages (48 products) and 6 histories,
and the credit cap stopped it cleanly at 14 of 15 credits. Two additions since validation, both checked on the
year-long data: a **seasonal rule** (downgrades a deal when the price fell 10%+ in the month after this date last year)
and a **junk-price cleaner** (ignores days far below the surrounding 2-month median, e.g. a 299 kr offer on 2,500 kr
headphones). Together: flagged deals beaten within 30 days 20.4%, against 21.6% for the frozen method and 39% base rate.

## 6e. Free mode, no running cost (1 Dec 2026)

At the user's request the app no longer needs a paid data source. Updates read Prisjakt's public category pages
(44 most popular products each, popularity rank, lowest price) and product pages (3 months of history with shops,
every current offer), both allowed by prisjakt.no/robots.txt, one request every 3 s, once a night. The app stores
its own daily record, so history grows by itself. ReefAPI is now an optional button for a product's full
multi-year history (2 prepaid credits).

| Verdict quality (85 products, Jun 2025 to Oct 2026) | Flagged deals beaten >3% within 30 days |
|---|---|
| Full history | 20.4% |
| Only the last 3 months (free mode at first) | 22.4% |
| Random day | 39% |

"Exceptional" was less reliable on 3 months (18% vs 11.5% beaten), so it now needs 6 months of history; until then
the top rating is "Good deal". Tested: 2 categories (78 products) updated with zero paid calls in 5 minutes; every
product page loads; the Docker image works from an empty data folder with no key. Risk: if Prisjakt changes its
page layout, updates fail until the page reader is adjusted.

## 7. Limitations and open questions

1. **Long-history validation is pending.** It needs a ReefAPI key (free tier: about 400 two-year histories).
2. **Dependence on Prisjakt's data via a reseller.** ReefAPI scrapes Prisjakt. For personal use the practical risk is the service changing or disappearing, not legal action. Your own nightly snapshots reduce that dependence over time.
3. **Shop trust.** The lowest price is often set by marketplace or obscure sellers. Prisjakt's history gives only the overall lowest price and the shop that set it, not the second-cheapest, so filtering a shop out is an approximation.
4. **Shipping is excluded** from history prices (Prisjakt's chart excludes it too).
5. **Variants.** Prisjakt's chart follows "the cheapest variant", so colour or size switches can masquerade as price changes.
6. **Prisjakten.no matching** is too fragmented to use as the main source without heavy cleanup.

## 8. Recommended first version

A single Docker container on Unraid: **Python (FastAPI) + SQLite + a built-in nightly job**, with server-rendered pages (HTMX) and a small chart library. No Postgres, no Redis, no separate front-end build.

Pages:
1. **Deals**: verdict filter, minimum % under typical, confidence, category, popularity, "exclude marketplace/operator shops", sorting by score, popularity or kroner saved. Every row shows its one-line reason.
2. **Popular**: by category, with the current verdict alongside.
3. **Product**: chart with typical price and sale floor bands, the full explanation, cheapest shops, links to the shop and to Prisjakt.
4. **Search**: look up anything, and its history is fetched on first view.

Out of scope for v1: price alerts, accounts, mobile app, scraping shops directly.

## 9. Roadmap

| Step | What | Effort |
|---|---|---|
| **0. Validate** (needs your key) | Pull 2-year history for ~150 products across categories. Run a proper year-long backtest including Black Friday 2025, tune thresholds, fix the trend rule | 1 session |
| **1. Data layer** | ReefAPI client, SQLite schema, backfill, nightly refresh, shop exclusion list | 1 session |
| **2. App** | The four pages above, Docker image, Unraid template | 1–2 sessions |
| **3. Polish** | Watchlist with alerts via ntfy or Discord, per-shop trust settings, prisjakten.no fallback for shop links | Optional |

## 10. Decisions for you

1. **Data route.** Recommended: **ReefAPI**, about 3–7 USD a month, most reliable and least maintenance. The alternatives are self-fetching Prisjakt pages (free, grey area, fragile) or prisjakten.no only (free and legitimate, but thin history).
2. **Create a free ReefAPI key** (no card) so validation can run on real long histories. I can then request it through a secure form; you never paste it in chat.
3. **Categories.** Which ones matter (electronics only, or also sport, home, kitchen)? It sets the catalogue size and the cost.
4. **Shop trust.** Default: exclude mobile operators always, and offer a toggle for marketplace sellers. Or would you rather only see a list of shops you'd actually buy from?
