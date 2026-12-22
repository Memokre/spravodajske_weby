from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton
from Addons.Czech_journals.widgets.common.style import (
    P,
    TAG_COLORS,
    style_button_ignore_active,
    style_button_ignore_inactive,
    style_button_delete,
)
from Addons.Czech_journals.widgets.common.style import P


class EntityListItemWidget(QWidget):
    def __init__(self, name, ent_type, freq, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        bg_col, txt_col = TAG_COLORS.get(ent_type, (P.SLATE_100, P.SLATE_500))

        self.tag = QLabel(ent_type)
        self.tag.setStyleSheet(
            f"background-color: {bg_col}; color: {txt_col};"
            " font-size: 9px; font-weight: bold; padding: 2px 4px; border-radius: 3px;"
        )
        layout.addWidget(self.tag)

        self.lbl_name = QLabel(name)
        self.lbl_name.setStyleSheet(f"font-weight: 600; font-size: 12px; color: {P.TEXT_STRONG};")
        layout.addWidget(self.lbl_name, 1)

        if freq is not None:
            self.lbl_freq = QLabel(f"{freq}x")
            self.lbl_freq.setStyleSheet(
                f"font-size: 10px; font-family: monospace; color: {P.TEXT_FAINT};"
                f" background-color: {P.BG_MUTED}; border-radius: 3px; padding: 2px 4px;"
            )
            layout.addWidget(self.lbl_freq)


class RemovableItemWidget(QWidget):
    def __init__(self, text, delete_cb, ignore_cb=None, is_ignored=False, auto_cb=None, show_auto=False, promote_cb=None, parent=None):
        super().__init__(parent)
        self._text = text
        self._ignore_cb = ignore_cb
        self._is_ignored = is_ignored
        self._auto_cb = auto_cb
        self._promote_cb = promote_cb

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)

        self.lbl = QLabel()
        self.lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.lbl, 1, Qt.AlignVCenter)

        if promote_cb is not None:
            self.btn_promote = QPushButton("↑")
            self.btn_promote.setFixedSize(20, 20)
            self.btn_promote.setToolTip(f"Promote {text} to base of rule")
            self.btn_promote.setAccessibleName(f"Promote {text}")
            self.btn_promote.setStyleSheet(f"""
                QPushButton {{
                    background-color: transparent;
                    color: {P.SLATE_500};
                    border: none;
                    border-radius: 3px;
                    font-size: 13px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background-color: {P.SLATE_200};
                    color: {P.ACCENT};
                }}
            """)
            self.btn_promote.clicked.connect(promote_cb)
            layout.addWidget(self.btn_promote, 0, Qt.AlignVCenter)
        else:
            self.btn_promote = None

        if show_auto and auto_cb is not None:
            self.btn_auto = QPushButton("AUTO")
            self.btn_auto.setFixedHeight(20)
            self.btn_auto.setFixedWidth(46)
            self.btn_auto.setToolTip("Auto-suggest entity variations")
            self.btn_auto.setStyleSheet(f"""
                QPushButton {{
                    background-color: {P.SLATE_100};
                    color: {P.SLATE_500};
                    border: 1px solid {P.SLATE_300};
                    border-radius: 3px;
                    font-size: 10px;
                    font-weight: bold;
                    padding: 1px 4px;
                }}
                QPushButton:hover {{
                    background-color: {P.ACCENT};
                    color: white;
                    border-color: {P.ACCENT};
                }}
                QPushButton:disabled {{
                    background-color: {P.SLATE_200};
                    color: {P.SLATE_300};
                    border-color: {P.SLATE_300};
                }}
            """)
            self.btn_auto.clicked.connect(self._on_auto_clicked)
            layout.addWidget(self.btn_auto, 0, Qt.AlignVCenter)
        else:
            self.btn_auto = None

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
        self.btn_del.setToolTip(f"Remove {text}")
        self.btn_del.setAccessibleName(f"Remove {text}")
        style_button_delete(self.btn_del)
        self.btn_del.clicked.connect(delete_cb)
        layout.addWidget(self.btn_del, 0, Qt.AlignVCenter)

        self._apply_state()

    def _apply_state(self):
        if self._is_ignored:
            self.lbl.setText(
                f"{self._text}  <span style='color:{P.ACCENT}; font-style:italic; font-size:10px;'>ignored</span>"
            )
            self.lbl.setTextFormat(Qt.RichText)
            self.lbl.setStyleSheet(f"font-size: 12px; color: {P.TEXT_DISABLED};")
        else:
            self.lbl.setText(self._text)
            self.lbl.setTextFormat(Qt.PlainText)
            self.lbl.setStyleSheet(f"font-size: 12px; color: {P.TEXT_STRONG};")

        if self.btn_ignore is not None:
            if self._is_ignored:
                self.btn_ignore.setText("⊘")
                style_button_ignore_active(self.btn_ignore)
            else:
                self.btn_ignore.setText("○")
                style_button_ignore_inactive(self.btn_ignore)

    def _on_auto_clicked(self):
        if self.btn_auto is not None:
            self.btn_auto.setEnabled(False)
            self.btn_auto.setText("...")
        if self._auto_cb is not None:
            self._auto_cb()

    def _on_ignore_clicked(self):
        if self._ignore_cb is not None:
            self._ignore_cb()
