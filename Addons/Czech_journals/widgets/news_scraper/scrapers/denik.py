from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import OrderedUrlSet
import asyncio
import re
from datetime import datetime, timedelta
from typing import Set, Dict, Any, Optional

# --- 1. KONFIGURACE ---
SCRAPER_CONFIG = {
    "name": "Denik.cz",
    "base_url": "https://www.denik.cz",
    "use_stealth": True,
    "resource_blocking": False, # Nutné pro správné načtení badge s datem a autorem
    "locale": "cs-CZ"
}

BOILERPLATE_MARKERS = [
    r'Staňte se předplatitelem Deníku nebo se přihlaste\.',
]

# --- 2. POMOCNÉ FUNKCE ---

async def _handle_consent(page):
    """Zpracování cookie banneru podle JS předlohy."""
    try:
        btn = page.locator('button:has-text("Souhlasím")').first
        if await btn.is_visible(timeout=5000):
            await btn.click()
            await asyncio.sleep(1)
    except:
        pass

def _parse_cz_date(text: str) -> str:
    """Robustní převod českých dat na ISO formát (YYYY-MM-DD HH:MM:SS)."""
    if not text:
        return ""
    t = text.strip().lower()
    now = datetime.now()

    # Relativní data: "dnes" a "včera"
    m = re.search(r'\b(dnes|včera)\s+(\d{1,2}):(\d{2})\b', t)
    if m:
        when, hh, mm = m.groups()
        base = now if when == 'dnes' else now - timedelta(days=1)
        return base.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0).strftime("%Y-%m-%d %H:%M:%S")

    # Fixní formát: DD.MM.YYYY HH:MM
    m = re.search(r'(\d{1,2})\.(\d{1,2})\.(\d{4})\s+(\d{1,2}):(\d{2})', t)
    if m:
        d, mo, y, hh, mm = m.groups()
        return f"{y}-{mo.zfill(2)}-{d.zfill(2)} {hh.zfill(2)}:{mm.zfill(2)}:00"
    
    return ""

# --- 3. HARVEST FUNKCE ---

async def get_front_page_links(page) -> Set[str]:
    """Sběr všech dostupných odkazů s dynamickým scrollováním."""
    unique_urls = OrderedUrlSet()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=30000)
        await _handle_consent(page)

        for _ in range(3):
            await page.mouse.wheel(0, 1200)
            await asyncio.sleep(1)

        links = await page.evaluate(r"""() => {
            return Array.from(document.querySelectorAll('a[href]'))
                .map(a => {
                    try {
                        let url = new URL(a.href);
                        url.search = '';
                        url.hash = '';
                        return url.href;
                    } catch(e) { return a.href; }
                })
                .filter(u => u.startsWith('https://www.denik.cz/'))
                .filter(u => !u.includes('/volebni-specialy/') && !u.includes('/specialy/'))
                .filter(u => {
                    try {
                        let path = new URL(u).pathname;
                        let parts = path.split('/').filter(p => p.length > 0);
                        if (parts.length < 2) return false;
                        let lastPart = parts[parts.length - 1];
                        if (lastPart.endsWith('.html')) return true;
                        if ((lastPart.match(/-/g) || []).length >= 2) return true;
                        return false;
                    } catch(e) { return false; }
                })
        }""")
        
        for url in links:
            from .base_scraper import AbstractScraper
            if AbstractScraper.is_valid_article_url(url, base_domain="denik.cz"):
                unique_urls.add(url)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

# --- 4. EXTRACTION FUNKCE ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        
        data = await page.evaluate(r"""() => {
            const getText = (el) => el ? el.textContent.trim() : '';
            const h1 = document.querySelector('h1');
            
            const metaAuthor = document.querySelector('meta[name="author"]');
            let author = metaAuthor ? metaAuthor.content.trim() : '';
            if (!author) {
                const a = document.querySelector('a[href^="/autor/"]');
                author = a ? getText(a) : '';
            }
            
            const badgeBlock = document.querySelector('div.badge__group.badge__group--dots');
            const time = document.querySelector('time');
            
            const perexEl = document.querySelector('p.text-xl') || document.querySelector('p.ac-perex, p[class*="ac-perex"]');
            const perex = getText(perexEl);
            
            const body = document.querySelector('.article-body-blocks') || document.querySelector('.article-content');
            let paras = body ? Array.from(body.querySelectorAll('p')).map(p => p.textContent.trim()) : [];
            
            if (paras.length === 0) {
                 paras = Array.from(document.querySelectorAll('p')).map(p => p.textContent.trim()).filter(t => t.length > 50);
            }
            
            return {
                title: getText(h1),
                author: author,
                timeAttr: time ? time.getAttribute('datetime') : '',
                badgeText: badgeBlock ? badgeBlock.textContent.replace(/\s+/g, ' ').trim() : '',
                perex: perex,
                fullContent: paras.filter(x => x && x !== perex).join('\n\n')
            };
        }""")

        author = data['author'].strip()
        if not author or author == SCRAPER_CONFIG.get("name", author) or author.lower() in ["redakce", "neznámý", "neznámý autor"]:
            try:
                meta_auth = page.locator("meta[name='author'], meta[property='article:author'], meta[name='twitter:creator'], meta[name='cxenseparse:ubt-authors']").first
                if await meta_auth.count() > 0:
                    content_val = await meta_auth.get_attribute("content")
                    if content_val:
                        author = content_val.strip()
                
                if not author or author == SCRAPER_CONFIG.get("name", author):
                    gen_el = page.locator(".author, .article-author, .author-name, [rel='author'], [itemprop='author']").first
                    if await gen_el.count() > 0:
                        author = (await gen_el.inner_text()).strip()
            except Exception:
                pass
                    
        if not author:
            author = SCRAPER_CONFIG.get("name", "Neznámý").replace(".cz", "")

        from .base_scraper import merge_perex_body
        perex_text = data['perex'].strip()
        body_text = data['fullContent'].strip()
        full_content = merge_perex_body(perex_text, body_text)

        now = datetime.now()
        date_str = now.strftime("%Y-%m-%dT%H:%M:%S")

        raw_dt = data['timeAttr'] if data['timeAttr'] else _parse_cz_date(data['badgeText'])

        if raw_dt:
            try:
                raw_dt = raw_dt.replace("T", " ").replace("Z", "")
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

        return {
            "title": data['title'].strip() or "Bez nadpisu",
            "url": url,
            "date": date_str,
            "author": author or "Neznámý",
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None