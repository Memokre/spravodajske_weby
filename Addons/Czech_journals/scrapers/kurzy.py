import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Kurzy",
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

async def get_front_page_links(page) -> Set[str]:
    """Extracts all article URLs from H4 tags discovered while scrolling."""
    unique_urls = set()
    article_pattern = re.compile(r"zpravy\.kurzy\.cz/\d{6}-")
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        await page.wait_for_selector("h4", timeout=15000)

        for _ in range(5):
            await page.keyboard.press("PageDown")
            await page.mouse.wheel(0, 3000)
            await asyncio.sleep(1.5)
            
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
    Extracts article detail with standardized date logic and validation.
    """
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        await page.wait_for_selector("h1", timeout=15000)

        # TITLE: Target H1 header
        title = (await page.locator("h1").first.inner_text()).strip()

        # --- DATE LOGIC (STANDARDIZED) ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        # Kurzy.cz uses #zprtime for the date string
        date_el = page.locator("#zprtime")
        raw_dt = None
        
        if await date_el.count() > 0:
            # Typically looks like: "29. 1. 2026 | 14:30"
            raw_text = await date_el.inner_text()
            # Standard string cleaning
            clean_date = raw_text.replace("\xa0", " ").strip()
            
            # Extract date and time components if possible
            # Kurzy usually format: DD. MM. YYYY | HH:MM
            m = re.search(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4}).*?(\d{1,2}):(\d{2})', clean_date)
            if m:
                d, mo, y, hh, mm = m.groups()
                raw_dt = f"{y}-{mo.zfill(2)}-{d.zfill(2)} {hh.zfill(2)}:{mm.zfill(2)}:00"

        if raw_dt:
            try:
                # Standard parsing and validation logic
                raw_dt = raw_dt.replace("T", " ").replace("Z", "")
                if "+" in raw_dt: raw_dt = raw_dt.split("+")[0]
                if "." in raw_dt: raw_dt = raw_dt.split(".")[0]
                raw_dt = raw_dt.strip()

                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                
                # Ultra old date check (5 years)
                five_years_ago = now - timedelta(days=5*365)
                if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                    date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                else:
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except Exception:
                pass
        # ---------------------------

        # AUTHOR: Extract from #zprautor b
        author_el = page.locator("#zprautor b")
        author = await author_el.inner_text() if await author_el.count() > 0 else "Kurzy.cz"

        # BODY: Comprehensive text merger
        content_parts = []
        
        paragraphs = await page.locator("p.MsoNormal").all()
        for p in paragraphs:
            text = (await p.inner_text()).strip()
            if text and text not in content_parts:
                content_parts.append(text)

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
            "source": SCRAPER_CONFIG["name"],
            "content_snippet": content_parts[0][:200] + "..." if content_parts else "",
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None