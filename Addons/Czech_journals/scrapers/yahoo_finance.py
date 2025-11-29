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
# We assume base_scraper.py is in the same package/folder
try:
    from Addons.Czech_journals.scrapers.base_scraper import BaseScraper
except ImportError:
    # Fallback for local testing if path differs
    from .base_scraper import BaseScraper

from Addons.Czech_journals import database

# --- CONSTANTS ---
BASE_URL = "https://finance.yahoo.com/"
SOURCE_SHORT = "yahoo"
SOURCE_FULL = "finance.yahoo.com"

# --- HELPER FUNCTIONS (Preserved from your original code) ---

def get_md5_hash(url: str) -> str:
    return hashlib.md5(url.encode('utf-8')).hexdigest()[-8:]

def filter_tickers(raw_text: str) -> list[str]:
    ticker_pattern = re.compile(r'\b[A-Z]{1,5}(?:\.[A-Z]{1,2})?\b')
    potential_tickers = ticker_pattern.findall(raw_text)
    return sorted(list(set(potential_tickers)))

def extract_financial_metrics(content: str) -> dict[str, list[str]]:
    percent_pattern = re.compile(r'([+-]?\s*\d{1,3}(?:\.\d+)?)\s*%')
    dollar_pattern = re.compile(r'\$[,\d]{1,16}\.\d{2}\b')
    acronym_pattern = re.compile(r'\b(GDP|CPI|Fed|IPO|M&A|CEO|CFO|EPS|EBITDA|S&P|Q\d)\b')
    
    percentages = [match.group(1).strip() for match in percent_pattern.finditer(content)]
    dollars = dollar_pattern.findall(content)
    acronyms = acronym_pattern.findall(content)

    return {
        "percentages": percentages,
        "dollar_values": dollars,
        "acronyms": acronyms
    }

# --- ASYNC SCRAPER CLASS ---

class YahooScraper(BaseScraper):
    def __init__(self, log_callback, progress_callback, stop_check_callback):
        # Initialize BaseScraper with 5 concurrent tabs
        # You can increase max_concurrency if your machine has more RAM
        super().__init__(headless=True, max_concurrency=5)
        self.log = log_callback
        self.progress = progress_callback
        self.should_stop = stop_check_callback

    async def get_links(self) -> Set[str]:
        """
        Navigates to the main page, scrolls to load dynamic content, and extracts links.
        Uses a fresh Stealth Context.
        """
        self.log("[Links] Requesting stealth context...")
        context = await self.browser.new_context()
        page = await self.get_stealth_page(context)
        
        try:
            self.log(f"[Links] Navigating to {BASE_URL}...")
            await page.goto(BASE_URL, timeout=60000, wait_until="domcontentloaded")
            
            # 1. Handle Cookie Popup (Simplified async version)
            try:
                # Yahoo often uses 'consent' or 'agree' in name attributes
                # We wait briefly to see if it pops up
                btn = page.locator('button[name="agree"], button[name="reject"], button:has-text("Accept")').first
                if await btn.is_visible(timeout=5000):
                    self.log("[Links] Cookie popup detected. Clicking...")
                    await btn.click()
                    await asyncio.sleep(1)
            except Exception:
                pass # Popup might not appear, ignore errors

            if self.should_stop(): return set()

            # 2. Scroll logic (Matches your funcs.py logic but async)
            self.log("[Links] Scrolling to trigger lazy loading...")
            for _ in range(5):
                await page.keyboard.press("PageDown")
                await asyncio.sleep(1.5)
            
            await page.keyboard.press("End")
            await asyncio.sleep(2)

            # 3. Extract Content
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')
            unique_urls = set()

            # A. Hero Section Parsing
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

            # B. News Stream Parsing
            news_stream = soup.find('div', attrs={'data-testid': 'news-stream'})
            stream_count = 0
            if news_stream:
                stream_items = news_stream.find_all('li', class_='stream-item')
                for item in stream_items:
                    link = item.find('a', href=True)
                    if link:
                        href = link['href']
                        abs_url = urljoin(BASE_URL, href)
                        
                        # Apply your filters
                        if "noisefreefinance.com" in abs_url: continue
                        if '/news/' not in abs_url and '/m/' not in abs_url: continue

                        cleaned_url = abs_url.split('?')[0]
                        unique_urls.add(cleaned_url)
                        stream_count += 1
            
            self.log(f"[Links] Found {stream_count} links in stream. Total unique: {len(unique_urls)}")
            return unique_urls

        except Exception as e:
            self.log(f"[Links] Error: {e}")
            return set()
        finally:
            await context.close()

    async def process_article(self, url: str) -> Optional[Dict[str, Any]]:
        """
        Fetches and parses a single article using BaseScraper's robust fetcher.
        """
        if self.should_stop(): return None

        try:
            # Use BaseScraper to get raw HTML (handles retries & stealth automatically)
            result = await self.fetch_page_content(url)
            html_content = result['html']
            
            soup = BeautifulSoup(html_content, 'html.parser')

            # --- Parsing Logic (Matches your original scrape_article_page) ---
            title = soup.select_one('h1.cover-title')
            title_text = title.get_text(strip=True) if title else "Not Found"

            author = "Not Found"
            author_container = soup.select_one('div.byline-attr-author')
            if author_container:
                if author_container.find('a'):
                    author = author_container.find('a').get_text(strip=True)
                else:
                    author_text = author_container.get_text(strip=True)
                    if '<span' in author_text:
                        author = author_text.split('<span')[0].strip()
                    else:
                        author = author_text.strip()

            time_el = soup.select_one('div.byline-attr-time-style time.byline-attr-meta-time')
            date_str = time_el['datetime'] if time_el and time_el.has_attr('datetime') else datetime.now().isoformat()

            article_body = soup.find('div', attrs={'data-testid': 'article-body'})
            paragraphs = [p.get_text(strip=True) for p in article_body.find_all('p')] if article_body else []
            full_text = "\n".join(filter(None, paragraphs))

            if not full_text:
                return None

            # Tickers & Metrics
            ticker_box = soup.find('div', class_="scroll-carousel yf-r5lvmz")
            tags = filter_tickers(ticker_box.get_text(separator=' ', strip=True)) if ticker_box else []
            
            metrics = extract_financial_metrics(full_text)
            tags.extend([f"PCT:{p}" for p in metrics["percentages"]])
            tags.extend([f"USD:{d}" for d in metrics["dollar_values"]])
            tags.extend([f"ACR:{a}" for a in metrics["acronyms"]])
            
            tags_str = str(sorted(list(set(tags))))

            return {
                "title": title_text,
                "url": url,
                "date": date_str,
                "author": author,
                "source": SOURCE_FULL,
                "content_snippet": full_text[:200] + "...",
                "full_content": full_text,
                "tags": tags_str
            }

        except Exception as e:
            # Uncomment for detailed debugging if needed:
            # self.log(f"Error parsing {url}: {e}") 
            return None

# --- MAIN ORCHESTRATION ---

async def async_run_scraper(log, progress, stop) -> List[Dict[str, Any]]:
    """
    The main async entry point.
    """
    scraper = YahooScraper(log, progress, stop)
    results = []
    
    try:
        log("[DB] Initializing database...")
        database.init_db()
        
        # 1. Start Browser Engine
        await scraper.start()
        
        # 2. Get Links
        if stop(): return []
        links = await scraper.get_links()
        total = len(links)
        
        if not total:
            log("No links found.")
            return []
            
        log(f"Found {total} unique articles. Starting async scrape...")
        
        # 3. Scrape Articles Concurrently
        # We create a list of tasks. BaseScraper's semaphore limits active tabs to 5.
        tasks = [scraper.process_article(url) for url in links]
        
        # Monitor progress as tasks finish
        completed = 0
        for future in asyncio.as_completed(tasks):
            if stop(): 
                log("Stop requested. Cancelling pending tasks...")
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
                # log(f"[{completed}/{total}] Skipped (empty/error).")
                pass

    except Exception as e:
        log(f"Critical Scraper Error: {e}")
        traceback.print_exc() # Print full stack trace to console for developer
    finally:
        # Always clean up browser resources!
        await scraper.stop()
        
    log(f"Scraping finished. Processed {len(results)} articles.")
    return results

def run_yahoo_scraper(
    log_callback: Callable[[str], None], 
    progress_callback: Callable[[float], None], 
    stop_check_callback: Callable[[], bool]
) -> List[Dict[str, Any]]:
    """
    Synchronous entry point called by the Widget Thread.
    Wraps the async logic in asyncio.run().
    """
    return asyncio.run(async_run_scraper(log_callback, progress_callback, stop_check_callback))