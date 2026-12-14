from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton
from Addons.Czech_journals.widgets.common.style import P

class SelectedEntityRowWidget(QWidget):
    def __init__(self, name, ent_type, on_remove, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(6)

        type_colors = {
            "PER": (P.TAG_PER_BG, P.INDIGO_800),
            "ORG": (P.TAG_ORG_BG, P.GREEN_700),
            "LOC": (P.WARNING_BG, P.AMBER_700),
            "MISC": (P.SLATE_100, P.SLATE_500)
        }
        bg_col, txt_col = type_colors.get(ent_type, (P.SLATE_100, P.SLATE_500))

        tag = QLabel(ent_type)
        tag.setStyleSheet(f"background-color: {bg_col}; color: {txt_col}; font-size: 9px; font-weight: bold; padding: 1px 4px; border-radius: 3px;")
        layout.addWidget(tag)

        lbl = QLabel(name)
        lbl.setStyleSheet(f"font-size: 11px; font-weight: 600; color: {P.SLATE_800};")
        layout.addWidget(lbl, 1)

        btn_remove = QPushButton("×")
        btn_remove.setFixedSize(20, 20)
        btn_remove.setToolTip(f"Remove {name}")
        btn_remove.setAccessibleName(f"Remove {name}")
        btn_remove.setStyleSheet(
            f"QPushButton {{ font-size: 14px; font-weight: bold; color: {P.SLATE_300}; border: none; background: transparent; padding: 0; }}"
            f"QPushButton:hover {{ color: {P.DANGER}; }}"
        )
        btn_remove.clicked.connect(on_remove)
        layout.addWidget(btn_remove)
