from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton

class SelectedEntityRowWidget(QWidget):
    def __init__(self, name, ent_type, on_remove, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(6)

        type_colors = {
            "PER": ("#e0e7ff", "#4338ca"),
            "ORG": ("#d1fae5", "#065f46"),
            "LOC": ("#fef3c7", "#92400e"),
            "MISC": ("#f1f5f9", "#475569")
        }
        bg_col, txt_col = type_colors.get(ent_type, ("#f1f5f9", "#475569"))

        tag = QLabel(ent_type)
        tag.setStyleSheet(f"background-color: {bg_col}; color: {txt_col}; font-size: 9px; font-weight: bold; padding: 1px 4px; border-radius: 3px;")
        layout.addWidget(tag)

        lbl = QLabel(name)
        lbl.setStyleSheet("font-size: 11px; font-weight: 600; color: #1e293b;")
        layout.addWidget(lbl, 1)

        btn_remove = QPushButton("×")
        btn_remove.setFixedSize(20, 20)
        btn_remove.setStyleSheet(
            "QPushButton { font-size: 14px; font-weight: bold; color: #94a3b8; border: none; background: transparent; padding: 0; }"
            "QPushButton:hover { color: #ef4444; }"
        )
        btn_remove.clicked.connect(on_remove)
        layout.addWidget(btn_remove)
