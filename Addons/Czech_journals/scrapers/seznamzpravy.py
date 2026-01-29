import asyncio
import re
from datetime import datetime
from typing import Set, Dict, Any, Optional
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
# The Orchestrator reads this to configure the browser context.
SCRAPER_CONFIG = {
    "name": "Seznam Zprávy",
    "base_url": "https://www.seznamzpravy.cz/",
    "use_stealth": True, 
    "resource_blocking": True, 
    "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "locale": "cs-CZ"
}

ARTICLE_PREFIX = "/clanek/"

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page) -> None:
    """Handles the Seznam CMP consent dialog."""
    try:
        btn = page.locator(
            'button:has-text("Souhlasím"), button.szn-cmp-dialog__button--agree'
        ).first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(0.7)
    except Exception:
        pass

def _clean_text(s: str) -> str:
    if not s:
        return ""
    return re.sub(r"\s+", " ", s).strip()

def _parse_date(soup: BeautifulSoup) -> str:
    """Extracts date in ISO format or fallback to current time."""
    t = soup.select_one("time[datetime]")
    if t and t.get("datetime"):
        return t["datetime"]
    
    for prop in ["article:published_time", "og:updated_time"]:
        m = soup.select_one(f'meta[property="{prop}"]')
        if m and m.get("content"):
            return m["content"]
            
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    """
    Navigates to the front page and extracts article URLs using scrolling logic.
    """
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)

        # Scroll several times to load dynamic content as per colleague's script
        for _ in range(5):
            await page.mouse.wheel(0, 1400)
            await asyncio.sleep(0.8)

        soup = BeautifulSoup(await page.content(), "html.parser")
        for a in soup.select("a[href]"):
            href = a.get("href")
            if not href:
                continue
            
            # Normalize URL
            full_url = urljoin(SCRAPER_CONFIG["base_url"], href)
            u = urlparse(full_url)
            clean_url = u._replace(fragment="", query="").geturl()
            
            # Filter for valid Seznam articles
            if clean_url.startswith(urljoin(SCRAPER_CONFIG["base_url"], ARTICLE_PREFIX)):
                unique_urls.add(clean_url)
                
    except Exception as e:
        # Logging standard matching your template
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Navigates to an article and extracts content matching the DB schema.
    """
    try:
        # Use fast request first as suggested in colleague's logic
        response = await page.request.get(url, timeout=30000)
        if response.status >= 400:
            return None
        
        html = await response.text()
        soup = BeautifulSoup(html, "html.parser")

        # Extraction logic for Title
        h1 = soup.find("h1")
        title = _clean_text(h1.get_text()) if h1 else ""
        if not title:
            return None

        # Extraction logic for Content
        container = soup.find("article") or soup.find("main")
        if not container:
            return None

        for bad in container.select("script, style, nav, footer, header"):
            bad.decompose()

        blocks = container.find_all(["p", "h2", "h3", "li"])
        parts = []
        for b in blocks:
            txt = _clean_text(b.get_text(" ", strip=True))
            if len(txt) > 20:
                parts.append(txt)
        
        full_content = "\n\n".join(parts)

        # Fallback for JS-rendered content if snippet is too short
        if len(full_content) < 200:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await _handle_consent(page)
            soup = BeautifulSoup(await page.content(), "html.parser")
         
            container = soup.find("article") or soup.find("main")
            if container:
                blocks = container.find_all(["p", "h2", "h3", "li"])
                full_content = "\n\n".join([_clean_text(b.get_text()) for b in blocks if len(b.get_text()) > 20])

        if len(full_content) < 200:
            return None

        # Metadata
        author = "Seznam Zprávy"
        auth_el = soup.select_one('meta[name="author"]')
        if auth_el and auth_el.get("content"):
            author = _clean_text(auth_el["content"])

        return {
            "title": title,
            "url": url,
            "date": _parse_date(soup),
            "author": author,
            "source": "seznamzpravy.cz",
            "content_snippet": (full_content[:200] + "...") if len(full_content) > 200 else full_content,
            "full_content": full_content
        }

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None