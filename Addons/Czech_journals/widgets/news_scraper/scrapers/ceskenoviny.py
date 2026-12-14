from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "České Noviny",
    "base_url": "https://www.ceskenoviny.cz/",
    "use_stealth": True, 
    "resource_blocking": True, 
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

def _extract_text(tag) -> str:
    return tag.get_text(strip=True) if tag else ""

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_selector("a[href*='/zpravy/']", timeout=10000)
        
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
        for a in soup.find_all("a", href=True):
            href = a["href"]
            full_url = urljoin(SCRAPER_CONFIG["base_url"], href)
            
            if "/zpravy/" in full_url and "ceskenoviny.cz" in full_url:
                unique_urls.add(full_url.split('#')[0].split('?')[0])
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_selector("#articlebody", timeout=10000)
        
        soup = BeautifulSoup(await page.content(), 'html.parser')

        # --- Date Logic ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        date_el = soup.select_one('span[itemprop="dateModified"]')
        if not date_el:
            date_el = soup.select_one('span[itemprop="datePublished"]')

        if date_el and date_el.get('content'):
            try:
                raw_dt = date_el['content'].strip()
                raw_dt = raw_dt.replace("T", " ").replace("Z", "")
                
                if "+" in raw_dt: raw_dt = raw_dt.split("+")[0]
                if "." in raw_dt: raw_dt = raw_dt.split(".")[0]
                
                raw_dt = raw_dt.strip()

                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                
                five_years_ago = now - timedelta(days=5*365)
                if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                    date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                else:
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except Exception:
                pass
        # ---------------------------

        # Extract text and merge snippet
        title = _extract_text(soup.select_one(".box-article > h1"))
        info = _extract_text(soup.select_one(".info"))
        author_el = soup.select_one(".author > a")
        author = _extract_text(author_el)
        
        if info and " - " in info:
            parts = info.split(" - ")
            author = author or parts[0].strip()

        from .base_scraper import merge_perex_body
        snippet_text = _extract_text(soup.select_one("p.big"))
        content_block = soup.select_one("#articlebody")
        body_text = ""
        if content_block:
            for junk in content_block.select("script, style, .tags, .tag, .author, .info, .share, .social, .reklama, .box-reklama, [class*='reklama'], [class*='share']"):
                junk.decompose()
            paras = [
                p.get_text(" ", strip=True)
                for p in content_block.find_all("p")
                if p.get_text(strip=True) and not p.get_text(strip=True).lower().startswith("reklama")
            ]
            body_text = "\n\n".join(paras) if paras else content_block.get_text(" ", strip=True)
        
        full_content = merge_perex_body(snippet_text, body_text)
        
        if not full_content:
            return None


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
            "title": title or "Bez nadpisu",
            "url": url,
            "date": date_str,
            "author": author or "České Noviny",
            "source": "České noviny",
            "full_content": full_content
        }

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None