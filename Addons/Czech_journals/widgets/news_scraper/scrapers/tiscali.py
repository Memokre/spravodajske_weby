from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional
from urllib.parse import urlparse
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "Tiscali",
    "base_url": "https://zpravy.tiscali.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

BOILERPLATE_MARKERS = [
    r'(?m)Pokud potřebujete poradit, napište nám, nebo zavolejte',
]

_TISCALI_DOMAIN = "zpravy.tiscali.cz"

_INVALID_PATH_PREFIXES = [
    "/zpravodajstvi", "/magazin", "/ekonomika", "/sport",
    "/hledani", "/public", "/autor/"
]

_ARTICLE_ID_RE = re.compile(r"-\d{4,}$")


def _is_tiscali_article_url(url: str) -> bool:
    if _TISCALI_DOMAIN not in url:
        return False
    parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    if not path or path == "/":
        return False
    for prefix in _INVALID_PATH_PREFIXES:
        if path.startswith(prefix):
            return False
    if not _ARTICLE_ID_RE.search(path):
        return False
    return True


async def _handle_consent(page):
    try:
        btn = page.locator("button.fc-button.fc-cta-consent.fc-primary-button, button#c-p-bn")
        if await btn.first.is_visible(timeout=3000):
            await btn.first.click()
            await asyncio.sleep(0.5)
    except Exception:
        pass


def _clean_text(s: str) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", s).strip()


async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)

        last_height = await page.evaluate("document.body.scrollHeight")
        same_counter = 0
        scroll_count = 0
        while scroll_count < 12:
            await page.mouse.wheel(0, 2000)
            await asyncio.sleep(1.0)
            new_height = await page.evaluate("document.body.scrollHeight")
            if new_height == last_height:
                same_counter += 1
                if same_counter >= 4:
                    break
            else:
                same_counter = 0
            last_height = new_height
            scroll_count += 1

        links = await page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        for link in links:
            clean = link.split("?")[0].split("#")[0]
            if _is_tiscali_article_url(clean):
                unique_urls.add(clean)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls


async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(0.3)
        html = await page.content()
        soup = BeautifulSoup(html, "html.parser")

        title_el = soup.select_one("h1")
        title = _clean_text(title_el.get_text()) if title_el else ""
        if not title:
            return None

        author_el = soup.select_one('meta[name="twitter:data1"]')
        if author_el and author_el.get("content"):
            author = _clean_text(author_el["content"])
        else:
            author_el2 = soup.select_one('a[data-ga-action="autor"], .author, [rel="author"], span[itemprop="author"]')
            author = _clean_text(author_el2.get_text()) if author_el2 else "Neznámý"

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        for prop in ["article:published_time", "og:published_time", "og:updated_time"]:
            date_el = soup.select_one(f'meta[property="{prop}"]')
            if date_el and date_el.get("content"):
                raw_dt = date_el["content"].strip()
                try:
                    raw_dt = raw_dt.replace("T", " ").replace("Z", "")
                    if "+" in raw_dt:
                        raw_dt = raw_dt.split("+")[0]
                    if "." in raw_dt:
                        raw_dt = raw_dt.split(".")[0]
                    raw_dt = raw_dt.strip()
                    dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                    five_years_ago = now - timedelta(days=5 * 365)
                    if five_years_ago <= dt_obj <= (now + timedelta(days=1)):
                        date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                    break
                except Exception:
                    continue

        perex_el = soup.select_one(".perex, .article-perex, .article__perex")
        perex_text = _clean_text(perex_el.get_text()) if perex_el else ""

        body_el = soup.select_one("div.article-body, #article-content, .article-content, article")

        if body_el:
            for bad in body_el.select("script, style, nav, footer, .related, .reklama, .ad"):
                bad.decompose()
            blocks = body_el.find_all(["p", "h2", "h3", "li"])
            parts = [_clean_text(b.get_text(" ", strip=True)) for b in blocks]
            body_text = "\n\n".join(p for p in parts if len(p) > 20)
        else:
            body_text = ""

        from .base_scraper import merge_perex_body
        full_content = merge_perex_body(perex_text, body_text)

        if len(full_content) < 150:
            return None


        # --- GENERIC AUTHOR FALLBACK ---
        if not author or author == SCRAPER_CONFIG.get("name", author) or author.lower() in ["redakce", "neznámý", "neznámý autor"]:
            # Try robust meta tags
            meta_auth = soup.select_one("meta[name='author'], meta[property='article:author'], meta[name='twitter:creator'], meta[name='cxenseparse:ubt-authors']")
            if meta_auth and meta_auth.get("content"):
                author = meta_auth.get("content").strip()
                # Parse iDnes-style URL authors
                if 'http' in author and 'novinari' in author:
                    author = author.split('/')[-1].split('.')[0].replace('-', ' ').title()
            else:
                # Try generic classes
                gen_el = soup.select_one(".author, .article-author, .author-name, [rel='author'], [itemprop='author'], #zprautor")
                if gen_el:
                    author = gen_el.get_text(separator=' ', strip=True)
                    
        # Clean up empty
        if not author:
            author = SCRAPER_CONFIG.get("name", "Neznámý").replace(".cz", "")
        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None

