import asyncio
import random
from typing import Callable, List, Dict, Any, Optional
from itertools import cycle 

from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import BrowserManager
from Addons.Czech_journals import database
from Addons.Czech_journals.widgets.news_scraper.event_bus import EventBus, ScraperEvents
from Addons.Czech_journals.widgets.news_scraper.scrapers import (
    novinky, echo24, idnes, lidovky, kurzy, denik, seznamzpravy, ceskenoviny, aktualne, tiscali, ct24,
    irozhlas, e15, parlamentnilisty
)

SCRAPERS = {
    "Seznam Zprávy": seznamzpravy,
    "České noviny": ceskenoviny,
    "Novinky.cz": novinky,
    "Echo24": echo24,
    "iDnes": idnes,
    "Lidovky": lidovky,
    "Kurzy": kurzy,
    "Denik.cz": denik,
    "Aktuálně": aktualne,
    "Tiscali": tiscali,
    "ČT24": ct24,
    "iRozhlas.cz": irozhlas,
    "E15.cz": e15,
    "Parlamentní Listy": parlamentnilisty
}

def get_available_sources() -> List[str]:
    """Returns a sorted list of all registered news source names."""
    return sorted(list(SCRAPERS.keys()))

async def _run_round_robin(
    source_names: List[str],
    event_bus: Optional[EventBus],
    stop_check: Callable[[], bool],
    max_articles: int,
    only_new_articles: bool
):
    """
    Internal orchestrator logic using a round-robin approach to scrape articles.
    Publishes events to the EventBus for decoupled monitoring.
    """
    managers = {} 
    results_by_source = {name: [] for name in source_names}
    statuses = {name: "gray" for name in source_names}
    all_results = []
    
    def emit(event_type, *args, **kwargs):
        if event_bus:
            event_bus.publish(event_type, *args, **kwargs)

    def update_status(name, color):
        statuses[name] = color
        emit(ScraperEvents.STATUS_CHANGE, name, color)

    try:
        queues = {} 
        total_items_to_process = 0 

        emit(ScraperEvents.LOG, "=== PHASE 1: INITIALIZE BROWSERS, HARVEST & FILTER ===")
        
        for name in source_names:
            if stop_check(): break
            if name not in SCRAPERS: continue
            
            update_status(name, "blue")
            module = SCRAPERS[name]
            config = getattr(module, "SCRAPER_CONFIG", {})

            emit(ScraperEvents.LOG, f"[{name}] Starting isolated browser...")
            manager = BrowserManager(headless=True)
            await manager.start()
            managers[name] = manager
            
            current_source_count = len(results_by_source[name])
            remaining_quota = max_articles - current_source_count
            
            if remaining_quota <= 0:
                emit(ScraperEvents.LOG, f"[{name}] Limit already met ({max_articles}). Skipping.")
                update_status(name, "green")
                continue 

            emit(ScraperEvents.LOG, f"[{name}] Harvesting links (Remaining Quota: {remaining_quota})...")
            ctx = await manager.create_context_for_source(config)
            page = await ctx.new_page()

            try:
                raw_links = await module.get_front_page_links(page)
                raw_list = list(raw_links)
                emit(ScraperEvents.LOG, f"[{name}] Found {len(raw_list)} links on front page.")
                
                if not raw_list:
                    update_status(name, "red")
                    continue

                if only_new_articles:
                    final_queue = database.filter_new_urls(raw_list)
                    emit(ScraperEvents.LOG, f"[{name}] Filtering against DB: {len(final_queue)} are NEW.")
                else:
                    found_data, missing_urls = database.classify_urls(raw_list)
                    db_take = found_data[:remaining_quota]
                    final_queue = missing_urls
                    
                    emit(ScraperEvents.LOG, f"[{name}] Found {len(db_take)} in DB. Queued {len(final_queue)} for scraping.")
                    
                    if db_take:
                        results_by_source[name].extend(db_take)
                        all_results.extend(db_take)
                        emit(ScraperEvents.DATA_READY, list(all_results))

                if final_queue:
                    queues[name] = final_queue
                    total_items_to_process += len(final_queue)
                else:
                    if len(results_by_source[name]) >= max_articles or only_new_articles:
                        update_status(name, "green")
                    else:
                        update_status(name, "yellow")
                    
            except Exception as e:
                emit(ScraperEvents.LOG, f"[{name}] Harvest Failed: {e}")
                update_status(name, "red")
            finally:
                await page.close()
                await ctx.close()

        # Calculate attainable count for progress tracking
        attainable_count = 0
        for name in source_names:
            in_db = len(results_by_source.get(name, []))
            in_queue = len(queues.get(name, []))
            attainable_count += min(max_articles, in_db + in_queue)
        
        total_progress_target = attainable_count if attainable_count > 0 else 1
        
        if total_items_to_process > 0:
            emit(ScraperEvents.LOG, f"=== PHASE 2: SCRAPING {total_items_to_process} ARTICLES ===")
            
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
                        
                        emit(ScraperEvents.PROGRESS, min(100.0, (len(all_results) / total_progress_target) * 100))
                        emit(ScraperEvents.LOG, f"[{name}] Saved: {data.get('title', 'Unknown')[:30]}...")
                    else:
                        emit(ScraperEvents.LOG, f"[{name}] Dropped/Failed: {url[:40]}...") 
                except Exception as e:
                    emit(ScraperEvents.LOG, f"[{name}] Scrape Error: {e}")
                finally:
                    await page.close()
                    await ctx.close()
                
                await asyncio.sleep(random.uniform(1.0, 3.0)) 
        
        for name in source_names:
            if statuses[name] in ["red", "green", "yellow"]: continue
            count = len(results_by_source[name])
            if count >= max_articles:
                update_status(name, "green")
            elif count > 0:
                update_status(name, "yellow")
            else:
                update_status(name, "red")

        emit(ScraperEvents.PROGRESS, 100.0)
        if total_items_to_process == 0:
            emit(ScraperEvents.LOG, "No scraping needed.")

    except Exception as e:
        emit(ScraperEvents.LOG, f"Orchestrator Critical Error: {e}")
    finally:
        for manager in managers.values():
            await manager.stop()
        return all_results, statuses

def run_scraper(source_names, stop_check_callback, max_articles=10, only_new_articles=False, event_bus: EventBus = None):
    """
    Main entry point for running the scraper.
    Uses the provided event_bus to publish events (Pub/Sub pattern).
    """
    return asyncio.run(_run_round_robin(
        source_names=source_names,
        event_bus=event_bus,
        stop_check=stop_check_callback,
        max_articles=max_articles,
        only_new_articles=only_new_articles
    ))
