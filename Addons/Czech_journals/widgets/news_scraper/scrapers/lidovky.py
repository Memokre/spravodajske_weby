import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime, timedelta

SCRAPER_CONFIG = {
    "name": "Lidovky",
    "base_url": "https://www.lidovky.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def _handle_consent(page):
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

async def get_front_page_links(page) -> Set[str]:
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)
        for _ in range(3):
            await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            await asyncio.sleep(1.0)
        links = await page.eval_on_selector_all("a[href*='lidovky.cz/']", "els => els.map(e => e.href)")
        for link in links:
            if ".A" in link and "lidovky.cz/" in link and "tv.idnes" not in link and "blog.idnes" not in link:
                from .base_scraper import AbstractScraper
                if AbstractScraper.is_valid_article_url(link, base_domain="lidovky.cz"):
                    unique_urls.add(link)
    except Exception: pass
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        context = page.context
        
        use_fallback = False
        soup = None
        try:
            response = await context.request.get(url, timeout=30000)
            content_bytes = await response.body()
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250")
            if not soup.find('h1') or "nastaveni-souhlasu" in response.url:
                use_fallback = True
        except Exception as req_e:
            from bs4 import BeautifulSoup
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

        title_el = soup.select_one('h1.arttit, h1[itemprop="name headline"]')
        title = title_el.get_text(strip=True) if title_el else ""
        if not title: return None

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
        date_el = soup.select_one('span[itemprop="datePublished"]')
        if date_el and date_el.get("content"):
            raw_dt = date_el.get("content")
            if raw_dt:
                try:
                    raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "").split("+")[0].split(".")[0].strip()
                    dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                    if (now - timedelta(days=5*365)) <= dt_obj <= (now + timedelta(days=1)):
                        date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                except: pass

        author_els = soup.select('.authors span[itemprop="name"]')
        author = ", ".join([el.get_text(strip=True) for el in author_els]) if author_els else "Lidovky"

        opener_el = soup.select_one('div.opener[itemprop="description"]')
        opener_text = opener_el.get_text(strip=True) if opener_el else ""

        p_elements = soup.select('div#art-text p')
        body_text = "\n\n".join([p.get_text(strip=True) for p in p_elements if p.get_text(strip=True)])
        
        full_content = f"{opener_text}\n\n{body_text}".strip() if opener_text else body_text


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
    except Exception: return None