import math
from AnyQt.QtWidgets import QWidget
from AnyQt.QtGui import QPainter, QColor, QFont, QPen
from AnyQt.QtCore import Qt, QRectF

class TopicMatrixDiagram(QWidget):
    COLORS = [
        QColor(59, 130, 246), QColor(168, 85, 247), QColor(6, 182, 212),
        QColor(239, 68, 68), QColor(245, 158, 11), QColor(16, 185, 129),
        QColor(236, 72, 153), QColor(99, 102, 241), QColor(20, 184, 166),
        QColor(244, 63, 94)
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.topics = []
        self.matrix = []
        self.max_val = 1.0
        self.crosstopic_only = False
        
        self.setMouseTracking(True)
        self.hovered_row = -1
        self.hovered_col = -1
        
        self.cell_size = 50
        self.margin_left = 180
        self.margin_top = 180
        self.margin_right = 80
        self.margin_bottom = 20
        
        self.setMinimumSize(400, 400)
        self.setStyleSheet("background-color: white;")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_cell_size()

    def update_cell_size(self):
        N = len(self.topics)
        if N > 0:
            available_w = self.width() - self.margin_left - self.margin_right
            available_h = self.height() - self.margin_top - self.margin_bottom
            ideal = min(available_w / N, available_h / N)
            self.cell_size = max(10, int(ideal))

    def mouseMoveEvent(self, event):
        from AnyQt.QtWidgets import QToolTip
        x, y = event.pos().x(), event.pos().y()
        
        N = len(self.topics)
        matrix_width = N * self.cell_size
        matrix_height = N * self.cell_size
        
        found_col = -1
        found_row = -1
        
        if (self.margin_left <= x <= self.margin_left + matrix_width and 
            self.margin_top <= y <= self.margin_top + matrix_height):
            
            found_col = int((x - self.margin_left) // self.cell_size)
            found_row = int((y - self.margin_top) // self.cell_size)
            
            if found_col >= N: found_col = N - 1
            if found_row >= N: found_row = N - 1
            
        if found_col != self.hovered_col or found_row != self.hovered_row:
            self.hovered_col = found_col
            self.hovered_row = found_row
            self.update()
            
            if self.hovered_col >= 0 and self.hovered_row >= 0:
                t1 = self.topics[self.hovered_row]
                t2 = self.topics[self.hovered_col]
                val = self.matrix[self.hovered_row][self.hovered_col]
                if self.hovered_row == self.hovered_col:
                    text = f"Dominance: {t1}\nScore: {val:.2f}"
                else:
                    text = f"Co-occurrence\n{t1} & {t2}\nScore: {val:.2f}"
                try:
                    QToolTip.showText(event.globalPosition().toPoint(), text, self)
                except AttributeError:
                    QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()

    def leaveEvent(self, event):
        from AnyQt.QtWidgets import QToolTip
        self.hovered_row = -1
        self.hovered_col = -1
        QToolTip.hideText()
        self.update()

    def set_data(self, topics, matrix, crosstopic_only=False):
        self.topics = topics
        self.matrix = matrix
        self.crosstopic_only = crosstopic_only
        
        if matrix and len(matrix) > 0:
            if crosstopic_only:
                self.max_val = 0
                for r in range(len(matrix)):
                    for c in range(len(matrix[r])):
                        if r != c and matrix[r][c] > self.max_val:
                            self.max_val = matrix[r][c]
            else:
                self.max_val = max(max(row) for row in matrix)
                
            if self.max_val <= 0: self.max_val = 1.0
            
        self.update_cell_size()
        self.update()
        
    def paintEvent(self, event):
        if not self.topics:
            return
            
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        N = len(self.topics)
        
        if self.hovered_row >= 0 and self.hovered_col >= 0:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(241, 245, 249, 200))
            
            row_y = self.margin_top + self.hovered_row * self.cell_size
            painter.drawRect(self.margin_left - 10, int(row_y), int(N * self.cell_size + 20), int(self.cell_size))
            
            col_x = self.margin_left + self.hovered_col * self.cell_size
            painter.drawRect(int(col_x), self.margin_top - 10, int(self.cell_size), int(N * self.cell_size + 20))
            
        painter.setPen(QPen(QColor(226, 232, 240), 1))
        for r in range(N):
            y = self.margin_top + r * self.cell_size + (self.cell_size / 2)
            painter.drawLine(self.margin_left, int(y), self.margin_left + N * self.cell_size, int(y))
            
            if r == self.hovered_row:
                painter.setPen(QColor(15, 23, 42))
                painter.setFont(QFont("Arial", 10, QFont.Bold))
            else:
                painter.setPen(QColor(100, 116, 139))
                painter.setFont(QFont("Arial", 10))
            
            text = self.topics[r]
            if len(text) > 22: text = text[:19] + "..."
            
            label_rect = QRectF(0, y - 10, self.margin_left - 15, 20)
            painter.drawText(label_rect, Qt.AlignRight | Qt.AlignVCenter, text)
            painter.setPen(QPen(QColor(226, 232, 240), 1))

        for c in range(N):
            x = self.margin_left + c * self.cell_size + (self.cell_size / 2)
            painter.drawLine(int(x), self.margin_top, int(x), self.margin_top + N * self.cell_size)
            
            painter.save()
            painter.translate(x, self.margin_top - 15)
            painter.rotate(-45)
            
            if c == self.hovered_col:
                painter.setPen(QColor(15, 23, 42))
                painter.setFont(QFont("Arial", 10, QFont.Bold))
            else:
                painter.setPen(QColor(100, 116, 139))
                painter.setFont(QFont("Arial", 10))
                
            text = self.topics[c]
            if len(text) > 22: text = text[:19] + "..."
            
            painter.drawText(QRectF(0, -10, 200, 20), Qt.AlignLeft | Qt.AlignVCenter, text)
            painter.restore()
            painter.setPen(QPen(QColor(226, 232, 240), 1))

        max_r = (self.cell_size / 2) - 4
        
        for r in range(N):
            row_color = self.COLORS[r % len(self.COLORS)]
            for c in range(N):
                if self.crosstopic_only and r == c:
                    continue
                val = self.matrix[r][c]
                if val > 0:
                    radius = max_r * math.sqrt(val / self.max_val)
                    if radius < 2: radius = 2
                    
                    x = self.margin_left + c * self.cell_size + (self.cell_size / 2)
                    y = self.margin_top + r * self.cell_size + (self.cell_size / 2)
                    
                    is_hovered = (r == self.hovered_row and c == self.hovered_col)
                    
                    color = QColor(row_color)
                    if is_hovered:
                        color.setAlpha(255)
                        painter.setPen(QPen(QColor(15, 23, 42), 2))
                    else:
                        color.setAlpha(180)
                        painter.setPen(Qt.NoPen)
                        
                    painter.setBrush(color)
                    painter.drawEllipse(QRectF(x - radius, y - radius, radius * 2, radius * 2))
