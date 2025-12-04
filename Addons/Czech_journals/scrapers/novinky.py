import asyncio
import traceback
import random
from datetime import datetime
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

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page, limit: int = 10) -> Set[str]:
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        
        await _handle_consent(page)
        
        scrolls = 0
        max_scrolls = 5 # Hard cap to prevent infinite scrolling
        
        while scrolls < max_scrolls:
            await page.keyboard.press("PageDown")
            await asyncio.sleep(0.8)
            scrolls += 1
            
            if scrolls % 3 == 0:
                content = await page.content()
                # Break if we have enough links (unless limit is huge)
                if limit < 1000 and content.count('/clanek/') > (limit * 1.2) + 10:
                    break
        
        content = await page.content()
        soup = BeautifulSoup(content, 'html.parser')
        
        raw_links = soup.select('a[href]')
        for link in raw_links:
            href = link.get('href')
            if not href: continue
            
            full_url = urljoin(SCRAPER_CONFIG["base_url"], href)
            
            # Highlight: Apply strict filtering for /clanek/
            if full_url.startswith("https://www.novinky.cz/clanek/"): # Only allow links that start with the article path
                clean_url = full_url.split('#')[0].split('?')[0]
                unique_urls.add(clean_url)
        
    except Exception as e:
        pass
    
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        
        # We use a standard request. Session logic was removed as it's not needed.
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
        title_text = title_el.get_text(strip=True) if title_el else "NOT FOUND"
        
        if "Něco nám brání" in title_text:
            return None

        # BODY
        full_content = ""
        rich_content = soup.select_one('div.ogm-content__richContent')
        if not rich_content: rich_content = soup.find('main')

        if rich_content:
            blocks = rich_content.find_all(['p', 'h2', 'h3'])
            if blocks:
                paragraphs = [b.get_text(strip=True) for b in blocks]
                full_content = "\n\n".join(paragraphs)
            else:
                full_content = rich_content.get_text(separator='\n', strip=True)
        else:
            return None

        # METADATA
        author = "Novinky.cz"
        auth_el = soup.select_one('div[data-dot="mol-author_names"]')
        if auth_el: author = auth_el.get_text(strip=True)
        
        # --- Date Logic ---
        date_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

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
            "content_snippet": full_content[:200] + "...",
            "full_content": full_content
        }

    except Exception as e:
        return None