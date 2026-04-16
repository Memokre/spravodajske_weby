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
    from Addons.Czech_journals.widgets.news_scraper import orchestrator
    from Addons.Czech_journals.widgets.news_scraper.orchestrator import get_available_sources
    from Addons.Czech_journals.widgets.news_scraper.event_bus import EventBus, ScraperEvents
except ImportError as e:
    print(f"Error: Could not import scraper modules. Ensure you are in the project root. {e}")
    sys.exit(1)

def cli_logger(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{timestamp}] {message}")

def cli_progress(value):
    # Simple text-based progress bar
    bar_length = 20
    filled_length = int(round(bar_length * value / 100))
    bar = '=' * filled_length + '-' * (bar_length - filled_length)
    sys.stdout.write(f'\rProgress: [{bar}] {value:.1f}%')
    sys.stdout.flush()
    if value >= 100:
        print()

def main():
    parser = argparse.ArgumentParser(description="Standalone News Scraper for Orange3 Czech Journals")
    parser.add_argument("--sources", nargs="+", help="Sources to scrape (e.g. 'iDnes' 'Novinky.cz'). All if omitted.")
    parser.add_argument("--limit", type=int, default=10, help="Max articles per source (default: 10)")
    parser.add_argument("--new-only", action="store_true", help="Only scrape articles not already in database")
    
    args = parser.parse_args()

    available = get_available_sources()
    selected = args.sources if args.sources else available
    
    # Filter valid sources
    valid_selected = [s for s in selected if s in available]
    if not valid_selected:
        print(f"No valid sources selected. Available: {', '.join(available)}")
        return

    print(f"\n" + "="*40)
    print(f"ORANGE3 CZECH JOURNALS - NEWS SCRAPER AUTOMATION")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Sources: {', '.join(valid_selected)}")
    print(f"Limit:   {args.limit} articles/source")
    print("="*40 + "\n")

    # Pub/Sub Setup for CLI
    bus = EventBus()
    bus.subscribe(ScraperEvents.LOG, cli_logger)
    bus.subscribe(ScraperEvents.PROGRESS, cli_progress)

    # Run the orchestrator
    results, statuses = orchestrator.run_scraper(
        source_names=valid_selected,
        stop_check_callback=lambda: False,
        max_articles=args.limit,
        only_new_articles=args.new_only,
        event_bus=bus
    )

    # Calculate summary
    summary = {}
    for r in results:
        src = r.get("source", "Unknown")
        summary[src] = summary.get(src, 0) + 1

    print(f"\n" + "="*40)
    print(f"SCRAPE SUMMARY")
    print(f"="*40)
    for src in valid_selected:
        count = summary.get(src, 0)
        status = statuses.get(src, "Unknown").upper()
        print(f"{src:20} : {count:3} articles (Status: {status})")
    
    print(f"\nAutomation Scrape Finished at {datetime.now().strftime('%H:%M:%S')}")

if __name__ == "__main__":
    main()
