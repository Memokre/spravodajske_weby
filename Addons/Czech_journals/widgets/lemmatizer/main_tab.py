import os
import json
import time
import socket
import urllib.request
import multiprocessing as mp
from concurrent.futures import ThreadPoolExecutor, as_completed

from Addons.Czech_journals.utils import funcs, database
from Addons.Czech_journals.widgets.lemmatizer.lemmatizer_worker import init_worker, process_line


def _rebuild_article_chunk(items, cached_lemmas, do_lemma, do_pos=True):
    results = []
    for item in items:
        row_idx = item["id"]
        raw_tokens = item["raw_tokens"]
        url = item["url"]
        row_dict = item["row_dict"]

        tags = []
        final_tokens = []
        for t in raw_tokens:
            if not t.strip():
                continue
            if t in cached_lemmas:
                l = cached_lemmas[t]["lemma"]
                p = cached_lemmas[t]["pos"] if do_pos else ""
            else:
                l = t
                p = ("X" if any(c.isalpha() for c in t) else "PUNCT") if do_pos else ""
            tags.append({"w": t, "l": l, "p": p})
            target_word = l if do_lemma else t
            final_tokens.append({"t": target_word, "p": p, "n": "O"})

        tags_json = json.dumps(tags, ensure_ascii=False) if (url and do_lemma and do_pos) else None
        row_dict["tagged_content"] = json.dumps(final_tokens, ensure_ascii=False)
        results.append((row_idx, row_dict, url, tags_json))
    return results

def _clear_stanza_locks(res_dir):
    if not os.path.exists(res_dir):
        return
    for root, dirs, files in os.walk(res_dir):
        for f in files:
            if f.endswith('.lock'):
                lock_file = os.path.join(root, f)
                try:
                    os.remove(lock_file)
                    timeout = 2.0
                    start_time = time.time()
                    while os.path.exists(lock_file) and (time.time() - start_time) < timeout:
                        time.sleep(0.01)
                except Exception:
                    pass

class LemmatizerLogic:
    def __init__(self, logger, should_stop_check):
        self.logger = logger
        self.should_stop_check = should_stop_check
        self.current_pool = None

    def check_internet_and_models(self):
        self.logger("Initializing Stanza...")
        lang = 'cs'
        res_dir = os.path.expanduser('~/stanza_resources')
        model_path = os.path.join(res_dir, lang)
        
        if os.path.exists(model_path):
            self.logger("Stanza models found locally.")
        else:
            self.logger(f"Models NOT found at {res_dir}.")
            try:
                urllib.request.urlopen('http://google.com', timeout=3)
                self.logger("Internet connection detected. Models will be downloaded.")
            except Exception:
                self.logger("WARNING: No internet connection! Widget may fail to download models.")

    def perform_lemmatization(self, corpus, settings, progress_cb):
        do_lemma = settings.get("do_lemma", True)
        do_pos = settings.get("do_pos", True)
        is_multi = settings.get("is_multi", False)
        num_threads = settings.get("num_threads", 1) if is_multi else 1

        total = len(corpus)
        self.logger(f"Processing {total} articles (Multiprocess: {is_multi}, Workers: {num_threads})...")
        
        new_data_list = [None] * total
        uncached = []
        from_corpus_count = 0
        from_db_count = 0
        
        self.logger("Checking article cache...")
        from Addons.Czech_journals.utils import database

        needs_db_lookup = []
        for i, example in enumerate(corpus):
            row_dict = {m.name: example[m] for m in corpus.domain.metas}
            original_text = str(row_dict.get('full_content', ""))
            url = str(row_dict.get('url', ""))
            tagged_json_str = str(row_dict.get('tagged_content', ""))
            
            is_valid = False
            if tagged_json_str and tagged_json_str != "None" and len(tagged_json_str.strip()) > 0:
                try:
                    parsed = json.loads(tagged_json_str)
                    if isinstance(parsed, list) and len(parsed) > 0:
                        has_pos = any(isinstance(tok, dict) and tok.get("p") for tok in parsed)
                        if do_pos and not has_pos:
                            parsed = []
                        final_tokens = []
                        valid_items = len(parsed) > 0
                        for tok in parsed:
                            if not isinstance(tok, dict):
                                valid_items = False
                                break
                            w = tok.get("w", "")
                            l = tok.get("l", w)
                            p = tok.get("p", "") if do_pos else ""
                            n = tok.get("n", "O")
                            target = l if do_lemma else w
                            final_tokens.append({"t": target, "p": p, "n": n})
                        if valid_items:
                            is_valid = True
                            row_dict['tagged_content'] = json.dumps(final_tokens, ensure_ascii=False)
                            new_data_list[i] = row_dict
                            from_corpus_count += 1
                except Exception:
                    is_valid = False

            if not is_valid:
                needs_db_lookup.append((i, original_text, url, row_dict))

        if needs_db_lookup:
            urls_to_check = [item[2] for item in needs_db_lookup if item[2]]
            db_articles, _ = database.classify_urls(urls_to_check)
            db_cache_map = {}
            for art in db_articles:
                t_content = art.get("tagged_content")
                if t_content and t_content != "None" and str(t_content).strip():
                    db_cache_map[art["url"]] = str(t_content)

            for i, original_text, url, row_dict in needs_db_lookup:
                matched_db = False
                if url and url in db_cache_map:
                    try:
                        parsed = json.loads(db_cache_map[url])
                        if isinstance(parsed, list) and len(parsed) > 0:
                            final_tokens = []
                            valid_items = True
                            for tok in parsed:
                                if not isinstance(tok, dict):
                                    valid_items = False
                                    break
                                w = tok.get("w", "")
                                l = tok.get("l", w)
                                p = tok.get("p", "")
                                n = tok.get("n", "O")
                                target = l if do_lemma else w
                                final_tokens.append({"t": target, "p": p, "n": n})
                            if valid_items:
                                row_dict['tagged_content'] = json.dumps(final_tokens, ensure_ascii=False)
                                new_data_list[i] = row_dict
                                from_db_count += 1
                                matched_db = True
                    except Exception:
                        matched_db = False

                if not matched_db:
                    uncached.append({"id": i, "text": original_text, "url": url, "row_dict": row_dict})

        matched_articles = from_corpus_count + from_db_count
        self.logger(f"Article cache: matched {matched_articles} / {total} articles ({len(uncached)} uncached remaining).")
        
        if uncached:
            from Addons.Czech_journals.widgets.lemmatizer.lemmatizer_worker import process_words_batch, init_worker
            import re
            import time
            
            for item in uncached:
                text = item["text"]
                raw_tokens = re.findall(r'\w+|\W', text)
                item["raw_tokens"] = raw_tokens
                
            all_words = set()
            for item in uncached:
                for t in item["raw_tokens"]:
                    if t.strip() and any(c.isalpha() for c in t):
                        all_words.add(t)
                        
            all_words = list(all_words)
            self.logger(f"Checking word cache for {len(all_words)} unique words...")
            
            cached_lemmas = database.get_lemmas_batch(all_words)
            blank_spots = [w for w in all_words if w not in cached_lemmas]
            
            if blank_spots:
                self.logger(f"Word cache: matched {len(cached_lemmas)} / {len(all_words)} words ({len(blank_spots)} new words to process).")
                
                self.logger("Checking Stanza environment...")
                checker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stanza_checker.py")
                import subprocess
                import sys
                try:
                    process = subprocess.Popen([sys.executable, checker_script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    stdout, stderr = process.communicate()
                    if "ERROR_IMPORT" in stdout:
                        raise Exception("Failed to import stanza. Is it installed?")
                    elif "ERROR_DOWNLOAD" in stdout:
                        raise Exception(f"Failed to download Stanza models. Subprocess error: {stdout} {stderr}")
                    elif "DOWNLOADING" in stdout:
                        self.logger("Downloaded missing Stanza models.")
                except Exception as e:
                    raise Exception(f"Stanza environment check failed: {str(e)}")

                self.logger(f"Spawning {num_threads} Stanza worker(s)...")
                manager = mp.Manager()
                log_queue = manager.Queue()
                
                chunk_size = 50
                chunks = [blank_spots[i:i + chunk_size] for i in range(0, len(blank_spots), chunk_size)]
                
                pool = mp.Pool(processes=num_threads, initializer=init_worker, initargs=(log_queue,))
                self.current_pool = pool

                ready_workers = 0
                start_wait = time.time()
                while ready_workers < num_threads and (time.time() - start_wait) < 30.0:
                    if self.should_stop_check():
                        break
                    while not log_queue.empty():
                        try:
                            log_data = log_queue.get_nowait()
                            self.logger(log_data["msg"])
                            if "ready" in log_data["msg"]:
                                ready_workers += 1
                        except Exception:
                            break
                    time.sleep(0.1)
                
                new_results = {}
                try:
                    last_log_time = time.time()
                    for idx, res_chunk in enumerate(pool.imap_unordered(process_words_batch, chunks)):
                        new_results.update(res_chunk)
                        
                        while not log_queue.empty():
                            try:
                                log_data = log_queue.get_nowait()
                                self.logger(log_data["msg"])
                            except Exception:
                                break
                                
                        if idx % 10 == 0 and idx > 0:
                            database.save_lemmas_batch(new_results)
                            cached_lemmas.update(new_results)
                            new_results.clear()
                            
                        if self.should_stop_check():
                            self.logger("Process aborted. Saving progress...")
                            break
                            
                        curr_time = time.time()
                        if curr_time - last_log_time >= 1.0 or idx == len(chunks) - 1:
                            if progress_cb:
                                progress_cb((idx + 1) / len(chunks) * 50)
                        if curr_time - last_log_time >= 3.0 or idx == len(chunks) - 1:
                            pct = int(((idx + 1) / len(chunks)) * 100)
                            self.logger(f"Processing chunk {idx + 1} / {len(chunks)} ({pct}%)...")
                            last_log_time = curr_time
                            
                except Exception as e:
                    self.logger(f"Stanza error: {str(e)}")
                    raise e
                finally:
                    if new_results:
                        database.save_lemmas_batch(new_results)
                        cached_lemmas.update(new_results)

                    try:
                        database.prune_lemmas_cache(headroom=0.1)
                    except Exception:
                        pass
                        
                    try: pool.terminate()
                    except: pass
                    
                    if self.should_stop_check():
                        return None
                        
            else:
                self.logger("All words found in cache! Skipping Stanza completely.")
                
            self.logger(f"Reassembling {len(uncached)} articles across {num_threads} threads...")
            # 3. Rebuild JSON representation in parallel threads.
            # cached_lemmas is read-only here, safe to share without copying.
            chunk_size = max(1, len(uncached) // num_threads)
            chunks = [uncached[i:i + chunk_size] for i in range(0, len(uncached), chunk_size)]

            completed = 0
            db_records = []

            with ThreadPoolExecutor(max_workers=num_threads) as executor:
                futures = {
                    executor.submit(_rebuild_article_chunk, chunk, cached_lemmas, do_lemma, do_pos): chunk
                    for chunk in chunks
                }
                for future in as_completed(futures):
                    chunk_results = future.result()
                    for row_idx, row_dict, url, tags_json in chunk_results:
                        new_data_list[row_idx] = row_dict
                        if url and tags_json:
                            db_records.append((tags_json, url))
                        completed += 1

                    if progress_cb:
                        progress_cb(50 + (completed / len(uncached) * 50))

            if db_records:
                self.logger(f"Writing {len(db_records)} article tags to DB...")
                database.update_article_tags_batch(db_records)

        else:
            progress_cb(100.0)

        new_data_list = [d for d in new_data_list if d is not None]
        self.logger("Processing complete. Transforming to corpus...")
        return funcs.transform_to_corpus(new_data_list)
