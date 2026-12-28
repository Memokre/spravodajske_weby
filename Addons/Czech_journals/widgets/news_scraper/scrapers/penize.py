from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from typing import Set, Dict, Any, Optional

SCRAPER_CONFIG = {
    "name": "Peníze.cz",
    "base_url": "https://www.penize.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

BOILERPLATE_MARKERS = [
    r'Největší web o osobních financích v Česku je tu s vámi už 25 let',
    r'Retro galerie:\s*Čtvrt století s Peníze\.cz',
]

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
            if href and "penize.cz" in href:
                if not href.startswith("http"):
                    href = "https://www.penize.cz" + href if href.startswith("/") else "https://www.penize.cz/" + href
                
                href = href.split("?")[0].split("#")[0].rstrip("/")
                blocked = ("/kalkulacky/", "/rubrika/", "/tag/", "/tema/", "/burza-cennych-papiru-praha/", "/kryptomeny/", "/kurzy-men/")
                if not any(b in href for b in blocked):
                    slug = href.rstrip("/").split("/")[-1]
                    import re as _re
                    if _re.match(r"^\d{5,}-", slug):
                        from .base_scraper import AbstractScraper
                        if AbstractScraper.is_valid_article_url(href, base_domain="penize.cz"):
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
        ["#article_content", ".article-detail__content", ".detailtext", ".article-detail", ".article-body", ".article-content", ".post-content", ".content", ".article", "article"],
        author_selector="a[href*='/autor/'], .article__author, .author-name, .author, .author-link",
    )
