from typing import Callable, List, Dict, Any
from datetime import datetime

# Import scrapers
from Addons.Czech_journals.scrapers import yahoo_finance
from Addons.Czech_journals.scrapers import novinky  # <--- NEW IMPORT
from Addons.Czech_journals import database 

SCRAPERS = {
    "Yahoo Finance": yahoo_finance,
    "Novinky.cz": novinky           # <--- NEW REGISTRATION
}

def get_available_sources() -> List[str]:
    return list(SCRAPERS.keys())

def run_scraper(
    source_name: str, 
    log_callback: Callable[[str], None],
    progress_callback: Callable[[float], None],
    stop_check_callback: Callable[[], bool]
) -> List[Dict[str, Any]]:
    
    if source_name not in SCRAPERS:
        log_callback(f"Error: Unknown source '{source_name}'")
        return []
    
    scraper_module = SCRAPERS[source_name]
    
    try:
        # Dispatch to the correct runner function
        if source_name == "Yahoo Finance":
            return scraper_module.run_yahoo_scraper(log_callback, progress_callback, stop_check_callback)
        elif source_name == "Novinky.cz":
            return scraper_module.run_novinky_scraper(log_callback, progress_callback, stop_check_callback)
        
        return []

    except Exception as e:
        log_callback(f"Orchestrator Error: {e}")
        return []

def fetch_stored_data(start_date: datetime, end_date: datetime) -> List[Dict[str, Any]]:
    """Bridge to fetch data from the database."""
    return database.fetch_articles_filtered(start_date, end_date, sources=None)