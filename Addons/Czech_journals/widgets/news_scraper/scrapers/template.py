"""
TEMPLATE SCRAPER MODULE
Required Keys in Return Dict: 'title', 'url', 'date', 'author', 'source', 'full_content'
"""

import asyncio
from typing import Set, Dict, Any, Optional

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Template Source", 
    "base_url": "https://www.example.com",
    "use_stealth": True, 
    "resource_blocking": True, 
    "locale": "cs-CZ"
}

# --- 2. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        # Add logic to find and return article URLs
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 3. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        
        # 1. Extract Lead text (perex) and Body text
        # 2. Merge them: full_content = f"{perex}\n\n{body}"
        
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