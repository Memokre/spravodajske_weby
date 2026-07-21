import os
import sys
import argparse
import asyncio
from datetime import datetime

current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

try:
    from Addons.Czech_journals.widgets.news_scraper import orchestrator as news_orchestrator
    from Addons.Czech_journals.widgets.news_scraper.smart_orchestrator import SmartOrchestrator, run_smart_scraper
    
    from Addons.Czech_journals.widgets.news_scraper.event_bus import EventBus, ScraperEvents
except ImportError as e:
    print(f"Error: Could not import scraper modules. Ensure you are in the project root. {e}")
    sys.exit(1)

def cli_logger(message):
    import re
    clean_msg = re.sub('<[^<]+?>', '', message)
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {clean_msg}")

def cli_progress(value):
    bar_length = 20
    filled_length = int(round(bar_length * value / 100))
    bar = '=' * filled_length + '-' * (bar_length - filled_length)
    sys.stdout.write(f'\rProgress: [{bar}] {value:.1f}%')
    sys.stdout.flush()
    if value >= 100:
        print()

def main():
    parser = argparse.ArgumentParser(description="Standalone News Scraper Automation for Orange3 Czech Journals")
    parser.add_argument("--sources", nargs="+", help="Sources to scrape (e.g. 'iDnes' 'seznamzpravy.cz'). All if omitted.")
    parser.add_argument("--limit", type=int, default=20, help="Max articles per source (default: 20)")
    parser.add_argument("--workers", type=int, default=4, help="Max concurrent workers/browsers (default: 4)")
    parser.add_argument("--db-match", action="store_true", help="Match against database (if set, pulls existing from DB instead of only new)")
    
    args = parser.parse_args()

    # Load hardcoded and smart sources
    available_hardcoded = news_orchestrator.get_available_sources()
    
    smart_orch = SmartOrchestrator()
    available_smart = list(smart_orch.knowledge.keys())
    
    all_available = available_hardcoded + available_smart
    
    selected = args.sources if args.sources else all_available
    
    # Filter
    hardcoded_to_run = [s for s in selected if s in available_hardcoded]
    smart_to_run = [s for s in selected if s in available_smart]
    
    valid_selected = hardcoded_to_run + smart_to_run
    if not valid_selected:
        print(f"No valid sources selected. Available: {', '.join(all_available)}")
        return

    print(f"\n" + "="*40)
    print(f"ORANGE3 CZECH JOURNALS - UNIFIED SCRAPER AUTOMATION")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Sources: {', '.join(valid_selected)}")
    print(f"Limit:   {args.limit} articles/source")
    print(f"Workers: {args.workers} concurrent browsers")
    print(f"DB Match:{args.db_match} (If False, scrapes {args.limit} NEW articles)")
    print("="*40 + "\n")

    summary = {}
    all_statuses = {}

    # 1. Run Hardcoded
    if hardcoded_to_run:
        print("\n--- Running Hardcoded Scrapers ---")
        news_bus = EventBus()
        news_bus.subscribe(ScraperEvents.LOG, cli_logger)
        news_bus.subscribe(ScraperEvents.PROGRESS, cli_progress)

        res, stats = news_orchestrator.run_scraper(
            source_names=hardcoded_to_run,
            stop_check_callback=lambda: False,
            max_articles=args.limit,
            only_new_articles=not args.db_match,
            event_bus=news_bus,
            max_workers=args.workers
        )
        if stats: all_statuses.update(stats)
        if res:
            for r in res:
                src = r.get("source", "Unknown")
                summary[src] = summary.get(src, 0) + 1

    # 2. Run Smart
    if smart_to_run:
        print("\n--- Running Smart Scrapers ---")
        smart_bus = EventBus()
        smart_bus.subscribe(ScraperEvents.LOG, cli_logger)
        smart_bus.subscribe(ScraperEvents.PROGRESS, cli_progress)

        res, stats = run_smart_scraper(
            domains=smart_to_run,
            stop_check_callback=lambda: False,
            max_articles=args.limit,
            match_urls_from_db=args.db_match,
            event_bus=smart_bus,
            max_workers=args.workers
        )
        if stats: all_statuses.update(stats)
        if res:
            for r in res:
                src = r.get("source", r.get("domain", "Unknown"))
                summary[src] = summary.get(src, 0) + 1

    print(f"\n" + "="*40)
    print(f"SCRAPE SUMMARY")
    print(f"="*40)
    for src in valid_selected:
        count = summary.get(src, 0)
        status = all_statuses.get(src, "Unknown").upper()
        print(f"{src:25} : {count:3} articles (Status: {status})")
    
    print(f"\nAutomation Finished at {datetime.now().strftime('%H:%M:%S')}")

if __name__ == "__main__":
    main()
