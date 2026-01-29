import asyncio
import random
from typing import Callable, List, Dict, Any
from itertools import cycle 

# Import the BrowserManager
from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import BrowserManager
from Addons.Czech_journals import database
from Addons.Czech_journals.widgets.news_scraper.scrapers import novinky
from Addons.Czech_journals.widgets.news_scraper.scrapers import echo24
from Addons.Czech_journals.widgets.news_scraper.scrapers import tiscali
from Addons.Czech_journals.widgets.news_scraper.scrapers import idnes 
from Addons.Czech_journals.widgets.news_scraper.scrapers import lidovky
from Addons.Czech_journals.widgets.news_scraper.scrapers import kurzy
from Addons.Czech_journals.widgets.news_scraper.scrapers import denik
from Addons.Czech_journals.widgets.news_scraper.scrapers import seznamzpravy
from Addons.Czech_journals.widgets.news_scraper.scrapers import ceskenoviny

# from Addons.Czech_journals.widgets.news_scraper.scrapers import irozhlas

SCRAPERS = {
    "Seznam Zprávy": seznamzpravy,
    "České noviny": ceskenoviny,
    "Novinky.cz": novinky,
    "Tiscali": tiscali,
    "Echo24": echo24,
    "iDNES.cz": idnes,
    "Lidovky.cz": lidovky,
    "Kurzy.cz": kurzy,
    "Deník.cz": denik
    # "iRozhlas.cz": irozhlas
}
def get_available_sources() -> List[str]:
    return list(SCRAPERS.keys())

async def _run_round_robin(
    source_names: List[str],
    log: Callable[[str], None],
    progress: Callable[[float], None],
    stop_check: Callable[[], bool],
    max_articles: int,
    on_data_ready: Callable[[List[Dict]], None],
    only_new_articles: bool
):
    """
    Revised Logic for Stability:
    1. Start a SEPARATE BrowserManager for each source.
    2. Harvest Links (using dedicated browsers) - NOW GATHERS ALL AVAILABLE LINKS.
    3. Queue ALL available new links.
    4. Scrape in Round-Robin, stopping only when max_articles is reached PER SOURCE.
    5. Clean articles: Drop any with empty content or snippets.
    """
    
    # Use a dictionary to hold one isolated manager per source
    managers = {} 
    
    # Tracks the final results collected from each source (DB + scraped)
    results_by_source = {name: [] for name in source_names}
    # The combined list of articles to return
    all_results = []
    
    try:
        # --- PHASE 1: INITIALIZE BROWSERS, HARVEST & QUEUE ALL LINKS ---
        queues = {} 
        total_items_to_process = 0 # Tracks total scraping attempts queued

        log("=== PHASE 1: INITIALIZE BROWSERS, HARVEST & FILTER ===")
        
        for name in source_names:
            if stop_check(): break
            if name not in SCRAPERS: continue
            
            module = SCRAPERS[name]
            config = getattr(module, "SCRAPER_CONFIG", {})

            # 1. Start dedicated BrowserManager for this source
            log(f"[{name}] Starting isolated browser...")
            manager = BrowserManager(headless=True)
            await manager.start()
            managers[name] = manager
            
            # Check limit for this source
            current_source_count = len(results_by_source[name])
            if current_source_count >= max_articles:
                log(f"[{name}] Already met limit ({max_articles}). Skipping preparation.")
                continue 

            remaining_quota = max_articles - current_source_count
            
            log(f"[{name}] Preparing (Quota: {remaining_quota})...")
            
            # 2. Create Context/Page using dedicated manager
            ctx = await manager.create_context_for_source(config)
            page = await ctx.new_page()

            try:
                # --- MODIFICATION: Removed limit argument to gather all available links ---
                log(f"[{name}] Scanning front page...")
                
                raw_links = await module.get_front_page_links(page)
                
                raw_list = list(raw_links)
                log(f"[{name}] Found {len(raw_list)} raw links.")
                
                if not raw_list:
                    continue

                # --- FILTERING & QUEUEING LOGIC (QUEUES ALL AVAILABLE LINKS) ---
                final_queue = []
                
                if only_new_articles:
                    # Case A: Only New (Ignore DB)
                    new_links = database.filter_new_urls(raw_list)
                    final_queue = new_links
                    log(f"[{name}] Queued {len(final_queue)} NEW articles to scrape (Max attempt count).")
                    
                else:
                    # Case B: Mix (Use DB + Scrape)
                    found_data, missing_urls = database.classify_urls(raw_list)
                    
                    # 1. Take from DB first (still cap DB intake to remaining quota)
                    db_take = found_data[:remaining_quota]
                    
                    # 2. Queue ALL available missing links for scraping
                    final_queue = missing_urls
                    
                    log(f"[{name}] Using {len(db_take)} from DB + Queued {len(final_queue)} to scrape.")
                    
                    # Add DB items to results
                    if db_take:
                        results_by_source[name].extend(db_take)
                        all_results.extend(db_take)
                        # Emit early partial result
                        if on_data_ready: on_data_ready(list(all_results))

                if final_queue:
                    queues[name] = final_queue
                    total_items_to_process += len(final_queue)
                    
            except Exception as e:
                log(f"[{name}] Prep Failed: {e}")
            finally:
                # Close the page and context used for harvesting
                await page.close()
                await ctx.close()

        # 1. Calculate the TOTAL expected result count across all sources
        total_progress_target = sum(max_articles for name in source_names)
        
        # 2. Check if scraping is even necessary
        if total_items_to_process > 0:
            log(f"=== PHASE 2: SCRAPING {total_items_to_process} ARTICLES ===")
            
            # Start the progress bar from where the DB collection left off
            current_total_saved = len(all_results)
            progress((current_total_saved / total_progress_target) * 100)
            
            # Prepare for round-robin iteration
            scraping_sources = list(source_names)
            source_cycle = cycle(scraping_sources)
            
            # Loop as long as there is anything left in any queue
            while any(len(queues.get(s, [])) > 0 for s in scraping_sources):
                if stop_check(): break
                
                # Get the next source name in the cycle
                name = next(source_cycle)

                # Check if the current source is done (empty queue or limit met)
                if not queues.get(name):
                    continue
                
                if len(results_by_source[name]) >= max_articles:
                    log(f"[{name}] Limit reached ({max_articles}). Clearing remaining queue.")
                    queues[name] = [] 
                    continue 

                module = SCRAPERS[name]
                config = getattr(module, "SCRAPER_CONFIG", {})
                manager = managers[name]
                
                # Pop one URL (Scrape attempt)
                url = queues[name].pop(0)
                
                # Scrape
                ctx = await manager.create_context_for_source(config) 
                page = await ctx.new_page()
                
                try:
                    data = await module.scrape_article(page, url)

                    # --- NEW ARTICLE CLEANING LOGIC ---
                    # If content or snippet is empty, drop the article and do not count it toward quota
                    if data:
                        snippet_ok = bool(data.get("content_snippet", "").strip())
                        content_ok = bool(data.get("full_content", "").strip())
                        
                        if not snippet_ok or not content_ok:
                            log(f"[{name}] Dropped: Empty content or snippet ({url[:40]}...)")
                            data = None 
                    # ---------------------------------------------

                    if data:
                        # SUCCESS: Only this path moves the progress bar
                        database.save_article(data)
                        
                        results_by_source[name].append(data)
                        all_results.append(data)
                        
                        log(f"[{name}] Saved: {data.get('title', 'Unknown')[:30]}...")
                        
                        # --- PROGRESS CALCULATION ---
                        current_total_saved = len(all_results)
                        progress((current_total_saved / total_progress_target) * 100)
                        
                        # Stream update
                        if on_data_ready:
                            on_data_ready(list(all_results))
                    else:
                        # --- FAILURE/DROPPED: Progress bar remains unchanged ---
                        log(f"[{name}] Failed/Dropped (Attempt did not count): {url[:30]}...") 
                except Exception as e:
                    log(f"[{name}] Error: {e}")
                finally:
                    await page.close()
                    await ctx.close() # Close context after use
                
                await asyncio.sleep(random.uniform(1.0, 3.0)) 
        else:
            # If no scraping was needed (all from DB or no links found), set to 100%
            progress(100.0) 
            log("No scraping needed (limit already met, or no links found).")
            # Ensure we emit at least once if we only had DB data
            if on_data_ready:
                on_data_ready(list(all_results))

    except Exception as e:
        log(f"Orchestrator Critical Error: {e}")
    finally:
        # --- PHASE 3: STOP ALL MANAGERS ---
        for manager in managers.values():
            await manager.stop()
        return all_results

def run_scraper(
    source_names: List[str], 
    log_callback: Callable[[str], None],
    progress_callback: Callable[[float], None],
    stop_check_callback: Callable[[], bool],
    max_articles: int = 10,
    on_data_ready_callback: Callable[[List[Dict]], None] = None,
    only_new_articles: bool = False
) -> List[Dict[str, Any]]:
    return asyncio.run(_run_round_robin(
        source_names,
        log_callback,
        progress_callback,
        stop_check_callback,
        max_articles,
        on_data_ready_callback,
        only_new_articles
    ))