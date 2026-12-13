import asyncio
import random
from typing import Callable, List, Dict, Any, Optional
import time

from Addons.Czech_journals.widgets.news_scraper.scrapers.base_scraper import BrowserManager
from Addons.Czech_journals.utils import database
from Addons.Czech_journals.widgets.news_scraper.event_bus import EventBus, ScraperEvents
from Addons.Czech_journals.widgets.news_scraper.scrapers import (
    novinky, echo24, idnes, lidovky, kurzy, denik, seznamzpravy, ceskenoviny, aktualne, tiscali, ct24,
    irozhlas, e15, parlamentnilisty, hn, euro, penize, forum24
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
    "Parlamentní Listy": parlamentnilisty,
    "Hospodářské noviny": hn,
    "Euro.cz": euro,
    "Peníze.cz": penize,
    "Forum24": forum24
}

def get_available_sources() -> List[str]:
    """Returns a sorted list of all registered news source names."""
    return sorted(list(SCRAPERS.keys()))

import re

BOILERPLATE_MARKERS = [
    r'Tyto soubory cookie mohou společnosti třetích stran použít',
    r'Jakékoliv užití obsahu, včetně převzetí článků, je bez souhlasu',
    r'Chcete-li používat naše stránky bez reklamy',
    r'To view this video please enable JavaScript',
]


def clean_boilerplate_text(
    content: str,
    author: str = "",
    extra_markers: Optional[List[str]] = None,
    prefix_patterns: Optional[List[str]] = None,
) -> str:
    if not content:
        return content
    for pat in (prefix_patterns or ()):
        content = re.sub(pat, '', content)
    if author and len(author.strip()) >= 4:
        lines = content.splitlines()
        if lines and lines[0].strip().lower() == author.strip().lower():
            content = "\n".join(lines[1:]).lstrip()
    content = re.sub(r'(?i)beginning of dialog window\..*?end of dialog window\.\s*(this is a modal window\.)?', '', content, flags=re.DOTALL)
    cutoff = len(content)
    for marker in list(BOILERPLATE_MARKERS) + list(extra_markers or ()):
        match = re.search(marker, content)
        if match:
            cutoff = min(cutoff, match.start())
    return content[:cutoff].strip()


def clean_article_boilerplate(
    data: Optional[Dict[str, Any]],
    scraper_module: Any = None,
) -> Optional[Dict[str, Any]]:
    if not data or not data.get("full_content"):
        return data
    extra_markers = getattr(scraper_module, "BOILERPLATE_MARKERS", None)
    prefix_patterns = getattr(scraper_module, "PREFIX_PATTERNS", None)
    data["full_content"] = clean_boilerplate_text(
        data["full_content"],
        author=str(data.get("author", "") or ""),
        extra_markers=extra_markers,
        prefix_patterns=prefix_patterns,
    )
    return data


def is_valid_article(data: Optional[Dict[str, Any]], scraper_module: Any = None) -> tuple[bool, str]:
    if not data:
        return False, "No data returned"

    title = data.get("title", "").strip()
    title_l = title.lower()
    if not title or len(title) <= 20 or "404" in title or "Not Found" in title:
        return False, "Missing or invalid title"

    title_blacklist = getattr(scraper_module, "TITLE_BLACKLIST", ())
    if any(bad in title_l for bad in title_blacklist):
        return False, "Blacklisted title"

    content = data.get("full_content", "").strip()
    if len(content) < 200:
        return False, f"Content too short ({len(content)} chars)"

    return True, "Valid"

async def _run_round_robin(
    source_names: List[str],
    event_bus: Optional[EventBus],
    stop_check: Callable[[], bool],
    max_articles: int,
    only_new_articles: bool,
    max_workers: int = 4,
    limit_mode: int = 1
):
    manager = BrowserManager(headless=True)
    contexts = {}
    browser_lock = asyncio.Lock()
    results_by_source = {name: [] for name in source_names}
    statuses = {name: "gray" for name in source_names}
    all_results = []
    active_tasks = set()

    def emit(event_type, *args, **kwargs):
        if event_bus:
            event_bus.publish(event_type, *args, **kwargs)

    def update_status(name, color):
        statuses[name] = color
        emit(ScraperEvents.STATUS_CHANGE, name, color)

    async def ensure_browser_started():
        if manager.browser is None or not manager.browser.is_connected():
            try:
                await manager.stop()
            except Exception:
                pass
            contexts.clear()
            await manager.start()

    async def get_or_create_context(name, config):
        async with browser_lock:
            await ensure_browser_started()
            if name not in contexts:
                contexts[name] = await manager.create_context_for_source(config)
            return contexts[name]

    async def reset_context(name):
        async with browser_lock:
            ctx = contexts.pop(name, None)
            if ctx is not None:
                try:
                    await ctx.close()
                except Exception:
                    pass

    try:
        queues = {}
        total_items_to_process = 0

        emit(ScraperEvents.LOG, "=== PHASE 1: INITIALIZE BROWSER, HARVEST & FILTER ===")
        await manager.start()

        harvest_sem = asyncio.Semaphore(max(1, min(max_workers, 6)))

        async def harvest_source(name):
            nonlocal total_items_to_process
            if stop_check():
                return
            if name not in SCRAPERS:
                return

            async with harvest_sem:
                if stop_check():
                    return

                update_status(name, "blue")
                module = SCRAPERS[name]
                config = getattr(module, "SCRAPER_CONFIG", {})

                if limit_mode == 0:
                    remaining_quota = max_articles - len(all_results)
                else:
                    remaining_quota = max_articles - len(results_by_source[name])

                if remaining_quota <= 0:
                    emit(ScraperEvents.LOG, f"[{name}] Limit already met ({max_articles}). Skipping.")
                    update_status(name, "green")
                    return

                emit(ScraperEvents.LOG, f"[{name}] Harvesting links (Remaining Quota: {remaining_quota})...")
                page = None
                try:
                    ctx = await get_or_create_context(name, config)
                    page = await ctx.new_page()
                    raw_links = await asyncio.wait_for(module.get_front_page_links(page), timeout=35.0)
                    raw_list = list(raw_links)
                    emit(ScraperEvents.LOG, f"[{name}] Found {len(raw_list)} links on front page.")

                    if not raw_list:
                        update_status(name, "red")
                        return

                    if only_new_articles:
                        final_queue = await asyncio.to_thread(database.filter_new_urls, raw_list)
                        emit(ScraperEvents.LOG, f"[{name}] Filtering against DB: {len(final_queue)} are NEW.")
                    else:
                        found_data, missing_urls = await asyncio.to_thread(database.classify_urls, raw_list)
                        if limit_mode == 1:
                            db_take = found_data[:remaining_quota]
                            final_queue = missing_urls
                            emit(ScraperEvents.LOG, f"[{name}] Found {len(db_take)} in DB. Queued {len(final_queue)} for scraping.")
                            if db_take:
                                results_by_source[name].extend(db_take)
                                all_results.extend(db_take)
                                emit(ScraperEvents.DATA_READY, list(all_results))
                        else:
                            cached_by_url = {d['url']: d for d in found_data if 'url' in d}
                            final_queue = [cached_by_url[u] if u in cached_by_url else u for u in raw_list]
                            emit(ScraperEvents.LOG, f"[{name}] Found {len(found_data)} in DB, {len(missing_urls)} to scrape. Queued {len(final_queue)} items.")

                    if final_queue:
                        queues[name] = final_queue
                        total_items_to_process += len(final_queue)
                    else:
                        if limit_mode == 0:
                            if len(all_results) >= max_articles or only_new_articles:
                                update_status(name, "green")
                            else:
                                update_status(name, "yellow")
                        else:
                            if len(results_by_source[name]) >= max_articles or only_new_articles:
                                update_status(name, "green")
                            else:
                                update_status(name, "yellow")

                except asyncio.TimeoutError:
                    emit(ScraperEvents.LOG, f"[{name}] Harvest Timeout (35s)")
                    update_status(name, "red")
                    await reset_context(name)
                except Exception as e:
                    emit(ScraperEvents.LOG, f"[{name}] Harvest Failed: {e}")
                    update_status(name, "red")
                    await reset_context(name)
                finally:
                    if page:
                        try:
                            await page.close()
                        except Exception:
                            pass

        await asyncio.gather(*(harvest_source(name) for name in source_names))

        attainable_count = 0
        if limit_mode == 0:
            total_items = sum(len(results_by_source.get(name, [])) + len(queues.get(name, [])) for name in source_names)
            attainable_count = min(max_articles, total_items)
        else:
            for name in source_names:
                in_db = len(results_by_source.get(name, []))
                in_queue = len(queues.get(name, []))
                attainable_count += min(max_articles, in_db + in_queue)

        total_progress_target = attainable_count if attainable_count > 0 else 1

        if total_items_to_process > 0:
            emit(ScraperEvents.LOG, f"=== PHASE 2: SCRAPING {total_items_to_process} ARTICLES (Max Workers: {max_workers}) ===")

            cooldowns = {name: 0.0 for name in source_names}
            active_tasks = set()

            async def worker_task(name, url, config, module):
                try:
                    page = None
                    try:
                        ctx = await get_or_create_context(name, config)
                        page = await ctx.new_page()
                        data = await asyncio.wait_for(module.scrape_article(page, url), timeout=25.0)
                        data = clean_article_boilerplate(data, scraper_module=module)
                        is_valid, reason = is_valid_article(data, scraper_module=module)
                        if is_valid:
                            if not data.get("domain") and data.get("url"):
                                data["domain"] = database.get_root_domain(data["url"])
                            normalized_source = database.get_root_domain(data.get("url", "") or url)
                            if normalized_source:
                                data["source"] = normalized_source
                            saved = await asyncio.to_thread(database.save_article, data)
                            if saved:
                                results_by_source[name].append(data)
                                all_results.append(data)
                                emit(ScraperEvents.PROGRESS, min(100.0, (len(all_results) / total_progress_target) * 100))
                                emit(ScraperEvents.LOG, f"[{name}] Saved: {data.get('title', 'Unknown')[:30]}...")
                                emit(ScraperEvents.DATA_READY, list(all_results))
                            else:
                                emit(ScraperEvents.LOG, f"[{name}] Skipped (Not saved to DB): {url[:40]}...")
                                emit(ScraperEvents.ARTICLE_FAILED, name, url)
                        else:
                            emit(ScraperEvents.LOG, f"[{name}] Dropped (Invalid: {reason}): {url[:40]}...")
                            emit(ScraperEvents.ARTICLE_FAILED, name, url)
                    except asyncio.TimeoutError:
                        emit(ScraperEvents.LOG, f"[{name}] Scrape Timeout (25s): {url[:40]}...")
                        emit(ScraperEvents.ARTICLE_FAILED, name, url)
                    except Exception as e:
                        emit(ScraperEvents.LOG, f"[{name}] Scrape Error: {e}")
                        emit(ScraperEvents.ARTICLE_FAILED, name, url)
                        if "closed" in str(e).lower():
                            await reset_context(name)
                    finally:
                        if page:
                            try:
                                await page.close()
                            except Exception:
                                pass
                except Exception as critical_e:
                    emit(ScraperEvents.LOG, f"[{name}] Critical Worker Error: {critical_e}")
                finally:
                    cooldowns[name] = time.time() + random.uniform(1.0, 3.0)

            while any(len(queues.get(s, [])) > 0 for s in source_names) or active_tasks:
                if stop_check():
                    break

                if limit_mode == 0 and len(all_results) >= max_articles:
                    for s in source_names:
                        if queues.get(s):
                            queues[s].clear()
                    break

                for s in source_names:
                    if limit_mode == 1:
                        if queues.get(s) and len(results_by_source[s]) >= max_articles:
                            queues[s].clear()

                if active_tasks:
                    done, _ = await asyncio.wait(active_tasks, return_when=asyncio.FIRST_COMPLETED, timeout=0.1)
                    for task in done:
                        active_tasks.remove(task)

                if limit_mode == 0 and len(all_results) >= max_articles:
                    for s in source_names:
                        if queues.get(s):
                            queues[s].clear()
                    break

                while len(active_tasks) < max_workers:
                    if stop_check():
                        break
                    if limit_mode == 0 and len(all_results) >= max_articles:
                        break
                    now = time.time()

                    ready_domains = []
                    for name in source_names:
                        is_active = any(getattr(t, 'domain_name', None) == name for t in active_tasks)
                        has_items = bool(queues.get(name))
                        can_take = (len(all_results) < max_articles) if limit_mode == 0 else (len(results_by_source[name]) < max_articles)
                        if not is_active and has_items and can_take:
                            if now >= cooldowns[name]:
                                ready_domains.append(name)

                    if not ready_domains:
                        break

                    if limit_mode == 0:
                        ready_domains.sort(key=lambda d: len(results_by_source[d]))
                    elif only_new_articles:
                        ready_domains.sort(key=lambda d: (len(results_by_source[d]), cooldowns[d]))
                    else:
                        ready_domains.sort(key=lambda d: max_articles - len(results_by_source[d]), reverse=True)

                    best_name = ready_domains[0]
                    item = queues[best_name].pop(0)

                    if isinstance(item, dict):
                        results_by_source[best_name].append(item)
                        all_results.append(item)
                        emit(ScraperEvents.PROGRESS, min(100.0, (len(all_results) / total_progress_target) * 100))
                        emit(ScraperEvents.LOG, f"[{best_name}] Retrieved from DB: {item.get('title', 'Unknown')[:30]}...")
                        emit(ScraperEvents.DATA_READY, list(all_results))
                        cooldowns[best_name] = time.time() + 0.1
                    else:
                        module = SCRAPERS[best_name]
                        config = getattr(module, "SCRAPER_CONFIG", {})
                        task = asyncio.create_task(worker_task(best_name, item, config, module))
                        task.domain_name = best_name
                        active_tasks.add(task)

                if not active_tasks:
                    await asyncio.sleep(0.2)

        for name in source_names:
            if statuses[name] in ["red", "green", "yellow"]:
                continue
            count = len(results_by_source[name])
            if limit_mode == 0:
                if len(all_results) >= max_articles and count > 0:
                    update_status(name, "green")
                elif count > 0:
                    update_status(name, "yellow")
                else:
                    if len(all_results) >= max_articles:
                        update_status(name, "yellow")
                    else:
                        update_status(name, "red")
            else:
                if count >= max_articles:
                    update_status(name, "green")
                elif count > 0:
                    update_status(name, "yellow")
                else:
                    update_status(name, "red")

        if limit_mode == 0 and len(all_results) > max_articles:
            all_results = all_results[:max_articles]

        emit(ScraperEvents.PROGRESS, 100.0)
        if total_items_to_process == 0:
            emit(ScraperEvents.LOG, "No scraping needed.")

    except Exception as e:
        emit(ScraperEvents.LOG, f"Orchestrator Critical Error: {e}")
    finally:
        for task in active_tasks:
            if not task.done():
                task.cancel()
        for ctx in list(contexts.values()):
            try:
                await ctx.close()
            except Exception:
                pass
        contexts.clear()
        try:
            await manager.stop()
        except Exception:
            pass
        return all_results, statuses

def run_scraper(source_names, stop_check_callback, max_articles=10, only_new_articles=False, event_bus: EventBus = None, max_workers=4, limit_mode=1):
    return asyncio.run(_run_round_robin(
        source_names=source_names,
        event_bus=event_bus,
        stop_check=stop_check_callback,
        max_articles=max_articles,
        only_new_articles=only_new_articles,
        max_workers=max_workers,
        limit_mode=limit_mode
    ))
