import asyncio
import json
import os
from typing import Dict, Any, Optional
from urllib.parse import urlparse

class SmartOrchestrator:
    """
    Handles knowledge management and smart recovery for scraping.
    """
    def __init__(self, knowledge_path: str = "Addons/Czech_journals/site_knowledge.json"):
        self.knowledge_path = knowledge_path
        self.knowledge = self._load_knowledge()

    def _load_knowledge(self) -> Dict[str, Any]:
        if os.path.exists(self.knowledge_path):
            try:
                with open(self.knowledge_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def save_knowledge(self):
        os.makedirs(os.path.dirname(self.knowledge_path), exist_ok=True)
        with open(self.knowledge_path, "w", encoding="utf-8") as f:
            json.dump(self.knowledge, f, indent=4, ensure_ascii=False)

    def get_site_data(self, url: str) -> Dict[str, Any]:
        domain = urlparse(url).netloc
        return self.knowledge.get(domain, {
            "consent_selector": None,
            "content_selector": None,
            "status": "new"
        })

    def update_site_data(self, url: str, key: str, value: Any):
        domain = urlparse(url).netloc
        if domain not in self.knowledge:
            self.knowledge[domain] = {"consent_selector": None, "content_selector": None, "status": "learning"}
        self.knowledge[domain][key] = value
        self.save_knowledge()

async def smart_consent_solver(page, url: str) -> Optional[str]:
    """
    TOOL: Iteratively tries to solve a consent wall by pressing buttons one by one.
    """
    print(f"[Smart Solver] Attempting to solve consent for {url}")
    
    # Common text keywords for consent in Czech and English
    keywords = ["Souhlasím", "Přijmout", "Rozumím", "Agree", "Accept", "Allow", "OK"]
    
    # 1. Try specific text-based selectors first (high probability)
    for text in keywords:
        selector = f"button:has-text('{text}'), a:has-text('{text}')"
        try:
            locators = page.locator(selector)
            count = await locators.count()
            for i in range(count):
                btn = locators.nth(i)
                if await btn.is_visible(timeout=1000):
                    print(f"  [Action] Clicking button with text: '{text}'")
                    await btn.click()
                    await asyncio.sleep(1.5) # Wait for UI to react
                    # Check if page is now readable (simple check)
                    # For now, we return the selector that worked
                    return selector
        except Exception:
            continue

    # 2. "Brute force" - Press all visible buttons one by one
    print("  [Action] Keyword search failed. Trying brute force on all visible buttons...")
    try:
        buttons = page.locator("button, a.btn, .button")
        count = await buttons.count()
        for i in range(count):
            btn = buttons.nth(i)
            if await btn.is_visible(timeout=500):
                # We skip very small or hidden buttons
                box = await btn.bounding_box()
                if not box or box['width'] < 10 or box['height'] < 10:
                    continue
                
                print(f"  [Action] Trying button #{i}...")
                await btn.click()
                await asyncio.sleep(1.5)
                # If the page content changed significantly, we might have solved it.
                # In this phase, we just return the 'index' or a generic selector
                return f"button:nth-of-type({i+1})"
    except Exception as e:
        print(f"  [Error] Brute force failed: {e}")

    return None
