import asyncio
import feedparser
from datetime import datetime
from typing import Set, Dict, Any, Optional

# --- 1. CONFIGURATION ---
SCRAPER_CONFIG = {
    "name": "iRozhlas.cz",
    "base_url": "https://www.irozhlas.cz",
    "rss_url": "https://www.irozhlas.cz/rss/irozhlas",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

# --- 2. HARVEST FUNCTION ---

async def get_front_page_links(page, limit: int = 10) -> Set[str]:
    """
    Harvests article URLs from the official RSS feed using feedparser.
    """
    unique_urls = set()
    
    try:
        # Highlighting: Using feedparser for efficient frontpage harvesting
        feed = feedparser.parse(SCRAPER_CONFIG["rss_url"])
        
        for entry in feed.entries:
                
            url = entry.link
            # Basic validation to ensure we stay on the domain
            if "irozhlas.cz" in url:
                unique_urls.add(url)

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    
    return unique_urls

# --- 3. EXTRACTION FUNCTION ---

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    """
    Extracts article data using logic adapted from irozhlas_dorobit.py.
    """
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        
        # Highlighting: Extracting metadata directly from the page elements
        title = await page.locator("h1").first.inner_text()
        
        # Highlighting: Extracting date from time element or specific metadata IDs
        date_el = page.locator("time[datetime]").first
        if await date_el.count() > 0:
            date_str = await date_el.get_attribute("datetime")
        else:
            date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Highlighting: Extracting author logic
        author_el = page.locator(".article__author").first
        if await author_el.count() > 0:
            author = await author_el.inner_text()
        else:
            author = "iRozhlas.cz"

        # Highlighting: Targeting the main content container identified in irozhlas_dorobit.py
        #
        content_locator = page.locator("#article-main-1")
        if await content_locator.count() == 0:
            # Fallback for different article layouts
            content_locator = page.locator(".article__body")

        full_content = await content_locator.inner_text()

        return {
            "title": title.strip(),
            "url": url,
            "date": date_str,
            "author": author.strip(),
            "source": SCRAPER_CONFIG["base_url"],
            "content_snippet": full_content[:200].strip() + "...",
            "full_content": full_content.strip()
        }

    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None


'''
import os
import re
import json
import time
import hashlib
import datetime
import feedparser
from zoneinfo import ZoneInfo
from playwright.sync_api import sync_playwright


def parse_iso_date(date_struct):
    """Převede datum z RSS feedu do ISO8601 s časovou zónou Praha."""
    try:
        # vytvoří datetime z prvních 6 položek (rok, měsíc, den, hodina, minuta, sekunda)
        dt = datetime.datetime(*date_struct[:6], tzinfo=ZoneInfo("Europe/Prague"))
        return dt.isoformat()
    except Exception:
        # při chybě použij aktuální čas v pražské zóně
        return datetime.datetime.now(ZoneInfo("Europe/Prague")).isoformat()


def sanitize_filename(text):
    """Vrátí text bezpečný pro použití jako název souboru.

    Nahrazuje nealfanumerické znaky podtržítkem, zachová '-' a '_'.
    """
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in text)


# ==============================
# Funkce pro generování tagů
# ==============================

def generate_tags(title, summary):
    text = f"{title} {summary}".lower()
    tags = set()

    # Města + skloňování + regiony: hledačka přes varianty (základní vzor)
    city_pattern = r"\b(praž\w*|praha\w*|brn\w*|brno\w*|ostrav\w*|plze\w*|plzen\w*|olomou\w*|olomouc\w*|jihomoravsk\w*|moravskoslezsk\w*|libereck\w*|liberec\w*|pardubick\w*|pardubice\w*|karlovarsk\w*|karlovy\w*|vysočina\w*|zlin\w*|středočesk\w*|středočeská\w*|ústeck\w*|ústí\w*)\b"
    for match in re.findall(city_pattern, text):
        # mapování nalezených tvarů na standardní názvy
        if match.startswith("praž") or match.startswith("praha"):
            tags.add("Praha")
        elif match.startswith("brně") or match.startswith("brno"):
            tags.add("Brno")
        elif match.startswith("ostrav"):
            tags.add("Ostrava")
        elif match.startswith("plze"):
            tags.add("Plzeň")
        elif match.startswith("olomou") or match.startswith("olomouc"):
            tags.add("Olomouc")
        elif match.startswith("jihomoravsk"):
            tags.add("Jihomoravský kraj")
        elif match.startswith("moravoslezsk"):
            tags.add("Moravskoslezský kraj")
        elif match.startswith("libereck") or match.startswith("liberec"):
            tags.add("Liberecký kraj")
        elif match.startswith("pardubick") or match.startswith("pardubice"):
            tags.add("Pardubický kraj")
        elif match.startswith("karlovarsk") or match.startswith("karlovy"):
            tags.add("Karlovarský kraj")
        elif match.startswith("vysočina"):
            tags.add("Kraj Vysočina")
        elif match.startswith("zlin"):
            tags.add("Zlínský kraj")
        elif match.startswith("středočesk") or match.startswith("středočeská"):
            tags.add("Středočeský kraj")
        elif match.startswith("ústeck") or match.startswith("ústí"):
            tags.add("Ústecký kraj")

    # Témata + odvozeniny + obecná klíčová slova
    topic_pattern = r"\b(politik\w*|ekonom\w*|sport\w*|kultur\w*|věd\w*|technolog\w*|zdrav\w*|společensk\w*|životn\w*|dopravo\w*|česko\w*)\b"
    for match in re.findall(topic_pattern, text):
        if match.startswith("politik"):
            tags.add("politika")
        elif match.startswith("ekonom"):
            tags.add("ekonomika")
        elif match.startswith("sport"):
            tags.add("sport")
        elif match.startswith("kultur"):
            tags.add("kultura")
        elif match.startswith("věd"):
            tags.add("věda")
        elif match.startswith("technolog"):
            tags.add("technologie")
        elif match.startswith("zdrav"):
            tags.add("zdraví")
        elif match.startswith("společensk"):
            tags.add("společnost")
        elif match.startswith("životn"):
            tags.add("životní styl")
        elif match.startswith("dopravo"):
            tags.add("doprava")
        elif match.startswith("česko"):
            tags.add("Česko")

    # Osoby / instituce + typické výrazy (politici, organizace, atd.)
    person_pattern = (
        r"\b(babiš\w*|fial\w*|premiér\w*|vlád\w*|minist\w*|prezident\w*|česk\w*|evropsk\w*|unii\w*|eu\b|výbor\w*|putin\w*|biden\w*|soud\w*|nato\w*|osn\w*|parlament\w*|senat\w*)\b"
    )
    for match in re.findall(person_pattern, text):
        if match.startswith("babiš"):
            tags.add("Babiš")
        elif match.startswith("fial"):
            tags.add("Fiala")
        elif match.startswith("premiér"):
            tags.add("Premiér")
        elif match.startswith("vlád"):
            tags.add("Vláda")
        elif match.startswith("minist"):
            tags.add("Ministr")
        elif match.startswith("prezident"):
            tags.add("Prezident")
        elif match.startswith("česk"):
            tags.add("Česko")
        elif match.startswith("evropsk") or match.startswith("unii") or match == "eu":
            tags.add("Evropská unie")
        elif match.startswith("výbor"):
            tags.add("Výbor")
        elif match.startswith("putin"):
            tags.add("Putin")
        elif match.startswith("biden"):
            tags.add("Biden")
        elif match.startswith("soud"):
            tags.add("Soud")
        elif match.startswith("nato"):
            tags.add("NATO")
        elif match.startswith("osn"):
            tags.add("OSN")
        elif match.startswith("parlament"):
            tags.add("Parlament")
        elif match.startswith("senat"):
            tags.add("Senát")

    return list(tags)



# ==============================
# Hlavní logika
# ==============================

def fetch_dynamic_content(url):
    """Načte stránku v headless prohlížeči a extrahuje text článku.

    Hledá elementy `article`, `.article__content` nebo `.article-content` a vrátí jejich text.
    Pokud nic nenajde, vrátí prázdný řetězec.
    """
    with sync_playwright() as p:
        # spustí Firefox v headless módu
        browser = p.firefox.launch(headless=True)
        page = browser.new_page()  # nový tab/stránka
        page.goto(url, timeout=60000)  # načte URL, timeout 60s

        # počká, až se objeví některý z hlavních selektorů obsahu
        page.wait_for_selector("article, .article__content, .article-content", timeout=15000)

        sel = None
        # zkusíme několik běžných selektorů pořadí, dokud nenajdeme text
        for s in ["article", ".article__content", ".article-content"]:
            try:
                txt = page.text_content(s)  # získat text z elementu
                if txt and txt.strip():
                    sel = txt.strip()  # uložíme a přerušíme smyčku
                    break
            except:
                # ignorujeme chyby u konkrétních selektorů
                pass

        browser.close()  # zavřeme prohlížeč
        return sel or ""  # pokud nic, vrať prázdný string
        

def main():
    # URL RSS feedu iRozhlas
    rss_url = "https://www.irozhlas.cz/rss/irozhlas"
    print(f"[INFO] Stahuji RSS feed: {rss_url}")

    # stáhneme a rozparsujeme RSS feed
    feed = feedparser.parse(rss_url)
    print(f"[INFO] Nalezeno článků: {len(feed.entries)}")

    # kořenová složka pro ukládání dat
    root = os.path.join("data", "irozhlas")
    os.makedirs(root, exist_ok=True)  # vytvoří pokud neexistuje

    for entry in feed.entries:
        # základní metadat z RSS
        url = entry.link
        title = entry.title.strip()
        summary = entry.get("summary", "").strip()
        author = entry.get("author", "").strip() if "author" in entry else ""
        pub_date = parse_iso_date(entry.published_parsed)  # ISO string

        # vytvoření struktury složek podle roku a měsíce
        year = pub_date[:4]
        month = pub_date[5:7]
        folder = os.path.join(root, year, month)
        os.makedirs(folder, exist_ok=True)

        # unikátní jméno souboru založené na hashi URL + datu
        h = hashlib.md5(url.encode("utf-8")).hexdigest()[:8]
        date_str = pub_date[:10].replace("-", "")
        filename = f"irozhlas-{date_str}-{h}.json"
        filepath = os.path.join(folder, sanitize_filename(filename))

        if os.path.exists(filepath):
            # pokud soubor už existuje, přeskočíme (duplicitní článek)
            print(f"[SKIP] {url}")
            continue

        # Vygeneruj tagy z titulku + summary
        tags = generate_tags(title, summary)

        #==============================
        # Dynamické stažení fulltextu článku
        print(f"[INFO] Načítám článek dynamicky: {url}")
        full_content = fetch_dynamic_content(url)
        print(f"[OK] Full text má {len(full_content)} znaků")
        #==============================

        # složíme slovník s metadaty a obsahem pro uložení
        article_data = {
            "title": title,
            "url": url,
            "date": pub_date,
            "author": author,
            "source": "irozhlas.cz",
            "content_snippet": summary,
            "full_content": full_content,
            "tags": tags,
        }

        try:
            # uložíme JSON s UTF-8 a pěkným odsazením
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(article_data, f, indent=4, ensure_ascii=False)
            print(f"[OK] {filepath} (tags: {tags})")
        except Exception as e:
            print(f"[ERROR] Při ukládání {filepath}: {e}")

        # krátké zpoždění aby se omezilo zatížení serveru
        time.sleep(5)

    print("\n[INFO] Hotovo. Data uložena do 'data/irozhlas'.")

# ==============================
# Spuštění
# ==============================

if __name__ == "__main__":
    main()


'''