import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime, timedelta

SCRAPER_CONFIG = {
    "name": "Lidovky",
    "base_url": "https://www.lidovky.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def _handle_consent(page):
    try:
        btn = page.locator('button:has-text("Souhlas\u00edm"), .didomi-continue-without-agreeing').first
        if await btn.is_visible(timeout=5000):
            await btn.click()
            await asyncio.sleep(1.5)
            return True
    except: pass
    return False

async def get_front_page_links(page) -> Set[str]:
    unique_urls = set()
    allowed_categories = ["domov", "svet", "byznys", "nazory"]
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        for _ in range(5):
            await page.keyboard.press("PageDown")
            await page.mouse.wheel(0, 3000)
            await asyncio.sleep(1.5)
            links = await page.eval_on_selector_all("a[href*='lidovky.cz/']", "els => els.map(e => e.href)")
            for link in links:
                if any(f"/{cat}/" in link for cat in allowed_categories) and ".A" in link:
                    unique_urls.add(link)
    except Exception: pass
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="networkidle", timeout=60000)
        await _handle_consent(page)
        await page.wait_for_selector('h1.arttit', timeout=10000)

        title = (await page.locator('h1.arttit, h1[itemprop="name headline"]').first.inner_text()).strip()

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
        date_el = page.locator('span[itemprop="datePublished"]')
        if await date_el.count() > 0:
            raw_dt = await date_el.get_attribute("content")
            if raw_dt:
                try:
                    raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "").split("+")[0].split(".")[0].strip()
                    dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                    if (now - timedelta(days=5*365)) <= dt_obj <= (now + timedelta(days=1)):
                        date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                except: pass

        author_els = await page.locator('.authors span[itemprop="name"]').all()
        author = ", ".join([await el.inner_text() for el in author_els]) if author_els else "Lidovky.cz"

        # Merge perex (opener) into full content
        opener_el = page.locator('div.opener[itemprop="description"]')
        opener_text = (await opener_el.inner_text()).strip() if await opener_el.count() > 0 else ""

        p_elements = await page.locator('div#art-text p').all()
        body_text = "\n\n".join([await p.inner_text() for p in p_elements if (await p.inner_text()).strip()])
        
        full_content = f"{opener_text}\n\n{body_text}".strip() if opener_text else body_text

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }
    except Exception: return None