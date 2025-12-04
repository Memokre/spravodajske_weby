import asyncio
from datetime import datetime
from typing import Dict, Any, Optional, Set
from urllib.parse import urljoin
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "Yahoo Finance",
    "use_stealth": True,         
    
    # Keep False. Yahoo needs scripts to load the infinite scroll.
    "resource_blocking": False,   
    
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "locale": "en-US"
}

BASE_URL = "https://finance.yahoo.com/"
SOURCE_FULL = "finance.yahoo.com"

# --- 2. HELPER (Private) ---
async def _handle_consent(page):
    """Aggressively handles Yahoo's consent popups."""
    try:
        consent_selectors = [
            'button[name="agree"]', 'button.btn.primary',
            'button:has-text("Accept all")', 'button[value="agree"]',
            'button[name="reject"]', 'button:has-text("Reject all")'
        ]
        for selector in consent_selectors:
            if await page.locator(selector).first.is_visible(timeout=2000):
                try:
                    await page.locator(selector).first.click()
                except: pass
                return
    except: pass

# --- 3. UNIVERSAL INTERFACE FUNCTIONS ---

async def get_front_page_links(page, limit: int = 10) -> Set[str]:
    """
    Harvests article links using a 'Smart Scroll' loop.
    """
    unique_urls = set()
    
    try:
        await page.goto(BASE_URL, timeout=60000, wait_until="domcontentloaded")
        await _handle_consent(page)
        
        # Give the initial load a moment to settle
        await asyncio.sleep(3)

        # --- SMART SCROLL LOGIC ---
        scroll_attempts = 0
        max_attempts = 5 # <--- CAP SET TO 5
        last_count = 0
        
        while len(unique_urls) < limit and scroll_attempts < max_attempts:
            # 1. Harvest current links from the WHOLE page
            content = await page.content()
            soup = BeautifulSoup(content, 'html.parser')
            
            # Find all anchors
            anchors = soup.find_all('a', href=True)
            
            for a in anchors:
                href = a['href']
                full_url = urljoin(BASE_URL, href)
                
                # <--- STRICT FILTER: Only allow https://finance.yahoo.com/news/ ---
                if 'finance.yahoo.com/news/' in full_url:
                    
                    # Exclude junk/ads that might sneak in
                    if any(x in full_url for x in ["noisefreefinance.com", "google.com", "facebook.com"]):
                        continue
                        
                    clean_url = full_url.split('?')[0].split('#')[0]
                    unique_urls.add(clean_url)
            
            current_count = len(unique_urls)
            
            if current_count >= limit:
                break
            
            # 2. Scroll Action
            # Press End to trigger infinite load
            await page.keyboard.press("End")
            await asyncio.sleep(2.5) # Wait for network loading
            
            # Small wiggle to help trigger observers
            await page.mouse.wheel(0, -200) 
            await asyncio.sleep(0.5)
            await page.keyboard.press("End")
            
            last_count = current_count
            scroll_attempts += 1
            
        return unique_urls

    except Exception as e:
        return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        # 1. Navigate
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        await _handle_consent(page)
        
        # Wait for title to ensure hydration
        try:
            await page.wait_for_selector('h1', timeout=5000)
        except: pass
        
        # 2. Parse
        html_content = await page.content()
        soup = BeautifulSoup(html_content, 'html.parser')

        # Title
        title = soup.select_one('h1.cover-title, h1[data-test-locator="headline"], h1')
        title_text = title.get_text(strip=True) if title else "Not Found"
        
        if title_text == "Not Found": return None

        # Author & Date
        author = "Unknown"
        auth_el = soup.select_one('div.byline-attr-author, .caas-attr-author')
        if auth_el: author = auth_el.get_text(strip=True)

        date_str = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        time_el = soup.select_one('time')
        if time_el and time_el.has_attr('datetime'):
            try:
                # Cleanup date string
                raw_dt = time_el['datetime'].replace("Z", "+00:00")
                dt_obj = datetime.fromisoformat(raw_dt)
                date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except: pass

        # Body
        body = soup.select_one('div[data-testid="article-body"], .caas-body, div.caas-content-wrapper')
        if not body: return None
        
        full_text = "\n".join([p.get_text(strip=True) for p in body.find_all('p')])

        return {
            "title": title_text,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SOURCE_FULL,
            "content_snippet": full_text[:200] + "...",
            "full_content": full_text
        }

    except Exception as e:
        return None