import asyncio
import traceback
from datetime import datetime
from typing import Dict, Any, List, Optional, Set
from urllib.parse import urljoin
from bs4 import BeautifulSoup

try:
    from Addons.Czech_journals.scrapers.base_scraper import BaseScraper
except ImportError:
    from .base_scraper import BaseScraper

from Addons.Czech_journals import database

BASE_URL = "https://www.novinky.cz/"
SOURCE_FULL = "novinky.cz"
SOURCE_SHORT = "novinky"

class NovinkyScraper(BaseScraper):
    def __init__(self, log_callback, progress_callback, stop_check_callback):
        # [CONFIG] Novinky crashes with stealth, so we turn it OFF.
        # We also disable resource blocking to ensure the CMP script loads.
        super().__init__(
            headless=True, 
            max_concurrency=3, 
            use_stealth_plugin=False, 
            enable_resource_blocking=False
        )
        self.log = log_callback
        self.progress = progress_callback
        self.should_stop = stop_check_callback

    async def _handle_consent(self, page):
        """Handles the 'cmp.seznam.cz' redirect loop."""
        for _ in range(10):
            current_url = page.url
            if "cmp.seznam.cz" in current_url:
                try:
                    btn = page.locator('button:has-text("Souhlasím a pokračovat"), button:has-text("Souhlasím"), button.szn-cmp-dialog__button--agree').first
                    if await btn.is_visible(timeout=2000):
                        self.log("[Consent] Clicking button...")
                        await btn.click()
                        await page.wait_for_url(lambda u: "novinky.cz" in u, timeout=15000)
                        return
                except:
                    pass
            elif "novinky.cz" in current_url:
                try:
                    modal = page.locator('button:has-text("Souhlasím")').first
                    if await modal.is_visible(timeout=500):
                        await modal.click()
                except:
                    pass
                return
            await asyncio.sleep(0.5)

    async def get_links(self) -> Set[str]:
        self.log("[Links] Requesting context...")
        context = await self.browser.new_context(locale="cs-CZ")
        page = await self.get_stealth_page(context)
        unique_urls = set()
        
        try:
            self.log(f"[Links] Navigating to {BASE_URL}...")
            await page.goto(BASE_URL, timeout=60000, wait_until="domcontentloaded")
            await self._handle_consent(page)

            if self.should_stop(): return set()

            # Scroll
            for _ in range(3):
                await page.keyboard.press("PageDown")
                await asyncio.sleep(1)

            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')

            raw_links = soup.select('a[href]')
            for link in raw_links:
                href = link.get('href')
                if not href: continue
                
                full_url = urljoin(BASE_URL, href)
                if '/clanek/' not in full_url: continue
                
                clean_url = full_url.split('#')[0].split('?')[0]
                unique_urls.add(clean_url)
                
                # [CAP] Artificial limit of 10 articles
                if len(unique_urls) >= 10:
                    self.log("[Limit] Reached 10 articles cap.")
                    break

            self.log(f"[Links] Found {len(unique_urls)} articles.")
            return unique_urls

        except Exception as e:
            self.log(f"[Links] Error: {e}")
            return set()
        finally:
            await context.close()

    async def process_article(self, url: str) -> Optional[Dict[str, Any]]:
        if self.should_stop(): return None

        try:
            async with self.semaphore:
                context = await self.browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    locale="cs-CZ"
                )
                page = await self.get_stealth_page(context)
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    await self._handle_consent(page)
                    await page.wait_for_timeout(2000) # Wait for hydration
                    html_content = await page.content()
                finally:
                    await context.close()

            soup = BeautifulSoup(html_content, 'html.parser')

            title_el = soup.select_one('div[data-dot="ogm-article-header"] h1') or soup.find('h1')
            title_text = title_el.get_text(strip=True) if title_el else "Not Found"
            if title_text == "Not Found": return None

            author = "Novinky.cz"
            author_el = soup.select_one('div[data-dot="mol-author_names"] a')
            if author_el: author = author_el.get_text(strip=True)

            date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            date_el = soup.select_one('time.mol-formatted-date')
            if date_el and date_el.get('datetime'):
                raw_dt = date_el['datetime']
                try:
                    if raw_dt.endswith("Z"): raw_dt = raw_dt.replace("Z", "+00:00")
                    dt_obj = datetime.fromisoformat(raw_dt)
                    date_str = dt_obj.strftime("%Y-%m-%d %H:%M:%S")
                except ValueError:
                    pass

            full_text_parts = []
            perex_el = soup.select_one('p[data-dot="ogm-article-perex"]')
            if perex_el: full_text_parts.append(perex_el.get_text(strip=True))

            rich_content = soup.select_one('div.ogm-content__richContent')
            if rich_content:
                blocks = rich_content.select('p, div[data-dot="mol-paragraph"]')
                for b in blocks:
                    t = b.get_text(separator=' ', strip=True)
                    if t: full_text_parts.append(t)
            
            if not full_text_parts: return None
            full_content = "\n\n".join(full_text_parts)

            return {
                "title": title_text,
                "url": url,
                "date": date_str,
                "author": author,
                "source": SOURCE_FULL,
                "content_snippet": full_content[:200] + "...",
                "full_content": full_content
            }

        except Exception as e:
            self.log(f"[Error] {url}: {e}")
            return None

# --- RUNNER ---

async def async_run_scraper(log, progress, stop) -> List[Dict[str, Any]]:
    scraper = NovinkyScraper(log, progress, stop)
    results = []
    try:
        log("[DB] Initializing...")
        database.init_db()
        await scraper.start()
        
        links = await scraper.get_links()
        total = len(links)
        
        if not total:
            log("No articles found.")
            return []
            
        log(f"Scraping {total} articles...")
        tasks = [scraper.process_article(url) for url in links]
        completed = 0
        
        for future in asyncio.as_completed(tasks):
            if stop(): break
            data = await future
            completed += 1
            progress(100 * completed / total)
            
            if data:
                saved = database.save_article(data)
                status = "Saved" if saved else "Duplicate"
                log(f"[{completed}/{total}] {status}: {data['title'][:30]}...")
                results.append(data)
                
    except Exception as e:
        log(f"Error: {e}")
        traceback.print_exc()
    finally:
        await scraper.stop()
    return results

def run_novinky_scraper(log, progress, stop):
    return asyncio.run(async_run_scraper(log, progress, stop))