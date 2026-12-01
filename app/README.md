# Dealfinder

Personal, self-hosted deal finder for Norwegian online shops. It judges today's price against each product's
own price history (from Prisjakt, via ReefAPI), not against the shop's "before" price.

- **Deals**: products cheap compared with their own history, as image cards with a colour-coded
  "−20% vs usual" badge, verdict, 4-month trend line and icon chips (lowest in N days, seasonal, member price…).
- **Popular**: Prisjakt's overall popularity ranking (#1 overall first), across all tracked categories.
- **Watchlist**: anything you look up is updated every night, so its history keeps growing.
- **Product**: price chart, why-this-verdict, **other versions and bundles** with the price difference
  (e.g. Switch 2 + Mario Kart World: +1 121 kr), every shop's current offer and stock.
- **Search**: your own products, or paste any prisjakt.no product link to look it up and watch it.
- Every list: sort (deal, % under, kroner saved, popularity, price, rating, newest drop) and filter
  (verdict, category, brand, price range, % under, history length, popularity, in stock, text).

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

## Install on Unraid (SSH only)
```
curl -fsSL https://raw.githubusercontent.com/bennybanano/norwegian-deals/main/app/scripts/install.sh | bash
```
That downloads the code to `/mnt/user/appdata/dealfinder-src`, builds the image, starts the container on the first free port from
8080 (remembered for later updates) with its data in `/mnt/user/appdata/dealfinder`, and starts the first update (about an hour, in the
background). Run the same command again to update. A specific port: put `PORT=8085` in front of `bash`.
Stop and remove: `docker rm -f dealfinder`.

## Costs
Nothing, unless you use the optional full-history button: 2 prepaid ReefAPI credits per product
(1,000 free on signup; credits never expire). Hard caps (`DAILY_CREDIT_CAP` 60, `MONTHLY_CREDIT_CAP` 200)
stop any spending beyond that.

## Roadmap (not built yet)
- **Price alerts** to your phone (ntfy or Discord) when a watched product turns into a good deal.
- **Bundle value**: estimate what the included game or accessory costs alone, and say whether the bundle saves money.
- **Name search across all of Prisjakt** for free (Prisjakt's robots.txt blocks automated search; options to be looked at).
- **Price per unit** for consumables (coffee, batteries) and **used/refurbished** offers as a separate track.
- **Shop trust list**: hide marketplace sellers or shops you never buy from with one tap.
- Installable phone app (PWA) with an icon on the home screen.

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
