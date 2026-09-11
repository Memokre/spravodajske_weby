from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QCheckBox, QDialog, QFrame, QLabel
)
from AnyQt.QtCore import Qt, pyqtSignal, QPoint

class TogglePopup(QDialog):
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
            QPushButton:hover {
                background-color: #e2e8f0;
            }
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
            QPushButton:hover {
                background-color: #e2e8f0;
            }
        """)
        btn_none.clicked.connect(self._select_none)
        btn_row.addWidget(btn_none)

        frame_layout.addLayout(btn_row)

        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setFrameShadow(QFrame.Sunken)
        sep.setStyleSheet("color: #e2e8f0; margin: 2px 0;")
        frame_layout.addWidget(sep)

        for opt_key, opt_label in self.options:
            cb = QCheckBox(opt_label)
            cb.setStyleSheet("""
                QCheckBox {
                    font-size: 12px;
                    color: #1e293b;
                    padding: 2px 0;
                }
                QCheckBox::indicator {
                    width: 15px;
                    height: 15px;
                }
            """)
            cb.setChecked(opt_key in selected)
            cb.stateChanged.connect(self._on_check_changed)
            self.checkboxes[opt_key] = cb
            frame_layout.addWidget(cb)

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

    def _on_check_changed(self):
        self._emit_change()

    def _emit_change(self):
        selected = [k for k, cb in self.checkboxes.items() if cb.isChecked()]
        self.selectionChanged.emit(selected)

class ToggleDropdown(QWidget):
    changed = pyqtSignal(list)

    DEFAULT_OPTIONS = [
        ("Topic", "Topics"),
        ("Person", "Persons"),
        ("Organization", "Organizations"),
        ("Location", "Locations"),
        ("Misc", "Misc Entities"),
        ("Source", "News Sources"),
        ("Article", "Articles")
    ]

    def __init__(self, options=None, selected=None, parent=None):
        super().__init__(parent)
        self.options = options or self.DEFAULT_OPTIONS
        self.selected = list(selected) if selected is not None else [k for k, _ in self.options]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.btn = QPushButton()
        self.btn.setStyleSheet("""
            QPushButton {
                padding: 6px 10px;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                background-color: #ffffff;
                text-align: left;
                font-weight: bold;
                font-size: 12px;
                color: #1e293b;
            }
            QPushButton:hover {
                background-color: #f8fafc;
                border-color: #94a3b8;
            }
        """)
        self.btn.clicked.connect(self._toggle_popup)
        layout.addWidget(self.btn)

        self._update_button_text()

    def _update_button_text(self):
        if len(self.selected) == len(self.options):
            txt = f"All Types ({len(self.options)})"
        elif not self.selected:
            txt = "None Selected (0)"
        elif len(self.selected) <= 2:
            names = []
            for k, l in self.options:
                if k in self.selected:
                    names.append(l)
            txt = ", ".join(names)
        else:
            txt = f"{len(self.selected)} Types Selected"

        self.btn.setText(f"{txt}  ▼")

    def _toggle_popup(self):
        popup = TogglePopup(self.options, self.selected, self)
        popup.selectionChanged.connect(self._on_popup_selection_changed)

        pos = self.btn.mapToGlobal(QPoint(0, self.btn.height() + 2))
        popup.setMinimumWidth(self.btn.width())
        popup.move(pos)
        popup.exec_()

    def _on_popup_selection_changed(self, new_selected):
        self.selected = new_selected
        self._update_button_text()
        self.changed.emit(self.selected)

    def set_available_options(self, allowed_keys):
        allowed_set = set(allowed_keys)
        self.options = [opt for opt in self.DEFAULT_OPTIONS if opt[0] in allowed_set]
        self.selected = [k for k in self.selected if k in allowed_set]
        self._update_button_text()

    def get_selected(self):
        return list(self.selected)

    def set_selected(self, selected):
        self.selected = list(selected)
        self._update_button_text()
