import asyncio
import logging
from typing import Optional, Dict, List
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page, Response
from playwright_stealth import Stealth 
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Resource types to block to save bandwidth
BLOCKED_RESOURCE_TYPES = [
    "image", "media", "other", "texttrack",
    "object", "beacon", "csp_report", "imageset"
]

class BaseScraper:
    """
    A foundational scraper class that manages the browser lifecycle.
    Allows toggling Stealth and Resource Blocking for different sites.
    """

    def __init__(self, headless: bool = True, max_concurrency: int = 5, 
                 use_stealth_plugin: bool = True, enable_resource_blocking: bool = True):
        """
        Args:
            headless: Run browser without GUI.
            max_concurrency: Limits the number of concurrent tabs/contexts.
            use_stealth_plugin: Enable 'playwright-stealth' (Disable for Novinky).
            enable_resource_blocking: Block images/fonts (Disable for sensitive sites).
        """
        self.headless = headless
        self.semaphore = asyncio.Semaphore(max_concurrency)
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        
        # [NEW] Configurable flags
        self.use_stealth_plugin = use_stealth_plugin
        self.enable_resource_blocking = enable_resource_blocking

    async def start(self):
        """
        Initializes the browser process.
        """
        logger.info("Starting BaseScraper Browser Engine...")
        self.playwright = await async_playwright().start()

        # Standard arguments for stability
        launch_args = [
            "--no-sandbox",
            "--disable-infobars",
            "--disable-dev-shm-usage",
            "--disable-extensions",
            "--disable-gpu"
        ]
        
        # Only add AutomationControlled evasion if we are trying to be stealthy
        if self.use_stealth_plugin:
            launch_args.append("--disable-blink-features=AutomationControlled")

        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=launch_args
        )
        logger.info(f"Browser started (Stealth={'ON' if self.use_stealth_plugin else 'OFF'}).")

    async def stop(self):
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
        Returns a page, optionally applying stealth patches based on config.
        """
        # [BRANCH] If enabled, apply the Stealth Plugin
        if self.use_stealth_plugin:
            stealth = Stealth()
            await stealth.apply_stealth_async(context)

        page = await context.new_page()
        
        # [BRANCH] Manual JS patching only if stealth is requested
        if self.use_stealth_plugin:
            await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        # [BRANCH] Resource blocking
        if self.enable_resource_blocking:
            await page.route("**/*", self._intercept_route)
        
        return page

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
                context = await self.browser.new_context(
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    locale="en-US",
                    viewport={"width": 1920, "height": 1080}
                )
                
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