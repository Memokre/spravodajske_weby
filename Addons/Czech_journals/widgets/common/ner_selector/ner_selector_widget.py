from AnyQt.QtCore import Qt, QSize, QTimer, pyqtSignal
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QListWidget, QListWidgetItem, QLineEdit,
                             QPushButton, QSpinBox, QComboBox, QAbstractItemView)
from Addons.Czech_journals.widgets.common.ner_selector.ner_constants import DEFAULT_TYPES
from Addons.Czech_journals.widgets.common.ner_selector.ner_item_widget import NERItemWidget
from Addons.Czech_journals.widgets.common.style import P

class NERSelectorWidget(QWidget):
    selection_changed = pyqtSignal(list)
    item_clicked = pyqtSignal(dict)
    type_filters_changed = pyqtSignal(list)

    def __init__(self, mode="multi_checkbox", show_min_freq=True, default_min_freq=1,
                 max_display_limit=250, show_sort_combo=True, parent=None):
        super().__init__(parent)
        self.mode = mode
        self.show_min_freq = show_min_freq
        self.min_freq = default_min_freq
        self.max_display_limit = max_display_limit
        self.show_sort_combo = show_sort_combo

        self.entities_data = []
        self.selected_names = set()
        self.active_types = set(DEFAULT_TYPES)
        self.search_query = ""
        self.sort_mode = 0
        self.excluded_lookup = set()
        self.item_decorator = None
        self._syncing = False

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(180)
        self._debounce_timer.timeout.connect(self.rebuild_list)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(4)

        type_layout = QHBoxLayout()
        type_layout.setSpacing(3)
        self.type_btns = {}
        for cat in DEFAULT_TYPES:
            btn = QPushButton(cat)
            btn.setCheckable(True)
            btn.setChecked(cat in self.active_types)
            btn.setStyleSheet(f"""
                QPushButton {{ font-size: 10px; font-weight: bold; padding: 3px 6px; border: 1px solid {P.SLATE_300}; border-radius: 4px; background: white; color: {P.SLATE_500}; }}
                QPushButton:checked {{ background: {P.ACCENT}; color: white; border-color: {P.ACCENT}; }}
            """)
            btn.clicked.connect(lambda checked, c=cat: self._on_type_toggled(c, checked))
            type_layout.addWidget(btn)
            self.type_btns[cat] = btn
        main_layout.addLayout(type_layout)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(4)
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search entity...")
        self.txt_search.textChanged.connect(self._on_search_text_changed)
        self.txt_search.setStyleSheet(f"padding: 4px 6px; font-size: 11px; border: 1px solid {P.SLATE_300}; border-radius: 4px;")
        filter_row.addWidget(self.txt_search, 1)

        if self.show_min_freq:
            lbl_minfreq = QLabel("Min:")
            lbl_minfreq.setStyleSheet(f"font-size: 10px; color: {P.SLATE_500};")
            filter_row.addWidget(lbl_minfreq)
            self.spin_freq = QSpinBox()
            self.spin_freq.setRange(1, 99999)
            self.spin_freq.setValue(self.min_freq)
            self.spin_freq.setFixedWidth(52)
            self.spin_freq.setStyleSheet("padding: 2px 4px; font-size: 11px;")
            self.spin_freq.valueChanged.connect(self._on_min_freq_changed)
            filter_row.addWidget(self.spin_freq)

        if self.show_sort_combo:
            self.combo_sort = QComboBox()
            self.combo_sort.addItems(["Freq ↓", "A-Z", "Z-A"])
            self.combo_sort.setStyleSheet("font-size: 10px; padding: 2px;")
            self.combo_sort.currentIndexChanged.connect(self._on_sort_changed)
            filter_row.addWidget(self.combo_sort)

        main_layout.addLayout(filter_row)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(3)
        if self.mode == "multi_checkbox":
            btn_labels = ["All", "Clear", "Top 15", "Top 30", "Top 50"]
        else:
            btn_labels = ["All", "Clear", "Top 25", "Top 50"]

        self.quick_btns = []
        for label in btn_labels:
            btn = QPushButton(label)
            btn.setStyleSheet(f"font-size: 10px; padding: 2px 4px; color: {P.SLATE_500}; border: 1px solid {P.SLATE_200}; border-radius: 3px; background: {P.SLATE_100};")
            if label == "All":
                btn.clicked.connect(self.select_all_visible)
            elif label == "Clear":
                btn.clicked.connect(self.deselect_all)
            elif label == "Top 15":
                btn.clicked.connect(lambda: self.select_top_n(15))
            elif label == "Top 25":
                btn.clicked.connect(lambda: self.select_top_n(25))
            elif label == "Top 30":
                btn.clicked.connect(lambda: self.select_top_n(30))
            elif label == "Top 50":
                btn.clicked.connect(lambda: self.select_top_n(50))
            quick_row.addWidget(btn)
            self.quick_btns.append(btn)
        main_layout.addLayout(quick_row)

        self.lbl_stats = QLabel("0 entities")
        self.lbl_stats.setStyleSheet(f"font-size: 10px; color: {P.SLATE_500};")
        self.lbl_stats.setVisible(self.mode == "multi_checkbox")
        main_layout.addWidget(self.lbl_stats)

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        if self.mode == "single_select":
            self.list_widget.setSelectionMode(QAbstractItemView.SingleSelection)
        else:
            self.list_widget.setSelectionMode(QAbstractItemView.NoSelection)
        self.list_widget.setStyleSheet(f"""
            QListWidget {{ border: 1px solid {P.SLATE_200}; border-radius: 6px; background-color: {P.WHITE}; }}
            QListWidget::item {{ border-bottom: 1px solid {P.SLATE_100}; border-radius: 4px; padding: 1px; }}
            QListWidget::item:selected {{ background-color: {P.WARNING_BG}; }}
            QListWidget::item:hover:!selected {{ background-color: {P.SLATE_100}; }}
        """)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        main_layout.addWidget(self.list_widget, 1)

    def set_entities(self, entities_list):
        self.entities_data = entities_list or []
        self.rebuild_list()

    def set_selected_names(self, names):
        self.selected_names = set(names or [])
        self._update_all_item_checks()
        self._update_stats_label()

    def get_selected_names(self):
        return list(self.selected_names)

    def set_active_types(self, types_list):
        self.active_types = set(types_list or DEFAULT_TYPES)
        for cat, btn in self.type_btns.items():
            btn.blockSignals(True)
            btn.setChecked(cat in self.active_types)
            btn.blockSignals(False)
        self.rebuild_list()

    def get_active_types(self):
        return list(self.active_types)

    def set_excluded_lookup(self, lookup, rebuild=True):
        new_set = set(lookup or [])
        if new_set == self.excluded_lookup:
            return
        self.excluded_lookup = new_set
        if rebuild:
            self.rebuild_list()

    def set_item_decorator(self, decorator_func):
        self.item_decorator = decorator_func
        self.rebuild_list()

    def _on_type_toggled(self, cat, checked):
        if checked:
            self.active_types.add(cat)
        else:
            self.active_types.discard(cat)
        self.type_filters_changed.emit(list(self.active_types))
        self._debounce_timer.stop()
        self.rebuild_list()

    def _on_search_text_changed(self, text):
        self.search_query = text
        self._debounce_timer.start()

    def _on_min_freq_changed(self, val):
        self.min_freq = val
        self._debounce_timer.start()

    def _on_sort_changed(self, idx):
        self.sort_mode = idx
        self.rebuild_list()

    def rebuild_list(self):
        self._syncing = True
        self.list_widget.setUpdatesEnabled(False)
        self.list_widget.blockSignals(True)
        try:
            self.list_widget.clear()
            if not self.entities_data:
                self.lbl_stats.setText("No entities found")
                return

            search_tokens = [t.strip().lower() for t in self.search_query.split(",") if t.strip()]

            filtered = []
            for e in self.entities_data:
                if e["freq"] < self.min_freq:
                    continue
                if e["type"] not in self.active_types:
                    continue

                unique_key = e.get("unique_id", f"{e['name']} [{e['type']}]")
                if unique_key in self.excluded_lookup:
                    continue

                if search_tokens:
                    lower_name = e["name"].lower()
                    if not any(token in lower_name for token in search_tokens):
                        continue

                filtered.append(e)

            if self.sort_mode == 0:
                filtered.sort(key=lambda x: (-x["freq"], x["name"].lower()))
            elif self.sort_mode == 1:
                filtered.sort(key=lambda x: x["name"].lower())
            elif self.sort_mode == 2:
                filtered.sort(key=lambda x: x["name"].lower(), reverse=True)

            limit = self.max_display_limit
            displayed = filtered[:limit] if limit and limit > 0 else filtered

            for e in displayed:
                name = e["name"]
                etype = e["type"]
                freq = e["freq"]
                unique_key = e.get("unique_id", f"{name} [{etype}]")

                top_topic_color = None
                if self.item_decorator:
                    decor_info = self.item_decorator(e)
                    if isinstance(decor_info, dict):
                        top_topic_color = decor_info.get("top_topic_color")

                is_checked = (name in self.selected_names) if self.mode == "multi_checkbox" else None

                item = QListWidgetItem()
                item.setData(Qt.UserRole, unique_key)
                item.setData(Qt.UserRole + 1, name)
                item.setData(Qt.UserRole + 2, etype)
                item.setSizeHint(QSize(0, 32))

                widget = NERItemWidget(name, etype, freq, is_checked=is_checked, top_topic_color=top_topic_color)
                self.list_widget.addItem(item)
                self.list_widget.setItemWidget(item, widget)

            self._update_stats_label()
        finally:
            self.list_widget.blockSignals(False)
            self.list_widget.setUpdatesEnabled(True)
            self._syncing = False

    def _update_stats_label(self):
        total = len(self.entities_data)
        if self.mode == "multi_checkbox":
            sel_count = len(self.selected_names)
            self.lbl_stats.setText(f"{sel_count} selected of {total} entities")
        else:
            self.lbl_stats.setText(f"{total} entities")

    def _update_all_item_checks(self):
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            name = item.data(Qt.UserRole + 1)
            widget = self.list_widget.itemWidget(item)
            if widget and hasattr(widget, "set_checked"):
                widget.set_checked(name in self.selected_names)

    def _on_item_clicked(self, item):
        unique_key = item.data(Qt.UserRole)
        name = item.data(Qt.UserRole + 1)
        etype = item.data(Qt.UserRole + 2)

        entity_dict = {"name": name, "type": etype, "unique_id": unique_key}

        if self.mode == "multi_checkbox":
            if name in self.selected_names:
                self.selected_names.remove(name)
            else:
                self.selected_names.add(name)

            widget = self.list_widget.itemWidget(item)
            if widget and hasattr(widget, "set_checked"):
                widget.set_checked(name in self.selected_names)

            self._update_stats_label()
            self.selection_changed.emit(list(self.selected_names))
        else:
            self.item_clicked.emit(entity_dict)

    def select_all_visible(self):
        if self.mode != "multi_checkbox":
            return
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            name = item.data(Qt.UserRole + 1)
            self.selected_names.add(name)
            widget = self.list_widget.itemWidget(item)
            if widget and hasattr(widget, "set_checked"):
                widget.set_checked(True)
        self._update_stats_label()
        self.selection_changed.emit(list(self.selected_names))

    def deselect_all(self):
        if self.mode != "multi_checkbox":
            return
        self.selected_names.clear()
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            widget = self.list_widget.itemWidget(item)
            if widget and hasattr(widget, "set_checked"):
                widget.set_checked(False)
        self._update_stats_label()
        self.selection_changed.emit(list(self.selected_names))

    def select_top_n(self, n):
        if self.mode != "multi_checkbox":
            return
        self.selected_names.clear()
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            name = item.data(Qt.UserRole + 1)
            widget = self.list_widget.itemWidget(item)
            if i < n:
                self.selected_names.add(name)
                if widget and hasattr(widget, "set_checked"):
                    widget.set_checked(True)
            else:
                if widget and hasattr(widget, "set_checked"):
                    widget.set_checked(False)
        self._update_stats_label()
        self.selection_changed.emit(list(self.selected_names))

    def clear_filters(self):
        self.txt_search.blockSignals(True)
        self.txt_search.clear()
        self.search_query = ""
        self.txt_search.blockSignals(False)
        self.active_types = set(DEFAULT_TYPES)
        for cat, btn in self.type_btns.items():
            btn.blockSignals(True)
            btn.setChecked(True)
            btn.blockSignals(False)
        self.rebuild_list()
