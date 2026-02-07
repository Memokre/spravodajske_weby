import asyncio
import feedparser
from datetime import datetime
from typing import Set, Dict, Any, Optional

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "iRozhlas",
    "base_url": "https://www.irozhlas.cz",
    "rss_url": "https://www.irozhlas.cz/rss/irozhlas",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

# --- 2. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    unique_urls = set()
    try:
        feed = feedparser.parse(SCRAPER_CONFIG["rss_url"])
        for entry in feed.entries:
            url = entry.link
            if "irozhlas.cz" in url:
                unique_urls.add(url)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 3. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        
        data = await page.evaluate("""() => {
            const getT = (s) => document.querySelector(s)?.textContent.trim() || '';
            return {
                title: getT('h1'),
                author: getT('.article-meta__author') || 'iRozhlas Redakce',
                content: Array.from(document.querySelectorAll('.article-entry p')).map(p => p.textContent.trim()).join('\\n\\n')
            }
        }""")

        if not data['content']: return None

        return {
            "title": data['title'],
            "url": url,
            "date": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
            "author": data['author'],
            "source": "iRozhlas",
            "full_content": data['content']
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None