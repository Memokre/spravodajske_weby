import asyncio
from typing import Set, Dict, Any, Optional

SCRAPER_CONFIG = {
    "name": "Forum24",
    "base_url": "https://www.forum24.cz/",
    "use_stealth": True,
    "resource_blocking": True,
    "locale": "cs-CZ"
}

async def get_front_page_links(page) -> Set[str]:
    unique_urls = set()
    try:
        await page.goto(SCRAPER_CONFIG["base_url"], wait_until="domcontentloaded", timeout=60000)
        
        for _ in range(2):
            await page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
            await asyncio.sleep(1.5)
            
        links = await page.query_selector_all("a")
        for link in links:
            href = await link.get_attribute("href")
            if href and "forum24.cz" in href:
                if not href.startswith("http"):
                    href = "https://www.forum24.cz" + href if href.startswith("/") else "https://www.forum24.cz/" + href
                
                parsed_path = href.replace("https://www.forum24.cz", "")
                if parsed_path.startswith("/") and len(parsed_path) > 10:
                    if not parsed_path.startswith("/rubrika/") and not parsed_path.startswith("/plus/") and not parsed_path.startswith("/autor/"):
                        unique_urls.add(href)
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Harvest Error: {e}")
    return unique_urls

async def scrape_article(page, url: str) -> Optional[Dict[str, Any]]:
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        
        # Title
        title_elem = await page.query_selector("h1")
        title = await title_elem.inner_text() if title_elem else "No title found"
        
        # Perex
        perex_elem = await page.query_selector(".perex, p.perex, .article-perex, p.lead, meta[name='description']")
        if perex_elem:
            if await perex_elem.evaluate("el => el.tagName") == "META":
                perex = await perex_elem.get_attribute("content")
            else:
                perex = await perex_elem.inner_text()
        else:
            perex = "No perex found"
            
        # Content
        paragraphs = await page.query_selector_all(".article-content p, article p, .post-content p, .article__content p")
        content_texts = []
        for p_tag in paragraphs:
            text = await p_tag.inner_text()
            if text.strip():
                content_texts.append(text.strip())
        
        full_content = perex + "\n\n" + "\n".join(content_texts)
        
        # Date
        date = ""
        date_elem = await page.query_selector("time, .date, .time, meta[property='article:published_time']")
        if date_elem:
            if await date_elem.evaluate("el => el.tagName") == "META":
                date = await date_elem.get_attribute("content")
            elif await date_elem.evaluate("el => el.tagName") == "TIME":
                date = await date_elem.get_attribute("datetime")
            if not date:
                date = await date_elem.inner_text()
                
        # Author
        author_names = []
        meta_author = await page.query_selector("meta[name='author'], meta[property='article:author']")
        if meta_author:
            name = await meta_author.get_attribute("content")
            if name and name.strip():
                author_names.append(name.strip())
                
        if not author_names:
            author_elements = await page.query_selector_all("a[href*='/autor/'], .article__author, .author-name, .author, .entry-author")
            for el in author_elements:
                name = await el.inner_text()
                if name and name.strip() and name.strip() not in author_names:
                    author_names.append(name.strip())
        
        author = ", ".join(author_names) if author_names else "Redakce"
        
        return {
            "title": title,
            "url": url,
            "date": date,
            "author": author,
            "source": SCRAPER_CONFIG["name"],
            "full_content": full_content
        }
    except Exception as e:
        print(f"[{SCRAPER_CONFIG['name']}] Article Error {url}: {e}")
        return None
