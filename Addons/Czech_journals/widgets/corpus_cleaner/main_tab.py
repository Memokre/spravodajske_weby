import json
import numpy as np
import datetime
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QPushButton, QMessageBox, QVBoxLayout, QGroupBox, QCheckBox, QRadioButton, QSpinBox, QLabel, QTextEdit
from AnyQt.QtCore import Qt
from Orange.widgets import gui
from Addons.Czech_journals.utils import funcs
from Addons.Czech_journals.widgets.common.style import P

class MainTab(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.parent_widget = parent
        
        main_layout = QHBoxLayout()
        main_layout.setAlignment(Qt.AlignTop)
        self.setLayout(main_layout)
        
        # Text Processing Group
        text_group = QGroupBox("Text Processing")
        text_layout = QVBoxLayout()
        text_group.setLayout(text_layout)
        
        self.rb_original = QRadioButton("Original")
        self.rb_lower = QRadioButton("lowercase")
        self.rb_lower.setChecked(True)
        self.rb_upper = QRadioButton("UPPERCASE")
        text_layout.addWidget(self.rb_original)
        text_layout.addWidget(self.rb_lower)
        text_layout.addWidget(self.rb_upper)
        
        text_layout.addSpacing(10)
        
        min_layout = QHBoxLayout()
        self.chk_min_len = QCheckBox("Min Word Length")
        self.chk_min_len.setChecked(True)
        self.spin_min_len = QSpinBox()
        self.spin_min_len.setRange(1, 20)
        self.spin_min_len.setValue(4)
        min_layout.addWidget(self.chk_min_len)
        min_layout.addWidget(self.spin_min_len)
        text_layout.addLayout(min_layout)
        
        max_layout = QHBoxLayout()
        self.chk_max_len = QCheckBox("Max Word Length")
        self.chk_max_len.setChecked(True)
        self.spin_max_len = QSpinBox()
        self.spin_max_len.setRange(1, 100)
        self.spin_max_len.setValue(6)
        max_layout.addWidget(self.chk_max_len)
        max_layout.addWidget(self.spin_max_len)
        text_layout.addLayout(max_layout)
        
        text_layout.addStretch(1)
        main_layout.addWidget(text_group)
        
        # POS Filtering Group
        filter_group = QGroupBox("Filter Words (POS)")
        filter_layout = QVBoxLayout()
        filter_group.setLayout(filter_layout)
        
        self.chk_noun = QCheckBox("Nouns (NOUN)")
        self.chk_verb = QCheckBox("Verbs (VERB)")
        self.chk_adj = QCheckBox("Adjectives (ADJ)")
        self.chk_adv = QCheckBox("Adverbs (ADV)")
        self.chk_propn = QCheckBox("Proper Nouns (PROPN)")
        
        self.chk_noun.setChecked(True)
        self.chk_verb.setChecked(True)
        self.chk_adj.setChecked(True)
        self.chk_propn.setChecked(True)
        
        for chk in [self.chk_noun, self.chk_verb, self.chk_adj, self.chk_adv]:
            filter_layout.addWidget(chk)
            
        filter_layout.addSpacing(10)
        filter_layout.addWidget(self.chk_propn)
        
        main_layout.addWidget(filter_group)
        
        left_panel_h = QHBoxLayout()
        left_panel_h.addWidget(text_group)
        left_panel_h.addWidget(filter_group)
        
        left_panel_v = QVBoxLayout()
        left_panel_v.addLayout(left_panel_h)
        
        self.apply_btn = QPushButton("Apply Filter")
        self.apply_btn.setStyleSheet("background-color: orange; color: white; font-weight: bold; padding: 10px;")
        self.apply_btn.clicked.connect(self.parent_widget.start_cleaning)
        left_panel_v.addWidget(self.apply_btn)
        
        main_layout.addLayout(left_panel_v, stretch=2)
        
        # Right Panel - Activity Log
        right_panel = QVBoxLayout()
        log_header = QHBoxLayout()
        header_lbl = QLabel("<b>ACTIVITY LOG</b>")
        header_lbl.setStyleSheet(f"color: {P.SLATE_500}; font-size: 9pt;")
        log_header.addWidget(header_lbl)
        log_header.addStretch()
        right_panel.addLayout(log_header)
        
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet(f"background-color: {P.SLATE_100}; color: {P.SLATE_800}; font-family: monospace;")
        right_panel.addWidget(self.log_text)
        
        main_layout.addLayout(right_panel, stretch=1)
        
    def append_log(self, text):
        from AnyQt.QtCore import QMetaObject, Qt, Q_ARG
        timestamp = datetime.datetime.now().strftime("[%H:%M:%S]")
        msg = f"{timestamp} {text}"
        QMetaObject.invokeMethod(self.log_text, "append", Qt.QueuedConnection, Q_ARG(str, msg))
        
    def get_settings(self):
        return {
            "use_original": self.rb_original.isChecked(),
            "use_lower": self.rb_lower.isChecked(),
            "keep_nouns": self.chk_noun.isChecked(),
            "keep_verbs": self.chk_verb.isChecked(),
            "keep_adj": self.chk_adj.isChecked(),
            "keep_adv": self.chk_adv.isChecked(),
            "keep_propn": self.chk_propn.isChecked(),
            "use_min_len": self.chk_min_len.isChecked(),
            "min_len": self.spin_min_len.value(),
            "use_max_len": self.chk_max_len.isChecked(),
            "max_len": self.spin_max_len.value(),
        }

    def perform_cleaning_logic(self, corpus, settings, progress_cb):
        self.append_log(f"Starting corpus cleaning (Settings: {settings})...")
        allowed_pos = []
        if settings.get("keep_nouns"): allowed_pos.append('NOUN')
        if settings.get("keep_verbs"): allowed_pos.append('VERB')
        if settings.get("keep_adj"): allowed_pos.append('ADJ')
        if settings.get("keep_adv"): allowed_pos.append('ADV')
        if settings.get("keep_propn"): allowed_pos.append('PROPN')
        
        use_lower = settings.get("use_lower", True)
        min_len = settings.get("min_len", 0) if settings.get("use_min_len") else 0
        max_len = settings.get("max_len", 999) if settings.get("use_max_len") else 999
        has_pos_filter = any(settings.get(k, False) for k in ["keep_nouns", "keep_verbs", "keep_adj", "keep_propn", "keep_adv"])

        new_data_list = []
        total = len(corpus)
        
        for i, example in enumerate(corpus):
            row_dict = {m.name: example[m] for m in corpus.domain.metas}
            
            tagged_json_str = str(row_dict.get('tagged_content', ""))
            original_text = str(row_dict.get('full_content', ""))
            
            final_words = []
            
            if tagged_json_str and tagged_json_str != "None" and tagged_json_str.strip():
                try:
                    parsed = json.loads(tagged_json_str)
                    if isinstance(parsed, list):
                        for tok in parsed:
                            if not isinstance(tok, dict): continue
                            target = tok.get('t', '')
                            pos = tok.get('p', '')
                            
                            if has_pos_filter and pos not in allowed_pos:
                                continue
                            
                            if min_len > 0 and len(target) < min_len:
                                continue
                            if max_len < 999 and len(target) > max_len:
                                continue
                                
                            final_words.append(target)
                except Exception:
                    # Fallback if json is corrupted
                    final_words = original_text.split()
            else:
                # If no tagged content, just use the original text split by spaces, without advanced filtering
                final_words = original_text.split()
                
            filtered_text = " ".join(final_words)
            if settings.get("use_original"):
                pass
            elif use_lower:
                filtered_text = filtered_text.lower()
            else:
                filtered_text = filtered_text.upper()
                
            row_dict['filtered_content'] = filtered_text
            
            for k, v in row_dict.items():
                if isinstance(v, np.float64): 
                    row_dict[k] = float(v)
                    
            new_data_list.append(row_dict)
            progress_cb((i + 1) / total * 100)

        self.append_log(f"Cleaning complete. Outputting {len(new_data_list)} cleaned articles.")
        return funcs.transform_to_corpus(new_data_list)