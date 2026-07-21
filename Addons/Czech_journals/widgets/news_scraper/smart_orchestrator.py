import asyncio
import json
import os
import chardet
import re
import random
import time
from datetime import datetime
from typing import Dict, Any, Optional, List, Callable
from urllib.parse import urlparse
from playwright.async_api import async_playwright, Page, Browser
try:
    from playwright_stealth import Stealth
except ImportError:
    Stealth = None
import trafilatura
from bs4 import BeautifulSoup
import dateparser
from itertools import cycle

from Addons.Czech_journals import database
from Addons.Czech_journals.widgets.news_scraper.event_bus import EventBus, ScraperEvents

# Path for the site knowledge in the actual addon
KNOWLEDGE_PATH = os.path.join(os.path.dirname(__file__), "site_knowledge.json")

DEFAULT_KNOWLEDGE = {}

class SmartOrchestrator:
    def __init__(self, knowledge_path: str = KNOWLEDGE_PATH):
        self.knowledge_path = knowledge_path
        self.knowledge = self._load_knowledge()

    def _load_knowledge(self) -> Dict[str, Any]:
        data = DEFAULT_KNOWLEDGE.copy()
        if os.path.exists(self.knowledge_path):
            try:
                with open(self.knowledge_path, "r", encoding="utf-8") as f:
                    data.update(json.load(f))
            except Exception:
                pass
        return data

    def save_knowledge(self):
        user_only = {k: v for k, v in self.knowledge.items() if k not in DEFAULT_KNOWLEDGE or DEFAULT_KNOWLEDGE[k] != v}
        with open(self.knowledge_path, "w", encoding="utf-8") as f:
            json.dump(user_only, f, indent=4, ensure_ascii=False)

    def get_site_data(self, url: str) -> Dict[str, Any]:
        domain = urlparse(url).netloc
        data = self.knowledge.get(domain, {})
        defaults = {
            "strategy": "auto", 
            "consent_fingerprint": None, 
            "last_success": None,
            "allowed_path_prefixes": [],
            "blocked_path_prefixes": [],
            "overrides": {}
        }
        for k, v in defaults.items():
            data.setdefault(k, v)
        return data

    def update_site_data(self, url: str, data_update: Dict[str, Any], override_path: str = None):
        domain = urlparse(url).netloc
        if domain not in self.knowledge:
            self.knowledge[domain] = self.get_site_data(url)
            
        if override_path:
            if "overrides" not in self.knowledge[domain]:
                self.knowledge[domain]["overrides"] = {}
            self.knowledge[domain]["overrides"][override_path] = data_update
        else:
            self.knowledge[domain].update(data_update)
            
        self.knowledge[domain]["last_success"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.save_knowledge()

async def _run_smart_round_robin(
    domains: List[str],
    orch: SmartOrchestrator,
    event_bus: Optional[EventBus],
    stop_check: Callable[[], bool],
    max_articles: int,
    match_urls_from_db: bool = True,
    max_workers: int = 4
):
    results_by_source = {d: [] for d in domains}
    statuses = {d: "gray" for d in domains}
    all_results = []
    
    def emit(event_type, *args, **kwargs):
        if event_bus: event_bus.publish(event_type, *args, **kwargs)

    def update_status(d, color):
        statuses[d] = color
        emit(ScraperEvents.STATUS_CHANGE, d, color)

    p = None
    browser = None
    try:
        p = await async_playwright().start()
        browser = await p.chromium.launch(headless=True)
        stealth = Stealth() if Stealth else None
        
        primary_queues = {}
        secondary_queues = {}
        total_items_to_process = 0
        
        emit(ScraperEvents.LOG, "=== PHASE 1: DISCOVERY & FILTERING ===")
        
        for domain in domains:
            if stop_check(): break
            update_status(domain, "blue")
            
            site_data = orch.get_site_data(f"https://{domain}")
            emit(ScraperEvents.LOG, f"[{domain}] Discovering links...")
            
            context = await browser.new_context()
            if stealth:
                await stealth.apply_stealth_async(context)
            page = await context.new_page()
            
            try:
                # pass bus for discovery logging
                bus = EventBus()
                bus.subscribe(ScraperEvents.LOG, lambda msg: emit(ScraperEvents.LOG, f"[{domain}] {msg}"))
                
                raw_links = await discover_article_links(page, f"https://{domain}", orch, event_bus=bus)
                if not raw_links:
                    update_status(domain, "red")
                    continue
                
                hp_netloc = urlparse(f"https://{domain}").netloc
                
                pri_links = []
                sec_links = []
                for link in raw_links:
                    prio = get_link_priority(link, site_data, hp_netloc)
                    if prio == 'primary': pri_links.append(link)
                    elif prio == 'secondary': sec_links.append(link)
                
                pri_links.sort(key=lambda x: urlparse(x).path.count('/'))
                total_targets = len(pri_links) + len(sec_links)
                emit(ScraperEvents.LOG, f"[{domain}] Found {total_targets} target links.")

                remaining_quota = max_articles - len(results_by_source[domain])

                if not match_urls_from_db:
                    primary_queues[domain] = database.filter_new_urls(pri_links)
                    secondary_queues[domain] = database.filter_new_urls(sec_links)
                    emit(ScraperEvents.LOG, f"[{domain}] DB Filter (Only New): {len(primary_queues[domain])} primary, {len(secondary_queues[domain])} secondary are NEW.")
                else:
                    found_p, missing_p = database.classify_urls(pri_links)
                    db_take_p = found_p[:remaining_quota]
                    
                    if db_take_p:
                        results_by_source[domain].extend(db_take_p)
                        all_results.extend(db_take_p)
                        emit(ScraperEvents.DATA_READY, db_take_p)
                        
                    primary_queues[domain] = missing_p
                    remaining_quota -= len(db_take_p)
                    
                    found_s, missing_s = database.classify_urls(sec_links)
                    db_take_s = found_s[:remaining_quota]
                    
                    if db_take_s:
                        results_by_source[domain].extend(db_take_s)
                        all_results.extend(db_take_s)
                        emit(ScraperEvents.DATA_READY, db_take_s)
                        
                    secondary_queues[domain] = missing_s
                    emit(ScraperEvents.LOG, f"[{domain}] DB Match: Took {len(db_take_p) + len(db_take_s)} from DB. Queued {len(missing_p)} primary, {len(missing_s)} secondary.")

                total_items_to_process += len(primary_queues[domain]) + len(secondary_queues[domain])
                
                if len(results_by_source[domain]) >= max_articles:
                    update_status(domain, "green")
                elif not primary_queues[domain] and not secondary_queues[domain]:
                    update_status(domain, "yellow")
                    
            except Exception as e:
                emit(ScraperEvents.LOG, f"[{domain}] Discovery Failed: {e}")
                update_status(domain, "red")
            finally:
                await page.close()
                await context.close()

        if total_items_to_process > 0:
            emit(ScraperEvents.LOG, f"=== PHASE 2: SCRAPING {total_items_to_process} LINKS (Max Workers: {max_workers}) ===")
            
            cooldowns = {d: 0.0 for d in domains}

            async def process_queue(queues_dict, label):
                active_tasks = set()
                
                async def worker_task(domain, url, site_data):
                    try:
                        context = await browser.new_context()
                        if stealth:
                            await stealth.apply_stealth_async(context)
                        page = await context.new_page()
                        
                        try:
                            effective_rules = site_data.copy()
                            path = urlparse(url).path
                            overrides = site_data.get("overrides", {})
                            sorted_paths = sorted(overrides.keys(), key=len, reverse=True)
                            for op in sorted_paths:
                                if path.startswith(op):
                                    effective_rules.update(overrides[op])
                                    emit(ScraperEvents.LOG, f"[{domain}] Using path-specific overrides for {op}")
                                    break
                            
                            emit(ScraperEvents.LOG, f"[{domain}] Loading article page...")
                            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                            
                            fp = site_data.get("consent_fingerprint")
                            if fp:
                                emit(ScraperEvents.LOG, f"[{domain}] Applying learned consent...")
                                await apply_robust_consent(page, fp)
                                await asyncio.sleep(1)
                                
                            if not (await is_article_loaded(page)):
                                emit(ScraperEvents.LOG, f"[{domain}] Article not loaded, attempting consent bypass...")
                                await solve_consent_with_verification(page, url)
                            
                            emit(ScraperEvents.LOG, f"[{domain}] Extracting metadata...")
                            title = await smart_get_text(page, effective_rules.get("title_selector"), event_bus=event_bus)
                            if not title or title == "N/A":
                                title = await smart_get_text(page, "h1", event_bus=event_bus)
                                if title and title != "N/A":
                                    emit(ScraperEvents.LOG, f"[{domain}] Info: Used H1 fallback for title.")
                            
                            author = await smart_get_text(page, effective_rules.get("author_selector"), event_bus=event_bus)
                            date_str = await smart_get_text(page, effective_rules.get("date_selector"), event_bus=event_bus)
                            
                            emit(ScraperEvents.LOG, f"[{domain}] Extracting body text...")
                            body = trafilatura.extract(await page.content())
                            
                            raw_data = {
                                "title": title, "author": author, "date": date_str,
                                "full_content": body, "url": url, "source": domain
                            }
                            
                            fail_reason = None
                            if not body: fail_reason = "Body extraction failed (Trafilatura returned empty)"
                            elif len(body) < 200: fail_reason = f"Body too short ({len(body)} chars)"
                            elif not title or title == "N/A": fail_reason = f"Title missing (N/A) using selector: {effective_rules.get('title_selector')}"
                            elif len(title) <= 20: fail_reason = f"Title too short ({len(title)} chars): {title[:30]}..."
                            
                            if not fail_reason:
                                final_data = finalize_metadata(raw_data, effective_rules)
                                final_data['date_published'] = final_data.get('date')
                                final_data['date'] = final_data.get('date_published')
                                
                                if database.save_article(final_data):
                                    results_by_source[domain].append(final_data)
                                    all_results.append(final_data)
                                    emit(ScraperEvents.LOG, f"[{domain}] SUCCESS: {final_data.get('title')[:40]}...")
                                    emit(ScraperEvents.PROGRESS, min(99.0, (len(all_results) / (len(all_results) + total_items_to_process)) * 100))
                                else:
                                    emit(ScraperEvents.LOG, f"[{domain}] DB REJECT: Validation failed on save")
                                    emit(ScraperEvents.ARTICLE_FAILED, domain, url)
                            else:
                                emit(ScraperEvents.LOG, f"[{domain}] DISCARD: {fail_reason} | {url}")
                                emit(ScraperEvents.ARTICLE_FAILED, domain, url)
                        except Exception as e:
                            emit(ScraperEvents.LOG, f"[{domain}] Scrape Error for {url}: {e}")
                            emit(ScraperEvents.ARTICLE_FAILED, domain, url)
                        finally:
                            await page.close()
                            await context.close()
                    finally:
                        cooldowns[domain] = time.time() + random.uniform(1.0, 3.0)

                while any(len(queues_dict.get(d, [])) > 0 for d in domains) or active_tasks:
                    if stop_check():
                        break

                    if active_tasks:
                        done, _ = await asyncio.wait(active_tasks, return_when=asyncio.FIRST_COMPLETED, timeout=0.1)
                        for task in done:
                            active_tasks.remove(task)

                    while len(active_tasks) < max_workers:
                        if stop_check(): break
                        now = time.time()
                        
                        ready_domains = []
                        for domain in domains:
                            is_active = any(getattr(t, 'domain_name', None) == domain for t in active_tasks)
                            if not is_active and queues_dict.get(domain) and len(results_by_source[domain]) < max_articles:
                                if now >= cooldowns[domain]:
                                    ready_domains.append(domain)
                                    
                        if not ready_domains:
                            break
                            
                        if not match_urls_from_db: 
                            ready_domains.sort(key=lambda d: len(queues_dict[d]), reverse=True)
                        else:
                            ready_domains.sort(key=lambda d: max_articles - len(results_by_source[d]), reverse=True)
                            
                        best_domain = ready_domains[0]
                        url = queues_dict[best_domain].pop(0)
                        
                        emit(ScraperEvents.LOG, f"[{best_domain}] Processing: {url}")
                        site_data = orch.get_site_data(url)
                        
                        task = asyncio.create_task(worker_task(best_domain, url, site_data))
                        task.domain_name = best_domain
                        active_tasks.add(task)

                    if not active_tasks:
                        await asyncio.sleep(0.2)

            await process_queue(primary_queues, "Primary")
            if not stop_check():
                needed_more = [d for d in domains if len(results_by_source[d]) < max_articles and secondary_queues.get(d)]
                if needed_more: await process_queue(secondary_queues, "Secondary")

        for domain in domains:
            if statuses[domain] in ["red", "green", "yellow"]: continue
            count = len(results_by_source[domain])
            if count >= max_articles: update_status(domain, "green")
            elif count > 0: update_status(domain, "yellow")
            else: update_status(domain, "red")

        emit(ScraperEvents.PROGRESS, 100.0)
        emit(ScraperEvents.FINISHED, statuses)
    except Exception as e:
        emit(ScraperEvents.LOG, f"Orchestrator Critical Error: {e}")
    finally:
        if browser: await browser.close()
        if p: await p.stop()
        return all_results, statuses

def run_smart_scraper(domains, stop_check_callback, max_articles=10, match_urls_from_db=True, event_bus: EventBus = None, max_workers=4):
    """
    Synchronous entry point for the smart scraper orchestrator.
    """
    orch = SmartOrchestrator()
    return asyncio.run(_run_smart_round_robin(
        domains=domains,
        orch=orch,
        event_bus=event_bus,
        stop_check=stop_check_callback,
        max_articles=max_articles,
        match_urls_from_db=match_urls_from_db,
        max_workers=max_workers
    ))

async def is_article_loaded(page: Page) -> bool:
    html = await page.content()
    article_selectors = ["article", "main", ".article-body", "[data-dot='ogm-article-content']"]
    for sel in article_selectors:
        try:
            element = page.locator(sel).first
            if await element.is_visible(timeout=500):
                if len((await element.inner_text()).strip()) > 400: return True
        except: continue
    content = trafilatura.extract(html)
    return True if content and len(content) > 400 else False

async def solve_consent_with_verification(page: Page, url: str) -> Optional[Dict[str, Any]]:
    keywords = ["Souhlasím", "Přijmout", "Rozumím", "Agree", "Accept", "OK", "Allow"]
    selectors = [f"button:has-text('{kw}'), a:has-text('{kw}')" for kw in keywords]
    selectors.append("button, a[role='button'], .btn, .button")
    for sel in selectors:
        locators = page.locator(sel); count = await locators.count()
        for i in range(min(count, 5)):
            btn = locators.nth(i)
            try:
                if await btn.is_visible(timeout=500):
                    text = (await btn.inner_text()).strip()
                    tag = await btn.evaluate("el => el.tagName.toLowerCase()")
                    classes = await btn.evaluate("el => Array.from(el.classList)")
                    await btn.click(); await asyncio.sleep(2.0)
                    if await is_article_loaded(page): return {"tag": tag, "text": text, "classes": classes, "index_fallback": i}
            except: continue
    return None

async def apply_robust_consent(page: Page, fingerprint: Dict[str, Any]) -> bool:
    if not fingerprint: return False
    tag = fingerprint.get("tag", "button")
    text = fingerprint.get("text", "")
    classes = fingerprint.get("classes", [])
    if text:
        try:
            btn = page.locator(f"{tag}:has-text('{text}')").first
            if await btn.is_visible(timeout=2000): await btn.click(); return True
        except: pass
    if classes:
        try:
            btn = page.locator(f"{tag}.{'.'.join(classes[:2])}").first
            if await btn.is_visible(timeout=1000): await btn.click(); return True
        except: pass
    return False

async def discover_metadata_candidates(page: Page) -> Dict[str, List[Dict[str, str]]]:
    candidates = {"title": [], "author": [], "date": []}
    h1s = page.locator("h1")
    for i in range(await h1s.count()):
        text = (await h1s.nth(i).inner_text()).strip()
        if len(text) > 5:
            candidates["title"].append({"text": text, "selector": f"h1 >> index:{i}"})
    author_selectors = [".author", "[itemprop='author']", ".writer", ".signature", "a[href*='/autor/']", "[class*='authors']", "[class*='author-wrapper']", "a[rel='author']"]
    seen_authors = set()
    for sel in author_selectors:
        locs = page.locator(sel); count = await locs.count()
        if count == 0: continue
        all_texts = []
        for i in range(count):
            text = (await locs.nth(i).inner_text()).strip(); text = " ".join(text.split())
            if 2 < len(text) < 150:
                all_texts.append(text)
                if text not in seen_authors:
                    snippet = await locs.nth(i).evaluate("el => el.outerHTML")
                    candidates["author"].append({"text": text, "selector": f"{sel} >> index:{i}", "snippet": snippet})
                    seen_authors.add(text)
        if count > 1 and len(all_texts) > 1:
            joined_text = ", ".join(all_texts)
            if joined_text not in seen_authors:
                candidates["author"].append({"text": joined_text, "selector": f"{sel} >> join: , ", "snippet": f"Multiple matches found for '{sel}'"})
                seen_authors.add(joined_text)
    date_patterns = [".date", ".time", "time", "[itemprop*='date']", ".published", ".updated"]
    seen_dates = set()
    for sel in date_patterns:
        locs = page.locator(sel)
        for i in range(await locs.count()):
            loc = locs.nth(i)
            raw_val = await loc.evaluate('''(el) => {
                const attrs = ["datetime", "content", "title", "data-e-ui-timeago-datetime-value", "data-value", "data-timestamp"];
                for (const a of attrs) {
                    let v = el.getAttribute(a); if (v) return v.trim();
                }
                return el.innerText.trim();
            }''')
            if raw_val and raw_val not in seen_dates:
                display_text = raw_val; formatted = validate_and_format_date(raw_val)
                if formatted: display_text = f"{formatted} (from: {raw_val})"
                snippet = await loc.evaluate("el => el.outerHTML")
                candidates["date"].append({"text": display_text, "selector": f"{sel} >> index:{i}", "is_formatted": bool(formatted), "snippet": snippet})
                seen_dates.add(raw_val)
    candidates["date"].sort(key=lambda x: x.get("is_formatted", False), reverse=True)
    for cand in candidates["title"]:
        idx = int(cand["selector"].split("index:")[1]); cand["snippet"] = await page.locator("h1").nth(idx).evaluate("el => el.outerHTML")
    return candidates

async def smart_get_text(page: Page, selector: str, event_bus: Optional[EventBus] = None) -> str:
    if not selector: return "N/A"
    def log(msg):
        if event_bus: event_bus.publish(ScraperEvents.LOG, msg)
    if " || " in selector:
        parts = selector.split(" || "); results = []
        for p in parts:
            res = await _smart_get_text_single(page, p.strip(), log)
            if res and res != "N/A": results.append(res)
        return ", ".join(results) if results else "N/A"
    return await _smart_get_text_single(page, selector, log)

async def _smart_get_text_single(page: Page, selector: str, log_func: Callable) -> str:
    try:
        if " >> index:" in selector:
            base_sel, idx = selector.split(" >> index:"); locator = page.locator(base_sel).nth(int(idx))
        elif " >> join: " in selector:
            base_sel, separator = selector.split(" >> join: "); locators = page.locator(base_sel); count = await locators.count(); texts = []
            for i in range(count):
                val = await locators.nth(i).evaluate('''(el) => {
                    const attrs = ["datetime", "content", "title", "data-e-ui-timeago-datetime-value", "data-value", "data-timestamp"];
                    let curr = el;
                    for (let j = 0; j < 3; j++) {
                        if (!curr) break;
                        for (const attr of attrs) { let v = curr.getAttribute(attr); if (v) return v.trim(); }
                        if (curr.tagName === 'TIME' && curr.dateTime) return curr.dateTime.trim();
                        curr = curr.parentElement;
                    }
                    return null;
                }''')
                if val: texts.append(val.strip())
                else:
                    t = await locators.nth(i).inner_text()
                    if t: texts.append(t.strip())
            return separator.join(texts) if texts else "N/A"
        else:
            locator = page.locator(selector).first
        val = await locator.evaluate('''(el) => {
            const attrs = ["datetime", "content", "title", "data-e-ui-timeago-datetime-value", "data-value", "data-timestamp"];
            let curr = el;
            for (let i = 0; i < 3; i++) {
                if (!curr) break;
                for (const attr of attrs) { let v = curr.getAttribute(attr); if (v) return v.trim(); }
                if (curr.tagName === 'TIME' && curr.dateTime) return curr.dateTime.trim();
                curr = curr.parentElement;
            }
            return null;
        }''')
        if val: return val.strip()
        text = await locator.inner_text(timeout=3000)
        return text.strip() if text else "N/A"
    except Exception: return "N/A"

def induce_path_pattern(urls: List[str]) -> str:
    if len(urls) < 3: return ""
    slugs = [urlparse(u).path.rstrip('/').split('/')[-1] for u in urls]
    
    # Tier 1: Numeric ID + Separator (856165-spotrebitelske...)
    num_matches = [re.match(r'^(\d+)([-_.]).+', s) for s in slugs]
    if all(num_matches):
        sep = num_matches[0].group(2)
        return rf"^\d{{{len(num_matches[0].group(1))}}}{re.escape(sep)}.*"
    if len([m for m in num_matches if m]) / len(slugs) > 0.7:
        # Most start with numbers
        return r"^\d+[-_.].*"

    # Tier 2: Date prefix (2026-04-14...)
    date_matches = [re.match(r'^(\d{4}[-_]\d{2}[-_]\d{2})([-_.].+)?', s) for s in slugs]
    if all(date_matches): return r"^\d{4}[-_]\d{2}[-_]\d{2}.*"

    # Tier 3: General Token Synthesis
    try:
        from urlpattern.pattern_maker import PatternMaker; from urlpattern.utils import get_url_meta
        pm = PatternMaker()
        for url in urls: pm.load(get_url_meta(url))
        patterns = pm.make_patterns()
        if patterns: return max(patterns, key=lambda x: x.count).regex
    except Exception: pass
    
    return guess_regex_from_slugs(slugs)

def guess_regex_from_slugs(slugs: List[str]) -> str:
    if not slugs: return ""
    if all(s.isdigit() for s in slugs):
        lens = [len(s) for s in slugs]; min_l, max_l = min(lens), max(lens)
        return rf"^\d{{{min_l},{max_l}}}$" if min_l != max_l else rf"^\d{{{min_l}}}$"
    if all("-" in s or "_" in s for s in slugs) and all(any(c.isdigit() for c in s) for s in slugs): 
        return r".*[-_].*\d.*"
    return ""

def _classify_token(t: str) -> str:
    if t.isdigit(): return "DIGIT"
    if t.isalpha(): return "ALPHA"
    if any(c.isdigit() for c in t) and any(c.isalpha() for c in t): return "ALNUM"
    return "OTHER"

def _synthesize_regex(token_groups: List[List[str]], separators: List[str]) -> str:
    pattern_parts = ["^"]
    for i, group in enumerate(token_groups):
        unique = set(group)
        if len(unique) == 1: pattern_parts.append(re.escape(list(unique)[0]))
        else:
            types = {_classify_token(t) for t in group}
            if types == {"DIGIT"}:
                lens = [len(t) for t in group]; min_l, max_l = min(lens), max(lens)
                pattern_parts.append(rf"\d{{{min_l},{max_l}}}" if min_l != max_l else rf"\d{{{min_l}}}")
            elif types == {"ALPHA"}: pattern_parts.append(r"[a-zA-Z]+")
            else: pattern_parts.append(r"[a-zA-Z0-9]+")
        if i < len(separators): pattern_parts.append(re.escape(separators[i]))
    pattern_parts.append(".*$")
    return "".join(pattern_parts)

def detect_slug_patterns(links: List[str], base_url: str = "") -> Dict[str, str]:
    patterns = {}; path_clusters = {}
    base_netloc = urlparse(base_url).netloc if base_url else ""
    for l in links:
        parsed = urlparse(l); netloc = parsed.netloc; path = parsed.path.strip("/")
        if not path: continue
        parts = path.split('/'); slug = parts[-1]
        domain_prefix = f"//{netloc}" if base_netloc and netloc != base_netloc else ""
        prefix = domain_prefix + "/" + "/".join(parts[:-1]) + "/" if len(parts) > 1 else domain_prefix + "/"
        if prefix not in path_clusters: path_clusters[prefix] = []
        path_clusters[prefix].append(slug)
    for prefix, slugs in path_clusters.items():
        if len(slugs) < 4: continue
        seps_by_slug = [re.findall(r'[-_.]', s) for s in slugs]; sep_sigs = [tuple(s) for s in seps_by_slug]
        from collections import Counter
        most_common_sep_sig, count = Counter(sep_sigs).most_common(1)[0]
        if count / len(slugs) < 0.6: continue
        consistent_slugs = [s for s, sep in zip(slugs, seps_by_slug) if tuple(sep) == most_common_sep_sig]
        token_matrix = []; sep_regex = "[" + re.escape("".join(set(most_common_sep_sig))) + "]" if most_common_sep_sig else None
        for s in consistent_slugs:
            tokens = re.split(sep_regex, s) if sep_regex else [s]; token_matrix.append(tokens)
        try:
            num_tokens = len(token_matrix[0]); groups = [[row[i] for row in token_matrix if i < len(row)] for i in range(num_tokens)]
            has_variable_digit = False
            for g in groups:
                if len(set(g)) > 1 and all(t.isdigit() for t in g): has_variable_digit = True; break
            if has_variable_digit or len(consistent_slugs) > 10:
                patterns[prefix] = _synthesize_regex(groups, list(most_common_sep_sig))
        except Exception: continue
    return patterns

def get_link_priority(link: str, site_data: Dict[str, Any], hp_netloc: str) -> str:
    if not link: return 'blocked'
    l_parsed = urlparse(link); link_domain = l_parsed.netloc.lower()
    def get_root(d):
        parts = d.lower().split('.'); return ".".join(parts[-2:]) if len(parts) >= 2 else d.lower()
    root_domain = get_root(hp_netloc)
    target_root = get_root(link_domain)
    if root_domain != target_root: return 'blocked'
    path = l_parsed.path or "/"
    full_identity = f"//{l_parsed.netloc}{path}" if l_parsed.netloc != hp_netloc else path
    def matches_prefix(p, prefix):
        pre = prefix.rstrip("/"); return p == pre or p.startswith(pre + "/") if pre else True
    targets = site_data.get("allowed_path_prefixes", []); traversal = site_data.get("traversal_path_prefixes", []); blocked = site_data.get("blocked_path_prefixes", [])
    if not targets and not blocked and not traversal: return 'primary'
    all_rules = []
    for t in targets: all_rules.append((t, 'primary'))
    for t in traversal: all_rules.append((t, 'traversal'))
    for b in blocked: all_rules.append((b, 'blocked'))
    matches = [r for r in all_rules if matches_prefix(full_identity, r[0])]
    if not matches: return 'blocked'
    best_rule, best_prio = max(matches, key=lambda x: len(x[0]))
    if best_prio == 'blocked': return 'blocked'
    if best_prio == 'primary':
        patterns = site_data.get("path_patterns", {})
        if best_rule in patterns:
            rule_clean = best_rule.rstrip("/"); slug = [s for s in full_identity[len(rule_clean):].split('/') if s]
            if not slug or not re.match(patterns[best_rule], slug[-1]): return 'traversal'
        return 'primary'
    return 'traversal'

def is_link_valid(link: str, site_data: Dict[str, Any], hp_netloc: str) -> bool:
    return get_link_priority(link, site_data, hp_netloc) == 'primary'

def group_links_by_style(links: List[str]) -> Dict[str, List[str]]:
    groups = {}
    for link in links:
        if not link: continue
        parsed = urlparse(link); segments = [s for s in parsed.path.split('/') if s]; base_path = "/" + "/".join(segments[:2]) + "/" if len(segments) >= 2 else "/"; fingerprint = f"{parsed.netloc} | Path: {base_path}"
        if fingerprint not in groups: groups[fingerprint] = []
        groups[fingerprint].append(link)
    return dict(sorted(groups.items(), key=lambda item: len(item[1]), reverse=True))

import socket
def check_connectivity(host="8.8.8.8", port=53, timeout=3):
    try:
        socket.setdefaulttimeout(timeout); socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port)); return True
    except socket.error: return False

def process_metadata_text(text: str, split_char: str = None, split_index: int = 0) -> str:
    if not text or not split_char: return text
    parts = text.split(split_char)
    return parts[split_index].strip() if 0 <= split_index < len(parts) else text

def validate_and_format_date(text: str) -> Optional[str]:
    if not text: return None
    dt = dateparser.parse(text, languages=['cs', 'en'], settings={'PREFER_DATES_FROM': 'past'})
    return dt.strftime("%Y-%m-%d %H:%M:%S") if dt else None

def finalize_metadata(data: Dict[str, Any], site_data: Dict[str, Any]) -> Dict[str, Any]:
    for field in ["title", "author", "date"]:
        val = data.get(field, ""); split_char = site_data.get(f"{field}_split_char"); split_idx = site_data.get(f"{field}_split_index", 0)
        if split_char and val:
            parts = val.split(split_char)
            val = parts[split_idx].strip() if 0 <= split_idx < len(parts) else val
        if field == "date" and val:
            formatted = validate_and_format_date(val); val = formatted if formatted else val
        data[field] = val
    if not data.get("author") or data["author"] == "N/A": 
        data["author"] = site_data.get("friendly_name") or site_data.get("domain", "Unknown Source"); data["author_fallback"] = True
    if not data.get("date") or data["date"] == "N/A": 
        data["date"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S"); data["date_fallback"] = True
    return data

def find_selector_in_html(html: str, search_text: str) -> List[Dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser"); candidates = []; search_text = search_text.strip()
    if not search_text: return []
    matches = soup.find_all(string=re.compile(re.escape(search_text), re.I))
    selector_groups = {}
    for m in matches:
        target = m.parent
        if not target: continue
        if target.get("id"): sel = "#" + target.get("id")
        elif target.get("class"): sel = target.name + "." + ".".join(target.get("class"))
        else: sel = target.name
        if sel not in selector_groups: selector_groups[sel] = []
        selector_groups[sel].append(target)
    attr_selectors = []
    if search_text.startswith(".") or search_text.startswith("#"): attr_selectors.append(search_text)
    elif re.match(r'^[a-zA-Z0-9_-]+$', search_text): attr_selectors.extend([f".{search_text}", f"#{search_text}"])
    for attr_sel in attr_selectors:
        try:
            els = soup.select(attr_sel)
            if els:
                if attr_sel not in selector_groups: selector_groups[attr_sel] = []
                for e in els:
                    if e not in selector_groups[attr_sel]: selector_groups[attr_sel].append(e)
        except: continue
    for sel, elements in selector_groups.items():
        for i, el in enumerate(elements):
            text = el.get_text(strip=True)
            if not text: continue
            candidates.append({"text": text, "selector": f"{sel} >> index:{i}", "snippet": str(el)[:500]})
        if len(elements) > 1:
            joined_text = ", ".join([el.get_text(strip=True) for el in elements if el.get_text(strip=True)])
            if joined_text:
                candidates.append({"text": joined_text, "selector": f"{sel} >> join: , ", "snippet": f"Combined {len(elements)} matches for '{sel}'", "is_manual": True})
    return candidates

async def find_selector_by_text(page: Page, search_text: str) -> Optional[str]:
    return await page.evaluate('''(text) => {
        const elements = Array.from(document.querySelectorAll('body *'));
        const matches = elements.filter(el => el.innerText.includes(text) && Array.from(el.children).every(child => !child.innerText.includes(text)));
        if (matches.length === 0) return null;
        const t = matches[0]; if (t.id) return "#" + t.id; if (t.className) return t.tagName.toLowerCase() + "." + Array.from(t.classList).join('.');
        return t.tagName.toLowerCase();
    }''', search_text)

async def discover_article_links(page: Page, homepage_url: str, orch: SmartOrchestrator, event_bus: Optional[EventBus] = None) -> List[str]:
    def log(msg):
        if event_bus: event_bus.publish(ScraperEvents.LOG, msg)
    hp_netloc = urlparse(homepage_url).netloc; log(f"Loading page to extract links: {homepage_url}")
    try:
        await page.goto(homepage_url, wait_until="domcontentloaded", timeout=45000)
    except Exception as e:
        log(f"Error loading homepage: {e}")
        return []
        
    links = await page.evaluate("() => Array.from(document.querySelectorAll('a')).map(a => a.href)")
    log(f"Initial scan: Found {len(links)} raw anchor tags.")
    
    valid_links = []; seen = set()
    for link in links:
        if not link or link in seen: continue
        if is_link_valid(link, orch.get_site_data(homepage_url), hp_netloc): 
            valid_links.append(link); seen.add(link)
            
    log(f"Filtering complete: {len(valid_links)} valid articles identified for this domain.")
    return valid_links
