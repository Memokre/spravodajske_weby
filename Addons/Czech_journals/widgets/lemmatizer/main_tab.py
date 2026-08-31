import os
import json
import time
import socket
import urllib.request
import multiprocessing as mp
from concurrent.futures import ThreadPoolExecutor

from Addons.Czech_journals.utils import funcs, database
from Addons.Czech_journals.widgets.lemmatizer.lemmatizer_worker import init_worker, process_line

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
        # SAFELY check and download stanza models without loading PyTorch into Orange GUI
        checker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stanza_checker.py")
        import subprocess
        import sys
        
        self.logger("Verifying Stanza environment in a safe subprocess...")
        try:
            process = subprocess.Popen([sys.executable, checker_script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            stdout, stderr = process.communicate()
            
            if "ERROR_IMPORT" in stdout:
                raise Exception("Failed to import stanza. Is it installed?")
            elif "ERROR_DOWNLOAD" in stdout:
                raise Exception(f"Failed to download Stanza models. Subprocess error: {stdout} {stderr}")
            elif "DOWNLOADING" in stdout:
                self.logger("Downloaded missing Stanza models.")
            else:
                self.logger("Stanza models exist locally.")
        except Exception as e:
            raise Exception(f"Stanza environment check failed: {str(e)}")

        do_lemma = settings.get("do_lemma", True)
        is_multi = settings.get("is_multi", False)
        num_threads = settings.get("num_threads", 1) if is_multi else 1

        total = len(corpus)
        self.logger(f"Processing {total} articles (Multithread: {is_multi}, Workers: {num_threads})...")
        
        new_data_list = [None] * total
        uncached = []
        
        for i, example in enumerate(corpus):
            row_dict = {m.name: example[m] for m in corpus.domain.metas}
            original_text = str(row_dict.get('full_content', ""))
            url = str(row_dict.get('url', ""))
            tagged_json_str = str(row_dict.get('tagged_content', ""))
            
            if not tagged_json_str or tagged_json_str == "None" or len(tagged_json_str.strip()) == 0:
                uncached.append({"id": i, "text": original_text, "url": url, "row_dict": row_dict})
            else:
                final_tokens = []
                is_valid = False
                try:
                    parsed = json.loads(tagged_json_str)
                    if isinstance(parsed, list) and len(parsed) > 0:
                        is_valid = True
                        for tok in parsed:
                            if not isinstance(tok, dict): 
                                is_valid = False
                                break
                            w = tok.get("w", "")
                            l = tok.get("l", w)
                            p = tok.get("p", "")
                            n = tok.get("n", "O")
                            target = l if do_lemma else w
                            final_tokens.append({"t": target, "p": p, "n": n})
                except Exception:
                    is_valid = False
                
                if not is_valid:
                    uncached.append({"id": i, "text": original_text, "url": url, "row_dict": row_dict})
                else:
                    row_dict['tagged_content'] = json.dumps(final_tokens, ensure_ascii=False)
                    new_data_list[i] = row_dict
                
        self.logger(f"Found {total - len(uncached)} cached articles. {len(uncached)} remaining.")
        
        if uncached:
            temp_in = os.path.join(os.path.dirname(__file__), "temp_input.jsonl")
            temp_out = os.path.join(os.path.dirname(__file__), "temp_output.jsonl")
            
            with open(temp_in, 'w', encoding='utf-8') as f:
                for item in uncached:
                    f.write(json.dumps({"id": item["id"], "text": item["text"]}) + "\n")
                    
            def line_generator():
                with open(temp_in, 'r', encoding='utf-8') as f:
                    for line in f: yield line
            
            self.logger("Spawning worker processes...")
            
            manager = mp.Manager()
            log_queue = manager.Queue()
            worker_id_map = {}
            
            count = 0
            with open(temp_out, 'w', encoding='utf-8') as out_f:
                pool = mp.Pool(processes=num_threads, initializer=init_worker, initargs=(log_queue,))
                self.current_pool = pool
                try:
                    async_results = []
                    for line in line_generator():
                        async_results.append(pool.apply_async(process_line, (line,)))
                    
                    last_log_time = time.time()
                    
                    while async_results:
                        while not log_queue.empty():
                            try:
                                log_data = log_queue.get_nowait()
                                pid = log_data["pid"]
                                msg = log_data["msg"]
                                if pid not in worker_id_map:
                                    worker_id_map[pid] = len(worker_id_map) + 1
                                self.logger(f"[WORKER {worker_id_map[pid]}] {msg}")
                            except Exception:
                                break
                                
                        if self.should_stop_check():
                            self.logger("Process aborted.")
                            return None
                            
                        not_ready = []
                        for r in async_results:
                            if r.ready():
                                try:
                                    result_json = r.get()
                                except Exception as e:
                                    self.logger(f"Worker Error: {e}")
                                    result_json = None
                                    
                                if result_json:
                                    out_f.write(result_json + '\n')
                                    out_f.flush()
                                    
                                    try: result_data = json.loads(result_json)
                                    except Exception: result_data = {}
                                        
                                    if not isinstance(result_data, dict): result_data = {}
                                        
                                    row_idx = result_data.get("id", -1)
                                    if row_idx == -1: continue
                                        
                                    tags = result_data.get("tags", [])
                                    if not isinstance(tags, list): tags = []
                                    
                                    target_item = next(item for item in uncached if item["id"] == row_idx)
                                    url = target_item["url"]
                                    row_dict = target_item["row_dict"]
                                    
                                    original_tags_json = json.dumps(tags, ensure_ascii=False)
                                    if url:
                                        database.update_article_tags(url, original_tags_json)
                                        
                                    final_tokens = []
                                    for tok in tags:
                                        if not isinstance(tok, dict): continue
                                        w = tok.get("w", "")
                                        l = tok.get("l", w)
                                        p = tok.get("p", "")
                                        n = tok.get("n", "O")
                                        target = l if do_lemma else w
                                        final_tokens.append({"t": target, "p": p, "n": n})
                                        
                                    row_dict['tagged_content'] = json.dumps(final_tokens, ensure_ascii=False)
                                    new_data_list[row_idx] = row_dict
                                    
                                    count += 1
                                    
                                    current_time = time.time()
                                    if current_time - last_log_time >= 5.0 or count == len(uncached):
                                        self.logger(f"Lemmatized article {count} / {len(uncached)}")
                                        last_log_time = current_time
                                        
                                    progress_cb(((total - len(uncached) + count) / total) * 100)
                            else:
                                not_ready.append(r)
                            
                        async_results = not_ready
                        time.sleep(0.05)
                        
                except Exception as e:
                    if self.should_stop_check():
                        self.logger("Process aborted.")
                        return None
                    else:
                        raise e
                finally:
                    try: pool.terminate()
                    except: pass
                    self.current_pool = None
            
            try:
                os.remove(temp_in)
                os.remove(temp_out)
            except Exception: pass
        else:
            progress_cb(100.0)

        new_data_list = [d for d in new_data_list if d is not None]
        self.logger("Processing complete. Transforming to corpus...")
        return funcs.transform_to_corpus(new_data_list)
