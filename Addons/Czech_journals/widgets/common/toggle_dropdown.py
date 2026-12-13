from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QCheckBox, QDialog, QFrame, QLabel, QScrollArea
)
from AnyQt.QtCore import Qt, pyqtSignal, QPoint
from Addons.Czech_journals.widgets.common.style import P


POPUP_FRAME_QSS = """
    QFrame {
        background-color: palette(base);
        border: 1px solid palette(mid);
        border-radius: 6px;
    }
"""

POPUP_ACTION_BTN_QSS = """
    QPushButton {
        padding: 3px 8px;
        border: 1px solid palette(mid);
        border-radius: 4px;
        background-color: palette(button);
        color: palette(button-text);
        font-size: 11px;
        font-weight: bold;
    }
    QPushButton:hover {
        background-color: palette(midlight);
    }
"""

DROPDOWN_BTN_QSS = """
    QPushButton {
        padding: 6px 10px;
        border: 1px solid palette(mid);
        border-radius: 5px;
        background-color: palette(base);
        text-align: left;
        font-weight: 600;
        font-size: 12px;
        color: palette(text);
    }
    QPushButton:hover {
        background-color: palette(alternate-base);
        border-color: palette(dark);
    }
"""

CHECKBOX_QSS = """
    QCheckBox {
        font-size: 12px;
        color: palette(text);
        font-weight: 500;
        padding: 2px 0;
    }
    QCheckBox::indicator {
        width: 15px;
        height: 15px;
    }
"""


def _normalize_options(options, label_map=None):
    normalized = []
    for opt in options:
        if isinstance(opt, (tuple, list)) and len(opt) >= 2:
            normalized.append((opt[0], opt[1]))
        else:
            key = opt
            if label_map and key in label_map:
                label = f"{key} ({label_map[key]})"
            else:
                label = str(key)
            normalized.append((key, label))
    return normalized


class BaseTogglePopup(QDialog):
    selectionChanged = pyqtSignal(list)

    def __init__(
        self,
        options,
        selected,
        parent=None,
        color_map=None,
        default_color=P.SLATE_500,
        label_map=None,
        scroll_threshold=8,
        scroll_height=240,
        show_separator=True,
    ):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.options = _normalize_options(options, label_map=label_map)
        self.checkboxes = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        frame = QFrame(self)
        frame.setStyleSheet(POPUP_FRAME_QSS)
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(8, 8, 8, 8)
        frame_layout.setSpacing(6)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        btn_all = QPushButton("ALL")
        btn_all.setStyleSheet(POPUP_ACTION_BTN_QSS)
        btn_all.clicked.connect(self._select_all)
        btn_row.addWidget(btn_all)

        btn_none = QPushButton("NONE")
        btn_none.setStyleSheet(POPUP_ACTION_BTN_QSS)
        btn_none.clicked.connect(self._select_none)
        btn_row.addWidget(btn_none)

        frame_layout.addLayout(btn_row)

        if show_separator:
            sep = QFrame()
            sep.setFrameShape(QFrame.HLine)
            sep.setFrameShadow(QFrame.Sunken)
            sep.setStyleSheet("color: palette(midlight); margin: 2px 0;")
            frame_layout.addWidget(sep)

        use_scroll = scroll_threshold is not None and len(self.options) > scroll_threshold
        if use_scroll:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
            scroll.setFixedHeight(scroll_height)
            container = QWidget()
            items_layout = QVBoxLayout(container)
            items_layout.setContentsMargins(0, 2, 4, 2)
            items_layout.setSpacing(4)
        else:
            container = None
            items_layout = frame_layout

        for opt_key, opt_label in self.options:
            cb = QCheckBox(opt_label)
            cb.setStyleSheet(CHECKBOX_QSS)
            cb.setChecked(opt_key in selected)
            cb.stateChanged.connect(self._emit_change)
            self.checkboxes[opt_key] = cb

            if color_map is not None:
                row = QHBoxLayout()
                row.setContentsMargins(2, 2, 2, 2)
                row.setSpacing(6)
                dot = QLabel()
                dot.setFixedSize(10, 10)
                hex_c = color_map.get(opt_key, default_color)
                dot.setStyleSheet(f"background-color: {hex_c}; border-radius: 5px;")
                row.addWidget(dot)
                row.addWidget(cb)
                row.addStretch()
                items_layout.addLayout(row)
            else:
                items_layout.addWidget(cb)

        if use_scroll:
            items_layout.addStretch()
            scroll.setWidget(container)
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
        active = [k for k, cb in self.checkboxes.items() if cb.isChecked()]
        self.selectionChanged.emit(active)


class BaseToggleDropdown(QWidget):
    changed = pyqtSignal(list)

    def __init__(self, options=None, selected=None, parent=None, min_popup_width=180):
        super().__init__(parent)
        self.options = _normalize_options(options) if options else []
        self._min_popup_width = min_popup_width
        if selected is not None:
            self.selected = list(selected)
        else:
            self.selected = [k for k, _ in self.options]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.btn = QPushButton()
        self.btn.setStyleSheet(DROPDOWN_BTN_QSS)
        self.btn.clicked.connect(self._toggle_popup)
        layout.addWidget(self.btn)

        self._update_button_text()

    def _format_button_text(self):
        if len(self.selected) == len(self.options) and len(self.options) > 0:
            return f"All ({len(self.options)})"
        if not self.selected:
            return "None Selected (0)"
        if len(self.selected) <= 2:
            names = [label for k, label in self.options if k in self.selected]
            return ", ".join(names)
        return f"{len(self.selected)} Selected"

    def _update_button_text(self):
        self.btn.setText(f"{self._format_button_text()}  ▼")

    def _toggle_popup(self):
        popup = BaseTogglePopup(self.options, self.selected, self)
        popup.selectionChanged.connect(self._on_popup_selection_changed)
        pos = self.btn.mapToGlobal(QPoint(0, self.btn.height() + 2))
        popup.setMinimumWidth(max(self.btn.width(), self._min_popup_width))
        popup.move(pos)
        popup.exec_()

    def _on_popup_selection_changed(self, new_selected):
        self.selected = new_selected
        self._update_button_text()
        self.changed.emit(self.selected)

    def get_selected(self):
        return list(self.selected)

    def set_selected(self, selected):
        self.selected = list(selected)
        self._update_button_text()

    def set_options(self, options, selected=None):
        self.options = _normalize_options(options) if options else []
        valid_keys = {k for k, _ in self.options}
        if selected is not None:
            self.selected = [k for k in selected if k in valid_keys]
        else:
            self.selected = [k for k, _ in self.options]
        self._update_button_text()


class BaseToggleButtonDropdown(QPushButton):
    selectionChanged = pyqtSignal(list)

    def __init__(
        self,
        options,
        selected,
        parent=None,
        color_map=None,
        default_color=P.SLATE_500,
        label_map=None,
        scroll_threshold=8,
    ):
        super().__init__(parent)
        self.options = list(options)
        self.selected = list(selected)
        self._color_map = color_map
        self._default_color = default_color
        self._label_map = label_map
        self._scroll_threshold = scroll_threshold

        self.setStyleSheet(DROPDOWN_BTN_QSS)
        self._update_text()
        self.clicked.connect(self._show_popup)

    def _update_text(self):
        self.setText(f"{len(self.selected)} / {len(self.options)} ▾")

    def _show_popup(self):
        if not self.options:
            return
        popup = BaseTogglePopup(
            self.options,
            self.selected,
            self,
            color_map=self._color_map,
            default_color=self._default_color,
            label_map=self._label_map,
            scroll_threshold=self._scroll_threshold,
            show_separator=False,
        )
        popup.selectionChanged.connect(self._on_popup_changed)
        pos = self.mapToGlobal(QPoint(0, self.height() + 2))
        popup.move(pos)
        popup.exec_()

    def _on_popup_changed(self, active_list):
        self.selected = active_list
        self._update_text()
        self.selectionChanged.emit(active_list)
