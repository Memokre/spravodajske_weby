from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QCheckBox, QDialog, QFrame, QLabel
)
from AnyQt.QtCore import Qt, pyqtSignal, QPoint
from .svg_generator import NODE_COLORS

class TypeTogglePopup(QDialog):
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

        for opt in self.options:
            item_row = QHBoxLayout()
            item_row.setContentsMargins(2, 2, 2, 2)
            item_row.setSpacing(6)

            dot = QLabel()
            dot.setFixedSize(10, 10)
            hex_c = NODE_COLORS.get(opt, NODE_COLORS["Entity"])
            dot.setStyleSheet(f"background-color: {hex_c}; border-radius: 5px;")
            item_row.addWidget(dot)

            cb = QCheckBox(opt)
            cb.setStyleSheet("font-size: 12px; color: #1e293b; font-weight: 500;")
            cb.setChecked(opt in selected)
            cb.stateChanged.connect(self._emit_change)
            item_row.addWidget(cb)
            item_row.addStretch()

            self.checkboxes[opt] = cb
            frame_layout.addLayout(item_row)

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

class HighlightTypeDropdown(QPushButton):
    selectionChanged = pyqtSignal(list)

    def __init__(self, options, selected, parent=None):
        super().__init__(parent)
        self.options = options
        self.selected = list(selected)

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

    def set_available_types(self, available_types):
        prev_options = set(self.options)
        new_types = [t for t in available_types if t not in prev_options]
        self.options = list(available_types)
        valid_selected = [t for t in self.selected if t in self.options]
        for nt in new_types:
            if nt not in valid_selected:
                valid_selected.append(nt)
        if not valid_selected and self.options:
            valid_selected = list(self.options)
        self.selected = valid_selected
        self._update_text()
        self.selectionChanged.emit(self.selected)

    def _update_text(self):
        n_sel = len(self.selected)
        n_tot = len(self.options)
        if n_tot == 0:
            self.setText("Highlight: None available ▾")
            return
        if n_sel == n_tot:
            self.setText("Highlight: All Types ▾")
        elif n_sel == 0:
            self.setText("Highlight: None ▾")
        elif n_sel <= 2:
            self.setText(f"Highlight: {', '.join(self.selected)} ▾")
        else:
            self.setText(f"Highlight: {n_sel} Types ▾")

    def _show_popup(self):
        if not self.options:
            return
        popup = TypeTogglePopup(self.options, self.selected, self)
        popup.selectionChanged.connect(self._on_popup_changed)
        pos = self.mapToGlobal(QPoint(0, self.height() + 2))
        popup.move(pos)
        popup.exec_()

    def _on_popup_changed(self, active_list):
        self.selected = active_list
        self._update_text()
        self.selectionChanged.emit(active_list)

