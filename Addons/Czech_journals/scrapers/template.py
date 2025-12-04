"""
TEMPLATE SCRAPER MODULE
Copy this file to create a new scraper.
Implementing these 3 components (CONFIG, get_front_page_links, scrape_article)
is mandatory for the Orchestrator to recognize it.
"""

import asyncio
from typing import Set, Dict, Any, Optional

# --- 1. CONFIGURATION (Mandatory) ---
# The Orchestrator reads this to configure the browser context.
SCRAPER_CONFIG = {
    # Display name for the UI (Source list)
    "name": "Template Source", 
    
    # Base domain (used for internal logging/logic)
    "base_url": "https://www.example.com",
    
    # If True, applies 'playwright-stealth' and JS patches.
    # Set False for sites like Novinky that break with stealth.
    "use_stealth": True, 
    
    # If True, blocks images/fonts/media to save bandwidth.
    # Set False if the site detects resource blocking.
    "resource_blocking": True, 
    
    # Specific User Agent (Optional - delete to use default)
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ...",
    
    # Locale code (e.g., 'cs-CZ', 'en-US')
    "locale": "cs-CZ"
}

# --- 2. HARVEST FUNCTION (Mandatory) ---

async def get_front_page_links(page, limit: int = 10) -> Set[str]:
    """
    Navigates to the front page and extracts article URLs.
    
    Args:
        page: An active Playwright Page object (provided by Orchestrator).
        limit: A soft limit on how many links to return.
        
    Returns:
        A set of unique URL strings (absolute URLs).
    """
    unique_urls = set()
    
    try:
        # 1. Navigate
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=30000)
        
        # 2. Handle Consent (Optional helper function can be defined above)
        # await _handle_consent(page)
        
        # 3. Extract Links
        # Example logic:
        # links = await page.locator('a.article-link').all()
        # for link in links:
        #     url = await link.get_attribute('href')
        #     unique_urls.add(url)
        
        pass # <--- YOUR HARVEST LOGIC HERE

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    
    return unique_urls

# --- 3. EXTRACTION FUNCTION (Mandatory) ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Navigates to a specific article URL and extracts content.
    
    Args:
        page: An active Playwright Page object.
        url: The full URL to scrape.
        
    Returns:
        A dictionary matching the Database schema, or None if failed.
        Required Keys: 'title', 'url', 'date', 'author', 'source', 
                       'content_snippet', 'full_content'
    """
    try:
        # 1. Navigate
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        
        # 2. Extract Data
        # title = await page.inner_text("h1")
        # content = ...
        
        # 3. Construct Return Dictionary
        return {
            "title": "Example Title",            # str
            "url": url,                          # str
            "date": "2023-01-01 12:00:00",       # str (YYYY-MM-DD HH:MM:SS)
            "author": "Author Name",             # str
            "source": SCRAPER_CONFIG["base_url"],# str (e.g., "novinky.cz")
            "content_snippet": "First 200...",   # str
            "full_content": "Full text..."       # str
        }

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None