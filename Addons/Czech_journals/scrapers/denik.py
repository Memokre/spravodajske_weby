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

async def get_front_page_links(page, limit: int = 10) -> Set[str]:
    """Sběr odkazů s dynamickým scrollováním."""
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="networkidle", timeout=60000)
        await _handle_consent(page)

        # Scrollování pro načtení dynamických prvků
        for _ in range(3):
            await page.mouse.wheel(0, 1200)
            await asyncio.sleep(1)

        # Sběr a filtrace odkazů
        links = await page.evaluate(r"""() => {
            return Array.from(document.querySelectorAll('a[href]'))
                .map(a => a.href)
                .filter(u => u.startsWith('https://www.denik.cz/') && /\.html($|\\?)/.test(u))
        }""")
        
        for url in links:
            if len(unique_urls) >= limit:
                break
            unique_urls.add(url)

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    
    return unique_urls

# --- 4. EXTRACTION FUNKCE ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """Extrakce obsahu článků s fixem escape znaků."""
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45000)
        
        data = await page.evaluate(r"""() => {
            const getText = (el) => el ? el.textContent.trim() : '';
            const h1 = document.querySelector('h1');
            const badgeBlock = document.querySelector('div.badge__group.badge__group--dots');
            
            let author = '';
            if (badgeBlock) {
                const a = badgeBlock.querySelector('a[href^="/autor/"]');
                author = a ? getText(a) : getText(badgeBlock.querySelector('span.badge.badge--dots.font-bold'));
            }
            if (!author) {
                const meta = document.querySelector('meta[name="author"]');
                author = meta ? meta.content.trim() : '';
            }

            const time = document.querySelector('time');
            const body = document.querySelector('div.article-content.article-body');
            const paras = body ? Array.from(body.querySelectorAll('p')).map(p => p.textContent.trim()) : [];
            const perex = getText(document.querySelector('p.ac-perex, p[class*="ac-perex"]'));
            
            return {
                title: getText(h1),
                author: author,
                timeAttr: time ? time.getAttribute('datetime') : '',
                badgeText: badgeBlock ? badgeBlock.textContent.replace(/\s+/g, ' ').trim() : '',
                perex: perex,
                fullContent: paras.filter(x => x).join('\n\n')
            }
        }""")

        full_content = data['fullContent'].strip()
        # Fallback pro perex pokud chybí
        content_snippet = data['perex'].strip() if data['perex'] else full_content[:200]

        # Priorita data: ISO atribut -> Badge text
        date_str = data['timeAttr'] if data['timeAttr'] else _parse_cz_date(data['badgeText'])

        return {
            "title": data['title'].strip() or "Bez nadpisu",
            "url": url,
            "date": date_str,
            "author": data['author'].strip() or "Redakce",
            "source": SCRAPER_CONFIG["base_url"],
            "content_snippet": content_snippet[:200].strip() + "...",
            "full_content": full_content
        }

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None