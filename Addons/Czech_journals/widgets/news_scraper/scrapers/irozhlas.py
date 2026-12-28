from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
import re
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

BOILERPLATE_MARKERS = [
    r"Sledujte nás na Facebooku",
    r"Sledujte nás na Twitteru",
    r"Sledujte nás na Instagramu",
]

ARTICLE_URL_RE = re.compile(r"_\d{10}_[a-z0-9]{2,5}$", re.IGNORECASE)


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
        except Exception:
            pass

        links = await page.eval_on_selector_all("a", "els => els.map(e => e.href)")
        from .base_scraper import AbstractScraper
        for raw_link in links:
            clean_url = raw_link.split("?")[0].split("#")[0].rstrip("/")
            if "irozhlas.cz" in clean_url and ARTICLE_URL_RE.search(clean_url):
                if AbstractScraper.is_valid_article_url(clean_url, base_domain="irozhlas.cz"):
                    unique_urls.add(clean_url)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls


async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        resp = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        if resp is not None and resp.status >= 400:
            print(f"[{SCRAPER_CONFIG['name']}] HTTP {resp.status}: {url}")
            return None
        try:
            consent_btn = page.locator("button#c-p-bn")
            if await consent_btn.is_visible(timeout=500):
                await consent_btn.click()
        except Exception:
            pass
        html = await page.content()
        soup = BeautifulSoup(html, 'html.parser')

        title = ""
        title_el = soup.select_one('.b-detail h1, article h1, h1[itemprop="headline"], h1.article-title')
        if title_el:
            cand = title_el.get_text(strip=True)
            if cand and cand.lower() not in ("irozhlas", "irozhlas.cz"):
                title = cand
        if not title:
            og_title = soup.select_one('meta[property="og:title"]')
            if og_title and og_title.get("content"):
                title = og_title["content"].split("|")[0].strip()
        if not title and soup.title:
            title = soup.title.text.split("|")[0].strip()
        if not title:
            print(f"[{SCRAPER_CONFIG['name']}] Missing title: {url}")
            return None

        author_el = soup.select_one('.author, [rel="author"], span[itemprop="author"], .article-author, .meta__author')
        author = author_el.get_text(strip=True) if author_el else "iRozhlas"

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        raw_dt = None
        date_el = soup.select_one('meta[property="article:published_time"]')
        if date_el and date_el.get('content'):
            raw_dt = date_el['content'].strip()
        else:
            time_el = soup.select_one('.b-detail time[datetime], time[datetime]')
            if time_el and time_el.get('datetime'):
                raw_dt = time_el['datetime'].strip()

        if raw_dt:
            raw_dt = raw_dt.replace("T", " ").replace("Z", "").split("+")[0].split(".")[0].strip()
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
                try:
                    dt_obj = datetime.strptime(raw_dt, fmt)
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                    break
                except ValueError:
                    continue

        body_el = soup.select_one(".b-detail, article, .article-content, .article-body, #article-content, main")
        full_content = ""
        if body_el:
            for junk in body_el.select("script, style, aside, .m-social, .c-social, .b-inline, [class*='social'], [class*='related'], [class*='share']"):
                junk.decompose()
            paras = [p.get_text(" ", strip=True) for p in body_el.find_all("p") if p.get_text(strip=True)]
            full_content = "\n\n".join(paras) if paras else body_el.get_text(separator="\n", strip=True)

        if not full_content:
            return None

        if not author or author == SCRAPER_CONFIG.get("name", author) or author.lower() in ["redakce", "neznámý", "neznámý autor"]:
            meta_auth = soup.select_one("meta[name='author'], meta[property='article:author'], meta[name='twitter:creator'], meta[name='cxenseparse:ubt-authors']")
            if meta_auth and meta_auth.get("content"):
                author = meta_auth.get("content").strip()
                if 'http' in author and 'novinari' in author:
                    author = author.split('/')[-1].split('.')[0].replace('-', ' ').title()
            else:
                gen_el = soup.select_one(".author, .article-author, .author-name, [rel='author'], [itemprop='author'], #zprautor")
                if gen_el:
                    author = gen_el.get_text(separator=' ', strip=True)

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