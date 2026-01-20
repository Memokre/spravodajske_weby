import asyncio
import dateparser
from typing import Set, Dict, Any, Optional
from datetime import datetime
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "Tiscali.cz",
    "base_url": "https://www.tiscali.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def _handle_consent(page):
    try:
        btn = page.locator("button.fc-button.fc-cta-consent.fc-primary-button")
        if await btn.is_visible(timeout=3000):
            await btn.click()
    except:
        pass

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

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    # ... (remains the same as previous version)
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        html = await page.content()
        soup = BeautifulSoup(html, 'html.parser')

        title_el = soup.select_one('.object-title.h1')
        title = title_el.get_text(strip=True) if title_el else ""

        author_el = soup.select_one('a[data-ga-action="autor"]')
        author = author_el.get_text(strip=True) if author_el else "Redakce"

        date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        meta_el = soup.select_one('p.content-color.small.mb-2')
        if meta_el:
            raw_date = meta_el.get_text().split('|')[0].strip()
            dt = dateparser.parse(raw_date, languages=['cs'])
            if dt:
                date_str = dt.strftime("%Y-%m-%d %H:%M:%S")

        perex_el = soup.select_one(".perex")
        content_snippet = perex_el.get_text(strip=True) if perex_el else ""
        
        body_el = soup.select_one("#article-content")
        full_content = body_el.get_text(separator="\n", strip=True) if body_el else ""

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["base_url"],
            "content_snippet": content_snippet if content_snippet else full_content[:200] + "...",
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None