from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
from datetime import datetime
from typing import Set, Dict, Any, Optional
from bs4 import BeautifulSoup

SCRAPER_CONFIG = {
    "name": "Parlamentní Listy",
    "base_url": "https://www.parlamentnilisty.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

BOILERPLATE_MARKERS = [
    r'(?m)^Psali jsme:$',
    r'(?m)^Líbil se Vám tento článek\? Podpořte nás',
    r'(?m)^box PL na Seznam\.cz',
    r'(?m)^Štítky\s*$',
    r'(?m)^Hodnotit\s*$',
    r'(?m)^Položit dotaz\s*$',
    r'(?m)^Odpovědi\s*$',
    r'(?m)^Sympatizovat\s*$',
    r'(?m)^Profil\s*$',
]

async def _handle_consent(page):
    if "nastaveni-souhlasu" in page.url:
        btn = page.locator("button:has-text('Souhlasím a vstupuji'), button[data-pl-consent]").first
        try:
            await btn.wait_for(state="visible", timeout=10000)
            await btn.click()
            await page.wait_for_url(lambda u: "nastaveni-souhlasu" not in u, wait_until="domcontentloaded", timeout=15000)
            await asyncio.sleep(1.0)
        except Exception:
            pass
    else:
        try:
            consent_btn = page.locator("button#c-p-bn, button.didomi-continue-without-agreeing, button:has-text('Souhlasím')").first
            if await consent_btn.is_visible(timeout=2000):
                await consent_btn.click()
                await asyncio.sleep(2.0)
        except Exception:
            pass


async def get_front_page_links(page) -> Set[str]:
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        await _handle_consent(page)

        # 2. Scroll to load lazy content
        for _ in range(3):
            try:
                await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            except Exception:
                pass # Ignore context destruction during scroll
            await asyncio.sleep(1.0)

        # 3. Extract links (with retry if context gets destroyed late)
        try:
            links = await page.eval_on_selector_all("a", "els => els.map(e => e.href)")
        except Exception:
            await asyncio.sleep(2.0)
            links = await page.eval_on_selector_all("a", "els => els.map(e => e.href)")

        import re
        article_links = [
            l for l in links
            if "parlamentnilisty.cz" in l
            and "/galerie/" not in l
            and "/napoveda/" not in l
            and "/vop/" not in l
            and "kodex" not in l
            and re.search(r"-\d+/?$", l.split("?")[0].split("#")[0])
        ]
        from .base_scraper import AbstractScraper
        unique_urls.update([l for l in article_links if AbstractScraper.is_valid_article_url(l, base_domain="parlamentnilisty.cz")])
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await _handle_consent(page)
        html = await page.content()
        soup = BeautifulSoup(html, 'html.parser')

        title_el = soup.select_one('h1[itemprop="headline"], h1.article-title, h1')
        title = title_el.get_text(strip=True) if title_el else soup.title.text if soup.title else ""
        if not title:
            return None

        author_el = soup.select_one('.author, [rel="author"], span[itemprop="author"], .article-author, .author-name')
        author = author_el.get_text(strip=True) if author_el else "Parlamentní Listy"

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
        
        # 1. Try to extract from the literal time div to bypass the website's broken JS meta tag
        time_div = soup.select_one('div.time')
        parsed_from_div = False
        if time_div:
            # text looks like "09.04.2026 4:40  | Analza" or "09.04.2026 4:40"
            raw_time_text = time_div.get_text(strip=True).split('|')[0].strip()
            try:
                import re
                # Match DD.MM.YYYY H:MM or HH:MM
                match = re.search(r"(\d{1,2}\.\d{1,2}\.\d{4}\s+\d{1,2}:\d{2})", raw_time_text)
                if match:
                    dt_obj = datetime.strptime(match.group(1), "%d.%m.%Y %H:%M")
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                    parsed_from_div = True
            except Exception:
                pass
                
        # 2. Fallback to meta tag if div fails (but meta tag might have MM/DD swaps!)
        if not parsed_from_div:
            date_el = soup.select_one('meta[property="article:published_time"]')
            raw_dt = None
            if date_el and date_el.get('content'):
                raw_dt = date_el['content'].strip()
            
            if raw_dt:
                try:
                    raw_dt = raw_dt.replace("T", " ").replace("Z", "").split("+")[0].split(".")[0].strip()
                    dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                    date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                except:
                    pass

        for bad in soup.select(".poll, .pollNormal, .section-inarticle, .section-brown"):
            bad.decompose()

        from .base_scraper import AbstractScraper
        full_content = AbstractScraper.extract_clean_soup_body(
            soup,
            [".article-content", ".article-body", "#article-content", ".section-content", "article", "main"],
        )

        if full_content:
            import re
            markers = [r'(?m)^Psali jsme:$', r'(?m)^Líbil se Vám tento článek\? Podpořte nás', r'(?m)^box PL na Seznam\.cz', r'Tyto soubory cookie mohou společnosti třetích stran použít']
            cutoff = len(full_content)
            for marker in markers:
                match = re.search(marker, full_content)
                if match:
                    cutoff = min(cutoff, match.start())
            full_content = full_content[:cutoff].strip()

        if not full_content:
            return None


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
            author = SCRAPER_CONFIG.get("name", "Neznámý").replace(".cz", "")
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
