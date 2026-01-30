import os
import numpy as np
from PyQt5.QtWidgets import QWidget, QHBoxLayout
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
        
        # Initialize button state
        self.mark_dirty() 

    def _setup_ui(self):
        # --- Column 1: Text Processing ---
        col1 = gui.widgetBox(self, "Text Processing")
        gui.checkBox(col1, self.parent, "do_lemmatize", "Enable Lemmatization", callback=self.mark_dirty)
        
        gui.separator(col1, height=10) 
        
        # REMOVED "Keep Original"
        gui.radioButtons(col1, self.parent, "case_transform", 
                         btnLabels=["lowercase", "UPPERCASE"],
                         callback=self.mark_dirty)
        
        col1.layout().addStretch(1)
        
        gui.separator(col1, height=5)
        gui.checkBox(col1, self.parent, "check_updates", "Check for updates", 
                     tooltip="If checked, Stanza will check online for newer models. Keep unchecked for faster offline performance.",
                     callback=self.mark_dirty)

        # --- Column 2: POS Filtering ---
        col2 = gui.widgetBox(self, "Filter Words (POS)")
        gui.checkBox(col2, self.parent, "keep_nouns", "Nouns (NOUN)", callback=self.mark_dirty)
        gui.checkBox(col2, self.parent, "keep_verbs", "Verbs (VERB)", callback=self.mark_dirty)
        gui.checkBox(col2, self.parent, "keep_adj", "Adjectives (ADJ)", callback=self.mark_dirty)
        gui.checkBox(col2, self.parent, "keep_propn", "Proper Nouns (PROPN)", callback=self.mark_dirty)
        gui.checkBox(col2, self.parent, "keep_adv", "Adverbs (ADV)", callback=self.mark_dirty)
        col2.layout().addStretch(1)

        # --- Column 3: Constraints & Control ---
        col3_box = gui.widgetBox(self, "Constraints & Control")
        
        # Row 1: Min Length
        r1 = gui.hBox(col3_box)
        gui.checkBox(r1, self.parent, "min_len_active", "Min Word Length", callback=self.mark_dirty)
        gui.spin(r1, self.parent, "min_length", minv=1, maxv=50, checked='min_len_active', callback=self.mark_dirty)
        
        # Row 2: Max Length
        r2 = gui.hBox(col3_box)
        gui.checkBox(r2, self.parent, "max_len_active", "Max Word Length", callback=self.mark_dirty)
        gui.spin(r2, self.parent, "max_length", minv=1, maxv=50, checked='max_len_active', callback=self.mark_dirty)

        col3_box.layout().addStretch(1)
        
        # Apply Button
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

    def mark_dirty(self):
        """Enable the button and turn it GREEN (Ready to apply)."""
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
        """Disable the button and turn it ORANGE (Applied/Current)."""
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

    def perform_cleaning_logic(self, corpus, settings, progress_cb):
        try:
            import stanza
            from Addons.Czech_journals import funcs
        except ImportError:
            return corpus

        lang = 'cs'
        
        model_exists = os.path.exists(os.path.expanduser(f'~/stanza_resources/{lang}'))
        
        if not model_exists:
            print("Model not found locally. Downloading Stanza 'cs' model...")
            stanza.download(lang)
            
        elif settings.get("check_updates", False):
            print("User requested update check. Connecting to Stanza servers...")
            stanza.download(lang)

        has_pos_filter = any([settings["keep_nouns"], settings["keep_verbs"], settings["keep_adj"]])
        procs = 'tokenize,lemma,pos' if has_pos_filter else 'tokenize,lemma'
        
        try:
            nlp = stanza.Pipeline(
                lang=lang, 
                processors=procs, 
                use_gpu=False, 
                verbose=False, 
                download_method=None
            )
        except TypeError:
            nlp = stanza.Pipeline(lang=lang, processors=procs, use_gpu=False, verbose=False)

        allowed = []
        if settings["keep_nouns"]: allowed.append('NOUN')
        if settings["keep_verbs"]: allowed.append('VERB')
        if settings["keep_adj"]: allowed.append('ADJ')
        if settings["keep_propn"]: allowed.append('PROPN')
        if settings["keep_adv"]: allowed.append('ADV')

        def clean_text(text):
            if not text or not isinstance(text, str): return ""
            doc = nlp(text)
            words = []
            for sent in doc.sentences:
                for w in sent.words:
                    if not has_pos_filter or w.upos in allowed:
                        token = w.lemma if settings["do_lemmatize"] else w.text
                        
                        # Simplified case logic (0=lower, 1=upper)
                        if settings["case_transform"] == 0: token = token.lower()
                        elif settings["case_transform"] == 1: token = token.upper()
                        
                        t_len = len(token)
                        
                        if settings["min_len_active"]:
                            try: min_v = int(settings["min_length"])
                            except: min_v = 0
                            if t_len < min_v: continue

                        if settings.get("max_len_active", False):
                            try: max_v = int(settings["max_length"])
                            except: max_v = 999
                            if t_len > max_v: continue

                        words.append(token)
            return " ".join(words)

        new_data_list = []
        total = len(corpus)
        
        for i, example in enumerate(corpus):
            row_dict = {m.name: example[m] for m in corpus.domain.metas}
            original_text = str(row_dict.get('full_content', ""))
            row_dict['full_content'] = clean_text(original_text)
            
            for k, v in row_dict.items():
                if isinstance(v, np.float64): row_dict[k] = float(v)

            new_data_list.append(row_dict)
            progress_cb((i + 1) / total * 100)

        return funcs.transform_to_corpus(new_data_list)