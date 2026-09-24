from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QCheckBox, QDialog, QFrame, QLabel, QScrollArea
)
from AnyQt.QtCore import Qt, pyqtSignal, QPoint

POS_COLORS = {
    "NOUN": "#2563eb",
    "VERB": "#059669",
    "ADJ": "#d97706",
    "ADV": "#7c3aed",
    "PROPN": "#4f46e5",
    "NUM": "#0891b2",
    "PRON": "#db2777",
    "DET": "#0d9488",
    "ADP": "#64748b",
    "AUX": "#10b981",
    "CCONJ": "#ea580c",
    "SCONJ": "#c026d3",
    "PART": "#e11d48",
    "INTJ": "#f59e0b",
    "PUNCT": "#94a3b8",
    "SYM": "#a855f7",
    "X": "#6b7280"
}

POS_LABELS = {
    "NOUN": "Noun",
    "VERB": "Verb",
    "ADJ": "Adjective",
    "ADV": "Adverb",
    "PROPN": "Proper Noun",
    "NUM": "Numeral",
    "PRON": "Pronoun",
    "DET": "Determiner",
    "ADP": "Preposition",
    "AUX": "Auxiliary",
    "CCONJ": "Coord. Conj.",
    "SCONJ": "Subord. Conj.",
    "PART": "Particle",
    "INTJ": "Interjection",
    "PUNCT": "Punctuation",
    "SYM": "Symbol",
    "X": "Other"
}

class PosTagTogglePopup(QDialog):
    selectionChanged = pyqtSignal(list)

    def __init__(self, options, selected, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.options = options
        self.checkboxes = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        frame = QFrame(self)
        frame.setStyleSheet("""
            QFrame {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
            }
        """)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(8, 8, 8, 8)
        frame_layout.setSpacing(6)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        btn_all = QPushButton("ALL")
        btn_all.setStyleSheet("""
            QPushButton {
                padding: 3px 8px;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                background-color: #f1f5f9;
                color: #334155;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #e2e8f0; }
        """)
        btn_all.clicked.connect(self._select_all)
        btn_row.addWidget(btn_all)

        btn_none = QPushButton("NONE")
        btn_none.setStyleSheet("""
            QPushButton {
                padding: 3px 8px;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                background-color: #f1f5f9;
                color: #334155;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #e2e8f0; }
        """)
        btn_none.clicked.connect(self._select_none)
        btn_row.addWidget(btn_none)

        frame_layout.addLayout(btn_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        if len(self.options) > 8:
            scroll.setFixedHeight(260)

        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 4, 4, 4)
        scroll_layout.setSpacing(5)

        for opt in self.options:
            item_row = QHBoxLayout()
            item_row.setContentsMargins(2, 2, 2, 2)
            item_row.setSpacing(6)

            dot = QLabel()
            dot.setFixedSize(10, 10)
            hex_c = POS_COLORS.get(opt, "#64748b")
            dot.setStyleSheet(f"background-color: {hex_c}; border-radius: 5px;")
            item_row.addWidget(dot)

            label_text = f"{opt} ({POS_LABELS[opt]})" if opt in POS_LABELS else opt
            cb = QCheckBox(label_text)
            cb.setStyleSheet("font-size: 12px; color: #1e293b; font-weight: 500;")
            cb.setChecked(opt in selected)
            cb.stateChanged.connect(self._emit_change)
            item_row.addWidget(cb)
            item_row.addStretch()

            self.checkboxes[opt] = cb
            scroll_layout.addLayout(item_row)

        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        frame_layout.addWidget(scroll)

        layout.addWidget(frame)

    def _select_all(self):
        for cb in self.checkboxes.values():
            cb.blockSignals(True)
            cb.setChecked(True)
            cb.blockSignals(False)
        self._emit_change()

    def _select_none(self):
        for cb in self.checkboxes.values():
            cb.blockSignals(True)
            cb.setChecked(False)
            cb.blockSignals(False)
        self._emit_change()

    def _emit_change(self):
        active = [opt for opt, cb in self.checkboxes.items() if cb.isChecked()]
        self.selectionChanged.emit(active)

class PosTagDropdown(QPushButton):
    selectionChanged = pyqtSignal(list)

    def __init__(self, options, selected, parent=None):
        super().__init__(parent)
        self.options = [t for t in options if " " not in t and t.isalpha() and t.isupper()]
        self.selected = [t for t in selected if t in self.options]

        self.setStyleSheet("""
            QPushButton {
                padding: 6px 10px;
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                font-size: 12px;
                font-weight: 600;
                color: #1e293b;
                text-align: left;
            }
            QPushButton:hover {
                border-color: #94a3b8;
                background-color: #f8fafc;
            }
        """)
        self._update_text()
        self.clicked.connect(self._show_popup)

    def set_available_tags(self, available_tags):
        clean_tags = []
        for tag in available_tags:
            for part in str(tag).split():
                cleaned = part.strip()
                if cleaned.isalpha() and cleaned.isupper() and cleaned not in clean_tags:
                    clean_tags.append(cleaned)
        self.options = clean_tags
        valid_selected = [t for t in self.selected if t in self.options]
        if not valid_selected and self.options:
            default_preferred = ["NOUN", "VERB", "ADJ", "PROPN"]
            valid_selected = [t for t in default_preferred if t in self.options]
            if not valid_selected:
                valid_selected = list(self.options)
        self.selected = valid_selected
        self._update_text()
        self.selectionChanged.emit(self.selected)

    def _update_text(self):
        n_sel = len(self.selected)
        n_tot = len(self.options)
        if n_tot == 0:
            self.setText("POS Tags: None available ▾")
            return
        if n_sel == n_tot:
            self.setText("POS Tags: All Tags ▾")
        elif n_sel == 0:
            self.setText("POS Tags: None ▾")
        elif n_sel <= 3:
            self.setText(f"POS: {', '.join(self.selected)} ▾")
        else:
            self.setText(f"POS Tags: {n_sel} of {n_tot} Selected ▾")

    def _show_popup(self):
        if not self.options:
            return
        popup = PosTagTogglePopup(self.options, self.selected, self)
        popup.selectionChanged.connect(self._on_popup_changed)
        pos = self.mapToGlobal(QPoint(0, self.height() + 2))
        popup.move(pos)
        popup.exec_()

    def _on_popup_changed(self, active_list):
        self.selected = active_list
        self._update_text()
        self.selectionChanged.emit(active_list)
