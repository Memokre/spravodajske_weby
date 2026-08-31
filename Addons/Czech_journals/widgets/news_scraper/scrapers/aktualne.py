import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime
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

# --- 2. HELPER FUNCTIONS ---
async def _handle_consent(page: Page):
    """
    Pomocná funkcia na kliknutie na súhlas s cookies.
    """
    try:
        btn = page.locator('button:has-text("Souhlasím"), #didomi-notice-agree-button').first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(1) 
            return True
    except:
        pass
    return False

# --- 3. IMPLEMENTATION ---
class AktualneScraper(AbstractScraper):
    async def get_front_page_links(self, page: Page) -> Set[str]:
        unique_urls = set()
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
                
                # Normalize URL
                if url.startswith('//'):
                    url = "https:" + url
                elif url.startswith('/'):
                    url = "https://www.aktualne.cz" + url
                    
                # Filter valid articles (contain /r~)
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
            
            # TITLE
            title_el = page.locator("h1").first
            title = await title_el.inner_text() if await title_el.count() > 0 else ""
            if not title:
                return None

            # DATE
            now = datetime.now()
            date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
            date_el = page.locator(".article__date, time, .date").first
            if await date_el.count() > 0:
                date_str = await date_el.inner_text()

            # AUTHOR
            author_el = page.locator(".article__author, [rel='author'], .author").first
            author = await author_el.inner_text() if await author_el.count() > 0 else ""

            content_parts = []
            paragraphs = await page.locator(".article__content p, article p, main p, p").all()
            for p in paragraphs:
                text = (await p.inner_text()).strip()
                if text and len(text) > 20:
                    content_parts.append(text)

            full_content = "\n\n".join(content_parts)
            if not full_content:
                return None


            # --- GENERIC AUTHOR FALLBACK ---
            if not author or author == SCRAPER_CONFIG.get("name", author) or author.lower() in ["redakce", "neznámý", "neznámý autor"]:
                try:
                    # Try robust meta tags
                    meta_auth = page.locator("meta[name='author'], meta[property='article:author'], meta[name='twitter:creator'], meta[name='cxenseparse:ubt-authors']").first
                    if await meta_auth.count() > 0:
                        content_val = await meta_auth.get_attribute("content")
                        if content_val:
                            author = content_val.strip()
                    
                    if not author or author == SCRAPER_CONFIG.get("name", author):
                        # Try generic classes
                        gen_el = page.locator(".author, .article-author, .author-name, [rel='author'], [itemprop='author']").first
                        if await gen_el.count() > 0:
                            author = (await gen_el.inner_text()).strip()
                except:
                    pass
                        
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

# --- Legacy Functional Interface (for backward compatibility) ---
_scraper = AktualneScraper()
get_front_page_links = _scraper.get_front_page_links
scrape_article = _scraper.scrape_article
