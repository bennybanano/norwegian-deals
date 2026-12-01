# Dealfinder

Personal, self-hosted deal finder for Norwegian online shops. It judges today's price against each product's
own price history (from Prisjakt, via ReefAPI), not against the shop's "before" price.

- **Today**: rows like Prisjakt's: new deals today, buy now (rare prices), biggest discounts, most popular,
  your lists, and category shortcuts.
- **Categories**: Prisjakt's own tree (e.g. Hjem & husholdning › Rengjøring › Robotstøvsuger), each with
  product count, "good deals" count, brand chips, sorting and filters.
- **Deals / Popular**: image cards with a colour-coded "−20% vs usual" badge, rating, 4-month trend line and chips.
- **Buy or wait?** on every product, tested on past prices (see below).
- **My lists**: track products in named lists with a target price; alerts to your phone (free ntfy app or
  Discord) when one hits your price, becomes a good deal, reaches a new low or drops 5%. Checked every 3 hours.
- **Product**: interactive price chart (1M/3M/6M/1Y/All, touch to read any day), buy-or-wait gauges, every shop's offer.
- **Best value across bundles**: a bundle's included game or accessory is valued at what it costs alone (via the open
  prisjakten.no API), so Switch 2 + a 643 kr game at 6 216 kr counts as 5 573 kr for the console: cheaper than the console
  alone. Marked "Best value", sortable, and the value can be corrected per product.
- **Search**: your own products, or paste any prisjakt.no product link to look it up and track it.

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

## Buy now or wait (how it was tested)
On 85 products with multi-year history, fitted on half and tested on the other half:
- Waiting for a sale in general did **not** save money on average: prices often drift up meanwhile.
- **Wait** is only shown when the price is >3% above usual on a product that goes on sale 3+ times a year, or
  when the model gives >45% chance of a drop and the price is above its typical sale price. When it fired,
  waiting saved 6–7% on average (7.0% in early December), usually within 6 weeks.
- **Buy now** (rarely this cheap): waiting instead would have cost about 1% on average.
- The exact date of the next sale proved unpredictable, so the app shows the *chance* of a sale within 30 days
  (from 5% for products rarely on sale to about 60% for products on sale 8+ times a year) instead of a date.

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
- **Name search across all of Prisjakt** for free (Prisjakt's robots.txt blocks automated search; options to be looked at).
- **Price per unit** for consumables (coffee, batteries) and **used/refurbished** offers as a separate track.
- **Shop trust list**: hide marketplace sellers or shops you never buy from with one tap.
- Installable phone app (PWA) with an icon on the home screen.
- Browse all of Prisjakt's categories (not only tracked ones) and track a category with one tap.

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
