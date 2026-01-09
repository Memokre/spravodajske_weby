import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime

SCRAPER_CONFIG = {
    "name": "Lidovky.cz",
    "base_url": "https://www.lidovky.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def _handle_consent(page):
    try:
        # Highlighting: Mafra-wide consent button selector
        btn = page.locator('button:has-text("Souhlas\u00edm"), .didomi-continue-without-agreeing').first
        if await btn.is_visible(timeout=5000):
            await btn.click()
            await asyncio.sleep(1.5)
            return True
    except:
        pass
    return False

async def get_front_page_links(page) -> Set[str]:
    """
    Returns ALL matching links from the front page.
    The 'limit' parameter is removed to ensure total coverage.
    """
    unique_urls = set()
    allowed_categories = ["domov", "svet", "byznys", "nazory"]
    
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)

        # Highlighting: Scrolling 5 times to trigger lazy-loading of all articles
        for _ in range(5):
            await page.keyboard.press("PageDown")
            await page.mouse.wheel(0, 3000)
            await asyncio.sleep(1.5)
            
            # Highlighting: Extracting all matching Mafra-pattern links (.A)
            links = await page.eval_on_selector_all(
                "a[href*='lidovky.cz/']",
                "els => els.map(e => e.href)"
            )
            
            for link in links:
                if any(f"/{cat}/" in link for cat in allowed_categories) and ".A" in link:
                    unique_urls.add(link)

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    
    # Highlighting: Returns the full set, ignoring any external quota
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="networkidle", timeout=60000)
        await _handle_consent(page)
        
        # Highlighting: Wait for title to ensure page is not blank
        await page.wait_for_selector('h1.arttit', timeout=10000)

        title = (await page.locator('h1.arttit, h1[itemprop="name headline"]').first.inner_text()).strip()

        # Date & Author extraction based on Lidovky schema
        date_el = page.locator('span[itemprop="datePublished"]')
        date_str = await date_el.get_attribute("content") if await date_el.count() > 0 else datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        author_els = await page.locator('.authors span[itemprop="name"]').all()
        author_names = [await el.inner_text() for el in author_els]
        author = ", ".join(author_names) if author_names else "Lidovky.cz"

        # Content construction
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
            "source": SCRAPER_CONFIG["base_url"],
            "content_snippet": opener_text,
            "full_content": full_content.strip()
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None