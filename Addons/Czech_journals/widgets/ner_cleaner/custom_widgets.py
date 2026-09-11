from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton

class EntityListItemWidget(QWidget):
    def __init__(self, name, ent_type, freq, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        type_colors = {
            "PER": ("#e0e7ff", "#4338ca"),
            "ORG": ("#d1fae5", "#065f46"),
            "LOC": ("#fef3c7", "#92400e"),
            "MISC": ("#f1f5f9", "#475569")
        }
        bg_col, txt_col = type_colors.get(ent_type, ("#f1f5f9", "#475569"))

        self.tag = QLabel(ent_type)
        self.tag.setStyleSheet(f"background-color: {bg_col}; color: {txt_col}; font-size: 9px; font-weight: bold; padding: 2px 4px; border-radius: 3px;")
        layout.addWidget(self.tag)

        self.lbl_name = QLabel(name)
        self.lbl_name.setStyleSheet("font-weight: 600; font-size: 12px; color: #1e293b;")
        layout.addWidget(self.lbl_name, 1)

        if freq is not None:
            self.lbl_freq = QLabel(f"{freq}x")
            self.lbl_freq.setStyleSheet("font-size: 10px; font-family: monospace; color: #64748b; background-color: #f1f5f9; border-radius: 3px; padding: 2px 4px;")
            layout.addWidget(self.lbl_freq)

class RemovableItemWidget(QWidget):
    def __init__(self, text, delete_cb, ignore_cb=None, is_ignored=False, parent=None):
        super().__init__(parent)
        self._text = text
        self._ignore_cb = ignore_cb
        self._is_ignored = is_ignored

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)

        self.lbl = QLabel()
        self.lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.lbl, 1, Qt.AlignVCenter)

        if ignore_cb is not None:
            self.btn_ignore = QPushButton()
            self.btn_ignore.setFixedSize(20, 20)
            self.btn_ignore.setToolTip("Toggle ignored")
            self.btn_ignore.clicked.connect(self._on_ignore_clicked)
            layout.addWidget(self.btn_ignore, 0, Qt.AlignVCenter)
        else:
            self.btn_ignore = None

        self.btn_del = QPushButton("×")
        self.btn_del.setFixedSize(20, 20)
        self.btn_del.setStyleSheet(
            "QPushButton { color: #ef4444; font-weight: bold; font-size: 18px; border: none;"
            " background: transparent; margin: 0; padding-bottom: 3px; }"
            " QPushButton:hover { background: #fee2e2; border-radius: 10px; }"
        )
        self.btn_del.clicked.connect(delete_cb)
        layout.addWidget(self.btn_del, 0, Qt.AlignVCenter)

        self._apply_state()

    def _apply_state(self):
        if self._is_ignored:
            self.lbl.setText(
                f"{self._text}  <span style='color:#ea580c; font-style:italic; font-size:10px;'>ignored</span>"
            )
            self.lbl.setTextFormat(Qt.RichText)
            self.lbl.setStyleSheet("font-size: 12px; color: #94a3b8;")
        else:
            self.lbl.setText(self._text)
            self.lbl.setTextFormat(Qt.PlainText)
            self.lbl.setStyleSheet("font-size: 12px; color: #1e293b;")

        if self.btn_ignore is not None:
            if self._is_ignored:
                self.btn_ignore.setText("⊘")
                self.btn_ignore.setStyleSheet(
                    "QPushButton { color: #ea580c; font-weight: bold; font-size: 13px; border: none;"
                    " background: #fff7ed; border-radius: 10px; margin: 0; }"
                    " QPushButton:hover { background: #fed7aa; }"
                )
            else:
                self.btn_ignore.setText("○")
                self.btn_ignore.setStyleSheet(
                    "QPushButton { color: #cbd5e1; font-size: 13px; border: none;"
                    " background: transparent; border-radius: 10px; margin: 0; }"
                    " QPushButton:hover { color: #ea580c; background: #fff7ed; }"
                )

    def _on_ignore_clicked(self):
        if self._ignore_cb is not None:
            self._ignore_cb()
