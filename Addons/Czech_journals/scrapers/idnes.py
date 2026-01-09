import asyncio
import dateparser
from typing import Set, Dict, Any, Optional
from datetime import datetime
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "iDnes.cz",
    "base_url": "https://www.idnes.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def _handle_consent(page):
    """
    Pomocná funkcia na kliknutie na súhlas s cookies.
    """
    try:
        # Hľadáme tlačidlo 'Souhlasím' (ošetrené kódovanie pre iDnes)
        btn = page.locator('button:has-text("Souhlas\u00edm"), .didomi-continue-without-agreeing').first
        if await btn.is_visible(timeout=3000):
            await btn.click()
            await asyncio.sleep(1) # Čas na uloženie cookies do kontextu
            return True
    except:
        pass
    return False

async def get_front_page_links(page, limit: int = 0) -> Set[str]:
    """
    Získava odkazy na články z hlavnej stránky.
    """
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

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Robustný scraper článku (Možnosť A). 
    Ak narazí na antibot/consent, sám si ho vyrieši.
    """
    try:
        # KROK 1: Skúsime rýchly request pomocou cookies v kontexte
        context = page.context
        response = await context.request.get(url)
        content_bytes = await response.body()
        soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250") # Fix kódovania

        # Kontrola, či sme nedostali 'vatu' (len logo iDnes namiesto článku)
        if not soup.find('h1') or "nastaveni-souhlasu" in response.url:
            # KROK 2: Ak request zlyhal/bol presmerovaný, použijeme prehliadač na vyriešenie súhlasu
            await page.goto(url, wait_until="domcontentloaded")
            await _handle_consent(page)
            
            # Po vyriešení súhlasu skúsime request znova (teraz už s cookies)
            response = await context.request.get(url)
            content_bytes = await response.body()
            soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250")

        # --- EXTRAKCIA DÁT (Inšpirované robustnosťou Novinky.cz) ---

        # TITUL
        title_el = soup.find('h1')
        title = title_el.get_text(strip=True) if title_el else ""

        # AUTOR (Priorita: itemprop name -> additionalName -> href záloha)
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

        # DATUM
        date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        date_meta = soup.find("meta", property="article:published_time")
        if date_meta:
            dt = dateparser.parse(date_meta["content"])
            if dt:
                date_str = dt.strftime("%Y-%m-%d %H:%M:%S")

        # PEREX / OPENER
        opener_el = soup.select_one(".opener") or soup.select_one(".perex")
        opener_text = opener_el.get_text(strip=True) if opener_el else ""
        
        # OBSAH ČLÁNKU
        body_container = soup.select_one("#art-text") or soup.select_one(".bbtext")
        body_text = ""
        if body_container:
            # Odstránenie nepotrebných elementov (skripty, štýly)
            for s in body_container(["script", "style"]):
                s.extract()
            paragraphs = body_container.find_all('p')
            body_text = "\n\n".join([p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)])

        full_content = f"{opener_text}\n\n{body_text}".strip()
        
        # CONTENT SNIPPET (Opener alebo prvých 200 znakov)
        content_snippet = opener_text if opener_text else full_content[:200]

        return {
            "title": title,
            "url": url,
            "date": date_str,
            "author": author,
            "source": SCRAPER_CONFIG["base_url"],
            "content_snippet": content_snippet,
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None