from collections import defaultdict
from AnyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QTableWidget, QTableWidgetItem, QPushButton,
    QHeaderView, QAbstractItemView
)
from AnyQt.QtCore import Qt
from Addons.Czech_journals.widgets.common.style import P, style_combo, style_button_primary, style_button_secondary

class NumericTableWidgetItem(QTableWidgetItem):
    def __init__(self, value):
        super().__init__(str(value))
        self.val = value

    def __lt__(self, other):
        if isinstance(other, NumericTableWidgetItem):
            return self.val < other.val
        return super().__lt__(other)

class NodeSelectorDialog(QDialog):
    MAX_DISPLAY_ROWS = 300

    def __init__(self, node_catalog, current_node="", title="Select Node", parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle(title)
        self.resize(680, 520)
        self.node_catalog = node_catalog or {}
        self.selected_node = current_node

        self.sorted_nodes = sorted(
            self.node_catalog.values(),
            key=lambda x: (x.get("mentions", 0), x.get("degree", 0)),
            reverse=True
        )

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(10)

        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(8)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Type to search nodes (e.g. Petr Pavel, Praha)...")
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.setStyleSheet(f"""
            QLineEdit {{
                padding: 7px 12px;
                border: 1px solid {P.SLATE_300};
                border-radius: 6px;
                font-size: 13px;
                background: {P.WHITE};
            }}
            QLineEdit:focus {{
                border-color: {P.INDIGO_500};
            }}
        """)
        self.txt_search.textChanged.connect(self._apply_filter)
        filter_layout.addWidget(self.txt_search, 1)

        self.combo_type = QComboBox()
        style_combo(self.combo_type)
        self.combo_type.setMinimumWidth(150)
        self._populate_type_combo()
        self.combo_type.currentIndexChanged.connect(self._apply_filter)
        filter_layout.addWidget(self.combo_type)

        main_layout.addLayout(filter_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Node Name", "Type", "Mentions", "Connections"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet(f"""
            QTableWidget {{
                border: 1px solid {P.SLATE_200};
                border-radius: 6px;
                background-color: {P.WHITE};
                gridline-color: {P.SLATE_100};
            }}
            QTableWidget::item:selected {{
                background-color: {P.TAG_PER_BG};
                color: {P.INDIGO_800};
            }}
            QHeaderView::section {{
                background-color: {P.SLATE_100};
                color: {P.SLATE_500};
                font-weight: bold;
                padding: 6px;
                border: none;
                border-bottom: 1px solid {P.SLATE_300};
            }}
        """)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)

        self.table.doubleClicked.connect(self._on_table_double_clicked)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        main_layout.addWidget(self.table, 1)

        bottom_layout = QHBoxLayout()
        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px;")
        bottom_layout.addWidget(self.lbl_status)
        bottom_layout.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setStyleSheet(f"""
            QPushButton {{
                padding: 6px 14px;
                border: 1px solid {P.SLATE_300};
                border-radius: 6px;
                background: {P.WHITE};
                color: {P.SLATE_500};
            }}
            QPushButton:hover {{
                background: {P.SLATE_100};
            }}
        """)
        self.btn_cancel.clicked.connect(self.reject)
        bottom_layout.addWidget(self.btn_cancel)

        self.btn_select = QPushButton("Select")
        self.btn_select.setEnabled(False)
        self.btn_select.setStyleSheet(f"""
            QPushButton {{
                padding: 6px 18px;
                border: none;
                border-radius: 6px;
                background: {P.INDIGO_500};
                color: {P.WHITE};
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: {P.INDIGO_800};
            }}
            QPushButton:disabled {{
                background: {P.SLATE_300};
                color: {P.SLATE_300};
            }}
        """)
        self.btn_select.clicked.connect(self._on_select_clicked)
        bottom_layout.addWidget(self.btn_select)

        main_layout.addLayout(bottom_layout)

        self._populate_table()

    def _populate_type_combo(self):
        type_counts = defaultdict(int)
        for data in self.node_catalog.values():
            n_type = data.get("type", "Entity")
            type_counts[n_type] += 1

        self.combo_type.clear()
        total_nodes = len(self.node_catalog)
        self.combo_type.addItem(f"All Types ({total_nodes:,})", "ALL")

        for n_type in sorted(type_counts.keys()):
            count = type_counts[n_type]
            self.combo_type.addItem(f"{n_type} ({count:,})", n_type)

    def _populate_table(self):
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)

        query = self.txt_search.text().strip().lower()
        selected_type = self.combo_type.currentData()

        matched_nodes = []
        for data in self.sorted_nodes:
            n_type = data.get("type", "Entity")
            if selected_type and selected_type != "ALL" and n_type != selected_type:
                continue
            if query and query not in data.get("name", "").lower():
                continue
            matched_nodes.append(data)
            if len(matched_nodes) >= self.MAX_DISPLAY_ROWS:
                break

        self.table.setRowCount(len(matched_nodes))
        row_to_select = -1

        for r_idx, data in enumerate(matched_nodes):
            node_id = data.get("id") or data.get("name", "")
            name = data.get("name", "")
            n_type = data.get("type", "")
            mentions = data.get("mentions", 0)
            degree = data.get("degree", 0)

            item_name = QTableWidgetItem(name)
            item_name.setData(Qt.UserRole, node_id)
            item_type = QTableWidgetItem(n_type)
            item_mentions = NumericTableWidgetItem(mentions)
            item_degree = NumericTableWidgetItem(degree)

            self.table.setItem(r_idx, 0, item_name)
            self.table.setItem(r_idx, 1, item_type)
            self.table.setItem(r_idx, 2, item_mentions)
            self.table.setItem(r_idx, 3, item_degree)

            if node_id == self.selected_node or name == self.selected_node:
                self.selected_node = node_id
                row_to_select = r_idx

        self.table.setSortingEnabled(True)
        if row_to_select != -1:
            self.table.selectRow(row_to_select)
            self.btn_select.setEnabled(True)
        else:
            self.btn_select.setEnabled(False)

        total_cat = len(self.node_catalog)
        if len(matched_nodes) >= self.MAX_DISPLAY_ROWS:
            self.lbl_status.setText(f"Showing top {self.MAX_DISPLAY_ROWS} matches of {total_cat:,} nodes (type to refine)")
        else:
            self.lbl_status.setText(f"Showing {len(matched_nodes)} matches of {total_cat:,} nodes")

    def _apply_filter(self):
        self._populate_table()

    def _on_selection_changed(self):
        selected_rows = self.table.selectionModel().selectedRows()
        if selected_rows:
            row = selected_rows[0].row()
            item = self.table.item(row, 0)
            if item:
                self.selected_node = item.data(Qt.UserRole)
                self.btn_select.setEnabled(True)
                return
        self.btn_select.setEnabled(False)

    def _on_table_double_clicked(self, index):
        row = index.row()
        item = self.table.item(row, 0)
        if item:
            self.selected_node = item.data(Qt.UserRole)
            self.accept()

    def _on_select_clicked(self):
        if self.selected_node:
            self.accept()

    def get_selected_node(self):
        return self.selected_node
