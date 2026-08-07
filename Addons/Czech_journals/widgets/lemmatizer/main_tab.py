import os
import json
import time
import socket
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QCheckBox, QSpinBox, QTextEdit, QLabel
from PyQt5.QtCore import Qt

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

class MainTab(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent_widget = parent
        
        main_layout = QHBoxLayout()
        self.setLayout(main_layout)
        
        # Left Panel - Settings
        left_panel = QVBoxLayout()
        left_panel.setAlignment(Qt.AlignTop)
        
        self.chk_lemma = QCheckBox("LEMMATIZATION")
        self.chk_lemma.setChecked(True)
        self.chk_lemma.setStyleSheet("font-weight: bold; font-size: 14px; padding: 5px;")
        left_panel.addWidget(self.chk_lemma)
        self.chk_lemma.stateChanged.connect(self.on_settings_changed)
        
        self.chk_autorun = QCheckBox("AUTO RUN")
        self.chk_autorun.setChecked(True)
        self.chk_autorun.setStyleSheet("font-weight: bold; font-size: 14px; padding: 5px;")
        self.chk_autorun.stateChanged.connect(self.on_settings_changed)
        left_panel.addWidget(self.chk_autorun)
        
        multi_layout = QVBoxLayout()
        multi_layout.setContentsMargins(0, 0, 0, 0)
        
        self.chk_multi = QCheckBox("MULTITHREAD")
        self.chk_multi.setChecked(False)
        self.chk_multi.setStyleSheet("font-weight: bold; font-size: 14px; padding: 5px;")
        self.chk_multi.stateChanged.connect(self.toggle_multithread)
        self.chk_multi.stateChanged.connect(self.on_settings_changed)
        
        thread_layout = QHBoxLayout()
        thread_layout.setContentsMargins(25, 0, 0, 0) # Indent slightly
        
        self.spin_threads = QSpinBox()
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setValue(2)
        self.spin_threads.setVisible(False)
        self.spin_threads.valueChanged.connect(self.on_settings_changed)
        
        self.lbl_threads = QLabel("THREADS")
        self.lbl_threads.setStyleSheet("color: #666; font-size: 11px; font-weight: bold;")
        self.lbl_threads.setVisible(False)
        
        thread_layout.addWidget(self.spin_threads)
        thread_layout.addWidget(self.lbl_threads)
        thread_layout.addStretch(1)
        
        multi_layout.addWidget(self.chk_multi)
        multi_layout.addLayout(thread_layout)
        
        left_panel.addLayout(multi_layout)
        
        left_panel.addStretch(1)
        main_layout.addLayout(left_panel, stretch=1)
        
        # Right Panel - Debug Log
        right_panel = QVBoxLayout()
        log_header = QHBoxLayout()
        header_lbl = QLabel("<b>ACTIVITY LOG</b>")
        header_lbl.setStyleSheet("color: #666; font-size: 9pt;")
        log_header.addWidget(header_lbl)
        log_header.addStretch()
        right_panel.addLayout(log_header)
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet("background-color: #f4f4f4; color: #333; font-family: monospace;")
        right_panel.addWidget(self.log_text)
        main_layout.addLayout(right_panel, stretch=2)
        
        self.check_internet_and_models()

    def append_log(self, text):
        from PyQt5.QtCore import QMetaObject, Qt, Q_ARG
        # Use invokeMethod to ensure thread-safe UI updates
        QMetaObject.invokeMethod(self.log_text, "append", Qt.QueuedConnection, Q_ARG(str, text))

    def on_settings_changed(self):
        if hasattr(self.parent_widget, "on_settings_changed"):
            self.parent_widget.on_settings_changed()

    def toggle_multithread(self, state):
        is_visible = self.chk_multi.isChecked()
        self.spin_threads.setVisible(is_visible)
        self.lbl_threads.setVisible(is_visible)

    def check_internet_and_models(self):
        self.append_log("Initializing widget...")
        lang = 'cs'
        res_dir = os.path.expanduser('~/stanza_resources')
        model_path = os.path.join(res_dir, lang)
        
        if os.path.exists(model_path):
            self.append_log("Stanza models found locally.")
        else:
            self.append_log(f"Models NOT found at {res_dir}.")
            # Check internet connection
            try:
                urllib.request.urlopen('http://google.com', timeout=3)
                self.append_log("Internet connection detected. Models will be downloaded automatically when started.")
            except Exception:
                self.append_log("WARNING: No internet connection available! Please connect to the internet to download Stanza models, or the widget will fail.")



    def perform_lemmatization(self, corpus, progress_cb):
        try:
            import stanza
            import multiprocessing as mp
            from Addons.Czech_journals import funcs, database
            from Addons.Czech_journals.widgets.lemmatizer.lemmatizer_worker import init_worker, process_line
        except ImportError as e:
            self.append_log(f"Import Error: {e}")
            raise Exception(f"Failed to import required modules. {e}")

        self.append_log("Starting lemmatization process...")
        lang = 'cs'
        res_dir = os.path.expanduser('~/stanza_resources')
        _clear_stanza_locks(res_dir)
        
        if not os.path.exists(os.path.join(res_dir, lang)):
            self.append_log("Downloading Stanza models... this may take a while.")
            try: 
                stanza.download(lang, model_dir=res_dir)
                self.append_log("Download complete.")
            except Exception as e: 
                self.append_log(f"Download failed: {e}")
                raise Exception(f"Failed to download Stanza models automatically. Error: {e}")

        do_lemma = self.chk_lemma.isChecked()
        is_multi = self.chk_multi.isChecked()
        num_threads = self.spin_threads.value() if is_multi else 1

        total = len(corpus)
        self.append_log(f"Processing {total} articles (Multithread: {is_multi}, Workers: {num_threads})...")
        
        new_data_list = [None] * total
        uncached = []
        
        # Step 1: Separate cached vs uncached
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
                            target = l if do_lemma else w
                            final_tokens.append({"t": target, "p": p})
                except Exception:
                    is_valid = False
                
                if not is_valid:
                    # If corrupted, re-process it
                    uncached.append({"id": i, "text": original_text, "url": url, "row_dict": row_dict})
                else:
                    row_dict['tagged_content'] = json.dumps(final_tokens)
                    row_dict['full_content'] = " ".join([tok["t"] for tok in final_tokens])
                    new_data_list[i] = row_dict
                
        self.append_log(f"Found {total - len(uncached)} cached articles. {len(uncached)} remaining to process.")
        
        # Step 2: Process uncached using multiprocessing
        if uncached:
            temp_in = os.path.join(os.path.dirname(__file__), "temp_input.jsonl")
            temp_out = os.path.join(os.path.dirname(__file__), "temp_output.jsonl")
            
            # Write uncached to disk
            with open(temp_in, 'w', encoding='utf-8') as f:
                for item in uncached:
                    f.write(json.dumps({"id": item["id"], "text": item["text"]}) + "\n")
                    
            def line_generator():
                with open(temp_in, 'r', encoding='utf-8') as f:
                    for line in f:
                        yield line
            
            self.append_log("Spawning worker processes...")
            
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
                    
                    while async_results:
                        # Drain the worker log queue
                        while not log_queue.empty():
                            try:
                                log_data = log_queue.get_nowait()
                                pid = log_data["pid"]
                                msg = log_data["msg"]
                                if pid not in worker_id_map:
                                    worker_id_map[pid] = len(worker_id_map) + 1
                                self.append_log(f"[WORKER {worker_id_map[pid]}] {msg}")
                            except Exception:
                                break
                                
                        if getattr(self, 'should_stop', False):
                            self.append_log("Process aborted by user setting changes.")
                            return None
                            
                        # Process ready results
                        not_ready = []
                        for r in async_results:
                            if r.ready():
                                try:
                                    result_json = r.get()
                                except Exception as e:
                                    self.append_log(f"Worker Error: {e}")
                                    result_json = None
                                    
                                if result_json:
                                    out_f.write(result_json + '\n')
                                    out_f.flush()
                                    
                                    # Update UI state and database
                                    try:
                                        result_data = json.loads(result_json)
                                    except Exception:
                                        result_data = {}
                                        
                                    if not isinstance(result_data, dict):
                                        result_data = {}
                                        
                                    row_idx = result_data.get("id", -1)
                                    if row_idx == -1:
                                        continue
                                        
                                    tags = result_data.get("tags", [])
                                    if not isinstance(tags, list):
                                        tags = []
                                    
                                    # Find original url and row_dict
                                    target_item = next(item for item in uncached if item["id"] == row_idx)
                                    url = target_item["url"]
                                    row_dict = target_item["row_dict"]
                                    
                                    # Cache original Stanza JSON to database (w, l, p)
                                    original_tags_json = json.dumps(tags)
                                    if url:
                                        database.update_article_tags(url, original_tags_json)
                                        
                                    # Format for Corpus based on Checkbox (t, p)
                                    final_tokens = []
                                    for tok in tags:
                                        if not isinstance(tok, dict): continue
                                        w = tok.get("w", "")
                                        l = tok.get("l", w)
                                        p = tok.get("p", "")
                                        target = l if do_lemma else w
                                        final_tokens.append({"t": target, "p": p})
                                        
                                    row_dict['tagged_content'] = json.dumps(final_tokens)
                                    row_dict['full_content'] = " ".join([tok["t"] for tok in final_tokens])
                                    new_data_list[row_idx] = row_dict
                                    
                                    count += 1
                                    
                                    # Show total processed explicitly as requested
                                    if count % 10 == 0 or count == len(uncached):
                                        self.append_log(f"Lemmatized article {count} / {len(uncached)}")
                                        
                                    progress_cb(((total - len(uncached) + count) / total) * 100)
                            else:
                                not_ready.append(r)
                            
                        async_results = not_ready
                        time.sleep(0.05)
                        
                except Exception as e:
                    if getattr(self, 'should_stop', False):
                        self.append_log("Process aborted by user setting changes.")
                        return None
                    else:
                        raise e
                finally:
                    try:
                        pool.terminate()
                    except:
                        pass
                    self.current_pool = None
            
            # Cleanup
            try:
                os.remove(temp_in)
                os.remove(temp_out)
            except Exception:
                pass
        else:
            progress_cb(100.0)

        # Filter out any articles that completely failed to process and remained None
        original_len = len(new_data_list)
        new_data_list = [d for d in new_data_list if d is not None]
        
        print(f"--- DEBUG LEMMATIZER ---")
        print(f"Original length: {original_len}")
        print(f"Filtered length (without None): {len(new_data_list)}")
        print(f"Number of None elements dropped: {original_len - len(new_data_list)}")
        
        self.append_log("Processing complete. Transforming to corpus...")
        return funcs.transform_to_corpus(new_data_list)
