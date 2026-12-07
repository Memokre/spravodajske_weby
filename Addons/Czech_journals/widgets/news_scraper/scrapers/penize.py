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
    unique_urls = set()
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
                
                if "/kalkulacky/" not in href and "/rubrika/" not in href and "/tag/" not in href:
                    slug = href.rstrip("/").split("/")[-1]
                    if "-" in slug and any(char.isdigit() for char in slug):
                        from .base_scraper import AbstractScraper
                        if AbstractScraper.is_valid_article_url(href, base_domain="penize.cz"):
                            unique_urls.add(href)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        
        # Title
        title_elem = await page.query_selector("h1")
        title = await title_elem.inner_text() if title_elem else "No title found"
        
        # Perex
        perex_elem = await page.query_selector(".perex, p.perex, .article-perex, p.lead, meta[name='description']")
        if perex_elem:
            if await perex_elem.evaluate("el => el.tagName") == "META":
                perex = await perex_elem.get_attribute("content")
            else:
                perex = await perex_elem.inner_text()
        else:
            perex = "No perex found"
            
        from .base_scraper import AbstractScraper
        body_text = await AbstractScraper.extract_clean_page_paragraphs(
            page,
            [".article-body", ".article-content", ".post-content", ".content", ".article", "article"],
        )
        full_content = (perex.strip() + "\n\n" + body_text).strip() if perex and perex != "No perex found" else body_text
        
        # Date
        date = ""
        date_elem = await page.query_selector("time, .date, .time, meta[property='article:published_time']")
        if date_elem:
            if await date_elem.evaluate("el => el.tagName") == "META":
                date = await date_elem.get_attribute("content")
            elif await date_elem.evaluate("el => el.tagName") == "TIME":
                date = await date_elem.get_attribute("datetime")
            if not date:
                date = await date_elem.inner_text()
                
        # Author
        author_names = []
        meta_author = await page.query_selector("meta[name='author'], meta[property='article:author']")
        if meta_author:
            name = await meta_author.get_attribute("content")
            if name and name.strip():
                author_names.append(name.strip())
                
        if not author_names:
            author_elements = await page.query_selector_all("a[href*='/autor/'], .article__author, .author-name, .author, .author-link")
            for el in author_elements:
                name = await el.inner_text()
                if name and name.strip() and name.strip() not in author_names:
                    author_names.append(name.strip())
        
        author = ", ".join(author_names) if author_names else "Redakce"
        
        return {
            "title": title,
            "url": url,
            "date": date,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None
