# Dealfinder

Personal, self-hosted deal finder for Norwegian online shops. It judges today's price against each product's
own price history (from Prisjakt, via ReefAPI), not against the shop's "before" price.

- **Deals**: products worth buying now, with a one-line reason, filters for verdict, % under typical,
  confidence, category, popularity and sorting.
- **Popular**: Prisjakt's popularity ranking per category, with today's verdict.
- **Product**: price chart with typical price and sale floor, full explanation, every shop's current offer.
- **Search**: your own products, or paste any prisjakt.no product link to add it.

**No running cost.** Data comes from Prisjakt's public category and product pages (allowed by prisjakt.no's
robots.txt), read slowly (one page every 3 s) once a night. Each product page carries 3 months of price
history; the app then keeps its own daily record, so the history grows longer every month it runs.
ReefAPI is optional: with a key, a button checks a product against its full multi-year history using
prepaid credits (2 per product, credits never expire, no subscription).

## How the verdict works
Today's price is compared with what the product has actually cost, day by day, over the past year:
how rarely it has been this cheap, how far under the typical (median) price it is, whether it is a
recurring sale level, whether the price is drifting down over the product's life, and whether it got much
cheaper in the month after this date last year (seasonal goods). Mobile-operator prices (need a
subscription) and implausible one-off prices are ignored. Validated on 85 popular products over
Jun 2025 to Oct 2026: deals it flags were beaten by more than 3% within 30 days 20% of the time with full
history and 22% with only 3 months of history, against 39% for a random day and 28% for shop sale banners.
With under 6 months of history the top rating is "Good deal"; "Exceptional" unlocks once the record is longer.

## Install on Unraid
1. Copy this folder to the server, e.g. `/mnt/user/appdata/dealfinder-src`.
2. In the Unraid terminal:
   ```
   cd /mnt/user/appdata/dealfinder-src
   docker build -t dealfinder:latest .
   mkdir -p /mnt/user/appdata/dealfinder && chown 99:100 /mnt/user/appdata/dealfinder
   ```
3. Docker tab → Add Container:
   - Repository `dealfinder:latest`, Network `bridge`, port `8080` → `8080`
   - Path `/data` → `/mnt/user/appdata/dealfinder`
   - Optional variables: `REFRESH_HOUR` (5, Oslo time), `PAGES_PER_CATEGORY` (1 = 44 most popular products),
     `REEFAPI_KEY` (optional, for full-history checks; mask it)
4. Open `http://<server>:8080`, go to **Settings**, press **Update now** once. The first update reads about
   1,000 pages and takes about an hour; it runs in the background. After that it updates itself every night.

Or with Docker Compose: `docker compose up -d --build` (an optional key goes in a `.env` file as `REEFAPI_KEY=...`).

## Costs
Nothing, unless you use the optional full-history button: 2 prepaid ReefAPI credits per product
(1,000 free on signup; credits never expire). Hard caps (`DAILY_CREDIT_CAP` 60, `MONTHLY_CREDIT_CAP` 200)
stop any spending beyond that.

## Data notes
- Prices reach Prisjakt about 1–1.5 hours after a shop changes them (measured on 38 changes).
- If the app is off for more than a few months, the gap is bridged by Prisjakt's 3 months of page history
  when it starts again; anything older than that is not recoverable for free.
- If Prisjakt changes its page layout, updates will fail until the page reader is adjusted (shown under Settings).
- "Member price" means the lowest price needs the shop's (free) membership club.
- Data © Prisjakt. For personal use only.

## Development
`pip install -r requirements.txt pytest`, `python -m pytest tests`,
`DATA_DIR=./data SCHEDULER=off uvicorn dealfinder.web:app --reload`.
`scripts/seed_from_research.py <file>` loads saved research data without spending credits.
