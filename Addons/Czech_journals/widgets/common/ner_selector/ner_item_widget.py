from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QCheckBox
from Addons.Czech_journals.widgets.common.ner_selector.ner_constants import TYPE_COLORS
from Addons.Czech_journals.widgets.common.style import P

class NERItemWidget(QWidget):
    def __init__(self, name, ent_type, freq, is_checked=None, top_topic_color=None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)

        self.cb = None
        if is_checked is not None:
            self.cb = QCheckBox()
            self.cb.setChecked(is_checked)
            self.cb.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            layout.addWidget(self.cb)

        bg_col, txt_col = TYPE_COLORS.get(ent_type, (P.SLATE_100, P.SLATE_500))
        self.tag = QLabel(ent_type)
        self.tag.setStyleSheet(f"background-color: {bg_col}; color: {txt_col}; font-size: 9px; font-weight: bold; padding: 1px 4px; border-radius: 3px;")
        layout.addWidget(self.tag)

        self.lbl_name = QLabel(name)
        self.lbl_name.setStyleSheet(f"font-weight: 600; font-size: 11px; color: {P.SLATE_800};")
        layout.addWidget(self.lbl_name, 1)

        if top_topic_color:
            self.dot = QLabel()
            self.dot.setFixedSize(8, 8)
            self.dot.setStyleSheet(f"background-color: {top_topic_color}; border-radius: 4px;")
            layout.addWidget(self.dot)

        if freq is not None:
            self.lbl_freq = QLabel(f"{freq}x")
            self.lbl_freq.setStyleSheet(f"font-size: 10px; font-family: monospace; color: {P.SLATE_500}; background-color: {P.SLATE_100}; border-radius: 3px; padding: 1px 4px;")
            layout.addWidget(self.lbl_freq)

    def set_checked(self, checked):
        if self.cb is not None:
            self.cb.setChecked(checked)
