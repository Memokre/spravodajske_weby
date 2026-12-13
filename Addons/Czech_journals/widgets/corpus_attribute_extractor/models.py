import numpy as np
from AnyQt.QtCore import Qt, QAbstractTableModel, QModelIndex
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QCheckBox
from Addons.Czech_journals.widgets.common.style import P

class FastTablePreviewModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.headers = []
        self.rows = []

    def set_table(self, table):
        self.beginResetModel()
        if table is None or len(table) == 0:
            self.headers = []
            self.rows = []
        else:
            attrs = table.domain.attributes
            metas = table.domain.metas
            self.headers = [v.name for v in attrs] + [v.name for v in metas]
            n_attrs = len(attrs)
            n_rows = min(15, len(table))
            self.rows = []
            for r in range(n_rows):
                row_vals = []
                for c in range(len(self.headers)):
                    if c < n_attrs:
                        val = table.X[r, c]
                        row_vals.append(f"{val:.2f}" if isinstance(val, float) and not np.isnan(val) else str(val))
                    else:
                        m_idx = c - n_attrs
                        val = table.metas[r, m_idx]
                        row_vals.append("" if val is None or str(val) in ("nan", "?", "None") else str(val))
                self.rows.append(row_vals)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.DisplayRole:
            return self.rows[index.row()][index.column()]
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            if section < len(self.headers):
                return self.headers[section]
        return super().headerData(section, orientation, role)

class FeatureBadgeItemWidget(QWidget):
    def __init__(self, var_name, var_type_code, group_tag="", is_checked=True, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)

        self.chk = QCheckBox()
        self.chk.setChecked(is_checked)
        self.chk.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.chk.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self.chk)

        colors = {
            "S": (P.BLUE_100, P.INDIGO_800),
            "N": (P.TAG_ORG_BG, P.GREEN_700),
            "T": (P.PURPLE_100, P.INDIGO_800),
            "C": (P.WARNING_BG, P.AMBER_700)
        }
        bg, fg = colors.get(var_type_code, (P.SLATE_100, P.SLATE_500))

        lbl_badge = QLabel(f" {var_type_code} ")
        lbl_badge.setStyleSheet(f"font-size: 10px; font-weight: bold; background: {bg}; color: {fg}; border-radius: 3px; padding: 1px 3px;")
        layout.addWidget(lbl_badge)

        self.lbl_name = QLabel(var_name)
        self.lbl_name.setStyleSheet(f"font-size: 11px; color: {P.SLATE_800}; font-weight: 500;")
        layout.addWidget(self.lbl_name)

        if group_tag:
            lbl_group = QLabel(f"[{group_tag}]")
            lbl_group.setStyleSheet(f"font-size: 9px; color: {P.SLATE_300}; padding-left: 2px;")
            layout.addWidget(lbl_group)

        layout.addStretch()
