import asyncio
from datetime import datetime
from typing import List, Dict, Optional, Set
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Echo24.cz",
    "base_url": "https://www.echo24.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
    "locale": "cs-CZ"
}

# Blacklist from main.py logic
BLACKLIST = ['/s/homepage', '/s/podcasty', 'https://www.blogosvet.cz?utm_source=echo_menu', '/s/specialni-prilohy']

# --- 2. HELPER FUNCTIONS ---

def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split()).strip()

async def _handle_cookies(page) -> None:
    """Handles the Echo24 consent overlay."""
    texts = ["Rozumím a přijímám", "Rozumím, přijímám", "Rozumím", "Souhlasím"]
    await asyncio.sleep(1)
    for txt in texts:
        loc = page.locator(f"button:has-text('{txt}')")
        try:
            if await loc.count() > 0 and await loc.first.is_visible():
                await loc.first.click()
                await asyncio.sleep(0.5)
                return
        except: continue

# --- 3. HARVESTING (Using main.py Rubric Logic) ---

async def get_front_page_links(page, limit: int = 10) -> Set[str]:
    """
    Implements the rubric scraping logic from main.py:
    1. Opens hamburger menu.
    2. Fetches rubric URLs.
    3. Scans rubrics for article links.
    """
    unique_urls: Set[str] = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=30000)
        await _handle_cookies(page)
        
        # Open hamburger menu and wait for categories
        menu_button = await page.query_selector(".hamburger")
        if menu_button:
            await menu_button.click()
            await page.wait_for_selector(".js-ClickMenu", timeout=5000)
            
            # Extract rubric URLs filtering with BLACKLIST
            rubric_links = await page.query_selector_all(".js-ClickMenu a")
            rubric_hrefs = []
            for link in rubric_links:
                href = await link.get_attribute("href")
                if href and href not in BLACKLIST:
                    rubric_hrefs.append(urljoin(SCRAPER_CONFIG["base_url"], href))
            
            # Visit rubrics to gather article links (e.g. from .list-flow)
            # We limit to the first 5 rubrics to avoid excessive wait times in one cycle
            for rub_url in rubric_hrefs[:5]:
                if len(unique_urls) >= limit: break
                
                await page.goto(rub_url, wait_until="domcontentloaded")
                content = await page.content()
                soup = BeautifulSoup(content, "lxml")
                
                # Logic: Articles in rubrics are usually children of .list-flow
                for a_tag in soup.select(".list-flow a"):
                    href = a_tag.get("href")
                    if href and "/a/" in href: # Article identifier for Echo24
                        full_url = urljoin(SCRAPER_CONFIG["base_url"], href).split("?")[0]
                        unique_urls.add(full_url)
                        if len(unique_urls) >= limit: break
                        
    except Exception:
        pass
            
    return unique_urls

# --- 4. EXTRACTION (Using main.py Selectors) ---

async def scrape_article(page, url: str) -> Optional[Dict]:
    """Parses article content using preferred main.py selectors."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        html = await page.content()
        soup = BeautifulSoup(html, "lxml")

        # Selectors directly from main.py logic
        title_el = soup.find('h1', class_='articleNewDetail__title')
        title = title_el.get_text(strip=True) if title_el else "N/A"

        # Date from meta or time tag
        date_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        time_tag = soup.find('time', class_='articleNew-online__time')
        if time_tag and time_tag.get('datetime'):
            date_str = time_tag.get('datetime').split("+")[0].replace("Z", "")

        # Author selector from main.py
        author_el = soup.find('a', class_='articleNew-opinion__author')
        author = author_el.get_text(strip=True) if author_el else "Redakce Echo24"

        # Content snippet (perex)
        perex_el = soup.find('p', class_='perex')
        content_snippet = perex_el.get_text(strip=True).replace('\xa0', ' ') if perex_el else ""

        # Main content paragraphs (p:not([class]) and h2)
        content_parts = soup.select('.articleNewDetail__content p:not([class]), .articleNewDetail__content h2')
        full_content_list = []
        for part in content_parts:
            # Join text strings within the tag to avoid deep nesting issues
            text = "".join(part.find_all(string=True, recursive=False)).strip()
            text = text.replace('\xa0', ' ')
            if text:
                full_content_list.append(text)
        
        full_content = "\n\n".join(full_content_list)
        if not full_content.strip():
            return None

        # Tags from the site only (no regex per your request)
        tags_p = soup.select('.articleNewDetail__tags .btn-tag')
        tags = [tag.get_text(strip=True) for tag in tags_p]

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": "echo24.cz",
            "content_snippet": content_snippet if content_snippet else full_content[:200] + "...",
            "full_content": full_content,
            "tags": tags
        }

    except Exception:
        return None