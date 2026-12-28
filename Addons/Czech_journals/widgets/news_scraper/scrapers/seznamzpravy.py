from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "Seznam Zprávy",
    "base_url": "https://www.seznamzpravy.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "locale": "cs-CZ"
}

ARTICLE_PREFIX = "/clanek/"

_INVALID_SEZNAM_SEGMENTS = [
    "/audio", "/podcast", "/video", "/magazin/",
    "/galerie", "/tema/", "/tag/", "/autor/",
    "/audio-podcast/", "/clanek/audio/", "/clanek/podcast/",
    "/clanek/tmbk-",
]

_ARTICLE_ID_RE = re.compile(r"-\d{4,}$")


def _is_seznam_article_url(url: str) -> bool:
    parsed = urlparse(url)
    if "seznamzpravy.cz" not in parsed.netloc:
        return False
    path = parsed.path.rstrip("/")
    if not path.startswith(ARTICLE_PREFIX):
        return False
    for seg in _INVALID_SEZNAM_SEGMENTS:
        if seg in path:
            return False
    if not _ARTICLE_ID_RE.search(path):
        return False
    return True


async def _handle_consent(page) -> None:
    try:
        btn = page.locator(
            'button:has-text("Souhlasím"), button.szn-cmp-dialog__button--agree'
        ).first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(0.7)
    except Exception:
        pass


def _clean_text(s: str) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", s).strip().strip('"').strip("'")


async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)

        for _ in range(5):
            await page.mouse.wheel(0, 1400)
            await asyncio.sleep(0.8)

        soup = BeautifulSoup(await page.content(), "html.parser")
        for a in soup.select("a[href]"):
            href = a.get("href")
            if not href:
                continue
            full_url = urljoin(SCRAPER_CONFIG["base_url"], href)
            u = urlparse(full_url)
            clean_url = u._replace(fragment="", query="").geturl()
            if _is_seznam_article_url(clean_url):
                unique_urls.add(clean_url)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls


# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Navigates to an article and extracts content, merging perex into full_content.
    """
    try:
        response = await page.request.get(url, timeout=30000)
        if response.status >= 400:
            return None
        
        html = await response.text()
        soup = BeautifulSoup(html, "html.parser")

        # TITLE
        h1 = soup.find("h1")
        title = _clean_text(h1.get_text()) if h1 else ""
        if not title:
            return None

        # --- Date Logic (Standardized) ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        date_el = soup.select_one("time[datetime]")
        raw_dt = None
        if date_el and date_el.get("datetime"):
            raw_dt = date_el["datetime"]
        else:
            for prop in ["article:published_time", "og:updated_time"]:
                m = soup.select_one(f'meta[property="{prop}"]')
                if m and m.get("content"):
                    raw_dt = m["content"]
                    break

        if raw_dt:
            try:
                raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "")
                if "+" in raw_dt: raw_dt = raw_dt.split("+")[0]
                if "." in raw_dt: raw_dt = raw_dt.split(".")[0]
                raw_dt = raw_dt.strip()

                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                five_years_ago = now - timedelta(days=5*365)
                if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                    date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                else:
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except Exception:
                pass

        # PEREX extraction
        perex_el = soup.select_one('[data-dot="ogm-article-perex"]') or soup.select_one('.article-perex')
        perex_text = _clean_text(perex_el.get_text()) if perex_el else ""

        # CONTENT extraction
        container = soup.find("article") or soup.find("main")
        if not container:
            return None

        for bad in container.select("script, style, nav, footer, header"):
            bad.decompose()

        blocks = container.find_all(["p", "h2", "h3", "li"])
        parts = [txt for b in blocks if (txt := _clean_text(b.get_text(" ", strip=True))) and len(txt) > 20]
        body_text = "\n\n".join(parts)

        # Merge Perex into full_content
        from .base_scraper import merge_perex_body
        full_content = merge_perex_body(perex_text, body_text)

        # Fallback for JS-rendered content
        if len(full_content) < 200:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await _handle_consent(page)
            if "cmp.seznam.cz" in (page.url or ""):
                return None
            soup = BeautifulSoup(await page.content(), "html.parser")
            container = soup.find("article") or soup.find("main")
            if container:
                blocks = container.find_all(["p", "h2", "h3", "li"])
                full_content = "\n\n".join([_clean_text(b.get_text()) for b in blocks if len(b.get_text()) > 20])

        if len(full_content) < 200:
            return None

        # AUTHOR
        author = SCRAPER_CONFIG["name"]
        auth_el = soup.select_one('meta[name="author"]')
        if auth_el and auth_el.get("content"):
            author = _clean_text(auth_el["content"])

        # Return only the 6 required keys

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