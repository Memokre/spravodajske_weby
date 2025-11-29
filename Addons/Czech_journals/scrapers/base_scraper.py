import asyncio
import logging
from typing import Optional, Dict, List
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page, Response

# [UPDATED] New Import for playwright-stealth 2.0.0+
from playwright_stealth import Stealth 

from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Resource types to block to save bandwidth (kept minimal to avoid breaking layouts)
BLOCKED_RESOURCE_TYPES = [
    "image", "media", "other", "texttrack",
    "object", "beacon", "csp_report", "imageset"
]

class BaseScraper:
    """
    A foundational stealth scraper class that manages the browser lifecycle.
    Implements the 'One Browser, Many Contexts' pattern.
    """

    def __init__(self, headless: bool = True, max_concurrency: int = 5):
        """
        Args:
            headless: Run browser without GUI.
            max_concurrency: Limits the number of concurrent tabs/contexts.
        """
        self.headless = headless
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None

    async def start(self):
        """
        Initializes the heavy browser process with stealth arguments.
        Must be called once at startup.
        """
        logger.info("Starting BaseScraper Browser Engine...")
        self.playwright = await async_playwright().start()

        # Critical CDP arguments for evasion
        launch_args = [
            "--disable-blink-features=AutomationControlled", 
            "--no-sandbox",
            "--disable-infobars",
            "--disable-dev-shm-usage",
            "--disable-extensions",
            "--disable-gpu"
        ]

        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=launch_args
        )
        logger.info("Browser engine started successfully.")

    async def stop(self):
        """Cleanly shuts down the browser resources."""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
        logger.info("Browser engine stopped.")

    async def _intercept_route(self, route):
        try:
            if route.request.resource_type in BLOCKED_RESOURCE_TYPES:
                await route.abort()
            else:
                await route.continue_()
        except Exception:
            pass

    async def get_stealth_page(self, context: BrowserContext) -> Page:
        """
        Applies stealth to the context and creates a new page.
        """
        # [UPDATED] New Stealth Logic for Version 2.0.0+
        # We apply stealth to the CONTEXT, which automatically covers all pages created in it.
        stealth = Stealth()
        await stealth.apply_stealth_async(context)
        
        # Now create the page (it will inherit stealth settings)
        page = await context.new_page()
        
        # Redundant manual patch (still good to keep as a backup)
        await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        # Enable resource blocking
        await page.route("**/*", self._intercept_route)
        
        return page

    # [FIXED] Added explicit 'retry=' keyword to prevent infinite hang
    @retry(
        retry=retry_if_exception_type(Exception), 
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    async def fetch_page_content(self, url: str) -> Dict[str, str]:
        """
        Scrapes a single URL using a fresh, isolated context.
        """
        async with self.semaphore:
            context = None
            try:
                # 1. Create a fresh context (Isolated "Incognito" session)
                context = await self.browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    locale="en-US",
                    viewport={"width": 1920, "height": 1080}
                )
                
                # 2. Get a stealth-patched page (Using the new logic above)
                page = await self.get_stealth_page(context)
                
                logger.info(f"Navigating to {url}")
                response = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                
                if not response:
                    raise Exception("No response received")
                
                content = await page.content()
                final_url = page.url
                
                return {
                    "url": final_url,
                    "html": content,
                    "status": response.status
                }

            except Exception as e:
                logger.error(f"Error fetching {url}: {e}")
                raise e
            finally:
                if context:
                    await context.close()