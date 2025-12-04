import asyncio
from typing import Optional, Dict
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page
from playwright_stealth import Stealth 

# Resource types to block to save bandwidth
BLOCKED_RESOURCE_TYPES = [
    "image", "media", "texttrack",
    "object", "beacon", "csp_report", "imageset"
]

class BrowserManager:
    """
    Manages the single Playwright Browser instance and generates 
    isolated contexts for different scrapers.
    """

    def __init__(self, headless: bool = True):
        self.headless = headless
        self.playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None

    async def start(self):
        """Initializes the global browser instance."""
        self.playwright = await async_playwright().start()

        # Standard arguments for stability + Global Evasion
        launch_args = [
            "--no-sandbox",
            "--disable-infobars",
            "--disable-dev-shm-usage",
            "--disable-extensions",
            "--disable-gpu",
            # We enable this globally. If a specific site breaks, we handle it in context settings.
            "--disable-blink-features=AutomationControlled" 
        ]

        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=launch_args
        )

    async def stop(self):
        """Closes the browser resources."""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()

    async def create_context_for_source(self, config: Dict) -> BrowserContext:
        """
        Creates a new BrowserContext configured specifically for a scraper's needs.
        
        Args:
            config: Dict containing 'use_stealth', 'resource_blocking', etc.
        """
        if not self.browser:
            raise Exception("Browser not started! Call start() first.")

        # 1. Create Context with specific User Agent and Locale
        context = await self.browser.new_context(
            user_agent=config.get("user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
            locale=config.get("locale", "en-US"),
            viewport={"width": 1920, "height": 1080}
        )

        # 2. Apply Stealth (If requested by the specific scraper)
        if config.get("use_stealth", True):
            stealth = Stealth()
            await stealth.apply_stealth_async(context)
            
            # Additional JS Patching
            await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        # 3. Apply Resource Blocking (If requested)
        if config.get("resource_blocking", True):
            await context.route("**/*", self._intercept_route)

        return context

    async def _intercept_route(self, route):
        """Network interceptor to block unnecessary resources."""
        try:
            if route.request.resource_type in BLOCKED_RESOURCE_TYPES:
                await route.abort()
            else:
                await route.continue_()
        except Exception:
            pass