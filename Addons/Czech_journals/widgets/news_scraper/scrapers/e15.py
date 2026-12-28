from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from datetime import datetime
from typing import Set, Dict, Any, Optional
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "E15.cz",
    "base_url": "https://www.e15.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

PREFIX_PATTERNS = [
    r'^\s*e15\.cz\s*\n+',
    r'^\s*(?:Byznys|Finexpert|Domácí|Zahraniční|Názory a analýzy|Tech|Krypto|Reality|Auto|Životní styl|Ekonomika|Technologie a média|Průmysl a energetika)\s*\n+',
]

BOILERPLATE_MARKERS = [
    r'(?m)^Blesk hráči\s*$',
    r'(?m)^F1 Sport\s*$',
    r'(?m)^Blesk\.cz\s*$',
    r'(?m)^Reklama\s*$',
    r'(?m)^Doporučujeme\s*$',
    r'(?m)^Zdravotní pojištění OSVČ\s*$',
    r'(?m)^Životní pojištění a penzijní produkty\s*$',
]

async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        
        
        for _ in range(3):
            await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            await asyncio.sleep(1.0)
        try:
            consent_btn = page.locator("button#c-p-bn")
            if await consent_btn.is_visible(timeout=2000):
                await consent_btn.click()
        except: pass

        links = await page.eval_on_selector_all("a", "els => els.map(e => e.href)")
        import re as _re
        article_links = []
        for l in links:
            clean = l.split("?")[0].split("#")[0].rstrip("/")
            if "e15.cz/" not in clean:
                continue
            path = clean.split("e15.cz/", 1)[1]
            if not path or path.startswith(("e15-premium", "danove-priznani", "valka-na-ukrajine")):
                continue
            if _re.search(r"-\d{5,}$", path):
                article_links.append(clean)
        from .base_scraper import AbstractScraper
        unique_urls.update([l for l in article_links if AbstractScraper.is_valid_article_url(l, base_domain="e15.cz")])
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        html = await page.content()
        soup = BeautifulSoup(html, 'html.parser')

        title_el = soup.select_one('h1[itemprop="headline"], h1.article-title, h1')
        title = title_el.get_text(strip=True) if title_el else soup.title.text if soup.title else ""
        if not title: return None

        author_el = soup.select_one('.author__name') or soup.select_one('.author, [rel="author"], span[itemprop="author"], .article-author, .article-meta__author')
        author = author_el.get_text(strip=True) if author_el else ""

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
        
        date_el = soup.select_one('meta[property="article:published_time"]')
        raw_dt = None
        if date_el and date_el.get('content'):
            raw_dt = date_el['content'].strip()
        
        if raw_dt:
            try:
                raw_dt = raw_dt.replace("T", " ").replace("Z", "").split("+")[0].split(".")[0].strip()
                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except: pass

        from .base_scraper import AbstractScraper
        full_content = AbstractScraper.extract_clean_soup_body(
            soup,
            [".article-content", ".article-body", "#article-content", ".article__content", ".bbtext", "article", "main"],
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
