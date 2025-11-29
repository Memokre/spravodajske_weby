import sys
import subprocess
import time
import random
import re
import hashlib
from datetime import datetime
from typing import Dict, Any, List, Optional, Callable
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from Addons.Czech_journals.browser_manager import BrowserManager

# Database Import
from Addons.Czech_journals import database

# Playwright Import
try:
    from playwright.sync_api import sync_playwright, Page, Error as PlaywrightError
except ImportError:
    sync_playwright = None

# --- CONSTANTS ---
BASE_URL = "https://finance.yahoo.com/"
SOURCE_SHORT = "yahoo"
SOURCE_FULL = "finance.yahoo.com"

# --- HELPER FUNCTIONS ---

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

def ensure_browsers_installed(log_callback: Callable[[str], None] = print):
    try:
        log_callback("[Setup] Checking Playwright browsers...")
        subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
    except Exception as e:
        log_callback(f"[Setup] Warning: Browser install check failed: {e}")

# --- PLAYWRIGHT INTERACTIONS ---

def handle_cookie_popup(page: 'Page', url: str, log_callback: Callable[[str], None]):
    log_callback(f"[Cookies] Navigating to {url}...")
    try:
        page.goto(url, timeout=60000)
        page.wait_for_load_state('domcontentloaded')
        time.sleep(2)

        accept_button = page.locator('button[name="agree"], button:has-text("Accept all")').first
        reject_button = page.locator('button[name="reject"], button:has-text("Reject all")').first

        if accept_button.is_visible():
            log_callback("[Cookies] Popup detected. Clicking 'Accept'...")
            accept_button.click()
            time.sleep(2)
        elif reject_button.is_visible():
            log_callback("[Cookies] Popup detected. Clicking 'Reject'...")
            reject_button.click()
            time.sleep(2)
        else:
            log_callback("[Cookies] No popup found.")
            
    except Exception as e:
        log_callback(f"[Cookies] Warning: {e}")


def scrape_article_links(page: 'Page', base_url: str, log_callback: Callable[[str], None]) -> set[str]:
    log_callback("[Links] Scanning for article links...")
    
    try:
        # 1. Scroll logic (Matches funcs.py)
        log_callback("[Links] Scrolling to trigger lazy loading...")
        for i in range(5):  # Increased from 3 to 5 to match funcs.py
            page.keyboard.press("PageDown")
            time.sleep(1.5)
        
        page.keyboard.press("End")
        time.sleep(2)

        # 2. CRITICAL FIX: Wait for the news stream to actually attach to the DOM
        try:
            log_callback("[Links] Waiting for stream items to load...")
            page.wait_for_selector('li.stream-item', state="attached", timeout=10000)
        except Exception:
            log_callback("[Links] Warning: Timed out waiting for specific stream selector.")

    except Exception as e:
        log_callback(f"[Links] Scrolling warning: {e}")

    try:
        # 3. Parse Content
        html_content = page.content()
        soup = BeautifulSoup(html_content, 'html.parser')
        unique_urls = set()

        # A. Hero Section
        target_section = soup.find('section', class_='module-hero')
        hero_count = 0
        if target_section:
            for link in target_section.find_all('a', href=True):
                href = link['href']
                if '/news/' in href:
                    full_url = urljoin(base_url, href).split('?')[0]
                    if full_url not in unique_urls:
                        unique_urls.add(full_url)
                        hero_count += 1
        
        log_callback(f"[Links] Found {hero_count} links in Hero section.")

        # B. News Stream (The "More News" section)
        news_stream = soup.find('div', attrs={'data-testid': 'news-stream'})
        stream_count = 0
        
        if news_stream:
            stream_items = news_stream.find_all('li', class_='stream-item')
            log_callback(f"[Links] Found {len(stream_items)} items in News Stream container.")

            for item in stream_items:
                link = item.find('a', href=True)
                if link:
                    href = link['href']
                    abs_url = urljoin(base_url, href)
                    
                    # Filters
                    if "noisefreefinance.com" in abs_url:
                        continue
                        
                    if '/news/' in abs_url or '/m/' in abs_url:
                        cleaned_url = abs_url.split('?')[0]
                        if cleaned_url not in unique_urls:
                            unique_urls.add(cleaned_url)
                            stream_count += 1
        
        log_callback(f"[Links] Found {stream_count} valid links in News Stream.")
                        
        return unique_urls

    except Exception as e:
        log_callback(f"[Links] Error extracting links: {e}")
        return set()

def scrape_article_page(page: 'Page', url: str) -> Optional[Dict[str, Any]]:
    try:
        page.goto(url, timeout=45000)
        page.wait_for_load_state('domcontentloaded')
        html_content = page.content()
    except Exception:
        return None

    soup = BeautifulSoup(html_content, 'html.parser')

    try:
        title = soup.select_one('h1.cover-title')
        title_text = title.get_text(strip=True) if title else "Not Found"

        author = "Not Found"
        author_container = soup.select_one('div.byline-attr-author')
        if author_container:
            if author_container.find('a'):
                author = author_container.find('a').get_text(strip=True)
            else:
                author = author_container.get_text(strip=True).split('<span')[0].strip()

        time_el = soup.select_one('div.byline-attr-time-style time.byline-attr-meta-time')
        date_str = time_el['datetime'] if time_el and time_el.has_attr('datetime') else datetime.now().isoformat()

        article_body = soup.find('div', attrs={'data-testid': 'article-body'})
        paragraphs = [p.get_text(strip=True) for p in article_body.find_all('p')] if article_body else []
        full_text = "\n".join(filter(None, paragraphs))

        if not full_text:
            return None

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
        print(f"Parse error {url}: {e}")
        return None

def run_yahoo_scraper(
    log_callback: Callable[[str], None], 
    progress_callback: Callable[[float], None], 
    stop_check_callback: Callable[[], bool]
) -> List[Dict[str, Any]]:
    
    # 1. Ensure Browsers
    ensure_browsers_installed(log_callback)
    
    results = []
    
    try:
        log_callback("[DB] Initializing database...")
        database.init_db()

        # 2. GET CONTEXT FROM MANAGER
        log_callback("[Browser] Requesting context...")
        context = BrowserManager.get_new_context()
        log_callback("[Browser] Context received.")
        
        context.route("**/*", lambda route: route.abort() if route.request.resource_type in ["image", "media", "font"] else route.continue_())
        
        page = context.new_page()

        # 3. Main Page & Cookies
        handle_cookie_popup(page, BASE_URL, log_callback)
        
        if stop_check_callback(): 
            context.close()
            return []

        # 4. Get Links
        article_urls = scrape_article_links(page, BASE_URL, log_callback)
        total = len(article_urls)
        
        if not total:
            log_callback("No articles found.")
            context.close()
            return []
        
        log_callback(f"Found {total} unique articles. Starting scrape...")

        # 5. Scrape Loop
        for i, url in enumerate(article_urls):
            if stop_check_callback():
                log_callback("Scraping cancelled.")
                break

            try:
                data = scrape_article_page(page, url)
                if data:
                    saved = database.save_article(data)
                    status = "Saved" if saved else "Duplicate"
                    log_callback(f"[{i+1}/{total}] {status}: {data['title'][:30]}...")
                    results.append(data)
                else:
                    log_callback(f"[{i+1}/{total}] Skipped (empty).")
            except Exception as e:
                log_callback(f"Error on {url}: {e}")

            progress_callback(100 * (i + 1) / total)
            time.sleep(random.uniform(0.5, 1.5))

        context.close()

    except Exception as e:
        import traceback
        log_callback(f"Scraper Error: {e}")
        print(traceback.format_exc()) # Print full stack trace to console
        return []

    log_callback(f"Scraping finished. Processed {len(results)} articles.")
    return results