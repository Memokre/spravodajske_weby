import asyncio
from playwright.async_api import async_playwright
import sys
import os

# Add the scraper directory to the path so we can import it
sys.path.append(r"c:\Users\tomas\Desktop\Orange_datamining\Addons\Czech_journals\widgets\news_scraper")

from scrapers.tiscali import get_front_page_links, scrape_article

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        print("Testing get_front_page_links...")
        links = await get_front_page_links(page)
        print(f"Found {len(links)} links")
        for link in list(links)[:3]:
            print(link)
            
        if links:
            print("\nTesting scrape_article on first link...")
            article = await scrape_article(page, list(links)[0])
            print("Article Data:")
            print(article)
            
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
