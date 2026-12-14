from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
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
            if await loc.is_visible(timeout=2000):
                await loc.click()
                await asyncio.sleep(1)
                break
        except:
            continue

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_cookies(page)
        
        last_height = await page.evaluate("document.body.scrollHeight")
        same_counter = 0
        while True:
            await page.mouse.wheel(0, 2000)
            await asyncio.sleep(1.0)
            new_height = await page.evaluate("document.body.scrollHeight")
            if new_height == last_height:
                same_counter += 1
                if same_counter >= 3: break
            else: same_counter = 0
            last_height = new_height
        
        soup = BeautifulSoup(await page.content(), 'html.parser')
        for a in soup.find_all('a', href=True):
            href = a['href']
            if href.startswith('/') and not any(b in href for b in BLACKLIST):
                full_url = urljoin(SCRAPER_CONFIG["base_url"], href)
                if "/a/" in full_url:
                    unique_urls.add(full_url.split('#')[0].split('?')[0])
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        soup = BeautifulSoup(await page.content(), 'html.parser')

        title_el = soup.find('h1')
        title = _normalize_whitespace(title_el.get_text()) if title_el else ""
        if not title: return None

        # DATE LOGIC
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
        time_el = soup.find('time', datetime=True)
        if time_el:
            try:
                raw_dt = time_el['datetime'].replace("T", " ").replace("Z", "").split("+")[0].strip()
                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                five_years_ago = now - timedelta(days=5*365)
                if five_years_ago <= dt_obj <= (now + timedelta(days=1)):
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except: pass

        # AUTHOR
        author_el = soup.find('a', class_='articleNew-opinion__author')
        author = author_el.get_text(strip=True) if author_el else "Neznámý"

        # MERGE PEREX INTO FULL CONTENT
        perex_el = soup.find('p', class_='perex')
        perex_text = perex_el.get_text(strip=True).replace('\xa0', ' ') if perex_el else ""

        content_parts = soup.select('.articleNewDetail__content p:not([class]), .articleNewDetail__content h2')
        body_list = []
        for part in content_parts:
            text = "".join(part.find_all(string=True, recursive=False)).strip()
            text = text.replace('\xa0', ' ')
            if text: body_list.append(text)
        
        from .base_scraper import merge_perex_body
        body_text = "\n\n".join(body_list)
        full_content = merge_perex_body(perex_text, body_text)
        
        if not full_content: return None


        # --- GENERIC AUTHOR FALLBACK ---
        if not author or author == SCRAPER_CONFIG.get("name", author) or author.lower() in ["redakce", "neznámý", "neznámý autor"]:
            # Try robust meta tags
            meta_auth = soup.select_one("meta[name='author'], meta[property='article:author'], meta[name='twitter:creator'], meta[name='cxenseparse:ubt-authors']")
            if meta_auth and meta_auth.get("content"):
                author = meta_auth.get("content").strip()
                # Parse iDnes-style URL authors
                if 'http' in author and 'novinari' in author:
                    author = author.split('/')[-1].split('.')[0].replace('-', ' ').title()
            else:
                # Try generic classes
                gen_el = soup.select_one(".author, .article-author, .author-name, [rel='author'], [itemprop='author'], #zprautor")
                if gen_el:
                    author = gen_el.get_text(separator=' ', strip=True)
                    
        # Clean up empty
        if not author:
            author = SCRAPER_CONFIG.get("name", "Neznámý").replace(".cz", "")
        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None