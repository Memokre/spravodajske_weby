import asyncio
import traceback
import random
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Novinky.cz",
    "base_url": "https://www.novinky.cz/",
    "use_stealth": True, 
    "resource_blocking": True, 
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page):
    try:
        if "cmp.seznam.cz" in page.url:
             btn = page.locator('button.szn-cmp-dialog__button--agree, button:has-text("Souhlasím")').first
             if await btn.is_visible(timeout=3000):
                 await btn.click()
                 await page.wait_for_url(lambda u: "novinky.cz" in u, timeout=10000)
        else:
             btn = page.locator('button.szn-cmp-dialog__button--agree, button:has-text("Souhlasím")').first
             if await btn.is_visible(timeout=2000):
                 await btn.click()
    except: pass

def _clean_text(s: str) -> str:
    """Normalizes whitespace and strips surrounding literal quotes."""
    if not s:
        return ""
    # Standardizing whitespace and removing common surrounding quote marks
    return re.sub(r"\s+", " ", s).strip().strip('"').strip("'").strip("„").strip("“")

# --- 3. HARVEST FUNCTION ---
async def get_front_page_links(page) -> Set[str]:
    """Harvests all available links from the front page."""
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        
        for _ in range(5):
            await page.keyboard.press("PageDown")
            await asyncio.sleep(0.8)
        
        soup = BeautifulSoup(await page.content(), 'html.parser')
        for link in soup.select('a[href]'):
            href = link.get('href')
            if href:
                full_url = urljoin(SCRAPER_CONFIG["base_url"], href)
                if full_url.startswith("https://www.novinky.cz/clanek/"):
                    unique_urls.add(full_url.split('#')[0].split('?')[0])
    except Exception: pass
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        
        response = await page.request.get(
            url,
            headers={"User-Agent": SCRAPER_CONFIG["user_agent"]}
        )
        
        if response.status == 403:
            return None
            
        html = await response.text()
        soup = BeautifulSoup(html, 'html.parser')

        # TITLE
        title_el = soup.select_one('div[data-dot="ogm-article-header"] h1') or soup.find('h1')
        title_text = _clean_text(title_el.get_text()) if title_el else "NOT FOUND"
        
        if "Něco nám brání" in title_text:
            return None

        # BODY
        full_content = ""
        rich_content = soup.select_one('div.ogm-content__richContent')
        if not rich_content: rich_content = soup.find('main')

        if rich_content:
            blocks = rich_content.find_all(['p', 'h2', 'h3'])
            if blocks:
                # Clean each block individually before joining to remove quotes from paragraphs
                paragraphs = [_clean_text(b.get_text()) for b in blocks if _clean_text(b.get_text())]
                full_content = "\n\n".join(paragraphs)
            else:
                full_content = _clean_text(rich_content.get_text(separator='\n'))
        else:
            return None

        # METADATA
        author = "Novinky.cz"
        auth_el = soup.select_one('div[data-dot="mol-author_names"]')
        if auth_el: author = _clean_text(auth_el.get_text())
        
        # --- Date Logic ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        date_el = soup.select_one('div[data-dot="ogm-date-of-publication"] time')
        if not date_el:
            date_el = soup.select_one('time.mol-formatted-date')

        if date_el and date_el.get('datetime'):
            try:
                raw_dt = date_el['datetime'].strip()
                raw_dt = raw_dt.replace("T", " ").replace("Z", "")
                
                if "+" in raw_dt: raw_dt = raw_dt.split("+")[0]
                if "." in raw_dt: raw_dt = raw_dt.split(".")[0]
                
                raw_dt = raw_dt.strip()

                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                
                # Check for "nonsensical" dates (older than 5 years or future dates)
                five_years_ago = now - timedelta(days=5*365)
                if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                    date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                else:
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                    
            except Exception:
                pass
        # ---------------------------

        return {
            "title": title_text,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["base_url"],
            "content_snippet": (full_content[:200] + "...") if len(full_content) > 200 else full_content,
            "full_content": full_content
        }

    except Exception as e:
        return None