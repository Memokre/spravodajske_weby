import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime, timedelta

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Lidovky",
    "base_url": "https://www.lidovky.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page):
    try:
        btn = page.locator('button:has-text("Souhlas\u00edm"), .didomi-continue-without-agreeing').first
        if await btn.is_visible(timeout=5000):
            await btn.click()
            await asyncio.sleep(1.5)
            return True
    except:
        pass
    return False

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    """
    Returns ALL matching links from the front page.
    """
    unique_urls = set()
    allowed_categories = ["domov", "svet", "byznys", "nazory"]
    
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)

        for _ in range(5):
            await page.keyboard.press("PageDown")
            await page.mouse.wheel(0, 3000)
            await asyncio.sleep(1.5)
            
            links = await page.eval_on_selector_all(
                "a[href*='lidovky.cz/']",
                "els => els.map(e => e.href)"
            )
            
            for link in links:
                if any(f"/{cat}/" in link for cat in allowed_categories) and ".A" in link:
                    unique_urls.add(link)

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="networkidle", timeout=60000)
        await _handle_consent(page)
        
        await page.wait_for_selector('h1.arttit', timeout=10000)

        title = (await page.locator('h1.arttit, h1[itemprop="name headline"]').first.inner_text()).strip()

        # --- Date Logic (Standardized) ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        date_el = page.locator('span[itemprop="datePublished"]')
        
        if await date_el.count() > 0:
            raw_dt = await date_el.get_attribute("content")
            if raw_dt:
                try:
                    # Standard string cleaning
                    raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "")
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

        author_els = await page.locator('.authors span[itemprop="name"]').all()
        author_names = [await el.inner_text() for el in author_els]
        author = ", ".join(author_names) if author_names else "Lidovky.cz"

        opener_el = page.locator('div.opener[itemprop="description"]')
        opener_text = (await opener_el.inner_text()).strip() if await opener_el.count() > 0 else ""

        p_elements = await page.locator('div#art-text p').all()
        p_texts = [await p.inner_text() for p in p_elements if (await p.inner_text()).strip()]
        
        full_content = f"{opener_text}\n\n" + "\n\n".join(p_texts)

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "content_snippet": opener_text if opener_text else full_content[:200] + "...",
            "full_content": full_content.strip()
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None