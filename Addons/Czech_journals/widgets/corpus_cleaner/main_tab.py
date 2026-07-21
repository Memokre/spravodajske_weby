import os
import threading
import numpy as np
import unicodedata
import re
from PyQt5.QtWidgets import QWidget, QHBoxLayout, QPushButton, QMessageBox
from PyQt5.QtCore import Qt
from Orange.widgets import gui

class MainTab(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent = parent
        self.main_layout = QHBoxLayout() 
        self.main_layout.setSpacing(10)
        self.setLayout(self.main_layout)
        
        self.apply_btn = None 
        self._setup_ui()
        
        self.mark_dirty() 

    def _setup_ui(self):
        col1 = gui.widgetBox(self, "Text Processing")
        gui.checkBox(col1, self.parent, "do_lemmatize", "Enable Lemmatization", callback=self.mark_dirty)
        
        gui.separator(col1, height=10) 
        
        gui.radioButtons(col1, self.parent, "case_transform", 
                         btnLabels=["lowercase", "UPPERCASE"],
                         callback=self.mark_dirty)
        
        col1.layout().addStretch(1)
        
        gui.separator(col1, height=5)
        
        download_box = gui.hBox(col1)
        self.download_btn = gui.button(download_box, self, "Redownload Models", callback=self.on_redownload_click)
        
        self.help_btn = QPushButton("?", self)
        self.help_btn.setFixedSize(20, 20)
        self.help_btn.setToolTip("Click for instructions on fixing permission errors.")
        self.help_btn.setStyleSheet("""
            QPushButton {
                border-radius: 10px;
                background-color: #e0e0e0;
                color: #555;
                font-weight: bold;
                border: 1px solid #ccc;
            }
            QPushButton:hover { background-color: #d0d0d0; }
        """)
        self.help_btn.clicked.connect(self.show_help_msg)
        download_box.layout().addWidget(self.help_btn)

        col2 = gui.widgetBox(self, "Filter Words (POS)")
        gui.checkBox(col2, self.parent, "keep_nouns", "Nouns (NOUN)", callback=self.mark_dirty)
        gui.checkBox(col2, self.parent, "keep_verbs", "Verbs (VERB)", callback=self.mark_dirty)
        gui.checkBox(col2, self.parent, "keep_adj", "Adjectives (ADJ)", callback=self.mark_dirty)
        gui.checkBox(col2, self.parent, "keep_adv", "Adverbs (ADV)", callback=self.mark_dirty)
        
        # HIGHLIGHTING CHANGE: Kept the vertical separator but removed horizontal spacing to align left
        gui.separator(col2, height=10)
        gui.checkBox(col2, self.parent, "keep_propn", "Proper Nouns (PROPN)", callback=self.mark_dirty)
        
        col2.layout().addStretch(1)

        col3_box = gui.widgetBox(self, "Constraints & Control")
        
        r1 = gui.hBox(col3_box)
        gui.checkBox(r1, self.parent, "min_len_active", "Min Word Length", callback=self.update_spin_states)
        self.spin_min = gui.spin(r1, self.parent, "min_length", minv=1, maxv=50, callback=self.mark_dirty)
        
        r2 = gui.hBox(col3_box)
        gui.checkBox(r2, self.parent, "max_len_active", "Max Word Length", callback=self.update_spin_states)
        self.spin_max = gui.spin(r2, self.parent, "max_length", minv=1, maxv=50, callback=self.mark_dirty)

        col3_box.layout().addStretch(1)
        
        self.apply_btn = gui.button(col3_box, self, "Apply Changes", callback=self.on_apply_click)
        self.apply_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50; 
                color: white; 
                font-weight: bold;
                border-radius: 4px;
                padding: 8px;
            }
            QPushButton:hover { background-color: #45a049; }
        """)

        self.main_layout.addWidget(col1)
        self.main_layout.addWidget(col2)
        self.main_layout.addWidget(col3_box)
        
        self.update_spin_states()

    def update_spin_states(self):
        min_active = getattr(self.parent, "min_len_active", False)
        max_active = getattr(self.parent, "max_len_active", False)
        
        if hasattr(self, 'spin_min'):
            self.spin_min.setEnabled(min_active)
        if hasattr(self, 'spin_max'):
            self.spin_max.setEnabled(max_active)
            
        self.mark_dirty()

    def show_help_msg(self):
        QMessageBox.information(self, "Help", 
            "If encountering permission denied error on stanza/resources:\n\n"
            "1. Close Orange.\n"
            "2. Delete the 'stanza_resources' folder in your user directory.\n"
            "3. Restart Orange and press the 'Redownload Models' button.")

    def mark_dirty(self):
        if self.apply_btn:
            self.apply_btn.setEnabled(True)
            self.apply_btn.setText("Apply Changes")
            self.apply_btn.setStyleSheet("""
                QPushButton {
                    background-color: #4CAF50; 
                    color: white; 
                    font-weight: bold;
                    border-radius: 4px;
                    padding: 8px;
                }
                QPushButton:hover { background-color: #45a049; }
            """)

    def mark_clean(self):
        if self.apply_btn:
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("Applied")
            self.apply_btn.setStyleSheet("""
                QPushButton {
                    background-color: #FF9800; 
                    color: white; 
                    font-weight: bold;
                    border-radius: 4px;
                    padding: 8px;
                }
                QPushButton:disabled {
                    background-color: #FF9800;
                    color: white;
                    opacity: 0.8;
                }
            """)

    def on_apply_click(self):
        self.mark_clean()
        self.parent.start_cleaning()

    def on_redownload_click(self):
        self.download_btn.setEnabled(False)
        self.download_btn.setText("Downloading...")
        def run_background_download():
            try:
                import stanza
                res_dir = os.path.expanduser('~/stanza_resources')
                stanza.download('cs', dir=res_dir)
            except Exception as e: 
                print(f"Stanza download error: {e}")
            finally:
                self.download_btn.setEnabled(True)
                self.download_btn.setText("Redownload Models")
        threading.Thread(target=run_background_download, daemon=True).start()

    def perform_cleaning_logic(self, corpus, settings, progress_cb):
        try:
            import stanza
            from Addons.Czech_journals import funcs
        except ImportError as e:
            raise Exception(f"Failed to import required modules (stanza or funcs). {e}")

        lang = 'cs'
        res_dir = os.path.expanduser('~/stanza_resources')
        if not os.path.exists(os.path.join(res_dir, lang)):
            try: 
                stanza.download(lang, dir=res_dir)
            except Exception as e: 
                raise Exception(f"Failed to download Stanza models automatically. Error: {e}")

        pos_keys = ["keep_nouns", "keep_verbs", "keep_adj", "keep_propn", "keep_adv"]
        has_pos_filter = any(settings.get(k, False) for k in pos_keys)
        procs = 'tokenize,lemma,pos' if has_pos_filter else 'tokenize,lemma'
        
        try:
            nlp = stanza.Pipeline(lang=lang, dir=res_dir, processors=procs, use_gpu=False, verbose=False, download_method=None)
        except TypeError:
            try:
                nlp = stanza.Pipeline(lang=lang, dir=res_dir, processors=procs, use_gpu=False, verbose=False)
            except Exception as e:
                raise Exception(f"Failed to load Stanza Pipeline: {e}\nTry deleting '{res_dir}' and redownloading.")
        except Exception as e:
            raise Exception(f"Failed to load Stanza Pipeline: {e}\nTry deleting '{res_dir}' and redownloading.")

        allowed = []
        if settings.get("keep_nouns"): allowed.append('NOUN')
        if settings.get("keep_verbs"): allowed.append('VERB')
        if settings.get("keep_adj"): allowed.append('ADJ')
        if settings.get("keep_propn"): allowed.append('PROPN')
        if settings.get("keep_adv"): allowed.append('ADV')

        def clean_text(text):
            if not text or not isinstance(text, str): 
                return ""
            if "\\" in text:
                try: 
                    text = text.encode('utf-8').decode('unicode-escape')
                except: 
                    pass
            text = unicodedata.normalize('NFKC', text)
            
            doc = nlp(text)
            words = []
            for sent in doc.sentences:
                for w in sent.words:
                    raw_token = w.text or ""
                    clean_token = re.sub(r'[^\w\s]', '', raw_token).strip()

                    lemma_val = w.lemma if w.lemma is not None else clean_token 
                    token = lemma_val if settings.get("do_lemmatize") else clean_token
                    
                    token = re.sub(r'[^\w\s]', '', token).strip()
                    
                    c_transform = int(settings.get("case_transform", 0))
                    if c_transform == 0: 
                        token = token.lower()
                    elif c_transform == 1: 
                        token = token.upper()

                    t_len = len(token)
                    if t_len == 0: 
                        continue

                    if settings.get("min_len_active", False):
                        if t_len < int(settings.get("min_length", 0)):
                            continue
                            
                    if settings.get("max_len_active", False):
                        if t_len > int(settings.get("max_length", 999)):
                            continue

                    if has_pos_filter and w.upos not in allowed:
                        continue

                    words.append(token)
            return " ".join(words)

        new_data_list = []
        total = len(corpus)
        for i, example in enumerate(corpus):
            row_dict = {m.name: example[m] for m in corpus.domain.metas}
            original_text = str(row_dict.get('full_content', ""))
            row_dict['full_content'] = clean_text(original_text)
            for k, v in row_dict.items():
                if isinstance(v, np.float64): 
                    row_dict[k] = float(v)
            new_data_list.append(row_dict)
            progress_cb((i + 1) / total * 100)

        return funcs.transform_to_corpus(new_data_list)