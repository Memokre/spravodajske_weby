import math
from AnyQt.QtWidgets import QWidget, QToolTip
from AnyQt.QtGui import QPainter, QColor, QFont, QPen, QBrush, QFontMetrics
from AnyQt.QtCore import Qt, QRectF, pyqtSignal
from Addons.Czech_journals.widgets.common.style import P

class UniversalMatrixDiagram(QWidget):
    cellClicked = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []
        self.cols = []
        self.matrix = []
        self.raw_counts = []
        self.max_val = 1.0
        self.display_mode = "HEATMAP"
        self.metric_mode = "COUNT"

        self.setMouseTracking(True)
        self.hovered_row = -1
        self.hovered_col = -1

        self.cell_w = 48
        self.cell_h = 30
        self.margin_left = 180
        self.margin_top = 130
        self.margin_right = 60
        self.margin_bottom = 40

        self.setStyleSheet("background-color: white;")

    def set_data(self, rows, cols, matrix, raw_counts=None, display_mode="HEATMAP", metric_mode="COUNT"):
        self.rows = rows
        self.cols = cols
        self.matrix = matrix
        self.raw_counts = raw_counts if raw_counts is not None else []
        self.display_mode = display_mode
        self.metric_mode = metric_mode

        if matrix and len(matrix) > 0:
            flat = [v for r in matrix for v in r if v is not None]
            self.max_val = max(flat) if flat else 1.0
            if self.max_val <= 0:
                self.max_val = 1.0

        self.update_dimensions()
        self.update()

    def update_dimensions(self):
        n_rows = len(self.rows)
        n_cols = len(self.cols)
        if n_rows == 0 or n_cols == 0:
            self.setMinimumSize(400, 300)
            return

        font_label = QFont("Arial", 9)
        fm = QFontMetrics(font_label)
        max_txt_w = 120
        for r in self.rows:
            w = fm.boundingRect(r.get("name", "")).width()
            if w > max_txt_w:
                max_txt_w = w
        self.margin_left = max(180, min(320, max_txt_w + 30))

        total_w = self.margin_left + n_cols * self.cell_w + self.margin_right
        total_h = self.margin_top + n_rows * self.cell_h + self.margin_bottom
        self.setMinimumSize(int(total_w), int(total_h))

    def mouseMoveEvent(self, event):
        pos = event.pos()
        x, y = pos.x(), pos.y()
        n_rows = len(self.rows)
        n_cols = len(self.cols)

        if n_rows == 0 or n_cols == 0:
            return

        found_r = -1
        found_c = -1

        if (self.margin_left <= x <= self.margin_left + n_cols * self.cell_w and
            self.margin_top <= y <= self.margin_top + n_rows * self.cell_h):
            found_c = int((x - self.margin_left) // self.cell_w)
            found_r = int((y - self.margin_top) // self.cell_h)
            if found_c >= n_cols:
                found_c = n_cols - 1
            if found_r >= n_rows:
                found_r = n_rows - 1

        if found_r != self.hovered_row or found_c != self.hovered_col:
            self.hovered_row = found_r
            self.hovered_col = found_c
            self.update()

            if self.hovered_row >= 0 and self.hovered_col >= 0:
                r_item = self.rows[self.hovered_row]
                c_item = self.cols[self.hovered_col]
                r_name = r_item.get("name", "Row")
                c_name = c_item.get("name", "Col")
                val = self.matrix[self.hovered_row][self.hovered_col]
                count_str = ""
                if self.raw_counts and self.hovered_row < len(self.raw_counts) and self.hovered_col < len(self.raw_counts[self.hovered_row]):
                    cnt = self.raw_counts[self.hovered_row][self.hovered_col]
                    count_str = f'<div style="color: {P.SLATE_500}; font-size: 11px;">Articles: <b style="color: {P.SLATE_800};">{cnt}</b></div>'

                val_display = f"{val:.1f}%" if "NORM" in self.metric_mode else f"{val:.1f}"
                tooltip_html = (
                    f'<div style="font-family: Arial, sans-serif; font-size: 12px; color: {P.SLATE_800}; min-width: 140px;">'
                    f'<div style="font-weight: bold; margin-bottom: 2px;">{r_name}</div>'
                    f'<div style="color: {P.SLATE_500}; font-size: 11px; margin-bottom: 4px;">&times; {c_name}</div>'
                    f'<div style="font-size: 13px; font-weight: bold; color: {P.INFO};">Value: {val_display}</div>'
                    f'{count_str}'
                    f'</div>'
                )
                try:
                    global_pos = event.globalPosition().toPoint()
                except AttributeError:
                    global_pos = event.globalPos()
                QToolTip.showText(global_pos, tooltip_html, self)
            else:
                QToolTip.hideText()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.hovered_row >= 0 and self.hovered_col >= 0:
            r_id = self.rows[self.hovered_row].get("id", "")
            c_id = self.cols[self.hovered_col].get("id", "")
            self.cellClicked.emit(r_id, c_id)

    def leaveEvent(self, event):
        self.hovered_row = -1
        self.hovered_col = -1
        QToolTip.hideText()
        self.update()

    def get_cell_color(self, ratio):
        clamped = max(0.0, min(1.0, ratio))
        r = int(239 - clamped * (239 - 30))
        g = int(246 - clamped * (246 - 64))
        b = int(255 - clamped * (255 - 175))
        return QColor(r, g, b)

    def paintEvent(self, event):
        if not self.rows or not self.cols or not self.matrix:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        n_rows = len(self.rows)
        n_cols = len(self.cols)

        font_label = QFont("Arial", 9)
        painter.setFont(font_label)
        fm = QFontMetrics(font_label)

        for c_idx, col in enumerate(self.cols):
            col_x = self.margin_left + c_idx * self.cell_w
            painter.save()
            painter.translate(col_x + self.cell_w / 2, self.margin_top - 8)
            painter.rotate(-45)
            is_hovered = (c_idx == self.hovered_col)
            painter.setPen(QColor(P.SLATE_800 if is_hovered else P.SLATE_500))
            if is_hovered:
                font_bold = QFont("Arial", 9, QFont.Bold)
                painter.setFont(font_bold)
            col_name = fm.elidedText(col.get("name", ""), Qt.ElideRight, 130)
            painter.drawText(0, 0, col_name)
            painter.restore()

        for r_idx, row in enumerate(self.rows):
            row_y = self.margin_top + r_idx * self.cell_h
            is_hovered = (r_idx == self.hovered_row)
            painter.setPen(QColor(P.SLATE_800 if is_hovered else P.SLATE_500))
            if is_hovered:
                font_bold = QFont("Arial", 9, QFont.Bold)
                painter.setFont(font_bold)
            else:
                painter.setFont(font_label)
            row_name = fm.elidedText(row.get("name", ""), Qt.ElideRight, self.margin_left - 16)
            painter.drawText(
                QRectF(8, row_y, self.margin_left - 18, self.cell_h),
                Qt.AlignRight | Qt.AlignVCenter,
                row_name
            )

        font_cell = QFont("Arial", 8)
        painter.setFont(font_cell)

        for r_idx in range(n_rows):
            for c_idx in range(n_cols):
                cell_x = self.margin_left + c_idx * self.cell_w
                cell_y = self.margin_top + r_idx * self.cell_h
                cell_rect = QRectF(cell_x, cell_y, self.cell_w - 2, self.cell_h - 2)

                val = self.matrix[r_idx][c_idx] if r_idx < len(self.matrix) and c_idx < len(self.matrix[r_idx]) else 0.0
                ratio = (val / self.max_val) if self.max_val > 0 else 0.0

                is_cell_hovered = (r_idx == self.hovered_row and c_idx == self.hovered_col)
                is_row_col_hovered = (r_idx == self.hovered_row or c_idx == self.hovered_col)

                if val <= 0.0001:
                    painter.setPen(QPen(QColor(P.SLATE_100), 1))
                    painter.setBrush(QBrush(QColor(P.SLATE_100)))
                else:
                    bg_col = self.get_cell_color(ratio)
                    painter.setPen(QPen(QColor(255, 255, 255, 160), 1))
                    painter.setBrush(QBrush(bg_col))
                painter.drawRoundedRect(cell_rect, 3, 3)

                if val > 0.001:
                    text_col = Qt.white if ratio > 0.55 else QColor(P.SLATE_800)
                    painter.setPen(text_col)
                    disp = f"{int(round(val))}%" if "NORM" in self.metric_mode else f"{val:.1f}" if val < 10 else f"{int(round(val))}"
                    painter.drawText(cell_rect, Qt.AlignCenter, disp)

                if is_cell_hovered:
                    painter.setPen(QPen(QColor(P.INFO), 2))
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRoundedRect(cell_rect, 3, 3)
                elif is_row_col_hovered:
                    painter.setPen(QPen(QColor(P.SLATE_300), 1.2))
                    painter.setBrush(Qt.NoBrush)
                    painter.drawRoundedRect(cell_rect, 3, 3)
