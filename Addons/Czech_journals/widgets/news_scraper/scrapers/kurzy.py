from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from datetime import datetime
from typing import Set, Dict, Any, Optional
import urllib.request
from bs4 import BeautifulSoup
import re

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Kurzy",
    "base_url": "https://www.kurzy.cz",
    "use_stealth": False,
    "resource_blocking": False,
    "locale": "cs-CZ"
}

BOILERPLATE_MARKERS = [
    r'(?m)Kryptoměny-Bitcoin,Ethereum Zlato',
    r'(?m)Dluhopisy,Podílové fondy',
    r'(?m)Ropa-PHM,Benzín,Nafta',
    r'(?m)^Akcie USA,\s*Akcie CZ,\s*DIP',
    r'(?m)^Podpora v nezaměstnanosti\s*$',
    r'(?m)^Úřad práce,\s*Mzda,\s*Platy',
    r'(?m)^Úrokové sazby,\s*Hypotéky',
    r'(?m)Poslední zprávy z rubriky',
    r'(?m)Kreslené vtipy Marka Simona',
]

def _fetch_kurzy_html(req, timeout=20, max_bytes=2_000_000):
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(max_bytes)
    return raw.decode('windows-1250', errors='replace')


# --- 2. HARVEST FUNCTION ---
async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        # Kurzy blocks Playwright headless aggressively, but standard urllib works perfectly.
        req = urllib.request.Request(
            SCRAPER_CONFIG["base_url"],
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        )
        
        loop = asyncio.get_running_loop()
        html = await loop.run_in_executor(None, _fetch_kurzy_html, req)
        
        soup = BeautifulSoup(html, 'html.parser')
        
        for a_tag in soup.find_all('a', href=True):
            url = a_tag['href']
            
            # Make sure it's an absolute URL
            if url.startswith('/'):
                url = "https://www.kurzy.cz" + url
            elif url.startswith('http') and "zpravy.kurzy.cz" not in url:
                continue # External link
            elif not url.startswith('http'):
                url = "https://zpravy.kurzy.cz/" + url
                
            # Articles are located on zpravy.kurzy.cz and start with the ID number
            # e.g. https://zpravy.kurzy.cz/861309-valna-hromada-cez-zive-vse-dulezite-pro-investory/
            if "zpravy.kurzy.cz/" in url:
                parts = url.split("zpravy.kurzy.cz/")
                if len(parts) == 2 and parts[1] and parts[1][0].isdigit():
                    unique_urls.add(url.split('?')[0])
                    
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
        
    return unique_urls

# --- 3. HELPER FUNCTIONS ---
async def _handle_consent(page):
    try:
        selectors = ['button:has-text("Consent")', 'button:has-text("Souhlasím")', '#didomi-notice-agree-button']
        for selector in selectors:
            btn = page.locator(selector).first
            if await btn.is_visible(timeout=5000):
                await btn.click()
                await asyncio.sleep(2)
                return True
        try:
            consent_btn = page.locator("button#c-p-bn")
            if await consent_btn.is_visible(timeout=2000):
                await consent_btn.click()
        except: pass
    except: pass
    return False

# --- 4. EXTRACTION FUNCTION ---
async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        # Kurzy blocks Playwright heavily. Use urllib for article fetching as well.
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        )
        loop = asyncio.get_running_loop()
        html = await loop.run_in_executor(None, _fetch_kurzy_html, req)
        
        soup = BeautifulSoup(html, 'html.parser')
        
        # TITLE
        title_el = soup.select_one("h1")
        title = title_el.get_text(strip=True) if title_el else soup.title.text if soup.title else ""
        if not title: return None

        # DATE
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
        date_el = soup.select_one(".zprtime, time")
        if date_el:
            extracted_date = date_el.get_text(strip=True)
            if extracted_date:
                date_str = extracted_date

        # AUTHOR
        author_el = soup.select_one("#zprautor b, .zprautor, [rel='author']")
        author = author_el.get_text(strip=True) if author_el else "Kurzy"

        # CONTENT
        full_content = ""
        zpr_el = soup.select_one("#zprtext")
        if zpr_el:
            for junk in zpr_el.select("script, style, aside, .reklama, [class*='ad']"):
                junk.decompose()
            full_content = zpr_el.get_text(separator=" ", strip=True)
            full_content = re.sub(r"[ \t]{2,}", " ", full_content).strip()
        if len(full_content) < 21:
            from .base_scraper import AbstractScraper
            full_content = AbstractScraper.extract_clean_soup_body(
                soup,
                ["#zprtext", "div.news-text", "div#zprava", "div.zprava", "div.article-body", "article", "main"],
                min_len=21,
            )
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