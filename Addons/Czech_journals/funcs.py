import requests
import sys
import re
import hashlib
import numpy as np
from bs4 import BeautifulSoup
from typing import Dict, Any, Optional, List
from urllib.parse import urljoin
from datetime import datetime

# --- ORANGE IMPORTS ---
try:
    from Orange.data import Table, Domain, StringVariable, TimeVariable
    from orangecontrib.text.corpus import Corpus
    HAS_ORANGE = True
except ImportError:
    HAS_ORANGE = False

# --- CONSTANTS ---
BASE_URL = "https://finance.yahoo.com/"
SOURCE_SHORT = "yahoo"
SOURCE_FULL = "finance.yahoo.com"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
}

# --- CORPUS TRANSFORMER ---
def transform_to_corpus(rows: List[Dict[str, Any]]) -> Optional['Corpus']:
    """
    Manually converts a list of dictionaries (from DB) into an Orange Corpus.
    Uses Corpus.from_numpy to avoid FutureWarnings.
    """
    if not HAS_ORANGE or not rows:
        return None

    # 1. Define Variables (The Domain)
    text_var = StringVariable("full_content")  # The main text
    title_var = StringVariable("title")        # The title
    
    # Metadata variables
    url_var = StringVariable("url")
    author_var = StringVariable("author")
    source_var = StringVariable("source")
    snippet_var = StringVariable("content_snippet")
    tags_var = StringVariable("tags")
    
    # Time variable (TimeVariable stores data as float timestamps)
    date_var = TimeVariable("date_published")

    # 2. Prepare Data
    metas = []
    times = []
    
    for row in rows:
        # -- Parse Date --
        raw_date = str(row.get('date_published', ''))
        time_val = float('nan')
        
        if raw_date and raw_date != 'None':
            try:
                # Try ISO format (YYYY-MM-DD)
                dt = datetime.fromisoformat(raw_date)
                time_val = dt.timestamp()
            except ValueError:
                try:
                    # Try format with T but no seconds
                    dt = datetime.strptime(raw_date, "%Y-%m-%dT%H:%M:%S") 
                    time_val = dt.timestamp()
                except:
                    pass 
            
        times.append(time_val)

        # -- Prepare Strings --
        metas.append([
            str(row.get('full_content', '')),
            str(row.get('title', 'Unknown')),
            str(row.get('url', '')),
            str(row.get('author', '')),
            str(row.get('source', '')),
            str(row.get('content_snippet', '')),
            str(row.get('tags', ''))
        ])

    # 3. Create Domain
    # Order matches the 'metas' list + the 'times' list
    meta_vars = [text_var, title_var, url_var, author_var, source_var, snippet_var, tags_var, date_var]
    domain = Domain(attributes=[], class_vars=[], metas=meta_vars)

    # 4. Combine Data for Orange
    X = np.zeros((len(rows), 0)) # Empty main attributes
    Y = None
    
    # Combine string metas and time column
    M_strings = np.array(metas, dtype=object)
    M_time = np.array(times).reshape(-1, 1)
    
    # Stack them horizontally
    M = np.hstack((M_strings, M_time))

    # 5. Create Corpus (The Fix)
    # We use .from_numpy() instead of the constructor to silence the warning
    try:
        corpus = Corpus.from_numpy(
            domain, 
            X, 
            Y, 
            metas=M, 
            text_features=[text_var] 
        )
        corpus.set_title_attribute(title_var)
        return corpus
    except Exception as e:
        print(f"Corpus creation failed: {e}")
        # Fallback: Create normal table
        return Table.from_numpy(domain, X, Y, metas=M)

# --- UTILITY FUNCTIONS ---
def get_md5_hash(url: str) -> str:
    return hashlib.md5(url.encode('utf-8')).hexdigest()[-8:]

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

# --- CORE SCRAPING FUNCTIONS ---
def get_page_content(session: requests.Session, url: str) -> Optional[str]:
    try:
        response = session.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        return response.text
    except requests.RequestException as e:
        print(f"Error fetching {url}: {e}")
        return None

def scrape_article_links(base_url: str = BASE_URL, headers: dict = HEADERS) -> set[str]:
    try:
        response = requests.get(base_url, headers=headers)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        print(f"Error: {e}", file=sys.stderr)
        return set()

    soup = BeautifulSoup(response.text, 'html.parser')
    target_section = soup.find('section', class_='module-hero hero-3-col yf-1mjoczb')
    unique_urls = set()

    if target_section:
        links = target_section.find_all('a', href=True)
        for link in links:
            href = link['href']
            absolute_url = urljoin(base_url, href)
            if '/news/' in absolute_url:
                cleaned_url = absolute_url.split('?')[0]
                unique_urls.add(cleaned_url)

    return unique_urls

def scrape_article_page(session: requests.Session, url: str) -> Optional[Dict[str, Any]]:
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

    except Exception as e:
        print(f"Error parsing article {url}: {e}")
        return None