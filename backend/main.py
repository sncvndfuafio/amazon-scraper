# backend/main.py
import os
import time
import random
import json
import logging
from typing import Optional, List, Dict
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from bs4 import BeautifulSoup
import requests
from requests.exceptions import RequestException

# -------------------------
# Basic config & logging
# -------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Amazon Scraper (with rotating proxies)")


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


BASE_URL = "https://www.amazon.com/s"

# -------------------------
# Proxy + UA configuration
# -------------------------
# Provide proxies via env var PROXIES (comma separated)
# OR create a file backend/proxies.txt with each proxy on its own line.
# Proxy format: http://user:pass@host:port  OR  http://host:port
PROXIES_ENV = os.getenv("PROXIES", "")  # e.g. "http://u:p@1.2.3.4:8000,http://5.6.7.8:8080"
PROXY_FILE = os.path.join(os.path.dirname(__file__), "proxies.txt")

# User-agent rotation list (short sample; add more)
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.1 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:131.0) Gecko/20100101 Firefox/131.0",
]

# Internal state for proxy health
_proxy_pool: List[str] = []
_bad_proxies: Dict[str, float] = {}  # proxy -> retry_after_timestamp

# -------------------------
# Helpers for proxies
# -------------------------
def load_proxies() -> List[str]:
    proxies = []
    if PROXIES_ENV:
        proxies = [p.strip() for p in PROXIES_ENV.split(",") if p.strip()]
    if os.path.exists(PROXY_FILE):
        with open(PROXY_FILE, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s:
                    proxies.append(s)
    # normalize -> ensure proper schema present (http://)
    normalized = []
    for p in proxies:
        if p.startswith("http://") or p.startswith("https://"):
            normalized.append(p)
        else:
            normalized.append("http://" + p)
    return normalized

def refresh_proxy_pool():
    global _proxy_pool, _bad_proxies
    all_proxies = load_proxies()
    now = time.time()
    # filter out bad proxies whose retry time hasn't passed
    good = []
    for p in all_proxies:
        retry_ts = _bad_proxies.get(p)
        if retry_ts and retry_ts > now:
            continue
        good.append(p)
    if not good:
        logger.warning("No healthy proxies available. Proxy pool empty.")
    _proxy_pool = list(good)
    random.shuffle(_proxy_pool)

def mark_bad_proxy(proxy: str, penalty_seconds: int = 300):
    # Temporarily blacklist a proxy for penalty_seconds
    _bad_proxies[proxy] = time.time() + penalty_seconds
    if proxy in _proxy_pool:
        try:
            _proxy_pool.remove(proxy)
        except ValueError:
            pass
    logger.info(f"Marked proxy {proxy} as bad for {penalty_seconds}s")

def get_random_proxy() -> Optional[str]:
    if not _proxy_pool:
        refresh_proxy_pool()
    if not _proxy_pool:
        return None
    return random.choice(_proxy_pool)

# -------------------------
# Request helper with rotation + retries
# -------------------------
def make_request_with_retries(url: str, params: dict = None, max_attempts: int = 6, backoff_base: float = 1.2):
    """
    Try to fetch `url` using rotating proxies and headers.
    Returns requests.Response on success, raises RequestException on failure.
    """
    last_exc = None
    for attempt in range(1, max_attempts + 1):
        ua = random.choice(USER_AGENTS)
        headers = {
            "User-Agent": ua,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Referer": "https://www.google.com/",
        }

        proxy = get_random_proxy()
        proxies = None
        if proxy:
            proxies = {"http": proxy, "https": proxy}
            logger.debug(f"Attempt {attempt}: using proxy {proxy} with UA {ua}")
        else:
            logger.debug(f"Attempt {attempt}: no proxy, using UA {ua}")

        try:
            # short timeout to fail fast on bad proxies; increase if many false positives
            resp = requests.get(url, headers=headers, params=params, proxies=proxies, timeout=12)
            status = resp.status_code
            # If we get 403/429/503 Amazon bot pages, treat as block and try another proxy
            if status in (403, 429, 503):
                logger.warning(f"Blocked (status {status}) on attempt {attempt} (proxy={proxy}).")
                if proxy:
                    mark_bad_proxy(proxy, penalty_seconds=600)  # heavier penalty
                last_exc = RequestException(f"Blocked with status {status}")
                # small jittered sleep then retry
                time.sleep(backoff_base ** attempt + random.random() * 0.5)
                continue

            # trust 200
            if status == 200:
                logger.info(f"Success (200) on attempt {attempt} (proxy={proxy}).")
                return resp

            # other non-200 treat as transient
            logger.warning(f"Unexpected status {status} on attempt {attempt} (proxy={proxy}). Retrying.")
            if proxy:
                mark_bad_proxy(proxy, penalty_seconds=120)
            last_exc = RequestException(f"Unexpected status {status}")
        except RequestException as e:
            logger.warning(f"Request exception on attempt {attempt} with proxy={proxy}: {e}")
            if proxy:
                mark_bad_proxy(proxy, penalty_seconds=180)
            last_exc = e

        # exponential backoff with jitter
        sleep_for = (backoff_base ** attempt) * (0.5 + random.random())
        logger.debug(f"Sleeping for {sleep_for:.2f}s before next attempt.")
        time.sleep(sleep_for)

    raise last_exc or RequestException("Failed after retries")

# -------------------------
# Scraping function (search)
# -------------------------
def parse_search_results(html: str):
    soup = BeautifulSoup(html, "html.parser")
    products = []
    # Amazon uses s-main-slot > s-result-item (data-asin present)
    for item in soup.select(".s-main-slot .s-result-item"):
        # skip sponsored/announcements if no data-asin
        asin = item.get("data-asin")
        if not asin:
            continue

        title_el = item.select_one("h2 a span")
        link_el = item.select_one("h2 a")
        price_el = item.select_one("span.a-offscreen")  # often contains "$123.45"
        rating_el = item.select_one("span.a-icon-alt")
        image_el = item.select_one("img.s-image")

        if not title_el or not link_el:
            continue

        title = title_el.get_text(strip=True)
        url = "https://www.amazon.com" + link_el.get("href")
        price = price_el.get_text(strip=True) if price_el else "Not available"
        rating = rating_el.get_text(strip=True) if rating_el else "No rating"
        image = image_el.get("src") if image_el else None

        products.append({
            "asin": asin,
            "title": title,
            "price": price,
            "rating": rating,
            "image": image,
            "url": url,
        })

    return products

# -------------------------
# API endpoints
# -------------------------
@app.on_event("startup")
def on_startup():
    refresh_proxy_pool()
    logger.info(f"Proxy pool loaded: {_proxy_pool}")

@app.get("/")
def root():
    return {"message": "Amazon scraper with rotating proxies running."}

@app.get("/scrape/")
def scrape(query: str = Query(..., description="search term")):
    if not query or not query.strip():
        return {"error": "query parameter required"}

    params = {"k": query}
    try:
        resp = make_request_with_retries(BASE_URL, params=params, max_attempts=6)
    except Exception as e:
        logger.error(f"All attempts failed fetching search page: {e}")
        return {"error": f"Failed to fetch Amazon search results: {str(e)}"}

    products = parse_search_results(resp.text)
    if not products:
        # give one more attempt without proxies (last resort)
        logger.info("No products parsed. Trying direct request without proxies as last resort.")
        try:
            resp2 = requests.get(BASE_URL, headers={"User-Agent": random.choice(USER_AGENTS)}, params=params, timeout=10)
            if resp2.status_code == 200:
                products = parse_search_results(resp2.text)
        except Exception as e:
            logger.debug("Direct no-proxy attempt failed: " + str(e))

    if not products:
        return {"error": "No products found; Amazon may be blocking requests or markup changed."}

    # limit results for speed
    return {"query": query, "count": len(products), "products": products[:30]}

# -------------------------
# Example helper to add proxies at runtime (optional)
# -------------------------
@app.post("/proxies/add/")
def add_proxy(proxy: str):
    # example: POST /proxies/add/?proxy=http://user:pass@1.2.3.4:8000
    p = proxy.strip()
    if not p:
        return {"error": "empty"}
    if not (p.startswith("http://") or p.startswith("https://")):
        p = "http://" + p
    # append to proxies file
    try:
        with open(PROXY_FILE, "a", encoding="utf-8") as f:
            f.write(p + "\n")
        refresh_proxy_pool()
        return {"ok": True, "proxy": p}
    except Exception as e:
        return {"error": str(e)}
