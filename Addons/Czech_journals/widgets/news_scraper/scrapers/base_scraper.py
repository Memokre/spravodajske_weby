from __future__ import annotations
import asyncio
import re
from typing import Optional, Dict, Set, Any, List, TYPE_CHECKING
from abc import ABC, abstractmethod
from urllib.parse import urlparse
if TYPE_CHECKING:
    from playwright.async_api import Playwright, Browser, BrowserContext, Page

# Resource types to block to save bandwidth
BLOCKED_RESOURCE_TYPES = [
    "image", "media", "texttrack",
    "object", "beacon", "csp_report", "imageset"
]


def merge_perex_body(perex: str, body: str) -> str:
    p = (perex or "").strip()
    b = (body or "").strip()
    if not p:
        return b
    if not b:
        return p
    p_norm = re.sub(r"\s+", " ", p)
    b_norm = re.sub(r"\s+", " ", b)
    first_para = re.split(r"\n\s*\n", b, maxsplit=1)[0].strip()
    first_para_norm = re.sub(r"\s+", " ", first_para)
    if b_norm.startswith(p_norm) or first_para_norm == p_norm:
        return b
    return f"{p}\n\n{b}"

class OrderedUrlSet:
    def __init__(self, items=None):
        self._items = []
        self._seen = set()
        if items:
            self.update(items)

    def add(self, item: str) -> None:
        if item not in self._seen:
            self._seen.add(item)
            self._items.append(item)

    def update(self, items) -> None:
        for item in items:
            self.add(item)

    def __iter__(self):
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __bool__(self) -> bool:
        return bool(self._items)

    def __contains__(self, item) -> bool:
        return item in self._seen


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
    def is_allowed_url(url: str, base_domain: str = None) -> bool:
        try:
            parsed = urlparse(url)
            if parsed.scheme != "https":
                return False
            host = (parsed.hostname or "").lower()
            if not host:
                return False
            if base_domain:
                bd = base_domain.lower().lstrip(".")
                if host != bd and not host.endswith("." + bd):
                    return False
            return True
        except Exception:
            return False

    @staticmethod
    def is_valid_article_url(url: str, base_domain: str = None) -> bool:
        """
        Validates if a harvested URL is likely a real article.
        Rules out common non-text patterns (tags, categories, galleries, external domains).
        """
        try:
            if not AbstractScraper.is_allowed_url(url, base_domain=base_domain):
                return False
            parsed = urlparse(url)
            path = parsed.path
            netloc = (parsed.hostname or "").lower()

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
            ".poll, .pollNormal, .section-inarticle, "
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
                const noiseSel = "nav, aside, footer, header, form, script, style, noscript, .related, .recommended, .promo, .ad, .ads, .reklama, .paywall, .subscription, .tags, .breadcrumbs, .share, .social, .author-box, .comments, .poll, .pollNormal, .section-inarticle, [class*='related'], [class*='promo'], [class*='paywall'], [class*='newsletter']";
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

    @staticmethod
    async def scrape_standard_article(
        page: Page,
        url: str,
        source_name: str,
        content_selectors: List[str],
        perex_selector: str = ".perex, p.perex, .article-perex, p.lead, meta[name='description']",
        date_selector: str = "time, .date, .time, meta[property='article:published_time']",
        author_selector: str = "a[href*='/autor/'], .article__author, .author-name, .author, .entry-author",
    ) -> Optional[Dict[str, Any]]:
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)

            title_elem = await page.query_selector("h1")
            title = await title_elem.inner_text() if title_elem else "No title found"

            perex = ""
            perex_elem = await page.query_selector(perex_selector)
            if perex_elem:
                if await perex_elem.evaluate("el => el.tagName") == "META":
                    perex = await perex_elem.get_attribute("content") or ""
                else:
                    perex = await perex_elem.inner_text() or ""

            body_text = await AbstractScraper.extract_clean_page_paragraphs(page, content_selectors)
            full_content = merge_perex_body(perex, body_text)

            date = ""
            full_date_sel = f"{date_selector}, meta[property='article:published_time'], meta[property='og:published_time'], meta[name='pubdate']"
            for date_elem in await page.query_selector_all(full_date_sel):
                tag_name = await date_elem.evaluate("el => el.tagName")
                cand = ""
                if tag_name == "META":
                    cand = await date_elem.get_attribute("content") or ""
                elif tag_name == "TIME":
                    cand = await date_elem.get_attribute("datetime") or ""
                if not cand:
                    cand = await date_elem.inner_text() or ""
                if cand and cand.strip():
                    date = cand.strip()
                    break
            if not date:
                try:
                    date = await page.evaluate("""() => {
                        for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
                            try {
                                const d = JSON.parse(s.textContent || '');
                                const arr = Array.isArray(d) ? d : [d];
                                for (const item of arr) {
                                    if (item && item.datePublished) return String(item.datePublished);
                                }
                            } catch (e) {}
                        }
                        return '';
                    }""") or ""
                except Exception:
                    date = ""
            if not date:
                from datetime import datetime
                date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            author_names = []
            meta_author = await page.query_selector("meta[name='author'], meta[property='article:author']")
            if meta_author:
                name = await meta_author.get_attribute("content")
                if name and name.strip():
                    author_names.append(name.strip())

            if not author_names and author_selector:
                author_elements = await page.query_selector_all(author_selector)
                for el in author_elements:
                    name = await el.inner_text()
                    if name and name.strip() and name.strip() not in author_names:
                        author_names.append(name.strip())

            author = ", ".join(author_names) if author_names else "Neznámý"
            return {
                "title": title,
                "url": url,
                "date": date,
                "author": author,
                "source": source_name,
                "full_content": full_content,
            }
        except Exception as e:
            print(f"[{source_name}] Article Error {url}: {e}")
            return None

    @staticmethod
    async def handle_mafra_consent(page: Page, cookies: List[Dict[str, Any]]) -> bool:
        if "nastaveni-souhlasu" not in page.url:
            return True
        try:
            await page.context.add_cookies(cookies)
        except Exception:
            pass
        try:
            await page.evaluate("""() => {
                const ws = document.getElementById('waiting-screen');
                if (ws) {
                    ws.remove();
                }
            }""")
        except Exception:
            pass
        try:
            btn = page.locator('.contentwall_ok, a.btn-cons, a:has-text("Souhlasím")').first
            if await btn.is_visible():
                await btn.click(force=True)
        except Exception:
            pass
        try:
            await page.evaluate("""() => {
                if (typeof Didomi !== 'undefined' && Didomi.setUserAgreeToAll) {
                    Didomi.setUserAgreeToAll();
                }
            }""")
        except Exception:
            pass
        for _ in range(6):
            await asyncio.sleep(0.5)
            if "nastaveni-souhlasu" not in page.url:
                return True
        if "nastaveni-souhlasu" in page.url and ("?url=" in page.url or "&url=" in page.url):
            import urllib.parse
            target = page.url.split("url=")[1].split("&")[0]
            decoded = urllib.parse.unquote(target)
            cur_host = (urlparse(page.url).hostname or "").lower()
            parts = cur_host.split(".")
            cur_base = ".".join(parts[-2:]) if len(parts) >= 2 else cur_host
            if AbstractScraper.is_allowed_url(decoded, base_domain=cur_base):
                try:
                    await page.goto(decoded, wait_until="domcontentloaded", timeout=60000)
                except Exception:
                    pass
        return "nastaveni-souhlasu" not in page.url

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
        from playwright.async_api import async_playwright
        self.playwright = await async_playwright().start()

        launch_args = [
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

        if config.get("use_stealth", True):
            try:
                from playwright_stealth import Stealth
            except ImportError as _stealth_err:
                import warnings
                warnings.warn(f"playwright_stealth unavailable ({_stealth_err}); stealth evasion disabled.")
                Stealth = None
            if Stealth:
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
