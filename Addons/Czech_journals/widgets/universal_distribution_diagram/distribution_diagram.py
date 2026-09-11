import json
from AnyQt.QtWidgets import QWidget, QToolTip
from AnyQt.QtGui import QPainter, QColor, QFont, QFontMetrics, QPainterPath, QPen
from AnyQt.QtCore import Qt, QRectF

class UniversalDistributionDiagram(QWidget):
    DEFAULT_PALETTE = [
        QColor("#3B82F6"),
        QColor("#10B981"),
        QColor("#F59E0B"),
        QColor("#EF4444"),
        QColor("#8B5CF6"),
        QColor("#EC4899"),
        QColor("#06B6D4"),
        QColor("#F97316"),
        QColor("#14B8A6"),
        QColor("#6366F1"),
        QColor("#84CC16"),
        QColor("#E11D48"),
        QColor("#0EA5E9"),
        QColor("#D97706"),
        QColor("#A855F7"),
        QColor("#64748B")
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = ""
        self.subtitle = ""
        self.segments = []
        self.hovered_index = None
        self.segment_rects = []
        self.setMinimumHeight(160)
        self.setMouseTracking(True)
        self.setStyleSheet("""
            QToolTip {
                background-color: #ffffff;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 8px 12px;
                font-family: Arial, sans-serif;
            }
        """)

    def mouseMoveEvent(self, event):
        pos = event.pos()
        new_hover = None
        for rect, idx, html_text in self.segment_rects:
            if rect.contains(pos):
                new_hover = idx
                break
        if new_hover != self.hovered_index:
            self.hovered_index = new_hover
            self.update()
            if self.hovered_index is not None:
                try:
                    global_pos = event.globalPosition().toPoint()
                except AttributeError:
                    global_pos = event.globalPos()
                QToolTip.showText(global_pos, self.segment_rects[self.hovered_index][2], self)
            else:
                QToolTip.hideText()

    def leaveEvent(self, event):
        if self.hovered_index is not None:
            self.hovered_index = None
            self.update()
        QToolTip.hideText()

    def set_data(self, title, segments_data, subtitle=""):
        self.title = title
        self.subtitle = subtitle
        if isinstance(segments_data, str):
            try:
                self.segments = json.loads(segments_data)
            except Exception:
                self.segments = []
        elif isinstance(segments_data, list):
            self.segments = segments_data
        else:
            self.segments = []
        self.setMinimumHeight(160)
        self.update()

    def paintEvent(self, event):
        if not self.segments:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = self.rect()
        margin = 32
        bar_height = 84
        bar_y = max(36.0, (rect.height() - bar_height) / 2.0)
        container_width = rect.width() - 2 * margin
        if container_width <= 0:
            return
        container_rect = QRectF(margin, bar_y, container_width, bar_height)
        container_path = QPainterPath()
        container_path.addRoundedRect(container_rect, 10, 10)
        painter.setClipPath(container_path)

        current_x = margin
        self.segment_rects.clear()

        for i, segment in enumerate(self.segments):
            val = float(segment.get("value", 0.0))
            seg_width = container_width * val
            if seg_width < 0.5:
                continue

            seg_rect = QRectF(current_x, bar_y, seg_width, bar_height)
            col_val = segment.get("color")
            if col_val and QColor(col_val).isValid():
                color = QColor(col_val)
            else:
                color = self.DEFAULT_PALETTE[i % len(self.DEFAULT_PALETTE)]

            draw_color = QColor(color)
            is_hovered = (self.hovered_index is None) or (self.hovered_index == i)
            if not is_hovered:
                draw_color.setAlpha(130)

            painter.fillRect(seg_rect, draw_color)

            if i < len(self.segments) - 1:
                painter.setPen(QPen(QColor(255, 255, 255, 200), 2))
                painter.drawLine(
                    int(current_x + seg_width),
                    int(bar_y),
                    int(current_x + seg_width),
                    int(bar_y + bar_height)
                )

            if self.hovered_index == i:
                painter.setPen(QPen(QColor(255, 255, 255, 240), 3))
                painter.drawRect(seg_rect)

            name = segment.get("name", "Item")
            pct = val * 100.0
            raw_count = segment.get("count")
            count_line = f'<div style="color: #64748b; font-size: 11px;">Count: <b style="color: #0f172a;">{raw_count}</b></div>' if raw_count is not None else ""
            tooltip_html = (
                f'<div style="font-family: Arial, sans-serif; font-size: 12px; color: #1e293b; min-width: 130px;">'
                f'<div style="font-weight: bold; margin-bottom: 4px; font-size: 13px;">'
                f'<span style="color: {color.name()}; font-size: 15px;">&#9632;</span> {name}'
                f'</div>'
                f'<div style="color: #64748b; font-size: 11px; margin-bottom: 2px;">'
                f'Share: <b style="color: #0f172a; font-size: 12px;">{pct:.1f}%</b>'
                f'</div>'
                f'{count_line}'
                f'</div>'
            )
            self.segment_rects.append((seg_rect, i, tooltip_html))
            current_x += seg_width

        painter.setClipping(False)

        painter.setPen(QPen(QColor(203, 213, 225, 180), 1))
        painter.drawRoundedRect(container_rect, 10, 10)

        if self.title:
            font_size = 20
            font = QFont("Arial", font_size, QFont.Bold)
            painter.setFont(font)
            fm = QFontMetrics(font)
            flags = Qt.AlignCenter | Qt.TextWordWrap
            while font_size > 10:
                needed_rect = fm.boundingRect(container_rect.toRect(), flags, self.title)
                if needed_rect.height() <= container_rect.height() - 12:
                    break
                font_size -= 2
                font = QFont("Arial", font_size, QFont.Bold)
                painter.setFont(font)
                fm = QFontMetrics(font)

            shadow_rect = QRectF(container_rect)
            shadow_rect.translate(2, 2)
            painter.setPen(QColor(0, 0, 0, 130))
            painter.drawText(shadow_rect, flags, self.title)
            painter.setPen(Qt.white)
            painter.drawText(container_rect, flags, self.title)
