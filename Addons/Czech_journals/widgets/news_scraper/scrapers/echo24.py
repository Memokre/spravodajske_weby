import asyncio
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Echo24",
    "base_url": "https://www.echo24.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
    "locale": "cs-CZ"
}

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

# --- 3. HARVESTING ---

async def get_front_page_links(page) -> Set[str]:
    """Harvests all article URLs from the first 5 rubrics."""
    unique_urls: Set[str] = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=30000)
        await _handle_cookies(page)
        
        menu_button = await page.query_selector(".hamburger")
        if menu_button:
            await menu_button.click()
            await page.wait_for_selector(".js-ClickMenu", timeout=5000)
            
            rubric_links = await page.query_selector_all(".js-ClickMenu a")
            rubric_hrefs = [urljoin(SCRAPER_CONFIG["base_url"], await link.get_attribute("href")) 
                           for link in rubric_links if await link.get_attribute("href") not in BLACKLIST]
            
            for rub_url in rubric_hrefs[:5]:
                await page.goto(rub_url, wait_until="domcontentloaded")
                soup = BeautifulSoup(await page.content(), "lxml")
                for a_tag in soup.select(".list-flow a"):
                    href = a_tag.get("href")
                    if href and "/a/" in href:
                        unique_urls.add(urljoin(SCRAPER_CONFIG["base_url"], href).split("?")[0])
    except Exception: pass
    return unique_urls

# --- 4. EXTRACTION ---

async def scrape_article(page, url: str) -> Optional[Dict]:
    """Parses article content using preferred main.py selectors."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        html = await page.content()
        soup = BeautifulSoup(html, "lxml")

        # TITLE
        title_el = soup.find('h1', class_='articleNewDetail__title')
        title = title_el.get_text(strip=True) if title_el else "N/A"

        # --- DATE LOGIC (STANDARDIZED) ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        time_tag = soup.find('time', class_='articleNew-online__time')
        raw_dt = None
        if time_tag and time_tag.get('datetime'):
            raw_dt = time_tag.get('datetime')
        
        if raw_dt:
            try:
                # Standard cleaning logic
                raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "")
                if "+" in raw_dt: raw_dt = raw_dt.split("+")[0]
                if "." in raw_dt: raw_dt = raw_dt.split(".")[0]
                raw_dt = raw_dt.strip()

                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                
                # Check for "nonsensical" dates (older than 5 years or future dates)
                five_years_ago = now - timedelta(days=5*365)
                if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                    date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                else:
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except Exception:
                pass
        # ---------------------------

        # AUTHOR
        author_el = soup.find('a', class_='articleNew-opinion__author')
        author = author_el.get_text(strip=True) if author_el else "Redakce Echo24"

        # CONTENT SNIPPET
        perex_el = soup.find('p', class_='perex')
        content_snippet = perex_el.get_text(strip=True).replace('\xa0', ' ') if perex_el else ""

        # FULL CONTENT
        content_parts = soup.select('.articleNewDetail__content p:not([class]), .articleNewDetail__content h2')
        full_content_list = []
        for part in content_parts:
            text = "".join(part.find_all(string=True, recursive=False)).strip()
            text = text.replace('\xa0', ' ')
            if text:
                full_content_list.append(text)
        
        full_content = "\n\n".join(full_content_list)
        if not full_content.strip():
            return None

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "content_snippet": content_snippet if content_snippet else full_content[:200] + "...",
            "full_content": full_content
        }

    except Exception:
        return None