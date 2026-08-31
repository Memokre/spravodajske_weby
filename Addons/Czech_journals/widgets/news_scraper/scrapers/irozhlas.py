import asyncio
from datetime import datetime
from typing import Set, Dict, Any, Optional
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "iRozhlas.cz",
    "base_url": "https://www.irozhlas.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def get_front_page_links(page) -> Set[str]:
    unique_urls = set()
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
        # iRozhlas articles usually have a specific structure, but generally any link with many slashes or ending in html is an article
        article_links = [l for l in links if "irozhlas.cz" in l and (l.count("/") >= 4 or "-" in l) and not l.endswith("/")]
        from .base_scraper import AbstractScraper
        unique_urls.update([l for l in article_links if AbstractScraper.is_valid_article_url(l, base_domain="irozhlas.cz")])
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

        author_el = soup.select_one('.author, [rel="author"], span[itemprop="author"], .article-author, .meta__author')
        author = author_el.get_text(strip=True) if author_el else "iRozhlas"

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

        body_el = soup.select_one("article, main, .article-content, .article-body, #article-content, .b-detail")
        full_content = body_el.get_text(separator="\n", strip=True) if body_el else ""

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
            author = SCRAPER_CONFIG.get("name", "Redakce").replace(".cz", "")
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