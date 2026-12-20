import os
import json
import time
import socket
import urllib.request
import multiprocessing as mp
from concurrent.futures import ThreadPoolExecutor, as_completed

from Addons.Czech_journals.utils import funcs, database
from Addons.Czech_journals.utils.corpus import (
    parse_tagged_content,
    resolve_text_variable,
    extract_row_text,
    rebuild_corpus_preserving_schema,
    find_corpus_variable,
    merge_configdata,
    CONFIGDATA_META,
)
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
            final_tokens.append({"t": target_word, "w": t, "l": l, "p": p, "n": "O"})

        tags_json = json.dumps(tags, ensure_ascii=False) if (url and do_lemma and do_pos) else None
        row_dict["tagged_content"] = json.dumps(final_tokens, ensure_ascii=False)
        results.append((row_idx, row_dict, url, tags_json))
    return results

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
                urllib.request.urlopen('https://www.google.com', timeout=3)
                self.logger("Internet connection detected. Models will be downloaded.")
            except Exception:
                self.logger("WARNING: No internet connection! Widget may fail to download models.")

    def perform_lemmatization(self, corpus, settings, progress_cb):
        do_lemma = settings.get("do_lemma", True)
        do_pos = settings.get("do_pos", True)
        lemmatize_mode = int(settings.get("lemmatize_mode", 0))
        is_multi = settings.get("is_multi", False)
        num_threads = settings.get("num_threads", 1) if is_multi else 1

        total = len(corpus)
        mode_name = "Detailed (Sentence Context)" if lemmatize_mode == 1 else "Fast (Word Cache)"
        self.logger(f"Processing {total} articles [{mode_name}] (Multiprocess: {is_multi}, Workers: {num_threads})...")
        
        new_data_list = [None] * total
        uncached = []
        from_corpus_count = 0
        from_db_count = 0
        
        self.logger("Checking article cache...")
        from Addons.Czech_journals.utils import database

        text_var = resolve_text_variable(corpus, prefer_raw=True)
        needs_db_lookup = []
        for i, example in enumerate(corpus):
            row_dict = {m.name: example[m] for m in corpus.domain.metas}
            original_text = extract_row_text(corpus, i, text_var=text_var)
            url = str(row_dict.get('url', "") or "")
            tagged_val = row_dict.get('tagged_content', "")

            is_valid_schema, parsed = parse_tagged_content(tagged_val)
            is_valid = False
            if is_valid_schema and len(parsed) > 0:
                has_pos = any(tok.get("p") for tok in parsed)
                if not (do_pos and not has_pos):
                    final_tokens = []
                    for tok in parsed:
                        w = tok["w"]
                        l = tok["l"]
                        p = tok["p"] if do_pos else ""
                        n = tok["n"]
                        target = l if do_lemma else w
                        final_tokens.append({"t": target, "w": w, "l": l, "p": p, "n": n})
                    is_valid = True
                    row_dict['tagged_content'] = json.dumps(final_tokens, ensure_ascii=False)
                    new_data_list[i] = row_dict
                    from_corpus_count += 1

            if not is_valid:
                needs_db_lookup.append((i, original_text, url, row_dict))

        if needs_db_lookup:
            keys_to_check = [database.make_cache_key(item[2], item[1]) for item in needs_db_lookup]
            valid_keys = [k for k in keys_to_check if k]
            db_cache_map = database.get_stanza_article_cache(valid_keys, allow_fast=(lemmatize_mode == 0))

            for idx_item, (i, original_text, url, row_dict) in enumerate(needs_db_lookup):
                cache_key = keys_to_check[idx_item]
                matched_db = False
                if cache_key and cache_key in db_cache_map:
                    is_valid_schema, parsed = parse_tagged_content(db_cache_map[cache_key])
                    if is_valid_schema and len(parsed) > 0:
                        final_tokens = []
                        for tok in parsed:
                            w = tok["w"]
                            l = tok["l"]
                            p = tok["p"] if do_pos else ""
                            n = tok["n"]
                            target = l if do_lemma else w
                            final_tokens.append({"t": target, "w": w, "l": l, "p": p, "n": n})
                        row_dict['tagged_content'] = json.dumps(final_tokens, ensure_ascii=False)
                        new_data_list[i] = row_dict
                        from_db_count += 1
                        matched_db = True

                if not matched_db:
                    uncached.append({"id": i, "text": original_text, "url": url, "cache_key": cache_key, "row_dict": row_dict})

        matched_articles = from_corpus_count + from_db_count
        self.logger(f"Article cache: matched {matched_articles} / {total} articles ({len(uncached)} uncached remaining).")
        
        if uncached and lemmatize_mode == 1:
            from Addons.Czech_journals.widgets.lemmatizer.lemmatizer_worker import process_article_text, init_worker
            from Addons.Czech_journals.utils.models.stanza_utils import clear_stanza_locks
            clear_stanza_locks()

            self.logger(f"Detailed Mode: spawning {num_threads} Stanza worker(s) for {len(uncached)} article(s)...")
            manager = mp.Manager()
            pool = None
            db_records = []
            uncached_by_id = {item["id"]: item for item in uncached}
            try:
                log_queue = manager.Queue()
                pool = mp.Pool(processes=num_threads, initializer=init_worker, initargs=(log_queue, None, False))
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

                async_tasks = [pool.apply_async(process_article_text, ((item["id"], item["text"]),)) for item in uncached]
                last_log_time = time.time()
                failed_articles = 0
                for idx, task in enumerate(async_tasks):
                    if self.should_stop_check():
                        self.logger("Process aborted. Saving progress...")
                        break
                    wait_deadline = time.time() + 180.0
                    res_item = None
                    while True:
                        if self.should_stop_check():
                            break
                        if task.ready():
                            res_item = task.get(timeout=1.0)
                            break
                        if time.time() >= wait_deadline:
                            raise TimeoutError(f"Stanza worker timed out on article {idx + 1}/{len(uncached)}")
                        time.sleep(0.1)
                    if self.should_stop_check() or res_item is None:
                        self.logger("Process aborted. Saving progress...")
                        break

                    row_idx, raw_tok_list, art_err = res_item
                    item = uncached_by_id[row_idx]
                    row_dict = item["row_dict"]
                    url = item["url"]
                    if art_err:
                        failed_articles += 1
                        self.logger(f"WARNING: Article #{row_idx + 1} failed Stanza lemmatization: {art_err}")
                    tags = []
                    final_tokens = []
                    for tok in raw_tok_list:
                        w = tok["w"]
                        l = tok["l"]
                        p = tok["p"] if do_pos else ""
                        tags.append({"w": w, "l": l, "p": p})
                        target_word = l if do_lemma else w
                        final_tokens.append({"t": target_word, "w": w, "l": l, "p": p, "n": "O"})
                    row_dict["tagged_content"] = json.dumps(final_tokens, ensure_ascii=False)
                    new_data_list[row_idx] = row_dict
                    cache_key = item.get("cache_key")
                    if cache_key and do_lemma and do_pos and tags and not art_err:
                        db_records.append((json.dumps(tags, ensure_ascii=False), cache_key))

                    while not log_queue.empty():
                        try:
                            log_data = log_queue.get_nowait()
                            self.logger(log_data["msg"])
                        except Exception:
                            break

                    curr_time = time.time()
                    if curr_time - last_log_time >= 1.0 or idx == len(async_tasks) - 1:
                        if progress_cb:
                            progress_cb((idx + 1) / len(async_tasks) * 95)
                    if curr_time - last_log_time >= 3.0 or idx == len(async_tasks) - 1:
                        pct = int(((idx + 1) / len(async_tasks)) * 100)
                        self.logger(f"Processed {idx + 1} / {len(async_tasks)} articles ({pct}%)...")
                        last_log_time = curr_time

                if failed_articles > 0:
                    self.logger(f"WARNING: {failed_articles}/{len(async_tasks)} article(s) failed Stanza lemmatization and were not cached.")
                if db_records:
                    self.logger(f"Writing {len(db_records)} article tags to DB...")
                    database.update_article_tags_batch(db_records, mode="detailed")
            except Exception as e:
                self.logger(f"Stanza error: {str(e)}")
                raise e
            finally:
                self.current_pool = None
                if pool is not None:
                    try:
                        pool.terminate()
                        pool.join()
                    except Exception:
                        pass
                try:
                    manager.shutdown()
                except Exception:
                    pass
                if self.should_stop_check():
                    return None
            if progress_cb:
                progress_cb(100.0)
        elif uncached:
            from Addons.Czech_journals.widgets.lemmatizer.lemmatizer_worker import process_words_batch, init_worker
            import re
            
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
                
                from Addons.Czech_journals.utils.models.stanza_utils import clear_stanza_locks
                clear_stanza_locks()

                self.logger(f"Spawning {num_threads} Stanza worker(s)...")
                manager = mp.Manager()
                pool = None
                new_results = {}
                try:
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

                    async_tasks = [pool.apply_async(process_words_batch, (ch,)) for ch in chunks]
                    last_log_time = time.time()
                    for idx, task in enumerate(async_tasks):
                        if self.should_stop_check():
                            self.logger("Process aborted. Saving progress...")
                            break
                        wait_deadline = time.time() + 180.0
                        res_chunk = None
                        while True:
                            if self.should_stop_check():
                                break
                            if task.ready():
                                res_chunk = task.get(timeout=1.0)
                                break
                            if time.time() >= wait_deadline:
                                raise TimeoutError(f"Stanza worker timed out on chunk {idx + 1}/{len(chunks)}")
                            time.sleep(0.1)
                        if self.should_stop_check() or res_chunk is None:
                            self.logger("Process aborted. Saving progress...")
                            break

                        valid_chunk = {w: v for w, v in res_chunk.items() if not v.get("_fallback")}
                        new_results.update(valid_chunk)
                        cached_lemmas.update(res_chunk)

                        while not log_queue.empty():
                            try:
                                log_data = log_queue.get_nowait()
                                self.logger(log_data["msg"])
                            except Exception:
                                break

                        if idx % 10 == 0 and idx > 0 and new_results:
                            database.save_lemmas_batch(new_results)
                            new_results.clear()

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

                    try:
                        database.prune_lemmas_cache(headroom=0.1)
                    except Exception:
                        pass

                    self.current_pool = None
                    if pool is not None:
                        try:
                            pool.terminate()
                            pool.join()
                        except Exception:
                            pass
                    try:
                        manager.shutdown()
                    except Exception:
                        pass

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
            uncached_keys = {item["id"]: item.get("cache_key") for item in uncached}

            with ThreadPoolExecutor(max_workers=num_threads) as executor:
                futures = {
                    executor.submit(_rebuild_article_chunk, chunk, cached_lemmas, do_lemma, do_pos): chunk
                    for chunk in chunks
                }
                for future in as_completed(futures):
                    chunk_results = future.result()
                    for row_idx, row_dict, url, tags_json in chunk_results:
                        new_data_list[row_idx] = row_dict
                        ck = uncached_keys.get(row_idx)
                        if ck and tags_json:
                            db_records.append((tags_json, ck))
                        completed += 1

                    if progress_cb:
                        progress_cb(50 + (completed / len(uncached) * 50))

            if db_records:
                self.logger(f"Writing {len(db_records)} article tags to DB...")
                database.update_article_tags_batch(db_records, mode="fast")

        else:
            progress_cb(100.0)

        lem_state = {
            "text_role": "tagged",
            "processing_state": "lemmatized" if do_lemma else "pos_tagged",
            "producer": "lemmatizer",
        }
        cd_var = find_corpus_variable(list(corpus.domain.metas), [CONFIGDATA_META])
        updated_rows = []
        for idx, d in enumerate(new_data_list):
            existing_cd = corpus[idx, cd_var] if cd_var is not None else None
            cd_json = merge_configdata(existing_cd, step="lemmatizer", state=lem_state)
            if isinstance(d, dict):
                updated_rows.append({
                    "tagged_content": d.get("tagged_content", "[]"),
                    CONFIGDATA_META: cd_json,
                })
            else:
                updated_rows.append({"tagged_content": "[]", CONFIGDATA_META: cd_json})
        self.logger("Processing complete. Preserving schema and updating corpus...")
        return rebuild_corpus_preserving_schema(corpus, updated_rows)
