import asyncio
from playwright.async_api import async_playwright
async def run():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        page = await b.new_page()
        await page.goto('https://www.aktualne.cz')
        links = await page.eval_on_selector_all('a[href]', 'els=>els.map(e=>e.href)')
        print(len([l for l in set(links) if '/r~' in l]))
        await b.close()
asyncio.run(run())
