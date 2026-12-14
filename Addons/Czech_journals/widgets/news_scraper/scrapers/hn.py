from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from typing import Set, Dict, Any, Optional

SCRAPER_CONFIG = {
    "name": "Hospodářské noviny",
    "base_url": "https://hn.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

BOILERPLATE_MARKERS = [
    r'Bez souhlasu Economia, a\.s\. je zapovězeno',
    r'Účet s tímto e-mailem již existuje',
    r'Pro účet\s+již máte aktivní předplatné',
    r'Můžete si prohlédnout kompletní nabídku,\s*která obsahuje předplatné',
    r'Zaškrtnutím políčka přijdete o možnost získavat informace',
    r'Beru na vědomí,\s*že budu dostávat obchodní sdělení',
    r'(?m)^Odmítnout zasílání\s*$',
    r'(?m)^S reklamou a bez mobilní aplikace:',
    r'Zajímají vás další kvalitní články z Hospodářských novin\?',
    r'Přeji si dostávat obchodní sdělení společnosti Economia',
    r'Odesláním objednávky beru na vědomí,\s*že mé osobní údaje',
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
            if href and ("hn.cz/c1-" in href or "archiv.hn.cz" in href):
                if not href.startswith("http"):
                    href = "https://hn.cz" + href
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
        [".article-body", ".article-content", ".content", "article"],
        perex_selector=".perex, .article-perex, p.lead, meta[name='description']",
        author_selector="a[href*='/autor/'], .article__author, .b-article-author__name, .author-name, .article-author",
    )
