from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from typing import Set, Dict, Any, Optional

SCRAPER_CONFIG = {
    "name": "Forum24",
    "base_url": "https://www.forum24.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        
        for _ in range(2):
            await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            await asyncio.sleep(1.5)
            
        links = await page.query_selector_all("a")
        for link in links:
            href = await link.get_attribute("href")
            if href and "forum24.cz" in href:
                if not href.startswith("http"):
                    href = "https://www.forum24.cz" + href if href.startswith("/") else "https://www.forum24.cz/" + href
                
                href = href.split("?")[0].split("#")[0].rstrip("/")
                parsed_path = href.replace("https://www.forum24.cz", "")
                if parsed_path.startswith("/") and len(parsed_path) > 10:
                    blocked_prefixes = (
                        "/rubrika/",
                        "/plus/",
                        "/autor/",
                        "/podcast-forum",
                        "/ochrana-soukromi",
                        "/o-nas",
                    )
                    if not parsed_path.startswith(blocked_prefixes):
                        unique_urls.add(href)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    from .base_scraper import AbstractScraper
    return await AbstractScraper.scrape_standard_article(
        page,
        url,
        SCRAPER_CONFIG["name"],
        [".article-content", ".post-content", ".article__content", "article"],
    )
