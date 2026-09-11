import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page
from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import AbstractScraper

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "iDnes",
    "base_url": "https://www.idnes.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page: Page):
    try:
        btn = page.locator('.contentwall_ok, a:has-text("Souhlasím"), button:has-text("Souhlasím"), #didomi-notice-agree-button, .didomi-continue-without-agreeing').first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(1)
            return True
    except Exception:
        pass
    try:
        await page.evaluate("if (typeof Didomi !== 'undefined' && Didomi.setUserAgreeToAll) Didomi.setUserAgreeToAll()")
    except Exception:
        pass
    return False

# --- 3. IMPLEMENTATION ---

class IDnesScraper(AbstractScraper):
    async def get_front_page_links(self, page: Page) -> Set[str]:
        """Získava všetky dostupné odkazy z hlavnej stránky pomocou špecifických selektorov."""
        unique_urls = set()
        try:
            await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
            await _handle_consent(page)

            for _ in range(3):
                await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
                await asyncio.sleep(1.0)
                
            # Using your specific selector logic for the front page
            links = await page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => e.href)"
            )
            from .base_scraper import AbstractScraper
            valid_links = [l for l in links if "idnes.cz" in l and ".A" in l and "/s/" not in l and "tv.idnes" not in l and "blog.idnes" not in l and "reality.idnes" not in l and AbstractScraper.is_valid_article_url(l, base_domain="idnes.cz")]
            unique_urls.update(valid_links)
        except Exception as e:
            print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
        return unique_urls

    async def scrape_article(self, page: Page, url: str) -> Optional[Dict[str, Any]]:
        """
        Robustný scraper článku s unifikovanou logikou dátumu a zlúčeným obsahom.
        """
        try:
            context = page.context
            
            use_fallback = False
            soup = None
            try:
                response = await context.request.get(url, timeout=30000)
                content_bytes = await response.body()
                # iDnes uses windows-1250 encoding for older articles
                soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250")
                if not soup.find('h1') or "nastaveni-souhlasu" in response.url:
                    use_fallback = True
            except Exception as req_e:
                print(f"[{SCRAPER_CONFIG['name']}] Request.get failed, trying fallback: {req_e}")
                use_fallback = True

            if use_fallback:
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                await _handle_consent(page)
                
                if "nastaveni-souhlasu" in page.url:
                    try:
                        await page.wait_for_url(lambda u: "nastaveni-souhlasu" not in u, timeout=15000)
                    except Exception:
                        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                
                try:
                    await page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass

                content_str = await page.content()
                soup = BeautifulSoup(content_str, 'html.parser')

            # TITUL
            title_el = soup.find('h1')
            title = title_el.get_text(strip=True) if title_el else ""

            # AUTOR
            author_el = (
                soup.select_one('[itemprop="author"] [itemprop="name"]') or 
                soup.select_one('[itemprop="author"] [itemprop="additionalName"]') or
                soup.select_one(".authors a")
            )
            
            author = "iDnes"
            if author_el:
                author = author_el.get_text(strip=True)
                if not author and author_el.has_attr('href'):
                    author = author_el['href']
            else:
                author_meta = soup.find("meta", attrs={"name": "author"})
                if author_meta:
                    author = author_meta.get("content", "iDnes").strip()

            # --- DATE LOGIC (STANDARDIZED) ---
            now = datetime.now()
            date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

            date_meta = soup.find("meta", property="article:published_time")
            raw_dt = None
            if date_meta and date_meta.get("content"):
                raw_dt = date_meta["content"]

            if raw_dt:
                try:
                    raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "")
                    if "+" in raw_dt:
                        raw_dt = raw_dt.split("+")[0]
                    if "." in raw_dt:
                        raw_dt = raw_dt.split(".")[0]
                    raw_dt = raw_dt.strip()

                    dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                    five_years_ago = now - timedelta(days=5*365)
                    if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                    else:
                        date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                except Exception:
                    pass

            # PEREX / OPENER
            opener_el = soup.select_one(".opener") or soup.select_one(".perex")
            opener_text = opener_el.get_text(strip=True) if opener_el else ""
            
            # OBSAH ČLÁNKU
            body_container = soup.select_one("#art-text") or soup.select_one(".bbtext")
            body_text = ""
            if body_container:
                for s in body_container(["script", "style"]):
                    s.extract()
                paragraphs = body_container.find_all('p')
                body_text = "\n\n".join([p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)])

            # Unified content logic (merging perex into full_content)
            full_content = f"{opener_text}\n\n{body_text}".strip()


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

# --- Legacy Functional Interface (for backward compatibility) ---
_scraper = IDnesScraper()
get_front_page_links = _scraper.get_front_page_links
scrape_article = _scraper.scrape_article
