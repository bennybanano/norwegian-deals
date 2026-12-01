# Dealfinder

Personal, self-hosted deal finder for Norwegian online shops. It judges today's price against each product's
own price history (from Prisjakt, via ReefAPI), not against the shop's "before" price.

- **Deals**: products worth buying now, with a one-line reason, filters for verdict, % under typical,
  confidence, category, popularity and sorting.
- **Popular**: Prisjakt's popularity ranking per category, with today's verdict.
- **Product**: 2-year chart with typical price and sale floor, full explanation, current shop offers.
- **Search**: your own products for free, all of Prisjakt for 2 credits.

## How the verdict works
Today's price is compared with what the product has actually cost, day by day, over the past year:
how rarely it has been this cheap, how far under the typical (median) price it is, whether it is a
recurring sale level, whether the price is drifting down over the product's life, and whether it got much
cheaper in the month after this date last year (seasonal goods). Mobile-operator prices (need a
subscription) and implausible one-off prices are ignored. Validated on 85 popular products over
Jun 2025 to Oct 2026: deals it flags were beaten by more than 3% within 30 days 20% of the time,
against 39% for a random day and 28% for shop sale banners.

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
   - Variable `REEFAPI_KEY` = your key from reefapi.com (mask it)
   - Optional variables: `DAILY_CREDIT_CAP` (400), `MONTHLY_CREDIT_CAP` (5000), `PAGES_PER_CATEGORY` (2),
     `REFRESH_HOUR` (5, Oslo time)
4. Open `http://<server>:8080`, go to **Settings**, press **Run refresh now** once.

Or with Docker Compose: put `REEFAPI_KEY=...` in a `.env` file next to `docker-compose.yml`, then `docker compose up -d --build`.

## Costs (ReefAPI credits)
| What | Credits |
|---|---|
| Nightly: each tracked category page (24 products) | 1 |
| First time a product is seen: full history | 2 |
| Weekly re-check of phones whose lowest price is an operator's | 2 |
| Loading shop offers on a product page | 1 |
| Searching all of Prisjakt / adding a product | 2 / 3 |

The 24 default categories at 2 pages each: ~48 credits a night (~1,450 a month) plus a one-off ~2,300 to
backfill about 1,150 products. Roughly 2–4 USD a month after the first month. Hard caps stop all
spending when reached; usage is shown in the header and under Settings. With the default daily cap the
first backfill takes about 6 nights; raise `DAILY_CREDIT_CAP` to 2500 for the first night to do it at once.

## Data notes
- Prices reach Prisjakt about 1–1.5 hours after a shop changes them (measured on 38 changes).
- The offers list shows one offer per shop, usually its cheapest colour or size.
- "Member price" means the lowest price needs the shop's (free) membership club.
- Data © Prisjakt, retrieved through ReefAPI. For personal use.

## Development
`pip install -r requirements.txt pytest`, `python -m pytest tests`,
`DATA_DIR=./data SCHEDULER=off uvicorn dealfinder.web:app --reload`.
`scripts/seed_from_research.py <file>` loads saved research data without spending credits.
