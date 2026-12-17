from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional

SCRAPER_CONFIG = {
    "name": "Euro.cz",
    "base_url": "https://www.euro.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}


def _parse_euro_date(text: str) -> str:
    if not text:
        return ""
    t = text.strip().lower()
    now = datetime.now()
    if t.startswith("dnes"):
        m = re.search(r'(\d{1,2}):(\d{2})', t)
        if m:
            return now.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
        return now.strftime("%Y-%m-%d 00:00:00")
    if t.startswith("včera") or t.startswith("vcera"):
        base = now - timedelta(days=1)
        m = re.search(r'(\d{1,2}):(\d{2})', t)
        if m:
            return base.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")
        return base.strftime("%Y-%m-%d 00:00:00")
    m = re.search(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})(?:\s+(\d{1,2}):(\d{2}))?', t)
    if m:
        d, mo, y, hh, mm = m.groups()
        hh = hh or "00"
        mm = mm or "00"
        return f"{y}-{mo.zfill(2)}-{d.zfill(2)} {hh.zfill(2)}:{mm.zfill(2)}:00"
    return text.strip()


async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        
        for _ in range(2):
            await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            await asyncio.sleep(1.5)
            
        links = await page.query_selector_all("a")
        for link in links:
            href = await link.get_attribute("href")
            if not href:
                continue
            href = href.strip()
            if href.startswith("/"):
                href = "https://www.euro.cz" + href
            href = href.split("#")[0].split("?")[0]
            if "euro.cz" in href:
                if ("/clanky/" in href or "/byznys/" in href or "/politika/" in href or "/light/" in href) and len(href) > 40:
                    if "/rubrika/" not in href and "/tag/" not in href and "/autor/" not in href:
                        from .base_scraper import AbstractScraper
                        if AbstractScraper.is_valid_article_url(href, base_domain="euro.cz"):
                            unique_urls.add(href)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        
        title_elem = await page.query_selector("h1")
        title = (await title_elem.inner_text()).strip() if title_elem else "No title found"
        
        perex_elem = await page.query_selector(".design-article__perex-content, .perex, .article-perex, p.lead, meta[name='description']")
        if perex_elem:
            if await perex_elem.evaluate("el => el.tagName") == "META":
                perex = (await perex_elem.get_attribute("content") or "").strip()
            else:
                perex = (await perex_elem.inner_text()).strip()
        else:
            perex = ""
            
        paragraphs = await page.query_selector_all(".o-article__text p, .o-article__content p, article p, .article-body p, .content p, .article-content p, .post-content p, .detail-clanku p, .entry-content p")
        content_texts = []
        for p_tag in paragraphs:
            text = (await p_tag.inner_text()).strip()
            if text:
                content_texts.append(text)
        
        from .base_scraper import merge_perex_body
        full_content = merge_perex_body(perex, "\n".join(content_texts))
        
        date = ""
        date_elem = await page.query_selector("meta[property='article:published_time'], time, .m-information-date__text, .m-information-date, .date, .time, .article__date")
        if date_elem:
            tag = await date_elem.evaluate("el => el.tagName")
            if tag == "META":
                date = await date_elem.get_attribute("content") or ""
            elif tag == "TIME":
                date = await date_elem.get_attribute("datetime") or ""
            if not date:
                date = await date_elem.inner_text()
            date = _parse_euro_date(date)
                
        author_names = []
        meta_author = await page.query_selector("meta[name='author'], meta[property='article:author']")
        if meta_author:
            name = await meta_author.get_attribute("content")
            if name and name.strip():
                author_names.append(name.strip())
                
        if not author_names:
            author_elements = await page.query_selector_all(".m-information-author__name, .m-information-author, a[href*='/autor/'], .article__author, .author-name, .author")
            for el in author_elements:
                name = (await el.inner_text()).strip()
                if name and name not in author_names:
                    author_names.append(name)
        
        author = ", ".join(author_names) if author_names else "Neznámý"
        
        return {
            "title": title,
            "url": url,
            "date": date,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None
