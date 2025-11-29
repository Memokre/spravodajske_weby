import atexit
import threading
from playwright.sync_api import sync_playwright

class BrowserManager:
    _playwright = None
    _browser = None
    _owner_thread = None  # Track which thread owns the browser
    
    @classmethod
    def get_browser(cls):
        """
        Returns the global browser instance. 
        If called from a different thread than the one that created it, it restarts.
        """
        current_thread = threading.current_thread()

        # If we are on a new thread, the old playwright instance is invalid. Reset it.
        if cls._playwright and cls._owner_thread != current_thread:
            print(f"[BrowserManager] Thread changed ({cls._owner_thread} -> {current_thread}). Resetting browser.")
            cls.close()

        if cls._browser is None:
            print(f"[BrowserManager] Launching browser on thread: {current_thread.name}...")
            cls._owner_thread = current_thread
            cls._playwright = sync_playwright().start()
            cls._browser = cls._playwright.chromium.launch(
                headless=True,
                args=['--disable-dev-shm-usage', '--no-sandbox']
            )
            atexit.register(cls.close)
            
        return cls._browser

    @classmethod
    def get_new_context(cls):
        print("[BrowserManager] Requesting new context...")
        browser = cls.get_browser()
        return browser.new_context(
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        )

    @classmethod
    def close(cls):
        print("[BrowserManager] Cleaning up...")
        if cls._browser:
            try:
                cls._browser.close()
            except Exception as e:
                print(f"[BrowserManager] Warning closing browser: {e}")
            cls._browser = None
        
        if cls._playwright:
            try:
                cls._playwright.stop()
            except Exception as e:
                print(f"[BrowserManager] Warning stopping playwright: {e}")
            cls._playwright = None
        
        cls._owner_thread = None