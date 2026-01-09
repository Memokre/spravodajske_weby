import asyncio
import re
from typing import Set, Dict, Any, Optional
from datetime import datetime

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Kurzy.cz",
    "base_url": "https://zpravy.kurzy.cz",
    "use_stealth": False,      # False prevents JS execution hangs on this domain
    "resource_blocking": False, # False ensures full DOM rendering for dynamic date elements
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page):
    """
    Handles the consent wall by targeting the blue 'Consent' button.
    """
    try:
        # Standard selectors for Kurzy/Mafra style consent walls
        selectors = [
            'button:has-text("Consent")',
            'button:has-text("Souhlas\u00edm")',
            '#didomi-notice-agree-button'
        ]
        for selector in selectors:
            btn = page.locator(selector).first
            if await btn.is_visible(timeout=5000):
                await btn.click()
                await asyncio.sleep(2)
                return True
    except:
        pass
    return False

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page, limit: int = 0) -> Set[str]:
    """
    Extracts article URLs from H4 tags. Returns all discovered links.
    """
    unique_urls = set()
    # Matches IDs directly following the subdomain, e.g., zpravy.kurzy.cz/843438-
    article_pattern = re.compile(r"zpravy\.kurzy\.cz/\d{6}-")
    
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        
        # Ensure initial headlines are rendered
        await page.wait_for_selector("h4", timeout=15000)

        for _ in range(5):
            await page.keyboard.press("PageDown")
            await page.mouse.wheel(0, 3000)
            await asyncio.sleep(1.5)
            
            # Targeted extraction from H4 anchors
            h4_locators = await page.locator("h4").all()
            for h4 in h4_locators:
                link_el = h4.locator("a").first
                if await link_el.count() > 0:
                    href = await link_el.get_attribute("href")
                    if href and article_pattern.search(href):
                        unique_urls.add(href)

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Extracts article detail with robust date cleaning and body merging.
    """
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        await page.wait_for_selector("h1", timeout=15000)

        # TITLE: Target H1 header
        title = (await page.locator("h1").first.inner_text()).strip()

        # DATE: Clean extraction from #zprtime
        date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        date_el = page.locator("#zprtime")
        if await date_el.count() > 0:
            raw_date = await date_el.inner_text()
            # Split by pipe, remove non-breaking spaces (\xa0), and trim
            clean_date = raw_date.split("|")[-1].replace("\xa0", " ").strip()
            if clean_date:
                date_str = clean_date

        # AUTHOR: Extract from #zprautor b
        author_el = page.locator("#zprautor b")
        author = await author_el.inner_text() if await author_el.count() > 0 else "Kurzy.cz"

        # BODY: Comprehensive text merger to handle fragmented tags
        content_parts = []
        
        # Primary: p.MsoNormal paragraphs
        paragraphs = await page.locator("p.MsoNormal").all()
        for p in paragraphs:
            text = (await p.inner_text()).strip()
            if text and text not in content_parts:
                content_parts.append(text)

        # Fallback: Capture main container if the MsoNormal list is empty or too short
        if len(" ".join(content_parts)) < 250:
            main_content = page.locator(".pdtop .zpravy-content")
            if await main_content.count() > 0:
                fallback_text = await main_content.inner_text()
                content_parts = [fallback_text.strip()]

        full_content = "\n\n".join(content_parts)
        
        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["base_url"],
            "content_snippet": content_parts[0][:200] + "..." if content_parts else "",
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None