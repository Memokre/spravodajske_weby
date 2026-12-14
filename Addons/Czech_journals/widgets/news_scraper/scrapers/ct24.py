from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "ČT24",
    "base_url": "https://ct24.ceskatelevize.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

_CT24_DOMAIN = "ct24.ceskatelevize.cz"

_INVALID_CT24_SEGMENTS = [
    "/rubrika/", "/tema/", "/pocasi", "/autor/",
    "/zive", "/podcast", "/tag/"
]


def _is_ct24_article_url(url: str) -> bool:
    if _CT24_DOMAIN not in url:
        return False
    if "/clanek/" not in url:
        return False
    for seg in _INVALID_CT24_SEGMENTS:
        if seg in url:
            return False
    return True


async def _handle_consent(page) -> None:
    try:
        btn = page.locator("button#c-p-bn, button.fc-button.fc-cta-consent")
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

        for _ in range(4):
            await page.mouse.wheel(0, 1600)
            await asyncio.sleep(0.8)

        links = await page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        for link in links:
            if _is_ct24_article_url(link):
                unique_urls.add(link.split("?")[0].split("#")[0])
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls


async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(0.5)
        html = await page.content()
        soup = BeautifulSoup(html, "html.parser")

        title_el = soup.select_one('h1[itemprop="name headline"], h1.article-title, h1')
        title = _clean_text(title_el.get_text()) if title_el else ""
        if not title:
            return None

        author_el = soup.select_one('.article-meta__authors a, [rel="author"], span[itemprop="author"]')
        author = _clean_text(author_el.get_text()) if author_el else "ČT24"

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        date_el = soup.select_one('meta[property="article:published_time"]')
        if date_el and date_el.get("content"):
            raw_dt = date_el["content"].strip()
            try:
                raw_dt = raw_dt.replace("T", " ").replace("Z", "").split("+")[0].split(".")[0].strip()
                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                five_years_ago = now - timedelta(days=5 * 365)
                if five_years_ago <= dt_obj <= (now + timedelta(days=1)):
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except Exception:
                pass

        perex_el = soup.select_one(".article__perex, .article__lead")
        perex_text = _clean_text(perex_el.get_text()) if perex_el else ""

        content_el = soup.select_one(
            "div.article__content, div.offset-lg-1.article__content, "
            "div[class*='article__content'], article"
        )

        if content_el:
            for bad in content_el.select("script, style, nav, footer, .article-strip, .related-articles"):
                bad.decompose()
            blocks = content_el.find_all(["p", "h2", "h3", "li"])
            parts = [_clean_text(b.get_text(" ", strip=True)) for b in blocks]
            body_text = "\n\n".join(p for p in parts if len(p) > 20)
        else:
            body_text = ""

        from .base_scraper import merge_perex_body
        full_content = merge_perex_body(perex_text, body_text)

        if not full_content:
            main_el = soup.select_one("main")
            if main_el:
                for bad in main_el.select("script, style, nav, footer, header"):
                    bad.decompose()
                full_content = _clean_text(main_el.get_text("\n", strip=True))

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
