import sys
import os
import datetime
import threading
import asyncio
import warnings
import traceback
import json
import pandas as pd
from AnyQt.QtCore import pyqtSignal, Qt, QObject, QThread
from AnyQt.QtWidgets import QMessageBox
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

TRY_CORPUS = False
try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    pass

from Addons.Czech_journals.widgets.smart_scraper.scraper_tab import ScraperTab
from Addons.Czech_journals.widgets.smart_scraper.learning_tab import LearningTab
from Addons.Czech_journals.widgets.smart_scraper.log_tab import LogTab
from Addons.Czech_journals.widgets.smart_scraper.edit_tab import EditTab
from Addons.Czech_journals.widgets.smart_scraper.db_tab import DatabaseTab
from Addons.Czech_journals.widgets.smart_scraper.event_bus import EventBus, ScraperEvents
from Addons.Czech_journals.widgets.smart_scraper.orchestrator import (
    SmartOrchestrator, discover_article_links, group_links_by_style, 
    discover_metadata_candidates, apply_robust_consent, is_article_loaded, 
    solve_consent_with_verification, find_selector_by_text, smart_get_text,
    finalize_metadata, is_link_valid, check_connectivity, find_selector_in_html,
    _run_smart_round_robin
)
from Addons.Czech_journals import funcs

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

warnings.filterwarnings("ignore", category=ResourceWarning)

class BaseWorker(QObject):
    sig_log = pyqtSignal(str)
    sig_finished = pyqtSignal(object)
    
    def __init__(self):
        super().__init__()
        self.orch = SmartOrchestrator()
        self._loop = None
        self._is_stopped = False
        
    def stop(self):
        self._is_stopped = True
        
    def run_async(self, coro):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            return self._loop.run_until_complete(coro)
        finally:
            pending = asyncio.all_tasks(loop=self._loop)
            for t in pending: t.cancel()
            if pending:
                self._loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
            self._loop.close()
            self._loop = None

class DiscoveryWorker(BaseWorker):
    def __init__(self, url):
        super().__init__()
        self.url = url
    def run(self):
        self.run_async(self._discover())
    async def _discover(self):
        from playwright.async_api import async_playwright
        from playwright_stealth import Stealth
        p = None
        browser = None
        try:
            self.sig_log.emit(f"Loading main page: {self.url}")
            p = await async_playwright().start()
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            stealth = Stealth()
            await stealth.apply_stealth_async(context)
            page = await context.new_page()
            links = await discover_article_links(page, self.url, self.orch)
            self.sig_log.emit(f"Main page loaded. Found {len(links)} unfiltered URLs.")
            grouped = group_links_by_style(links)
            self.sig_finished.emit(grouped)
        except Exception as e:
            self.sig_log.emit(f"Discovery Error: {e}")
            self.sig_finished.emit({})
        finally:
            if browser: await browser.close()
            if p: await p.stop()

class TrainingWorker(BaseWorker):
    def __init__(self, url):
        super().__init__()
        self.url = url
    def run(self):
        self.run_async(self._train())
    async def _train(self):
        from playwright.async_api import async_playwright
        from playwright_stealth import Stealth
        p = None
        browser = None
        try:
            self.sig_log.emit(f"Loading article for training: {self.url}")
            p = await async_playwright().start()
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            stealth = Stealth()
            await stealth.apply_stealth_async(context)
            page = await context.new_page()
            await page.goto(self.url, wait_until="domcontentloaded")
            if self._is_stopped: return
            
            site_data = self.orch.get_site_data(self.url)
            fp = site_data.get("consent_fingerprint")
            if fp:
                await apply_robust_consent(page, fp)
                await asyncio.sleep(2)
            
            if not (await is_article_loaded(page)):
                new_fp = await solve_consent_with_verification(page, self.url)
                if new_fp:
                    self.orch.update_site_data(self.url, {"consent_fingerprint": new_fp})
            
            if self._is_stopped: return
            candidates = await discover_metadata_candidates(page)
            html = await page.content()
            self.sig_log.emit(f"Article loaded. Metadata candidates identified.")
            self.sig_finished.emit({"candidates": candidates, "html": html})
        except Exception as e:
            self.sig_log.emit(f"Training Error: {e}")
            self.sig_finished.emit({})
        finally:
            if browser: await browser.close()
            if p: await p.stop()

class ScrapeWorker(BaseWorker):
    sig_progress = pyqtSignal(float)
    sig_status = pyqtSignal(str, str)
    sig_partial_data = pyqtSignal(object)

    def __init__(self, domains, limit, match_urls_from_db=True, rules_override=None):
        super().__init__()
        self.domains = domains
        self.limit = limit
        self.match_urls_from_db = match_urls_from_db
        self.rules_override = rules_override
        self.event_bus = EventBus()
        
        self.event_bus.subscribe(ScraperEvents.LOG, self.sig_log.emit)
        self.event_bus.subscribe(ScraperEvents.PROGRESS, self.sig_progress.emit)
        self.event_bus.subscribe(ScraperEvents.STATUS_CHANGE, self.sig_status.emit)
        self.event_bus.subscribe(ScraperEvents.DATA_READY, self.sig_partial_data.emit)
        self.event_bus.subscribe(ScraperEvents.FINISHED, self.sig_finished.emit)

    def run(self):
        if self.rules_override:
            self.run_async(self._test_scrape())
        else:
            self.run_async(_run_smart_round_robin(
                self.domains, self.orch, self.event_bus, 
                lambda: self._is_stopped, self.limit, self.match_urls_from_db
            ))

    async def _test_scrape(self):
        from playwright.async_api import async_playwright
        from playwright_stealth import Stealth
        results = []
        p = None
        browser = None
        try:
            p = await async_playwright().start()
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context()
            await Stealth().apply_stealth_async(context)
            page = await context.new_page()
            
            links = self.domains
            for i, link in enumerate(links):
                if self._is_stopped: break
                try:
                    self.sig_log.emit(f"Testing: {link}")
                    await page.goto(link, wait_until="domcontentloaded", timeout=30000)
                    
                    title = await smart_get_text(page, self.rules_override.get("title_selector"), event_bus=self.event_bus)
                    author = await smart_get_text(page, self.rules_override.get("author_selector"), event_bus=self.event_bus)
                    date_str = await smart_get_text(page, self.rules_override.get("date_selector"), event_bus=self.event_bus)
                    body = trafilatura.extract(await page.content())
                    
                    raw_data = {
                        "title": title, "author": author, "date": date_str,
                        "full_content": body, "url": link
                    }
                    
                    fail_reason = None
                    if not body: fail_reason = "Body extraction failed (Trafilatura returned empty)"
                    elif len(body) < 200: fail_reason = f"Body too short ({len(body)} chars)"
                    elif not title or title == "N/A": fail_reason = f"Title missing (N/A) using selector: {self.rules_override.get('title_selector')}"
                    elif len(title) <= 20: fail_reason = f"Title too short ({len(title)} chars): {title[:30]}..."
                    
                    if not fail_reason:
                        results.append(finalize_metadata(raw_data, self.rules_override))
                        self.sig_log.emit(f"SUCCESS: {title[:40]}...")
                    else:
                        self.sig_log.emit(f"DISCARD: {fail_reason} | {link}")
                        results.append(raw_data)
                        
                except Exception as ex: 
                    self.sig_log.emit(f"Test Error on {link}: {ex}")
                self.sig_progress.emit((i+1)/len(links)*100)
            
            if not self._is_stopped:
                self.sig_finished.emit(results)
        except Exception as e:
            self.sig_log.emit(f"Test Critical Error: {e}")
            self.sig_finished.emit(results)
        finally:
            if browser: await browser.close()
            if p: await p.stop()

class OWSmartScraper(OWWidget):
    name = "Smart News Scraper"
    description = "Self-learning scraper framework. Outputs Table and Corpus."
    icon = "icons/news_scraper.svg"
    priority = 11
    category = "Czech Journals"
    keywords = ["scraper", "news", "smart", "czech"]

    want_main_area = False
    resizing_enabled = True
    help = "widgets/smart_scraper"

    # --- PERSISTENT SETTINGS ---
    selected_source_index = Setting(0)
    show_debug = Setting(True)
    match_urls_from_db = Setting(True)
    
    # --- THREAD SIGNALS ---
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object)
    sig_partial_data = pyqtSignal(object)
    sig_status = pyqtSignal(str, str)

    class Outputs:
        data = Output("Data", Table)
        corpus = Output("Corpus", Corpus) if TRY_CORPUS else None

    def __init__(self):
        super().__init__()
        self.should_stop = False
        self.orch = SmartOrchestrator()

        self.sig_log.connect(self.log)
        self.sig_progress.connect(self.progressBarSet)
        self.sig_finished.connect(self.on_scraping_finished)
        self.sig_partial_data.connect(self.process_output)
        self.sig_status.connect(self.on_status_updated)
        
        self.tabs_widget = gui.tabWidget(self.controlArea)
        
        # Tab 1: Scraper
        t1 = gui.createTabPage(self.tabs_widget, "Scraper")
        self.scraper_tab = ScraperTab(t1, self)
        t1.layout().addWidget(self.scraper_tab)
        
        # Tab 2: Database
        t2 = gui.createTabPage(self.tabs_widget, "Database")
        self.db_tab = DatabaseTab(t2, self)
        t2.layout().addWidget(self.db_tab)
        
        # Tab 3: Learning
        t3 = gui.createTabPage(self.tabs_widget, "Learning")
        self.learning_tab = LearningTab(t3, self)
        t3.layout().addWidget(self.learning_tab)
        
        # Tab 4: Edit
        t4 = gui.createTabPage(self.tabs_widget, "Edit")
        self.edit_tab = EditTab(t4, self)
        t4.layout().addWidget(self.edit_tab)
        
        # Tab 5: Logs
        t5 = gui.createTabPage(self.tabs_widget, "Logs")
        self.log_tab = LogTab(self)
        t5.layout().addWidget(self.log_tab)
        
        self._worker_thread = None
        self._worker = None
        self._is_test_mode = False

    def log(self, message):
        self.log_tab.log(message)

    def on_status_updated(self, source_name, color):
        self.scraper_tab.update_status(source_name, color)
        
    def refresh_all_tabs(self):
        self.scraper_tab.refresh_sources()
        self.edit_tab.refresh()
        self.db_tab.refresh_ui()

    def _cleanup_thread(self):
        if self._worker:
            self._worker.stop()
            try:
                self._worker.sig_finished.disconnect()
            except: pass
        if self._worker_thread and self._worker_thread.isRunning():
            self._worker_thread.quit()
            self._worker_thread.wait(2000)
            if self._worker_thread.isRunning():
                self._worker_thread.terminate()

    def start_discovery(self, url):
        if not check_connectivity():
            QMessageBox.critical(self, "Network Error", "No internet.")
            return
        self._cleanup_thread()
        self._worker_thread = QThread()
        self._worker = DiscoveryWorker(url)
        self._worker.moveToThread(self._worker_thread)
        self._worker_thread.started.connect(self._worker.run)
        self._worker.sig_log.connect(self.log)
        self._worker_thread.started.connect(lambda: self.log("Discovery worker started..."))
        self.sig_finished.connect(self.on_discovery_finished)
        self._worker_thread.start()

    def on_discovery_finished(self, grouped):
        self._cleanup_thread()
        self.learning_tab.on_discovery_complete(grouped)

    def start_training_worker(self, url):
        if not check_connectivity():
            QMessageBox.critical(self, "Network Error", "No internet.")
            return
        self._cleanup_thread()
        self._worker_thread = QThread()
        self._worker = TrainingWorker(url)
        self._worker.moveToThread(self._worker_thread)
        self._worker_thread.started.connect(self._worker.run)
        self._worker.sig_log.connect(self.log)
        self._worker_thread.started.connect(lambda: self.log("Training worker started..."))
        self._worker.sig_finished.connect(self.on_training_finished)
        self._worker_thread.start()

    def on_training_finished(self, data):
        self._worker_thread.quit()
        self.learning_tab.on_training_data_ready(data.get("candidates", {}), data.get("html", ""))

    def start_visible_browser(self, url):
        def _open():
            from playwright.sync_api import sync_playwright
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=False)
                    page = browser.new_page()
                    page.goto(url)
                    while len(browser.contexts) > 0:
                        threading.Event().wait(1)
            except: pass
        threading.Thread(target=_open, daemon=True).start()

    def start_scraping(self, sources, limit, rules_override=None):
        if not check_connectivity():
            QMessageBox.critical(self, "Network Error", "No internet.")
            return
        self._cleanup_thread()
        self._is_test_mode = bool(rules_override)
        self._worker_thread = QThread()
        self._worker = ScrapeWorker(sources, limit, self.match_urls_from_db, rules_override)
        self._worker.moveToThread(self._worker_thread)
        self._worker_thread.started.connect(self._worker.run)
        
        # Connect worker signals to widget methods
        self._worker.sig_log.connect(self.log)
        self._worker.sig_status.connect(self.on_status_updated)
        self._worker.sig_finished.connect(self.on_scraping_finished)
        self._worker.sig_partial_data.connect(self.process_output)
        
        self._worker_thread.start()

    def on_scraping_finished(self, result):
        self._worker_thread.quit()
        if self._is_test_mode:
            self.learning_tab.on_test_finished(result)
        else:
            self.scraper_tab.on_finished(result)
            self.log("Scraping finished.")
            self.db_tab.refresh_ui()

    def process_output(self, rows_or_df):
        if rows_or_df is None: return
        data_list = rows_or_df.to_dict('records') if hasattr(rows_or_df, "to_dict") else rows_or_df
        
        for row in data_list:
            if 'date' in row and 'date_published' not in row:
                row['date_published'] = row['date']
            if 'full_content' in row and 'body' not in row:
                row['body'] = row['full_content']
            
            for key in list(row.keys()):
                value = row[key]
                if isinstance(value, (datetime.datetime, datetime.date)):
                    if isinstance(value, datetime.datetime):
                        row[key] = value.timestamp()
                    else:
                        row[key] = datetime.datetime.combine(value, datetime.time.min).timestamp()

        try:
            corpus = funcs.transform_to_corpus(data_list)
            if corpus:
                if TRY_CORPUS and isinstance(corpus, Corpus):
                    self.Outputs.corpus.send(corpus)
                self.Outputs.data.send(corpus)
        except Exception as e:
            self.log(f"Orange Output Error: {e}")
            traceback.print_exc()

    def onDeleteWidget(self):
        self._cleanup_thread()
        super().onDeleteWidget()

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWSmartScraper).run()
