import asyncio
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Tiscali",
    "base_url": "https://www.tiscali.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page):
    try:
        btn = page.locator("button.fc-button.fc-cta-consent.fc-primary-button")
        if await btn.is_visible(timeout=3000):
            await btn.click()
    except:
        pass

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    """Harvests ALL article URLs from the front page by scrolling to the bottom."""
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="networkidle", timeout=60000)
        await _handle_consent(page)

        if await page.locator("button.btn.btn-load-more").is_visible():
            await page.click("button.btn.btn-load-more")
            await asyncio.sleep(2)

        last_height = await page.evaluate("document.body.scrollHeight")
        same_counter = 0
        while True:
            await page.mouse.wheel(0, 2000)
            await asyncio.sleep(1.0)
            new_height = await page.evaluate("document.body.scrollHeight")
            if new_height == last_height:
                same_counter += 1
                if same_counter >= 5: break
            else: same_counter = 0
            last_height = new_height

        links = await page.eval_on_selector_all("h3.media-title a", "els => els.map(e => e.href)")
        unique_urls.update(links)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        html = await page.content()
        soup = BeautifulSoup(html, 'html.parser')

        title_el = soup.select_one('.object-title.h1')
        title = title_el.get_text(strip=True) if title_el else ""

        author_el = soup.select_one('a[data-ga-action="autor"]')
        author = author_el.get_text(strip=True) if author_el else "Redakce"

        # --- DATE LOGIC (STANDARDIZED) ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        # Tiscali often uses meta tags for cleaner date extraction
        date_el = soup.select_one('meta[property="article:published_time"]')
        
        # If meta is missing, fallback to the p.content-color element
        raw_dt = None
        if date_el and date_el.get('content'):
            raw_dt = date_el['content'].strip()
        else:
            meta_txt_el = soup.select_one('p.content-color.small.mb-2')
            if meta_txt_el:
                # Expected format "29. 1. 2026 14:30 | Redakce" - dateparser was removed for consistency
                # However, many Tiscali articles contain a hidden time/meta tag. 
                # For this standardized version, we try to parse the ISO string from meta if available.
                pass

        if raw_dt:
            try:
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

        perex_el = soup.select_one(".perex")
        content_snippet = perex_el.get_text(strip=True) if perex_el else ""
        
        body_el = soup.select_one("#article-content")
        full_content = body_el.get_text(separator="\n", strip=True) if body_el else ""

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "content_snippet": content_snippet if content_snippet else full_content[:200] + "...",
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None