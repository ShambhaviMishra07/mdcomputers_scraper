# mdcomputers-scraper

Scrapes product name, current price, old/MRP price, discount %, URL, and
image URL from mdcomputers.in search results for a given search term.

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
python scraper.py "external harddrive"
python scraper.py "external harddrive" --pages 5 --out hdd.json
```

Output columns: `name, price_current, price_old, discount_pct, url, image_url, page`

## Known limitations (read before trusting the output)

- **Selectors are a best guess, not verified against live rendered HTML.**
  This was built from a text-extracted view of the search page, not raw
  `<div class="...">` markup. Run it once, check `results.csv`, and if
  rows come back mostly empty, see "If selectors stop working" below.
- **No JavaScript execution.** `requests` fetches static HTML only. If the
  site loads product listings via a JS call after page load, this script
  will get zero results and you'd need Selenium/Playwright instead. The
  page I inspected returned products directly in the initial HTML, which
  suggests it's server-rendered [Likely], but that's not a guarantee for
  every route or filter combination.
- **Legal/ToS risk is on you, not on this script.** Automated scraping of
  a commercial site can violate its Terms of Service regardless of
  technical feasibility. This script doesn't check robots.txt or ToS for
  you. Check `https://mdcomputers.in/robots.txt` and the site's terms
  before running this at any real scale, and don't use scraped data
  commercially without a legal read.
- **Fragile by nature.** Any theme/markup change on the site breaks the
  selectors. This is true of every scraper for every site, not specific
  to this code.

## If selectors stop working

1. Open the search URL in a browser, e.g.
   `https://mdcomputers.in/?route=product/search&search=external+harddrive`
2. Right-click a product card → Inspect.
3. Find the actual container class (something like `product-layout` or
   `product-thumb` in OpenCart themes) and update the `.select(...)` call
   near the top of `parse_products()` in `scraper.py`.
4. Do the same for the price element if `price_current`/`price_old` come
   back empty.

## Rate limiting

The script waits 1.5s between page requests by default (`--delay`). Don't
drop this to 0 — hammering the site increases the odds of being IP-blocked
and is inconsiderate regardless.