from AnyQt.QtCore import Qt, QSize, pyqtSignal
from AnyQt.QtWidgets import (QFrame, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QListWidget, QListWidgetItem,
                             QAbstractItemView)
from Addons.Czech_journals.widgets.entity_filter.custom_widgets import SelectedEntityRowWidget
from Addons.Czech_journals.widgets.common.style import P

class SelectedEntitiesPanel(QFrame):
    entity_removed = pyqtSignal(str)
    cleared = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(220)
        self.setMaximumWidth(300)
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet(f"SelectedEntitiesPanel {{ border: 1px solid {P.SLATE_200}; border-radius: 6px; background: white; }}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        header_row = QHBoxLayout()
        hdr = QLabel("Selected Entities")
        hdr.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {P.SLATE_800}; border: none;")
        header_row.addWidget(hdr, 1)

        btn_clear = QPushButton("Clear All")
        btn_clear.setStyleSheet(f"font-size: 9px; padding: 2px 6px; border: 1px solid {P.SLATE_200}; border-radius: 3px; background: {P.RED_50}; color: {P.DANGER};")
        btn_clear.clicked.connect(self.cleared.emit)
        header_row.addWidget(btn_clear)
        layout.addLayout(header_row)

        self.selected_list = QListWidget()
        self.selected_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.selected_list.setStyleSheet(f"""
            QListWidget {{ border: 1px solid {P.SLATE_200}; border-radius: 6px; background-color: {P.SLATE_100}; }}
            QListWidget::item {{ border-bottom: 1px solid {P.SLATE_100}; padding: 2px; }}
        """)
        layout.addWidget(self.selected_list, 1)

        self.lbl_sel_count = QLabel("0 entities selected")
        self.lbl_sel_count.setStyleSheet(f"font-size: 10px; color: {P.SLATE_500}; border: none;")
        self.lbl_sel_count.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_sel_count)

    def update_selected(self, selected_names, entity_type_map):
        selected_set = set(selected_names or [])
        sorted_names = sorted(selected_set, key=lambda n: entity_type_map.get(n, "MISC"))
        self.selected_list.setUpdatesEnabled(False)
        self.selected_list.blockSignals(True)
        try:
            self.selected_list.clear()
            for name in sorted_names:
                ent_type = entity_type_map.get(name, "MISC")
                item = QListWidgetItem()
                item.setSizeHint(QSize(200, 34))
                row_widget = SelectedEntityRowWidget(
                    name, ent_type,
                    on_remove=lambda checked=False, n=name: self.entity_removed.emit(n)
                )
                self.selected_list.addItem(item)
                self.selected_list.setItemWidget(item, row_widget)
        finally:
            self.selected_list.blockSignals(False)
            self.selected_list.setUpdatesEnabled(True)

        count = len(selected_set)
        self.lbl_sel_count.setText(f"{count} {'entity' if count == 1 else 'entities'} selected")
