from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional
from urllib.parse import urljoin
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "Novinky.cz",
    "base_url": "https://www.novinky.cz/",
    "use_stealth": True, 
    "resource_blocking": True, 
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "locale": "cs-CZ"
}

async def _handle_consent(page):
    try:
        btn = page.locator('button.szn-cmp-dialog__button--agree, button:has-text("Souhlasím")').first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(1)
    except: pass

def _clean_text(s: str) -> str:
    if not s: return ""
    return re.sub(r"\s+", " ", s).strip().strip('"').strip("'").strip("„").strip("“")

async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        for _ in range(3):
            await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            await asyncio.sleep(1.0)
        
        soup = BeautifulSoup(await page.content(), 'html.parser')
        for link in soup.select('a[href]'):
            href = link.get('href')
            if href:
                full_url = urljoin(SCRAPER_CONFIG["base_url"], href)
                if full_url.startswith("https://www.novinky.cz/clanek/") and "/clanek/vtipy-" not in full_url:
                    unique_urls.add(full_url.split('#')[0].split('?')[0])
    except Exception: pass
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        response = await page.request.get(url, headers={"User-Agent": SCRAPER_CONFIG["user_agent"]})
        if response.status == 403: return None
        
        html = await response.text()
        soup = BeautifulSoup(html, 'html.parser')

        title_el = soup.select_one('div[data-dot="ogm-article-header"] h1') or soup.find('h1')
        title_text = _clean_text(title_el.get_text()) if title_el else "NOT FOUND"
        if "Něco nám brání" in title_text: return None

        # Content Logic: Merge perex into body
        perex_el = soup.select_one('.mol-perex')
        perex_text = _clean_text(perex_el.get_text()) if perex_el else ""

        body_text = ""
        rich_content = soup.select_one('div.ogm-content__richContent')
        if not rich_content: rich_content = soup.find('main')
        if rich_content:
            blocks = rich_content.find_all(['p', 'h2', 'h3'])
            if blocks:
                body_text = "\n\n".join([_clean_text(b.get_text()) for b in blocks if _clean_text(b.get_text())])
            else:
                body_text = _clean_text(rich_content.get_text(separator='\n'))

        from .base_scraper import merge_perex_body
        full_content = merge_perex_body(perex_text, body_text)

        # Metadata & Date
        author = "Novinky"
        auth_el = soup.select_one('div[data-dot="mol-author_names"]')
        if auth_el: author = _clean_text(auth_el.get_text())
        
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
        date_el = soup.select_one('div[data-dot="ogm-date-of-publication"] time') or soup.select_one('time.mol-formatted-date')

        if date_el and date_el.get('datetime'):
            try:
                raw_dt = date_el['datetime'].strip().replace("T", " ").replace("Z", "").split("+")[0].split(".")[0].strip()
                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                if (now - timedelta(days=5*365)) <= dt_obj <= (now + timedelta(days=1)):
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except: pass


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
            "title": title_text,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }
    except Exception: return None