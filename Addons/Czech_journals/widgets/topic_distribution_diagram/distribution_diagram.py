import json
import random

from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget, 
    QListWidgetItem, QLabel, QSizePolicy
)
from AnyQt.QtGui import QPainter, QColor, QFont, QFontMetrics, QPainterPath, QPen
from AnyQt.QtCore import Qt, QRectF

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input
try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None


class DistributionDiagram(QWidget):
    """Custom widget to draw the stacked bar chart 'Distribution' visualization."""
    
    COLORS = [
        QColor(59, 130, 246),   # Blue
        QColor(168, 85, 247),   # Purple
        QColor(6, 182, 212),    # Cyan
        QColor(239, 68, 68),    # Red
        QColor(245, 158, 11),   # Amber
        QColor(16, 185, 129),   # Emerald
        QColor(236, 72, 153),   # Pink
        QColor(99, 102, 241),   # Indigo
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = ""
        self.topics = []
        self.setMinimumHeight(300)
        
        self.setMouseTracking(True)
        self.hovered_index = None
        self.segment_rects = []

    def mouseMoveEvent(self, event):
        pos = event.pos()
        new_hover = None
        for rect, idx, text in self.segment_rects:
            if rect.contains(pos):
                new_hover = idx
                break
                
        if new_hover != self.hovered_index:
            self.hovered_index = new_hover
            self.update()
            
            if self.hovered_index is not None:
                self.setToolTip(self.segment_rects[self.hovered_index][2])
            else:
                self.setToolTip("")

    def leaveEvent(self, event):
        if self.hovered_index is not None:
            self.hovered_index = None
            self.setToolTip("")
            self.update()

    def set_data(self, title, topics_json_str):
        self.title = title
        try:
            self.topics = json.loads(topics_json_str)
            # Ensure the widget has enough height to render all topics without vertical overlap
            required_height = 200 + (len(self.topics) * 45)
            self.setMinimumHeight(max(300, required_height))
        except:
            self.topics = []
        self.update()

    def paintEvent(self, event):
        if not self.topics:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        rect = self.rect()
        margin = 80 # Increased from 20 to 80 to prevent first/last labels from clipping
        bar_height = 80
        bar_y = 20 # Anchor it to the top

        container_path = QPainterPath()
        container_rect = QRectF(margin, bar_y, rect.width() - 2 * margin, bar_height)
        container_path.addRoundedRect(container_rect, 10, 10)
        
        painter.setClipPath(container_path)

        current_x = margin
        total_width = rect.width() - 2 * margin
        
        segments = []
        self.segment_rects.clear()

        for i, topic in enumerate(self.topics):
            val = float(topic.get("value", 0))
            seg_width = total_width * val
            
            if seg_width < 1:
                continue
                
            seg_rect = QRectF(current_x, bar_y, seg_width, bar_height)
            color = self.COLORS[i % len(self.COLORS)]
            
            draw_color = QColor(color)
            is_hovered = (self.hovered_index is None) or (self.hovered_index == i)
            if not is_hovered:
                draw_color.setAlpha(60)
                
            painter.fillRect(seg_rect, draw_color)
            
            if i < len(self.topics) - 1:
                painter.setPen(QPen(Qt.white, 2))
                painter.drawLine(int(current_x + seg_width), int(bar_y), int(current_x + seg_width), int(bar_y + bar_height))

            segments.append((seg_rect, color, topic, i))
            
            tooltip_text = f"{topic.get('name', '')}: {val*100:.1f}%"
            self.segment_rects.append((seg_rect, i, tooltip_text))
            
            current_x += seg_width

        painter.setClipping(False)

        if self.title:
            font_size = 22
            font = QFont("Arial", font_size, QFont.Bold)
            painter.setFont(font)
            fm = QFontMetrics(font)
            flags = Qt.AlignCenter | Qt.TextWordWrap
            
            while font_size > 10:
                needed_rect = fm.boundingRect(container_rect.toRect(), flags, self.title)
                if needed_rect.height() <= container_rect.height() - 10:
                    break
                font_size -= 2
                font = QFont("Arial", font_size, QFont.Bold)
                painter.setFont(font)
                fm = QFontMetrics(font)
            
            shadow_rect = QRectF(container_rect)
            shadow_rect.translate(2, 2)
            painter.setPen(QColor(0, 0, 0, 100))
            painter.drawText(shadow_rect, flags, self.title)
            
            painter.setPen(Qt.white)
            painter.drawText(container_rect, flags, self.title)

        font = QFont("Arial", 10, QFont.Bold)
        painter.setFont(font)
        
        valid_segments = [(s, c, t, idx) for s, c, t, idx in segments if s.width() > 3]
        M = len(valid_segments)
        
        if M > 0:
            label_zone_width = total_width / M
            
            for i, (seg_rect, color, topic, original_i) in enumerate(valid_segments):
                val = float(topic.get("value", 0)) * 100
                text = f"{val:.1f}%\n{topic.get('name', '')}"
                
                segment_cx = seg_rect.x() + (seg_rect.width() / 2)
                label_cx = margin + (i + 0.5) * label_zone_width
                
                p1_x, p1_y = segment_cx, bar_y + bar_height
                # Wide vertical distribution: force 45 pixels of separation per level
                y_mid = p1_y + 20 + (i * 45)
                p4_x, p4_y = label_cx, y_mid + 10
                
                path = QPainterPath()
                path.moveTo(p1_x, p1_y)
                path.lineTo(p1_x, y_mid)
                path.lineTo(p4_x, y_mid)
                path.lineTo(p4_x, p4_y)
                
                is_hovered = (self.hovered_index is None) or (self.hovered_index == original_i)
                draw_color = QColor(color)
                if not is_hovered:
                    draw_color.setAlpha(60)
                
                pen_width = 3 if (self.hovered_index == original_i) else 2
                painter.setPen(QPen(draw_color, pen_width))
                painter.drawPath(path)
                
                text_color = QColor(71, 85, 105)
                if not is_hovered:
                    text_color.setAlpha(60)
                painter.setPen(text_color)
                
                generous_width = 160
                label_rect = QRectF(label_cx - (generous_width/2), p4_y, generous_width, 80)
                painter.drawText(label_rect, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, text)

