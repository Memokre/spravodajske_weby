import asyncio
import random
import re
import hashlib
import traceback
import sys
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable, Set
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- IMPORTS ---
try:
    from Addons.Czech_journals.scrapers.base_scraper import BaseScraper
except ImportError:
    from .base_scraper import BaseScraper

from Addons.Czech_journals import database

# --- CONSTANTS ---
BASE_URL = "https://finance.yahoo.com/"
SOURCE_SHORT = "yahoo"
SOURCE_FULL = "finance.yahoo.com"

# --- ASYNC SCRAPER CLASS ---

class YahooScraper(BaseScraper):
    def __init__(self, log_callback, progress_callback, stop_check_callback):
        super().__init__(headless=True, max_concurrency=5)
        self.log = log_callback
        self.progress = progress_callback
        self.should_stop = stop_check_callback

    async def _handle_consent(self, page):
        """Handles cookie popups."""
        try:
            accept_btn = page.locator('button[name="agree"], button:has-text("Accept all")').first
            reject_btn = page.locator('button[name="reject"], button:has-text("Reject all")').first
            
            if await accept_btn.is_visible(timeout=3000):
                self.log("[Stealth] Clicking 'Accept all' cookies...")
                await accept_btn.click()
                await asyncio.sleep(2)
            elif await reject_btn.is_visible(timeout=3000):
                self.log("[Stealth] Clicking 'Reject all' cookies...")
                await reject_btn.click()
                await asyncio.sleep(2)
        except Exception:
            pass

    async def get_links(self) -> Set[str]:
        """Navigates to main page to collect links."""
        self.log("[Links] Requesting stealth context...")
        context = await self.browser.new_context()
        page = await self.get_stealth_page(context)
        
        try:
            self.log(f"[Links] Navigating to {BASE_URL}...")
            await page.goto(BASE_URL, timeout=60000, wait_until="domcontentloaded")
            await self._handle_consent(page)

            if self.should_stop(): return set()

            self.log("[Links] Scrolling...")
            for _ in range(5):
                await page.keyboard.press("PageDown")
                await asyncio.sleep(1.5)
            await page.keyboard.press("End")
            await asyncio.sleep(2)

            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')
            unique_urls = set()

            # Target 'module-hero'
            target_section = soup.find('section', class_='module-hero')
            
            hero_count = 0
            if target_section:
                for link in target_section.find_all('a', href=True):
                    href = link['href']
                    if '/news/' in href:
                        full_url = urljoin(BASE_URL, href).split('?')[0]
                        unique_urls.add(full_url)
                        hero_count += 1
            
            self.log(f"[Links] Found {hero_count} links in Hero section.")

            news_stream = soup.find('div', attrs={'data-testid': 'news-stream'})
            if news_stream:
                stream_items = news_stream.find_all('li', class_='stream-item')
                for item in stream_items:
                    link = item.find('a', href=True)
                    if link:
                        href = link['href']
                        abs_url = urljoin(BASE_URL, href)
                        
                        if "noisefreefinance.com" in abs_url: continue
                        if '/news/' not in abs_url and '/m/' not in abs_url: continue

                        cleaned_url = abs_url.split('?')[0]
                        unique_urls.add(cleaned_url)
            
            self.log(f"[Links] Total unique links found: {len(unique_urls)}")
            return unique_urls

        except Exception as e:
            self.log(f"[Links] Critical Error: {e}")
            traceback.print_exc()
            return set()
        finally:
            await context.close()

    async def process_article(self, url: str) -> Optional[Dict[str, Any]]:
        if self.should_stop(): return None

        try:
            async with self.semaphore:
                context = await self.browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                )
                page = await self.get_stealth_page(context)
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    await self._handle_consent(page)
                    html_content = await page.content()
                finally:
                    await context.close()

            soup = BeautifulSoup(html_content, 'html.parser')

            # 1. Parse Title
            title = soup.select_one('h1.cover-title')
            if not title: title = soup.select_one('h1')
            title_text = title.get_text(strip=True) if title else "Not Found"
            
            if title_text == "Not Found":
                return None

            # 2. Parse Author
            author = "Not Found"
            author_container = soup.select_one('div.byline-attr-author') or soup.select_one('.caas-attr-author')
            if author_container:
                if author_container.find('a'):
                    author = author_container.find('a').get_text(strip=True)
                else:
                    txt = author_container.get_text(strip=True)
                    author = txt.split('<span')[0].strip() if '<span' in txt else txt

            # 3. Parse Date (Standardized)
            date_obj = datetime.now() # Default to NOW if all else fails
            
            # Try Priority 1: The ISO attribute (Most reliable)
            time_el = soup.select_one('div.byline-attr-time-style time')
            if not time_el: time_el = soup.find('time')

            if time_el and time_el.has_attr('datetime'):
                raw_dt = time_el['datetime']
                try:
                    # Fix the 'Z' issue immediately at source
                    if raw_dt.endswith("Z"):
                        raw_dt = raw_dt.replace("Z", "+00:00")
                    date_obj = datetime.fromisoformat(raw_dt)
                except ValueError:
                    pass # Keep 'now'
            else:
                # Priority 2: Text-based fallback
                time_span = soup.select_one('.caas-attr-meta-time')
                if time_span:
                    # Try to parse "Tue, Nov 28, 2023..."
                    # If complex parsing fails, we stick with 'now' to keep DB schema clean
                    pass

            # Format as SQL-friendly string (No 'T', no 'Z')
            date_str = date_obj.strftime("%Y-%m-%d %H:%M:%S")

            # 4. Parse Body
            article_body = soup.find('div', attrs={'data-testid': 'article-body'})
            if not article_body:
                article_body = soup.select_one('.caas-body')

            if article_body:
                paragraphs = [p.get_text(strip=True) for p in article_body.find_all('p')]
                full_text = "\n".join(filter(None, paragraphs))
            else:
                return None

            if not full_text:
                return None

            return {
                "title": title_text,
                "url": url,
                "date": date_str, # Clean SQL format
                "author": author,
                "source": SOURCE_FULL,
                "content_snippet": full_text[:200] + "...",
                "full_content": full_text
            }

        except Exception as e:
            self.log(f"[Error] {url}: {e}")
            return None

# --- MAIN ORCHESTRATION ---

async def async_run_scraper(log, progress, stop) -> List[Dict[str, Any]]:
    scraper = YahooScraper(log, progress, stop)
    results = []
    
    try:
        log("[DB] Initializing database...")
        database.init_db()
        
        await scraper.start()
        
        links = await scraper.get_links()
        total = len(links)
        
        if not total:
            log("No links found on main page.")
            return []
            
        log(f"Starting batch scrape of {total} articles...")
        
        tasks = [scraper.process_article(url) for url in links]
        completed = 0
        
        for future in asyncio.as_completed(tasks):
            if stop(): 
                log("Stop requested.")
                break
            
            data = await future
            completed += 1
            progress(100 * completed / total)
            
            if data:
                saved = database.save_article(data)
                status = "Saved" if saved else "Duplicate"
                log(f"[{completed}/{total}] {status}: {data['title'][:30]}...")
                results.append(data)
            else:
                pass

    except Exception as e:
        log(f"Global Scraper Error: {e}")
        traceback.print_exc()
    finally:
        await scraper.stop()
        
    log(f"Batch finished. {len(results)} valid articles collected.")
    return results

def run_yahoo_scraper(
    log_callback: Callable[[str], None], 
    progress_callback: Callable[[float], None], 
    stop_check_callback: Callable[[], bool]
) -> List[Dict[str, Any]]:
    return asyncio.run(async_run_scraper(log_callback, progress_callback, stop_check_callback))