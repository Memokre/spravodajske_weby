import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "iDnes",
    "base_url": "https://www.idnes.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

# --- 2. HELPER FUNCTIONS ---

async def _handle_consent(page):
    """
    Pomocná funkcia na kliknutie na súhlas s cookies.
    """
    try:
        btn = page.locator('button:has-text("Souhlas\u00edm"), .didomi-continue-without-agreeing').first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(1) 
            return True
    except:
        pass
    return False

# --- 3. HARVEST FUNCTION ---

async def get_front_page_links(page) -> Set[str]:
    """Získava všetky dostupné odkazy z hlavnej stránky."""
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)

        for _ in range(5):
            await page.keyboard.press("PageDown")
            await page.mouse.wheel(0, 2500)
            await asyncio.sleep(1.2)
            
            links = await page.eval_on_selector_all(
                "#articles-to-change .art a[href]",
                "els => els.map(e => e.href)"
            )
            unique_urls.update([l for l in links if "idnes.cz/zpravy" in l or "idnes.cz/ekonomika" in l])
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 4. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Robustný scraper článku s unifikovanou logikou dátumu.
    """
    try:
        context = page.context
        response = await context.request.get(url)
        content_bytes = await response.body()
        soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250")

        if not soup.find('h1') or "nastaveni-souhlasu" in response.url:
            await page.goto(url, wait_until="domcontentloaded")
            await _handle_consent(page)
            
            response = await context.request.get(url)
            content_bytes = await response.body()
            soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250")

        # TITUL
        title_el = soup.find('h1')
        title = title_el.get_text(strip=True) if title_el else ""

        # AUTOR
        author_el = (
            soup.select_one('[itemprop="author"] [itemprop="name"]') or 
            soup.select_one('[itemprop="author"] [itemprop="additionalName"]') or
            soup.select_one(".authors a")
        )
        
        author = "iDnes.cz"
        if author_el:
            author = author_el.get_text(strip=True)
            if not author and author_el.has_attr('href'):
                author = author_el['href']
        else:
            author_meta = soup.find("meta", attrs={"name": "author"})
            if author_meta:
                author = author_meta.get("content", "iDnes.cz").strip()

        # --- DATE LOGIC (STANDARDIZED) ---
        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        # iDnes typically uses meta tags for article times
        date_meta = soup.find("meta", property="article:published_time")
        raw_dt = None
        if date_meta and date_meta.get("content"):
            raw_dt = date_meta["content"]

        if raw_dt:
            try:
                # Standard string cleaning logic
                raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "")
                if "+" in raw_dt: raw_dt = raw_dt.split("+")[0]
                if "." in raw_dt: raw_dt = raw_dt.split(".")[0]
                raw_dt = raw_dt.strip()

                dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                
                # Ultra old date check (5 years)
                five_years_ago = now - timedelta(days=5*365)
                if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                    date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                else:
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
            except Exception:
                pass
        # ---------------------------------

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

        full_content = f"{opener_text}\n\n{body_text}".strip()
        content_snippet = opener_text if opener_text else full_content[:200]

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "content_snippet": content_snippet,
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None