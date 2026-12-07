import asyncio
from typing import Set, Dict, Any, Optional
from datetime import datetime, timedelta

MAFRA_CONSENT_COOKIES = [
    {
        "name": "pyoCMP",
        "value": "czaid=1,groupm=1,id5=1,gemius=1,seznam=1,cpex=1,piano=1,full=1,base=1,google=1,purposes=1,firstPurpose=1,publisher=1111,aab=,aabn=30",
        "domain": ".lidovky.cz",
        "path": "/"
    },
    {
        "name": "dCMP",
        "value": "mafra=1111,all=1,reklama=1,part=0,cpex=1,google=1,gemius=1,id5=1,nase=1111,groupm=1,piano=1,seznam=1,geozo=0,czaid=1,click=1,vendors=full,",
        "domain": ".lidovky.cz",
        "path": "/"
    },
    {
        "name": "adsCMP",
        "value": "czaid=1,groupm=1,id5=1,gemius=1,seznam=1,cpex=1,piano=1,full=1,base=1,google=1,purposes=1,firstPurpose=1,publisher=1111,aab=3",
        "domain": ".lidovky.cz",
        "path": "/"
    },
    {
        "name": "cwkol",
        "value": "1",
        "domain": ".lidovky.cz",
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
    "name": "Lidovky",
    "base_url": "https://www.lidovky.cz",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ",
    "cookies": MAFRA_CONSENT_COOKIES
}

TITLE_BLACKLIST = ("neviditelný pes", "vyhrajte auto", "knihu roku podle čtenářů ln")

async def _handle_consent(page):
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

async def get_front_page_links(page) -> Set[str]:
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
        links = await page.eval_on_selector_all("a[href*='lidovky.cz/']", "els => els.map(e => e.href)")
        for link in links:
            if ".A" in link and "lidovky.cz/" in link and "tv.idnes" not in link and "blog.idnes" not in link and "neviditelnypes" not in link:
                from .base_scraper import AbstractScraper
                if AbstractScraper.is_valid_article_url(link, base_domain="lidovky.cz"):
                    unique_urls.add(link)
    except Exception:
        pass
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        if "neviditelnypes" in url.lower():
            return None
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
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content_bytes, 'html.parser', from_encoding="windows-1250")
            h1_check = soup.find('h1')
            h1_check_text = h1_check.get_text(strip=True) if h1_check else ""
            if not h1_check_text or h1_check_text in ["Lidovky.cz", "iDNES.cz"] or "nastaveni-souhlasu" in response.url:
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

            from bs4 import BeautifulSoup
            content_str = await page.content()
            soup = BeautifulSoup(content_str, 'html.parser')

        title_el = soup.select_one('h1.arttit, h1[itemprop="name headline"], h1')
        title = title_el.get_text(strip=True) if title_el else ""
        if title in ["Lidovky.cz", "iDNES.cz"] or "neviditelný pes" in title.lower():
            title = ""
        if not title:
            return None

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
                except Exception:
                    pass

        author_els = soup.select('.authors span[itemprop="name"]')
        author = ", ".join([el.get_text(strip=True) for el in author_els]) if author_els else "Lidovky"

        opener_el = soup.select_one('div.opener[itemprop="description"], .opener, .perex')
        opener_text = opener_el.get_text(strip=True) if opener_el else ""

        body_container = soup.select_one('div#art-text, #art-text, .bbtext')
        body_text = ""
        if body_container:
            for s in body_container(["script", "style"]):
                s.extract()
            paragraphs = body_container.find_all('p')
            body_text = "\n\n".join([p.get_text(strip=True) for p in paragraphs if p.get_text(strip=True)])
        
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
    except Exception:
        return None