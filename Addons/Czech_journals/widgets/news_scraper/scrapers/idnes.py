import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from playwright.async_api import Page
from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import AbstractScraper

MAFRA_CONSENT_COOKIES = [
    {
        "name": "pyoCMP",
        "value": "czaid=1,groupm=1,id5=1,gemius=1,seznam=1,cpex=1,piano=1,full=1,base=1,google=1,purposes=1,firstPurpose=1,publisher=1111,aab=,aabn=30",
        "domain": ".idnes.cz",
        "path": "/"
    },
    {
        "name": "dCMP",
        "value": "mafra=1111,all=1,reklama=1,part=0,cpex=1,google=1,gemius=1,id5=1,nase=1111,groupm=1,piano=1,seznam=1,geozo=0,czaid=1,click=1,vendors=full,",
        "domain": ".idnes.cz",
        "path": "/"
    },
    {
        "name": "adsCMP",
        "value": "czaid=1,groupm=1,id5=1,gemius=1,seznam=1,cpex=1,piano=1,full=1,base=1,google=1,purposes=1,firstPurpose=1,publisher=1111,aab=3",
        "domain": ".idnes.cz",
        "path": "/"
    },
    {
        "name": "cwkol",
        "value": "1",
        "domain": ".idnes.cz",
        "path": "/"
    },
    {
        "name": "didomi_accept_cookie",
        "value": "1",
        "domain": ".1gr.cz",
        "path": "/"
    }
]

SCRAPER_CONFIG = {
    "name": "iDnes",
    "base_url": "https://www.idnes.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ",
    "cookies": MAFRA_CONSENT_COOKIES
}

TITLE_BLACKLIST = ("idnes premium", "vyhrajte auto")

BOILERPLATE_MARKERS = [
    r'(?m)^Připojte se ještě dnes a získejte:',
    r'Prohlédněte si pohodlně všechny fotografie',
]

async def _handle_consent(page: Page):
    if "nastaveni-souhlasu" not in page.url:
        return True
    try:
        await page.context.add_cookies(MAFRA_CONSENT_COOKIES)
    except Exception:
        pass
    try:
        await page.evaluate("""() => {
            const ws = document.getElementById('waiting-screen');
            if (ws) {
                ws.remove();
            }
        }""")
    except Exception:
        pass
    try:
        btn = page.locator('.contentwall_ok, a.btn-cons, a:has-text("Souhlasím")').first
        if await btn.is_visible():
            await btn.click(force=True)
    except Exception:
        pass
    try:
        await page.evaluate("""() => {
            if (typeof Didomi !== 'undefined' && Didomi.setUserAgreeToAll) {
                Didomi.setUserAgreeToAll();
            }
        }""")
    except Exception:
        pass
    for _ in range(6):
        await asyncio.sleep(0.5)
        if "nastaveni-souhlasu" not in page.url:
            return True
    if "nastaveni-souhlasu" in page.url and ("?url=" in page.url or "&url=" in page.url):
        import urllib.parse
        target = page.url.split("url=")[1].split("&")[0]
        decoded = urllib.parse.unquote(target)
        try:
            await page.goto(decoded, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            pass
    return "nastaveni-souhlasu" not in page.url

class IDnesScraper(AbstractScraper):
    async def get_front_page_links(self, page: Page) -> Set[str]:
        unique_urls = set()
        try:
            try:
                await page.context.add_cookies(MAFRA_CONSENT_COOKIES)
            except Exception:
                pass
            await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
            await _handle_consent(page)

            for _ in range(3):
                await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
                await asyncio.sleep(1.0)
                
            links = await page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => e.href)"
            )
            from .base_scraper import AbstractScraper
            valid_links = [l for l in links if "idnes.cz" in l and ".A" in l and "/s/" not in l and "tv.idnes" not in l and "blog.idnes" not in l and "reality.idnes" not in l and AbstractScraper.is_valid_article_url(l, base_domain="idnes.cz")]
            unique_urls.update(valid_links)
        except Exception as e:
            print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
        return unique_urls

    async def scrape_article(self, page: Page, url: str) -> Optional[Dict[str, Any]]:
        try:
            context = page.context
            try:
                await context.add_cookies(MAFRA_CONSENT_COOKIES)
            except Exception:
                pass
            
            use_fallback = False
            soup = None
            try:
                response = await context.request.get(url, timeout=30000)
                content_bytes = await response.body()
                soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250")
                h1_check = soup.find('h1')
                h1_check_text = h1_check.get_text(strip=True) if h1_check else ""
                if not h1_check_text or h1_check_text in ["iDNES.cz", "Lidovky.cz"] or "nastaveni-souhlasu" in response.url:
                    use_fallback = True
            except Exception as req_e:
                use_fallback = True

            if use_fallback:
                await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                await _handle_consent(page)
                
                if "nastaveni-souhlasu" in page.url:
                    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
                
                try:
                    await page.wait_for_load_state("domcontentloaded", timeout=10000)
                except Exception:
                    pass

                content_str = await page.content()
                soup = BeautifulSoup(content_str, 'html.parser')

            title_el = soup.select_one('h1.arttit, h1[itemprop="name headline"], h1')
            title = title_el.get_text(strip=True) if title_el else ""
            if title in ["iDNES.cz", "Lidovky.cz"]:
                title = ""
            if not title:
                return None

            # AUTOR
            author_el = (
                soup.select_one('[itemprop="author"] [itemprop="name"]') or 
                soup.select_one('[itemprop="author"] [itemprop="additionalName"]') or
                soup.select_one(".authors a")
            )
            
            author = "iDnes"
            if author_el:
                author = author_el.get_text(strip=True)
                if not author and author_el.has_attr('href'):
                    author = author_el['href']
            else:
                author_meta = soup.find("meta", attrs={"name": "author"})
                if author_meta:
                    author = author_meta.get("content", "iDnes").strip()

            # --- DATE LOGIC (STANDARDIZED) ---
            now = datetime.now()
            date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

            date_meta = soup.find("meta", property="article:published_time")
            raw_dt = None
            if date_meta and date_meta.get("content"):
                raw_dt = date_meta["content"]

            if raw_dt:
                try:
                    raw_dt = raw_dt.strip().replace("T", " ").replace("Z", "")
                    if "+" in raw_dt:
                        raw_dt = raw_dt.split("+")[0]
                    if "." in raw_dt:
                        raw_dt = raw_dt.split(".")[0]
                    raw_dt = raw_dt.strip()

                    dt_obj = datetime.strptime(raw_dt, "%Y-%m-%d %H:%M:%S")
                    five_years_ago = now - timedelta(days=5*365)
                    if dt_obj < five_years_ago or dt_obj > (now + timedelta(days=1)):
                        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")
                    else:
                        date_str = dt_obj.strftime("%Y-%m-%dT%H:%M:%S")
                except Exception:
                    pass

            # PEREX / OPENER
            opener_el = soup.select_one(".opener") or soup.select_one(".perex")
            opener_text = opener_el.get_text(strip=True) if opener_el else ""
            
            # OBSAH ČLÁNKU
            body_container = soup.select_one("#art-text, .bbtext, div#art-text")
            body_text = ""
            if body_container:
                for s in body_container(["script", "style"]):
                    s.extract()
                paragraphs = body_container.find_all('p')
                body_text = "\n\n".join([p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)])

            full_content = f"{opener_text}\n\n{body_text}".strip()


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
        except Exception as e:
            print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
            return None

# --- Legacy Functional Interface (for backward compatibility) ---
_scraper = IDnesScraper()
get_front_page_links = _scraper.get_front_page_links
scrape_article = _scraper.scrape_article
