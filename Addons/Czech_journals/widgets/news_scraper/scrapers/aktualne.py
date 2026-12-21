from __future__ import annotations
from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from typing import Set, Dict, Any, Optional, TYPE_CHECKING
from datetime import datetime
if TYPE_CHECKING:
    from playwright.async_api import Page
from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import AbstractScraper

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Aktuálně",
    "base_url": "https://www.aktualne.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

BOILERPLATE_MARKERS = [
    r'Vaše nastavení platí pro následující stránky: Aktuálně\.cz',
]

# --- 2. HELPER FUNCTIONS ---
async def _handle_consent(page: Page):
    try:
        btn = page.locator('#didomi-notice-agree-button, button:has-text("Souhlasím"), a:has-text("Souhlasím"), .didomi-continue-without-agreeing').first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(1)
            return True
    except Exception:
        pass
    try:
        await page.evaluate("if (window.Didomi && window.Didomi.setUserAgreeToAll) window.Didomi.setUserAgreeToAll()")
    except Exception:
        pass
    return False

class AktualneScraper(AbstractScraper):
    async def get_front_page_links(self, page: Page) -> Set[str]:
        unique_urls = OrderedUrlSet()
        try:
            await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=45000)
            await _handle_consent(page)
            
            last_height = await page.evaluate("document.body.scrollHeight")
            same_counter = 0
            while True:
                await page.mouse.wheel(0, 2000)
                await asyncio.sleep(1.0)
                new_height = await page.evaluate("document.body.scrollHeight")
                if new_height == last_height:
                    same_counter += 1
                    if same_counter >= 3:
                        break
                else:
                    same_counter = 0
                last_height = new_height
                
            links = await page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => e.getAttribute('href'))"
            )
            
            for url in links:
                if not url:
                    continue
                
                if url.startswith('//'):
                    url = "https:" + url
                elif url.startswith('/'):
                    url = "https://www.aktualne.cz" + url
                    
                if "aktualne.cz" in url and "/r~" in url:
                    from .base_scraper import AbstractScraper
                    if AbstractScraper.is_valid_article_url(url, base_domain="aktualne.cz"):
                        unique_urls.add(url.split('?')[0])
                    
        except Exception as e:
            print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
            
        return unique_urls

    async def scrape_article(self, page: Page, url: str) -> Optional[Dict[str, Any]]:
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await _handle_consent(page)
            
            title_el = page.locator("h1").first
            title = await title_el.inner_text() if await title_el.count() > 0 else ""
            if not title:
                return None
            title = title.strip()

            date_str = ""
            time_el = page.locator("time.e-ui-authors-and-date__date, time[datetime], .article__date, time").first
            if await time_el.count() > 0:
                dt = await time_el.get_attribute("datetime")
                if not dt:
                    dt = await time_el.get_attribute("data-e-ui-timeago-datetime-value")
                if dt:
                    date_str = dt.strip()
            if not date_str:
                meta_date = page.locator("meta[property='article:published_time'], meta[name='publication_date']").first
                if await meta_date.count() > 0:
                    val = await meta_date.get_attribute("content")
                    if val:
                        date_str = val.strip()
            if not date_str and await time_el.count() > 0:
                raw_txt = (await time_el.inner_text()).strip()
                if raw_txt and any(ch.isdigit() for ch in raw_txt) and "před" not in raw_txt.lower():
                    date_str = raw_txt
            if not date_str:
                now = datetime.now()
                date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

            author_labels = await page.locator(".e-ui-authors-and-date__author-label").all()
            author_list = []
            for a in author_labels:
                txt = (await a.inner_text()).strip().rstrip(",")
                if txt and txt not in author_list:
                    author_list.append(txt)
            author = ", ".join(author_list)

            if not author:
                meta_auth = page.locator("meta[name='author'], meta[property='article:author'], meta[name='twitter:creator'], meta[name='cxenseparse:ubt-authors']").first
                if await meta_auth.count() > 0:
                    val = await meta_auth.get_attribute("content")
                    if val:
                        author = val.strip()

            if not author:
                author_el = page.locator(".e-ui-authors-and-date__author, .article__author, [rel='author'], .author").first
                if await author_el.count() > 0:
                    author = (await author_el.inner_text()).strip().split("\n")[0].rstrip(",")

            if not author or author == SCRAPER_CONFIG.get("name", author) or author.lower() in ["redakce", "neznámý", "neznámý autor"]:
                author = SCRAPER_CONFIG.get("name", "Neznámý").replace(".cz", "")

            noise_phrases = [
                "beginning of dialog window",
                "end of dialog window",
                "this is a modal window",
                "bez souhlasu economia",
                "jakékoliv užití obsahu",
                "zásadách ochrany osobních",
                "chcete-li používat naše stránky bez reklamy",
                "souhlas se zpracováním údajů",
                "reklamu přizpůsobíme vašim zájmům"
            ]

            perex = ""
            perex_el = page.locator(".e-web-aktualne-articles-show-header__perex, .article__perex, .perex").first
            if await perex_el.count() > 0:
                perex = (await perex_el.inner_text()).strip()

            content_parts = []
            if perex and not any(p in perex.lower() for p in noise_phrases):
                content_parts.append(perex)

            body_loc = page.locator(".e-web-aktualne-articles-show-body .f-tiptap-content p, .e-articles-show-body-tiptap p, .article__content p, .article__body p")
            p_count = await body_loc.count()
            if p_count == 0:
                body_loc = page.locator("article p, main .content p")
                p_count = await body_loc.count()

            for i in range(p_count):
                elem = body_loc.nth(i)
                is_related = await elem.evaluate("el => !!el.closest('.e-tiptap-node-contents-related-article, .e-web-aktualne-articles-show-recommended, .e-web-aktualne-articles-timeline, .e-web-aktualne-articles-card-horizontal, #didomi-host')")
                if is_related:
                    continue
                txt = (await elem.inner_text()).strip()
                if txt and len(txt) > 20 and not any(p in txt.lower() for p in noise_phrases):
                    content_parts.append(txt)

            full_content = "\n\n".join(content_parts)
            if not full_content:
                return None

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

# --- Legacy Functional Interface (for backward compatibility) ---
_scraper = AktualneScraper()
get_front_page_links = _scraper.get_front_page_links
scrape_article = _scraper.scrape_article
