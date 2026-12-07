import asyncio
from typing import Optional, Dict, Set, Any, List
from abc import ABC, abstractmethod
from urllib.parse import urlparse
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext, Page
try:
    from playwright_stealth import Stealth 
except ImportError:
    Stealth = None

# Resource types to block to save bandwidth
BLOCKED_RESOURCE_TYPES = [
    "image", "media", "texttrack",
    "object", "beacon", "csp_report", "imageset"
]

class AbstractScraper(ABC):
    """
    Unified interface for all site-specific scrapers.
    Any new scraper MUST implement these methods to be compatible with the system.
    """
    
    @abstractmethod
    async def get_front_page_links(self, page: Page) -> Set[str]:
        """Harvest article URLs from the main page."""
        pass

    @abstractmethod
    async def scrape_article(self, page: Page, url: str) -> Optional[Dict[str, Any]]:
        """Extract article metadata and content."""
        pass

    @staticmethod
    def is_valid_article_url(url: str, base_domain: str = None) -> bool:
        """
        Validates if a harvested URL is likely a real article.
        Rules out common non-article patterns (tags, categories, galleries, external domains).
        """
        try:
            parsed = urlparse(url)
            path = parsed.path
            netloc = parsed.netloc

            # 1. Enforce base domain if provided
            if base_domain:
                if base_domain not in netloc:
                    return False

            # 2. Exclude common non-text media subdomains
            if netloc.startswith('video.') or netloc == 'premium.ikiosek.cz':
                return False

            # 3. Exclude common non-article path patterns
            invalid_path_segments = [
                '/foto', '/tag/', '/tagy/', '/temata/', '/profily/', 
                '/arena/', '/prave-ted/', '/kalendar/', '/actions/',
                '/nastaveni-souhlasu', '/predplatne'
            ]
            for segment in invalid_path_segments:
                if segment in path:
                    return False

            # 4. Exclude exact category paths
            invalid_exact_paths = [
                '/', '/magazin', '/sport', '/cestovani', '/zpravodajstvi', '/ekonomika', '/zeny'
            ]
            if path.rstrip('/') in invalid_exact_paths or path in invalid_exact_paths:
                return False

            return True
        except Exception:
            return False

    @staticmethod
    def extract_clean_soup_body(soup, container_selectors: List[str], min_len: int = 15) -> str:
        if soup is None:
            return ""
        body_el = None
        for sel in container_selectors:
            body_el = soup.select_one(sel)
            if body_el is not None:
                break
        if body_el is None:
            return ""

        noise_selectors = (
            "nav, aside, footer, header, form, script, style, noscript, "
            ".related, .recommended, .promo, .ad, .ads, .reklama, "
            ".paywall, .subscription, .tags, .breadcrumbs, .share, "
            ".social, .author-box, .comments, "
            "[class*='related'], [class*='promo'], [class*='paywall'], [class*='newsletter']"
        )
        for bad in body_el.select(noise_selectors):
            bad.decompose()

        parts = []
        for tag in body_el.find_all(["p", "h2", "h3", "blockquote", "li"]):
            txt = tag.get_text(" ", strip=True)
            if txt and len(txt) >= min_len:
                parts.append(txt)
        if not parts:
            txt = body_el.get_text(separator="\n", strip=True)
            return txt
        return "\n\n".join(parts)

    @staticmethod
    async def extract_clean_page_paragraphs(page: Page, container_selectors: List[str], min_len: int = 15) -> str:
        return await page.evaluate(
            """([selectors, minLen]) => {
                let root = null;
                for (const sel of selectors) {
                    const el = document.querySelector(sel);
                    if (el) {
                        root = el;
                        break;
                    }
                }
                if (!root) return "";
                const noiseSel = "nav, aside, footer, header, form, script, style, noscript, .related, .recommended, .promo, .ad, .ads, .reklama, .paywall, .subscription, .tags, .breadcrumbs, .share, .social, .author-box, .comments, [class*='related'], [class*='promo'], [class*='paywall'], [class*='newsletter']";
                const parts = [];
                for (const tag of root.querySelectorAll("p, h2, h3, blockquote")) {
                    if (tag.closest(noiseSel)) continue;
                    const txt = (tag.innerText || "").trim();
                    if (txt.length >= minLen) parts.push(txt);
                }
                return parts.join("\\n\\n");
            }""",
            [container_selectors, min_len],
        )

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
        """Creates a new BrowserContext configured specifically for a scraper's needs."""
        if not self.browser:
            raise Exception("Browser not started! Call start() first.")

        context = await self.browser.new_context(
            user_agent=config.get("user_agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"),
            locale=config.get("locale", "en-US"),
            viewport={"width": 1920, "height": 1080}
        )

        if config.get("use_stealth", True) and Stealth:
            stealth = Stealth()
            await stealth.apply_stealth_async(context)
            await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        if config.get("cookies"):
            await context.add_cookies(config["cookies"])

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
