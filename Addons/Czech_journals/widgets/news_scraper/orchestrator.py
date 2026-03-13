import asyncio
import random
from typing import Callable, List, Dict, Any
from itertools import cycle 

from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import BrowserManager
from Addons.Czech_journals import database
from Addons.Czech_journals.widgets.news_scraper.scrapers import (
    novinky, echo24, tiscali, idnes, lidovky, kurzy, denik, seznamzpravy, ceskenoviny
)

SCRAPERS = {
    "Seznam Zprávy": seznamzpravy,
    "České noviny": ceskenoviny,
    "Novinky.cz": novinky,
  #  "Tiscali": tiscali,
    "Echo24": echo24,
    "iDNES.cz": idnes,
    "Lidovky.cz": lidovky,
    "Kurzy.cz": kurzy,
    "Deník.cz": denik
}

def get_available_sources() -> List[str]:
    return sorted(list(SCRAPERS.keys()))

async def _run_round_robin(
    source_names: List[str],
    log: Callable[[str], None],
    progress: Callable[[float], None],
    stop_check: Callable[[], bool],
    max_articles: int,
    on_data_ready: Callable[[List[Dict]], None],
    only_new_articles: bool
):
    managers = {} 
    results_by_source = {name: [] for name in source_names}
    all_results = []
    
    try:
        queues = {} 
        total_items_to_process = 0 

        log("=== PHASE 1: INITIALIZE BROWSERS, HARVEST & FILTER ===")
        
        for name in source_names:
            if stop_check(): break
            if name not in SCRAPERS: continue
            
            module = SCRAPERS[name]
            config = getattr(module, "SCRAPER_CONFIG", {})

            # Restoration of detailed Phase 1 logging
            log(f"[{name}] Starting isolated browser...")
            manager = BrowserManager(headless=True)
            await manager.start()
            managers[name] = manager
            
            current_source_count = len(results_by_source[name])
            remaining_quota = max_articles - current_source_count
            
            if remaining_quota <= 0:
                log(f"[{name}] Limit already met ({max_articles}). Skipping.")
                continue 

            log(f"[{name}] Harvesting links (Remaining Quota: {remaining_quota})...")
            ctx = await manager.create_context_for_source(config)
            page = await ctx.new_page()

            try:
                raw_links = await module.get_front_page_links(page)
                raw_list = list(raw_links)
                log(f"[{name}] Found {len(raw_list)} links on front page.")
                
                if not raw_list:
                    continue

                if only_new_articles:
                    final_queue = database.filter_new_urls(raw_list)
                    log(f"[{name}] Filtering against DB: {len(final_queue)} are NEW.")
                else:
                    found_data, missing_urls = database.classify_urls(raw_list)
                    db_take = found_data[:remaining_quota]
                    final_queue = missing_urls
                    
                    log(f"[{name}] Found {len(db_take)} in DB. Queued {len(final_queue)} for scraping.")
                    
                    if db_take:
                        results_by_source[name].extend(db_take)
                        all_results.extend(db_take)
                        if on_data_ready: on_data_ready(list(all_results))

                if final_queue:
                    queues[name] = final_queue
                    total_items_to_process += len(final_queue)
                    
            except Exception as e:
                log(f"[{name}] Harvest Failed: {e}")
            finally:
                await page.close()
                await ctx.close()

        # Calculate what's actually attainable across all sources
        attainable_count = 0
        for name in source_names:
            in_db = len(results_by_source.get(name, []))
            in_queue = len(queues.get(name, []))
            # We can only get up to max_articles, but no more than what we found
            attainable_count += min(max_articles, in_db + in_queue)
        
        # Use the smaller of the requested total or what's actually possible
        total_progress_target = attainable_count if attainable_count > 0 else total_progress_target
        
        if total_items_to_process > 0:
            log(f"=== PHASE 2: SCRAPING {total_items_to_process} ARTICLES ===")
            
            scraping_sources = list(source_names)
            source_cycle = cycle(scraping_sources)
            
            while any(len(queues.get(s, [])) > 0 for s in scraping_sources):
                if stop_check(): break
                name = next(source_cycle)

                if not queues.get(name) or len(results_by_source[name]) >= max_articles:
                    queues[name] = [] 
                    continue 

                module = SCRAPERS[name]
                config = getattr(module, "SCRAPER_CONFIG", {})
                manager = managers[name]
                url = queues[name].pop(0)
                
                ctx = await manager.create_context_for_source(config) 
                page = await ctx.new_page()
                
                try:
                    data = await module.scrape_article(page, url)

                    if data and bool(data.get("full_content", "").strip()):
                        database.save_article(data)
                        results_by_source[name].append(data)
                        all_results.append(data)
                        
                        # Progress calculation based on the adjusted target
                        progress(min(100.0, (len(all_results) / total_progress_target) * 100))
                        log(f"[{name}] Saved: {data.get('title', 'Unknown')[:30]}...")
                    else:
                        log(f"[{name}] Dropped/Failed: {url[:40]}...") 
                except Exception as e:
                    log(f"[{name}] Scrape Error: {e}")
                finally:
                    await page.close()
                    await ctx.close()
                
                await asyncio.sleep(random.uniform(1.0, 3.0)) 
        
        progress(100.0) 
        if total_items_to_process == 0:
            log("No scraping needed.")

    except Exception as e:
        log(f"Orchestrator Critical Error: {e}")
    finally:
        for manager in managers.values():
            await manager.stop()
        return all_results

def run_scraper(source_names, log_callback, progress_callback, stop_check_callback, max_articles=10, on_data_ready_callback=None, only_new_articles=False):
    return asyncio.run(_run_round_robin(source_names, log_callback, progress_callback, stop_check_callback, max_articles, on_data_ready_callback, only_new_articles))