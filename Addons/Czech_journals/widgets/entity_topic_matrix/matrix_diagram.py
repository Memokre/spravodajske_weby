import math
from AnyQt.QtWidgets import QWidget, QToolTip
from AnyQt.QtGui import QPainter, QColor, QFont, QPen, QBrush
from AnyQt.QtCore import Qt, QRectF, pyqtSignal

class EntityMatrixDiagram(QWidget):
    cellClicked = pyqtSignal(str, str)

    TOPIC_COLORS = [
        QColor(249, 115, 22), QColor(6, 182, 212), QColor(139, 92, 246),
        QColor(236, 72, 153), QColor(16, 185, 129), QColor(59, 130, 246),
        QColor(234, 179, 8), QColor(99, 102, 241), QColor(20, 184, 166),
        QColor(244, 63, 94), QColor(132, 204, 22), QColor(168, 85, 247)
    ]

    TYPE_STYLES = {
        "PER": (QColor(224, 231, 255), QColor(67, 56, 202)),
        "ORG": (QColor(209, 250, 229), QColor(6, 95, 70)),
        "LOC": (QColor(254, 243, 199), QColor(146, 64, 14)),
        "MISC": (QColor(241, 245, 249), QColor(71, 85, 105))
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self.entities = []
        self.topics = []
        self.matrix = []
        self.cooccur_matrix = []
        self.max_val = 1.0
        self.draw_bubbles = False

        self.setMouseTracking(True)
        self.hovered_row = -1
        self.hovered_col = -1
        self.selected_row = -1
        self.selected_col = -1

        self.cell_w = 44
        self.cell_h = 28
        self.margin_left = 180
        self.margin_top = 140
        self.margin_right = 150
        self.margin_bottom = 30

        self.setStyleSheet("background-color: white;")

    def set_data(self, entities, topics, matrix, cooccur_matrix=None, draw_bubbles=False):
        self.entities = entities
        self.topics = topics
        self.matrix = matrix
        self.cooccur_matrix = cooccur_matrix if cooccur_matrix is not None else []
        self.draw_bubbles = draw_bubbles

        if matrix and len(matrix) > 0:
            flat = [v for row in matrix for v in row if v is not None]
            self.max_val = max(flat) if flat else 1.0
            if self.max_val <= 0:
                self.max_val = 1.0

        self.update_dimensions()
        self.update()

    def update_dimensions(self):
        num_rows = len(self.entities)
        num_cols = len(self.topics)

        total_w = self.margin_left + (num_cols * self.cell_w) + self.margin_right
        total_h = self.margin_top + (num_rows * self.cell_h) + self.margin_bottom

        min_w = max(400, total_w)
        min_h = max(300, total_h)
        self.setFixedSize(min_w, min_h)

    def mouseMoveEvent(self, event):
        x = event.pos().x()
        y = event.pos().y()

        num_rows = len(self.entities)
        num_cols = len(self.topics)

        found_col = -1
        found_row = -1

        matrix_w = num_cols * self.cell_w
        matrix_h = num_rows * self.cell_h

        if (self.margin_left <= x <= self.margin_left + matrix_w and 
            self.margin_top <= y <= self.margin_top + matrix_h):
            found_col = int((x - self.margin_left) // self.cell_w)
            found_row = int((y - self.margin_top) // self.cell_h)
            if found_col >= num_cols:
                found_col = num_cols - 1
            if found_row >= num_rows:
                found_row = num_rows - 1

        if found_col != self.hovered_col or found_row != self.hovered_row:
            self.hovered_col = found_col
            self.hovered_row = found_row
            self.update()

            if self.hovered_col >= 0 and self.hovered_row >= 0:
                ent = self.entities[self.hovered_row]
                top = self.topics[self.hovered_col]
                val = self.matrix[self.hovered_row][self.hovered_col]
                cooccur = 0
                if self.cooccur_matrix and self.hovered_row < len(self.cooccur_matrix):
                    if self.hovered_col < len(self.cooccur_matrix[self.hovered_row]):
                        cooccur = self.cooccur_matrix[self.hovered_row][self.hovered_col]

                e_name = ent.get("name", "") if isinstance(ent, dict) else str(ent)
                e_type = ent.get("type", "") if isinstance(ent, dict) else ""
                t_name = top.get("name", "") if isinstance(top, dict) else str(top)

                text = f"Entity: {e_name} ({e_type})\nTopic: {t_name}\nRelevance / Weight: {val:.3f}\nCo-occurring articles: {cooccur}"
                try:
                    QToolTip.showText(event.globalPosition().toPoint(), text, self)
                except AttributeError:
                    QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.hovered_row >= 0 and self.hovered_col >= 0:
            self.selected_row = self.hovered_row
            self.selected_col = self.hovered_col
            ent = self.entities[self.selected_row]
            top = self.topics[self.selected_col]
            e_name = ent.get("name", "") if isinstance(ent, dict) else str(ent)
            t_name = top.get("name", "") if isinstance(top, dict) else str(top)
            self.cellClicked.emit(e_name, t_name)
            self.update()

    def leaveEvent(self, event):
        self.hovered_row = -1
        self.hovered_col = -1
        QToolTip.hideText()
        self.update()

    def paintEvent(self, event):
        if not self.entities or not self.topics:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        num_rows = len(self.entities)
        num_cols = len(self.topics)

        if self.hovered_row >= 0 and self.hovered_col >= 0:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(241, 245, 249, 180))

            row_y = self.margin_top + self.hovered_row * self.cell_h
            painter.drawRect(0, int(row_y), int(self.margin_left + num_cols * self.cell_w), int(self.cell_h))

            col_x = self.margin_left + self.hovered_col * self.cell_w
            painter.drawRect(int(col_x), 0, int(self.cell_w), int(self.margin_top + num_rows * self.cell_h))

        if self.selected_row >= 0 and self.selected_col >= 0:
            sel_x = self.margin_left + self.selected_col * self.cell_w
            sel_y = self.margin_top + self.selected_row * self.cell_h
            painter.setPen(QPen(QColor(234, 88, 12), 2))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(sel_x, sel_y, self.cell_w, self.cell_h), 4, 4)

        painter.setPen(QPen(QColor(226, 232, 240), 1))
        for r in range(num_rows + 1):
            y = self.margin_top + r * self.cell_h
            painter.drawLine(self.margin_left, int(y), self.margin_left + num_cols * self.cell_w, int(y))

        for c in range(num_cols + 1):
            x = self.margin_left + c * self.cell_w
            painter.drawLine(int(x), self.margin_top, int(x), self.margin_top + num_rows * self.cell_h)

        for r, ent in enumerate(self.entities):
            y = self.margin_top + r * self.cell_h
            e_name = ent.get("name", "") if isinstance(ent, dict) else str(ent)
            e_type = ent.get("type", "MISC") if isinstance(ent, dict) else "MISC"

            bg_col, txt_col = self.TYPE_STYLES.get(e_type, self.TYPE_STYLES["MISC"])
            pill_rect = QRectF(self.margin_left - 170, y + 5, 28, self.cell_h - 10)
            painter.setPen(Qt.NoPen)
            painter.setBrush(bg_col)
            painter.drawRoundedRect(pill_rect, 3, 3)

            painter.setPen(txt_col)
            painter.setFont(QFont("Inter", 8, QFont.Bold))
            painter.drawText(pill_rect, Qt.AlignCenter, e_type)

            if r == self.hovered_row or r == self.selected_row:
                painter.setPen(QColor(15, 23, 42))
                painter.setFont(QFont("Inter", 9, QFont.Bold))
            else:
                painter.setPen(QColor(71, 85, 105))
                painter.setFont(QFont("Inter", 9))

            display_name = e_name
            if len(display_name) > 16:
                display_name = display_name[:14] + "..."

            name_rect = QRectF(self.margin_left - 136, y, 126, self.cell_h)
            painter.drawText(name_rect, Qt.AlignLeft | Qt.AlignVCenter, display_name)

        for c, top in enumerate(self.topics):
            x = self.margin_left + c * self.cell_w + (self.cell_w / 2)
            t_name = top.get("name", "") if isinstance(top, dict) else str(top)
            t_color = self.TOPIC_COLORS[c % len(self.TOPIC_COLORS)]

            painter.save()
            painter.translate(x, self.margin_top - 12)
            painter.rotate(-40)

            if c == self.hovered_col or c == self.selected_col:
                painter.setPen(QColor(15, 23, 42))
                painter.setFont(QFont("Inter", 9, QFont.Bold))
            else:
                painter.setPen(t_color)
                painter.setFont(QFont("Inter", 9, QFont.DemiBold))

            display_topic = t_name
            if len(display_topic) > 24:
                display_topic = display_topic[:22] + "..."

            painter.drawText(QRectF(0, -8, 180, 16), Qt.AlignLeft | Qt.AlignVCenter, display_topic)
            painter.restore()

        for r in range(num_rows):
            for c in range(num_cols):
                val = self.matrix[r][c]
                if val is None or val <= 0:
                    continue

                cell_x = self.margin_left + c * self.cell_w
                cell_y = self.margin_top + r * self.cell_h
                norm_ratio = min(1.0, val / self.max_val)

                if self.draw_bubbles:
                    max_r = min(self.cell_w, self.cell_h) / 2 - 2
                    radius = max(2.0, max_r * math.sqrt(norm_ratio))
                    center_x = cell_x + self.cell_w / 2
                    center_y = cell_y + self.cell_h / 2

                    t_color = self.TOPIC_COLORS[c % len(self.TOPIC_COLORS)]
                    fill_col = QColor(t_color)
                    fill_col.setAlpha(int(60 + 195 * norm_ratio))

                    painter.setPen(Qt.NoPen)
                    painter.setBrush(fill_col)
                    painter.drawEllipse(QRectF(center_x - radius, center_y - radius, radius * 2, radius * 2))
                else:
                    pad = 2
                    cell_rect = QRectF(cell_x + pad, cell_y + pad, self.cell_w - (pad * 2), self.cell_h - (pad * 2))

                    t_color = self.TOPIC_COLORS[c % len(self.TOPIC_COLORS)]
                    fill_col = QColor(t_color)
                    fill_col.setAlpha(int(40 + 215 * norm_ratio))

                    painter.setPen(Qt.NoPen)
                    painter.setBrush(fill_col)
                    painter.drawRoundedRect(cell_rect, 3, 3)

                    if self.cell_w >= 36 and norm_ratio >= 0.15:
                        painter.setFont(QFont("JetBrains Mono", 8, QFont.Bold))
                        painter.setPen(QColor(255, 255, 255) if norm_ratio > 0.6 else QColor(30, 41, 59))
                        pct_text = f"{int(round(val * 100))}%" if self.max_val <= 1.0 else f"{val:.1f}"
                        painter.drawText(cell_rect, Qt.AlignCenter, pct_text)
