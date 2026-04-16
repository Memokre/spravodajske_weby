import os
import sys
import argparse
import asyncio
from datetime import datetime

# Ensure the script can find the Addons package by adding the parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
if parent_dir not in sys.path:
    sys.path.append(parent_dir)

try:
    from Addons.Czech_journals.widgets.smart_scraper import orchestrator
    from Addons.Czech_journals.widgets.smart_scraper.orchestrator import run_smart_scraper
    from Addons.Czech_journals.widgets.smart_scraper.event_bus import EventBus, ScraperEvents
except ImportError as e:
    print(f"Error: Could not import smart scraper modules. {e}")
    sys.exit(1)

def cli_logger(message):
    # Strip HTML tags for console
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
    parser = argparse.ArgumentParser(description="Standalone Smart Scraper for Orange3 Czech Journals")
    parser.add_argument("--domains", nargs="+", help="Domains to scrape (e.g. 'seznamzpravy.cz'). All learned if omitted.")
    parser.add_argument("--limit", type=int, default=10, help="Max articles per source (default: 10)")
    parser.add_argument("--no-db-match", action="store_true", help="Do NOT match against database (scrape everything fresh)")
    
    args = parser.parse_args()

    # Load learned domains from orchestrator knowledge
    from Addons.Czech_journals.widgets.smart_scraper.orchestrator import SmartOrchestrator
    orch = SmartOrchestrator()
    available_domains = list(orch.knowledge.keys())
    
    selected = args.domains if args.domains else available_domains
    valid_selected = [d for d in selected if d in available_domains]
    
    if not valid_selected:
        print(f"No valid smart profiles found. Available learned domains: {', '.join(available_domains)}")
        return

    print(f"\n" + "="*40)
    print(f"ORANGE3 CZECH JOURNALS - SMART SCRAPER AUTOMATION")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Domains: {', '.join(valid_selected)}")
    print(f"Limit:   {args.limit} articles/source")
    print("="*40 + "\n")

    bus = EventBus()
    bus.subscribe(ScraperEvents.LOG, cli_logger)
    bus.subscribe(ScraperEvents.PROGRESS, cli_progress)

    # run_smart_scraper expects (domains, stop_check, limit, match_db, event_bus)
    results, statuses = run_smart_scraper(
        domains=valid_selected,
        stop_check_callback=lambda: False,
        max_articles=args.limit,
        match_urls_from_db=not args.no_db_match,
        event_bus=bus
    )

    # Summary
    summary = {}
    for r in results:
        src = r.get("source", "Unknown")
        summary[src] = summary.get(src, 0) + 1

    print(f"\n" + "="*40)
    print(f"SMART SCRAPE SUMMARY")
    print(f"="*40)
    for dom in valid_selected:
        count = summary.get(dom, 0)
        status = statuses.get(dom, "Unknown").upper()
        print(f"{dom:25} : {count:3} articles (Status: {status})")
    
    print(f"\nSmart Automation Finished at {datetime.now().strftime('%H:%M:%S')}")

if __name__ == "__main__":
    main()
