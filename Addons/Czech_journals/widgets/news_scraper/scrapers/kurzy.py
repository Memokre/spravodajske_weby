import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Kurzy",
    "base_url": "https://zpravy.kurzy.cz",
    "use_stealth": False,
    "resource_blocking": False,
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page):
    try:
        selectors = ['button:has-text("Consent")', 'button:has-text("Souhlas\\u00edm")', '#didomi-notice-agree-button']
        for selector in selectors:
            btn = page.locator(selector).first
            if await btn.is_visible(timeout=5000):
                await btn.click()
                await asyncio.sleep(2)
                return True
    except: pass
    return False

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        links = await page.evaluate("""() => Array.from(document.querySelectorAll('h4 a[href]')).map(a => a.href)""")
        for url in links:
            if "zpravy.kurzy.cz" in url and url.endswith(".html"):
                unique_urls.add(url.split('?')[0])
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        
        title_el = page.locator("h1")
        title = await title_el.inner_text() if await title_el.count() > 0 else ""
        if not title: return None

        # DATE
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        # AUTHOR
        author_el = page.locator("#zprautor b")
        author = await author_el.inner_text() if await author_el.count() > 0 else "Kurzy.cz"

        # CONTENT: Perex is naturally the first paragraph here
        content_parts = []
        paragraphs = await page.locator("p.MsoNormal").all()
        for p in paragraphs:
            text = (await p.inner_text()).strip()
            if text: content_parts.append(text)

        full_content = "\n\n".join(content_parts)
        if not full_content: return None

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