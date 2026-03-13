"""
TEMPLATE SCRAPER MODULE
Required Keys in Return Dict: 'title', 'url', 'date', 'author', 'source', 'full_content'

--- ARCHITECTURE OVERVIEW ---
The scraping system is modular. Each source is a Python module in the `scrapers/` directory.
The orchestrator (orchestrator.py) manages these modules using a Round-Robin strategy 
and handles database integration via `database.save_article`.

--- IMPLEMENTATION STEPS ---
1. Create a new .py file in this directory.
2. Define SCRAPER_CONFIG with the source's metadata.
3. Implement get_front_page_links(page) to harvest article URLs.
4. Implement scrape_article(page, url) to extract content.
5. Register the new module in `Addons/Czech_journals/widgets/news_scraper/orchestrator.py`.
"""

import asyncio
from typing import Set, Dict, Any, Optional

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Template Source",      # Display name in UI and 'source' field in DB
    "base_url": "https://www.example.cz",
    "use_stealth": True,           # Applies playwright-stealth to bypass bot detection
    "resource_blocking": True,      # Blocks images/media to save bandwidth
    "locale": "cs-CZ"               # Sets browser locale
}

# --- 2. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    """
    Visits the base_url and extracts unique article links.
    Args:
        page: Playwright Page object.
    Returns:
        Set of unique absolute URLs.
    """
    unique_urls = set()
    try:
        # Use wait_until="domcontentloaded" for speed
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        
        # Example logic to find links:
        # links = await page.query_selector_all("a.article-link")
        # for link in links:
        #     href = await link.get_attribute("href")
        #     if href: unique_urls.add(href)
        
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 3. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Scrapes content from a specific article URL.
    Returns:
        Dictionary with keys: title, url, date, author, source, full_content
    """
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        
        # DATA SCHEMA REQUIREMENTS:
        # title: Article headline
        # url: The original URL
        # date: YYYY-MM-DD HH:MM:SS (mapped to 'date_published' in DB)
        # author: Name or "Redakce"
        # source: Must match SCRAPER_CONFIG["name"]
        # full_content: The main text (perex + body content)
        
        return {
            "title": "Example Title",
            "url": url,
            "date": "2023-01-01 12:00:00",
            "author": "Author Name",
            "source": SCRAPER_CONFIG["name"],
            "full_content": "Perex text... \n\n Body content..."
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None
