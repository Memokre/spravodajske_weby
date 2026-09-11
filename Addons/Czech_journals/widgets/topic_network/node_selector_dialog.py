from collections import defaultdict
from AnyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QTableWidget, QTableWidgetItem, QPushButton,
    QHeaderView, QAbstractItemView
)
from AnyQt.QtCore import Qt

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
        self.txt_search.setStyleSheet("""
            QLineEdit {
                padding: 7px 12px;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                font-size: 13px;
                background: #ffffff;
            }
            QLineEdit:focus {
                border-color: #4f46e5;
            }
        """)
        self.txt_search.textChanged.connect(self._apply_filter)
        filter_layout.addWidget(self.txt_search, 1)

        self.combo_type = QComboBox()
        self.combo_type.setStyleSheet("""
            QComboBox {
                padding: 6px 10px;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                font-size: 12px;
                background: #ffffff;
                min-width: 150px;
            }
        """)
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
        self.table.setStyleSheet("""
            QTableWidget {
                border: 1px solid #e2e8f0;
                border-radius: 6px;
                background-color: #ffffff;
                gridline-color: #f1f5f9;
            }
            QTableWidget::item:selected {
                background-color: #e0e7ff;
                color: #1e1b4b;
            }
            QHeaderView::section {
                background-color: #f8fafc;
                color: #475569;
                font-weight: bold;
                padding: 6px;
                border: none;
                border-bottom: 1px solid #cbd5e1;
            }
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
        self.lbl_status.setStyleSheet("color: #64748b; font-size: 11px;")
        bottom_layout.addWidget(self.lbl_status)
        bottom_layout.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setStyleSheet("""
            QPushButton {
                padding: 6px 14px;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                background: #ffffff;
                color: #334155;
            }
            QPushButton:hover {
                background: #f1f5f9;
            }
        """)
        self.btn_cancel.clicked.connect(self.reject)
        bottom_layout.addWidget(self.btn_cancel)

        self.btn_select = QPushButton("Select")
        self.btn_select.setEnabled(False)
        self.btn_select.setStyleSheet("""
            QPushButton {
                padding: 6px 18px;
                border: none;
                border-radius: 6px;
                background: #4f46e5;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #4338ca;
            }
            QPushButton:disabled {
                background: #cbd5e1;
                color: #94a3b8;
            }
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
            name = data.get("name", "")
            n_type = data.get("type", "")
            mentions = data.get("mentions", 0)
            degree = data.get("degree", 0)

            item_name = QTableWidgetItem(name)
            item_name.setData(Qt.UserRole, name)
            item_type = QTableWidgetItem(n_type)
            item_mentions = NumericTableWidgetItem(mentions)
            item_degree = NumericTableWidgetItem(degree)

            self.table.setItem(r_idx, 0, item_name)
            self.table.setItem(r_idx, 1, item_type)
            self.table.setItem(r_idx, 2, item_mentions)
            self.table.setItem(r_idx, 3, item_degree)

            if name == self.selected_node:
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
