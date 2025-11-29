import requests
import re
import time
import random
from bs4 import BeautifulSoup
from typing import Dict, Any, List, Optional, Callable
from urllib.parse import urljoin
from datetime import datetime

# Import your database module
from Addons.Czech_journals import database

# --- CONSTANTS ---
BASE_URL = "https://finance.yahoo.com/"
SOURCE_SHORT = "yahoo"
SOURCE_FULL = "finance.yahoo.com"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
}

# --- UTILITY FUNCTIONS ---

def filter_tickers(raw_text: str) -> list[str]:
    ticker_pattern = re.compile(r'\b[A-Z]{1,5}(?:\.[A-Z]{1,2})?\b')
    potential_tickers = ticker_pattern.findall(raw_text)
    return sorted(list(set(potential_tickers)))

def extract_financial_metrics(content: str) -> dict[str, list[str]]:
    percent_pattern = re.compile(r'([+-]?\s*\d{1,3}(?:\.\d+)?)\s*%')
    dollar_pattern = re.compile(r'\$[,\d]{1,16}\.\d{2}\b')
    acronym_pattern = re.compile(r'\b(GDP|CPI|Fed|IPO|M&A|CEO|CFO|EPS|EBITDA|S&P|Q\d)\b')
    
    percentages = [match.group(1).strip() for match in percent_pattern.finditer(content)]
    dollars = dollar_pattern.findall(content)
    acronyms = acronym_pattern.findall(content)

    return {
        "percentages": percentages,
        "dollar_values": dollars,
        "acronyms": acronyms
    }

# --- SCRAPING FUNCTIONS ---
def get_page_content(session: requests.Session, url: str) -> Optional[str]:
    try:
        response = session.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        return response.text
    except requests.RequestException:
        return None

def scrape_links(log_callback: Optional[Callable[[str], None]] = None) -> set[str]:
    if log_callback:
        log_callback(f"Requesting {BASE_URL}...")
        
    try:
        response = requests.get(BASE_URL, headers=HEADERS, timeout=10)
        response.raise_for_status()
    except Exception as e:
        if log_callback:
            log_callback(f"Error fetching main page: {e}")
        return set()

    soup = BeautifulSoup(response.text, 'html.parser')
    target_section = soup.find('section', class_='module-hero hero-3-col yf-1mjoczb')
    unique_urls = set()

    if target_section:
        links = target_section.find_all('a', href=True)
        for link in links:
            href = link['href']
            absolute_url = urljoin(BASE_URL, href)
            if '/news/' in absolute_url:
                cleaned_url = absolute_url.split('?')[0]
                unique_urls.add(cleaned_url)
    
    return unique_urls

def scrape_page(session: requests.Session, url: str) -> Optional[Dict[str, Any]]:
    html_content = get_page_content(session, url)
    if not html_content:
        return None

    soup = BeautifulSoup(html_content, 'html.parser')

    try:
        title_element = soup.select_one('h1.cover-title')
        title = title_element.get_text(strip=True) if title_element else "Not Found"

        author = "Not Found"
        author_container = soup.select_one('div.byline-attr-author')
        if author_container:
            author_element = author_container.find('a')
            if author_element:
                author = author_element.get_text(strip=True)
            else:
                author_text = author_container.find(string=True, recursive=False)
                author = author_text.strip() if author_text else author_container.get_text(strip=True).split('<span')[0].strip()

        time_element = soup.select_one('div.byline-attr-time-style time.byline-attr-meta-time')
        published_date = time_element['datetime'] if time_element and time_element.has_attr('datetime') else datetime.now().isoformat()

        article_body = soup.find('div', attrs={'data-testid': 'article-body'})
        content_elements = article_body.find_all('p') if article_body else []
        full_content_paragraphs = [p.get_text(strip=True) for p in content_elements if p.get_text(strip=True)]
        full_content = "\n".join(full_content_paragraphs)

        if not full_content:
             return None

        snippet = full_content[:200] + "..." if len(full_content) > 200 else full_content

        ticker_box = soup.find('div', class_="scroll-carousel yf-r5lvmz")
        tags_list = []
        if ticker_box:
            raw_text = ticker_box.get_text(separator=' ', strip=True)
            tags_list.extend(filter_tickers(raw_text))

        metrics = extract_financial_metrics(full_content)
        tags_list.extend([f"PCT:{p}" for p in metrics["percentages"]])
        tags_list.extend([f"USD:{d}" for d in metrics["dollar_values"]])
        tags_list.extend([f"ACR:{a}" for a in metrics["acronyms"]])

        tags_list = sorted(list(set(tags_list)))

        return {
            "title": title,
            "url": url,
            "date": published_date,
            "author": author,
            "source": SOURCE_FULL,
            "content_snippet": snippet,
            "full_content": full_content,
            "tags": str(tags_list) 
        }

    except Exception:
        return None

# --- MAIN RUNNER FUNCTION ---
def run_yahoo_scraper(log_callback: Callable[[str], None], progress_callback: Callable[[float], None], should_stop: Callable[[], bool]) -> List[Dict[str, Any]]:
    
    log_callback("Scanning main page for articles...")
    links = scrape_links(log_callback)
    
    if not links:
        log_callback("No relevant links found.")
        return []

    total = len(links)
    log_callback(f"Found {total} potential articles.")
    
    results = []
    
    # Initialize DB (creates table if not exists)
    database.init_db()

    with requests.Session() as session:
        for i, url in enumerate(links):
            if should_stop():
                log_callback("Scraping cancelled by user.")
                break

            log_callback(f"({i+1}/{total}) Processing: {url}")
            
            try:
                data = scrape_page(session, url)
                if data:
                    # Save to Database instead of JSON
                    was_saved = database.save_article(data)
                    
                    status_msg = "Saved to DB" if was_saved else "Duplicate (skipped)"
                    log_callback(f"   -> Success: {status_msg}")
                    
                    results.append(data)
                else:
                    log_callback("   -> Skipped (Empty/Error)")
            except Exception as e:
                log_callback(f"   -> Critical Error: {e}")

            progress_callback(100 * (i + 1) / total)
            time.sleep(random.uniform(0.5, 1.2))

    log_callback(f"Done. Processed {len(results)} articles.")
    return results