import sys
import time
import random
import requests
import pandas as pd
from AnyQt.QtWidgets import QApplication

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Output
from Orange.data import Table
from Orange.data.pandas_compat import table_from_frame

from Addons.Czech_journals.funcs import scrape_article_links, scrape_article_page, BASE_URL, HEADERS

class OWYahooScraper(OWWidget):
    name = "Yahoo Finance Scraper"
    description = "Scrapes financial news from Yahoo Finance"
    icon = "icons/scraper.svg" 
    priority = 10
    
    class Outputs:
        data = Output("Data", Table)

    def __init__(self):
        super().__init__()
        
        # UI Setup
        self.status_label = gui.widgetLabel(self.controlArea, "Status: Ready")
        
        # Progress Bar (initially hidden)
        self.progressBarInit()

        gui.button(self.controlArea, self, "Scrape News", callback=self.start_scraping)

    def start_scraping(self):
        """
        Main execution logic with added debug prints.
        """
        print("--- [DEBUG] STARTING SCRAPER ---")
        self.status_label.setText("Status: Fetching links...")
        
        # 1. Get Links
        print(f"[DEBUG] Fetching links from {BASE_URL}...")
        article_urls = scrape_article_links(BASE_URL, HEADERS)
        
        if not article_urls:
            print("[DEBUG] No links found. Aborting.")
            self.status_label.setText("Status: No links found.")
            return

        total_links = len(article_urls)
        print(f"[DEBUG] Found {total_links} links to process.")
        self.status_label.setText(f"Status: Found {total_links} links. Scraping...")
        
        results = []
        
        # 2. Scrape Pages
        with requests.Session() as session:
            for i, url in enumerate(article_urls):
                print(f"[DEBUG] ({i+1}/{total_links}) Scraping: {url}")
                
                try:
                    data = scrape_article_page(session, url)
                    if data:
                        print(f"[DEBUG]   -> Success: '{data.get('title', 'No Title')}'")
                        results.append(data)
                    else:
                        print(f"[DEBUG]   -> Failed or skipped (empty content).")
                except Exception as e:
                    print(f"[DEBUG]   -> CRITICAL ERROR on url {url}: {e}")

                # Update progress bar
                self.progressBarSet(100 * (i + 1) / total_links)
                
                # FIX: Use QApplication to keep UI responsive without crashing
                QApplication.processEvents() 
                
                # Polite delay
                delay = random.uniform(0.5, 1.0)
                # print(f"[DEBUG]   -> Sleeping for {delay:.2f}s")
                time.sleep(delay)

        self.progressBarFinished()
        
        # 3. Convert to Orange Table
        if results:
            print(f"[DEBUG] converting {len(results)} items to Orange Table...")
            df = pd.DataFrame(results)
            # Convert to Orange Table
            orange_table = table_from_frame(df)
            
            print("[DEBUG] Sending data to Output.")
            self.Outputs.data.send(orange_table)
            self.status_label.setText(f"Status: Finished. Output {len(results)} rows.")
        else:
            print("[DEBUG] No valid data collected.")
            self.status_label.setText("Status: Finished (No data fetched).")
            self.Outputs.data.send(None)
        
        print("--- [DEBUG] DONE ---")

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWYahooScraper).run()