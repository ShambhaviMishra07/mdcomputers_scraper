#!/usr/bin/env python3
"""
mdcomputers_scraper.py

Scrapes product listings from mdcomputers.in search results for a given
search term and saves them to CSV / JSON.

Usage:
    python scraper.py "external harddrive"
    python scraper.py "external harddrive" --pages 3 --out results.csv
"""

import argparse
import csv
import json
import re
import sys
import time
from dataclasses import dataclass, asdict
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://mdcomputers.in/"
SEARCH_ROUTE = "product/search"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass
class Product:
    name: str
    price_current: str
    price_old: str
    discount_pct: str
    url: str
    image_url: str
    page: int


def build_search_url(term: str, page: int = 1) -> str:
    params = {
        "route": SEARCH_ROUTE,
        "search": term,
    }

    if page > 1:
        params["page"] = page

    return f"{BASE_URL}?{urlencode(params)}"


def fetch_page(
    url: str,
    session: requests.Session,
    retries: int = 3,
    timeout: int = 15,
) -> str:
    last_exc = None

    for attempt in range(1, retries + 1):
        try:
            resp = session.get(
                url,
                headers=HEADERS,
                timeout=timeout,
            )
            resp.raise_for_status()
            return resp.text

        except requests.RequestException as exc:
            last_exc = exc
            wait = 2 * attempt

            print(
                f"  request failed ({exc}); retrying in {wait}s...",
                file=sys.stderr,
            )

            time.sleep(wait)

    raise RuntimeError(
        f"Failed to fetch {url} after {retries} attempts"
    ) from last_exc


def _clean_price(text: str) -> str:
    if not text:
        return ""

    match = re.search(
        r"₹\s?[\d,]+(?:\.\d+)?",
        text,
    )

    if match:
        return match.group(0).replace(" ", "")

    return text.strip()


def parse_products(html: str, page: int) -> list[Product]:
    soup = BeautifulSoup(html, "html.parser")
    products: list[Product] = []

    containers = soup.select(
        """
        .product-layout,
        .product-thumb,
        .product-item,
        .product-card,
        .product-grid-item,
        .product
        """
    )

    if not containers:
        print(
            "  primary selectors matched nothing; using link-based fallback",
            file=sys.stderr,
        )

        seen_urls = set()

        for a in soup.find_all("a", href=True):
            href = a["href"]

            if "/product/" not in href:
                continue

            if href in seen_urls:
                continue

            seen_urls.add(href)

            name = (
                a.get_text(strip=True)
                or (
                    a.img.get("alt", "")
                    if a.img
                    else ""
                )
            )

            if not name:
                continue

            parent = a.find_parent()

            parent_text = (
                parent.get_text(" ", strip=True)
                if parent
                else ""
            )

            prices = re.findall(
                r"₹\s?[\d,]+(?:\.\d+)?",
                parent_text,
            )

            price_current = prices[-1] if prices else ""
            price_old = prices[0] if len(prices) > 1 else ""

            image_url = ""

            if a.img:
                image_url = (
                    a.img.get("src")
                    or a.img.get("data-src")
                    or ""
                )

            products.append(
                Product(
                    name=name,
                    price_current=price_current,
                    price_old=price_old,
                    discount_pct="",
                    url=(
                        href
                        if href.startswith("http")
                        else BASE_URL.rstrip("/") + href
                    ),
                    image_url=image_url,
                    page=page,
                )
            )

        return products

    for c in containers:
        name_tag = c.select_one(
            """
            h4 a,
            h3 a,
            .product-entities-title a,
            .caption a,
            .product-name a,
            a.product-title
            """
        )

        if not name_tag:
            name_tag = c.find("a", href=True)

        name = (
            name_tag.get_text(strip=True)
            if name_tag
            else ""
        )

        url = (
            name_tag.get("href", "")
            if name_tag
            else ""
        )

        price_current_tag = c.select_one(
            ".price .ins, .ins"
        )

        price_old_tag = c.select_one(
            ".price .del, .del"
        )

        price_current = (
            _clean_price(
                price_current_tag.get_text(
                    " ",
                    strip=True,
                )
            )
            if price_current_tag
            else ""
        )

        price_old = (
            _clean_price(
                price_old_tag.get_text(
                    " ",
                    strip=True,
                )
            )
            if price_old_tag
            else ""
        )

        if not price_current:
            price_block = c.select_one(".price")

            if price_block:
                prices = re.findall(
                    r"₹\s?[\d,]+(?:\.\d+)?",
                    price_block.get_text(
                        " ",
                        strip=True,
                    ),
                )

                if prices:
                    price_current = prices[-1]

                if len(prices) > 1:
                    price_old = prices[0]

        discount_match = re.search(
            r"-?\d{1,3}%",
            c.get_text(" ", strip=True),
        )

        discount_pct = (
            discount_match.group(0)
            if discount_match
            else ""
        )

        img_tag = c.find("img")

        image_url = ""

        if img_tag:
            image_url = (
                img_tag.get("src")
                or img_tag.get("data-src")
                or ""
            )

        if not name:
            continue

        products.append(
            Product(
                name=name,
                price_current=price_current,
                price_old=price_old,
                discount_pct=discount_pct,
                url=url,
                image_url=image_url,
                page=page,
            )
        )

    return products


def scrape(
    term: str,
    max_pages: int = 3,
    delay: float = 1.5,
) -> list[Product]:
    session = requests.Session()
    all_products: list[Product] = []

    for page in range(1, max_pages + 1):
        url = build_search_url(term, page)

        print(f"Fetching page {page}: {url}")

        html = fetch_page(url, session)

        page_products = parse_products(
            html,
            page,
        )

        if not page_products:
            print(
                f"  no products found on page {page}; stopping pagination"
            )
            break

        print(
            f"  found {len(page_products)} products"
        )

        all_products.extend(page_products)

        if page < max_pages:
            time.sleep(delay)

    return all_products


def save_csv(
    products: list[Product],
    path: str,
) -> None:
    if not products:
        print("Nothing to save.")
        return

    with open(
        path,
        "w",
        newline="",
        encoding="utf-8",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(
                asdict(products[0]).keys()
            ),
        )

        writer.writeheader()

        for p in products:
            writer.writerow(asdict(p))

    print(
        f"Saved {len(products)} products to {path}"
    )


def save_json(
    products: list[Product],
    path: str,
) -> None:
    with open(
        path,
        "w",
        encoding="utf-8",
    ) as f:
        json.dump(
            [asdict(p) for p in products],
            f,
            ensure_ascii=False,
            indent=2,
        )

    print(
        f"Saved {len(products)} products to {path}"
    )


def main():
    parser = argparse.ArgumentParser(
        description="Scrape product listings from mdcomputers.in"
    )

    parser.add_argument(
        "term",
        help="Search term",
    )

    parser.add_argument(
        "--pages",
        type=int,
        default=3,
        help="Maximum pages to scrape",
    )

    parser.add_argument(
        "--out",
        default="results.csv",
        help="Output CSV or JSON file",
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Delay between requests",
    )

    args = parser.parse_args()

    products = scrape(
        args.term,
        max_pages=args.pages,
        delay=args.delay,
    )

    if args.out.lower().endswith(".json"):
        save_json(products, args.out)
    else:
        save_csv(products, args.out)


if __name__ == "__main__":
    main()