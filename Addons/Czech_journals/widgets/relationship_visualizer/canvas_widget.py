import html
from AnyQt.QtWidgets import (
    QWidget, QToolTip, QPushButton
)
from AnyQt.QtGui import (
    QPainter, QColor, QFont, QPen, QBrush, QFontMetrics
)
from AnyQt.QtCore import (
    Qt, QRectF, QPointF, pyqtSignal
)

from .svg_generator import NODE_COLORS, PATH_COLORS
from Addons.Czech_journals.widgets.common.style import P

class InteractiveGraphCanvas(QWidget):
    nodeClicked = pyqtSignal(str)
    selectionChanged = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.graph = None
        self.positions = {}
        self.dark_mode = False
        self.show_labels = True
        self.show_arrows = True

        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.dragging = False
        self._drag_moved = False
        self.last_mouse_pos = None

        self.hovered_node = None
        self.selected_nodes = []
        self.highlighted_types = set(NODE_COLORS.keys())
        self._has_fitted = False

        self.setMouseTracking(True)
        self.setStyleSheet("background: transparent;")

        self.btn_fit = QPushButton("Fit", self)
        self.btn_fit.setCursor(Qt.PointingHandCursor)
        self.btn_fit.setToolTip("Reset zoom & center graph")
        self.btn_fit.setFixedSize(44, 26)
        self.btn_fit.setStyleSheet(
            f"QPushButton {{ background: {P.WHITE}; color: {P.SLATE_800}; border: 1px solid {P.SLATE_300}; "
            "border-radius: 5px; font-size: 11px; font-weight: bold; }"
            f"QPushButton:hover {{ background: {P.SLATE_100}; }}"
        )
        self.btn_fit.clicked.connect(self.reset_view)
        self._position_fit_btn()

    def _position_fit_btn(self):
        if hasattr(self, "btn_fit"):
            self.btn_fit.move(max(8, self.width() - self.btn_fit.width() - 12), max(8, self.height() - self.btn_fit.height() - 12))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_fit_btn()
        if not self._has_fitted and self.positions:
            self.reset_view()

    def set_highlighted_types(self, types_list):
        self.highlighted_types = set(types_list)
        self.update()

    def set_selected_nodes(self, nodes_list):
        self.selected_nodes = list(nodes_list)
        self.update()

    def set_graph_data(self, graph, positions, dark_mode=False, show_labels=True, show_arrows=True):
        self.graph = graph
        self.positions = positions
        self.dark_mode = dark_mode
        self.show_labels = show_labels
        self.show_arrows = show_arrows
        self.hovered_node = None
        self.selected_nodes = []
        self._has_fitted = False
        self.reset_view()
        self.update()

    def reset_view(self):
        if not self.positions:
            self.zoom = 1.0
            self.pan_x = 0.0
            self.pan_y = 0.0
            self.update()
            return

        xs = [pos[0] for pos in self.positions.values()]
        ys = [pos[1] for pos in self.positions.values()]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        span_x = max(1.0, max_x - min_x)
        span_y = max(1.0, max_y - min_y)
        center_x = (min_x + max_x) / 2.0
        center_y = (min_y + max_y) / 2.0

        w = self.width() if self.width() > 100 else 850
        h = self.height() if self.height() > 100 else 650

        margin = 120
        usable_w = max(50, w - margin)
        usable_h = max(50, h - margin)

        scale_x = usable_w / span_x
        scale_y = usable_h / span_y
        fit_zoom = min(scale_x, scale_y, 1.0)
        self.zoom = max(0.2, min(fit_zoom * 0.9, 1.0))

        if self.width() > 100 and self.height() > 100:
            self._has_fitted = True

        self.pan_x = (600.0 - center_x) * self.zoom
        self.pan_y = (400.0 - center_y) * self.zoom
        self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        zoom_factor = 1.15 if delta > 0 else 0.87
        new_zoom = self.zoom * zoom_factor
        if 0.2 <= new_zoom <= 8.0:
            self.zoom = new_zoom
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.hovered_node:
                if self.hovered_node in self.selected_nodes:
                    self.selected_nodes.remove(self.hovered_node)
                else:
                    self.selected_nodes.append(self.hovered_node)
                self.nodeClicked.emit(self.hovered_node)
                self.selectionChanged.emit(list(self.selected_nodes))
                self.update()
            else:
                self.dragging = True
                self._drag_moved = False
                self.last_mouse_pos = event.pos()

    def mouseMoveEvent(self, event):
        if self.dragging and self.last_mouse_pos is not None:
            delta = event.pos() - self.last_mouse_pos
            if abs(delta.x()) > 2 or abs(delta.y()) > 2:
                self._drag_moved = True
            self.pan_x += delta.x()
            self.pan_y += delta.y()
            self.last_mouse_pos = event.pos()
            self.update()
            return

        world_pos = self._screen_to_world(event.pos())
        found_node = None

        if self.graph and self.positions:
            degrees = dict(self.graph.degree())
            max_deg = max(degrees.values()) if degrees else 1
            for node, (nx_pos, ny_pos) in self.positions.items():
                deg = degrees.get(node, 1)
                r = max(8.0, min(24.0, 8.0 + (deg / max(1, max_deg)) * 16.0))
                dx = world_pos.x() - nx_pos
                dy = world_pos.y() - ny_pos
                if (dx * dx + dy * dy) <= (r + 4) * (r + 4):
                    found_node = node
                    break

        if found_node != self.hovered_node:
            self.hovered_node = found_node
            self.update()
            if self.hovered_node:
                n_data = self.graph.nodes[self.hovered_node]
                n_type = n_data.get("type", "Entity")
                deg = self.graph.degree(self.hovered_node)
                tooltip = f"<b>{html.escape(self.hovered_node)}</b> ({n_type})<br>Connections: {deg}"
                try:
                    g_pos = event.globalPosition().toPoint()
                except AttributeError:
                    g_pos = event.globalPos()
                QToolTip.showText(g_pos, tooltip, self)
            else:
                QToolTip.hideText()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.dragging and not self._drag_moved and self.selected_nodes:
                self.selected_nodes = []
                self.selectionChanged.emit([])
                self.update()
            self.dragging = False
            self._drag_moved = False
            self.last_mouse_pos = None

    def leaveEvent(self, event):
        self.hovered_node = None
        QToolTip.hideText()
        self.update()

    def _screen_to_world(self, screen_pt):
        cx = self.width() / 2.0
        cy = self.height() / 2.0
        wx = (screen_pt.x() - cx - self.pan_x) / self.zoom + 600.0
        wy = (screen_pt.y() - cy - self.pan_y) / self.zoom + 400.0
        return QPointF(wx, wy)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)

        bg_color = QColor(P.SLATE_800 if self.dark_mode else P.WHITE)
        painter.fillRect(self.rect(), bg_color)

        if not self.graph or not self.positions:
            painter.setPen(QColor(P.SLATE_300))
            painter.setFont(QFont("Arial", 12))
            painter.drawText(self.rect(), Qt.AlignCenter, "Connect Relationships or Nodes to visualize graph")
            return

        cx = self.width() / 2.0
        cy = self.height() / 2.0

        painter.save()
        painter.translate(cx + self.pan_x, cy + self.pan_y)
        painter.scale(self.zoom, self.zoom)
        painter.translate(-600.0, -400.0)

        edge_color = QColor(P.SLATE_500 if self.dark_mode else P.SLATE_300)
        active_edge_color = QColor(P.SKY_600 if self.dark_mode else P.SKY_600)

        selected_set = set(self.selected_nodes)
        has_focus = bool(selected_set or self.hovered_node)

        for u, v, data in self.graph.edges(data=True):
            if u not in self.positions or v not in self.positions:
                continue
            x1, y1 = self.positions[u]
            x2, y2 = self.positions[v]
            w = data.get("weight", 1.0)
            p_id = data.get("path_id", 0)
            is_path_mode = self.graph.graph.get("is_shortest_path", False)
            stroke_w = max(1.0, min(5.0, 1.0 + (w * 0.4)))
            if is_path_mode and p_id > 0:
                c_idx = (p_id - 1) % len(PATH_COLORS)
                path_edge_color = QColor(PATH_COLORS[c_idx])
            else:
                path_edge_color = None

            is_connected = False
            if selected_set:
                is_connected = (u in selected_set or v in selected_set)
            elif self.hovered_node:
                is_connected = (u == self.hovered_node or v == self.hovered_node)

            if is_connected:
                painter.setPen(QPen(active_edge_color, stroke_w + 1.2))
            elif path_edge_color:
                pen_col = QColor(path_edge_color)
                pen_col.setAlpha(120 if has_focus else 230)
                painter.setPen(QPen(pen_col, stroke_w + 1.0))
            else:
                pen_col = QColor(edge_color)
                pen_col.setAlpha(80 if has_focus else 180)
                painter.setPen(QPen(pen_col, stroke_w))

            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

            if self.show_arrows:
                dx = x2 - x1
                dy = y2 - y1
                dist = (dx * dx + dy * dy) ** 0.5
                if dist > 30:
                    mx = x1 + dx * 0.65
                    my = y1 + dy * 0.65
                    ux = dx / dist
                    uy = dy / dist
                    px = -uy
                    py = ux
                    arrow_size = 5.0
                    p1 = QPointF(mx, my)
                    p2 = QPointF(mx - ux * arrow_size + px * (arrow_size * 0.6), my - uy * arrow_size + py * (arrow_size * 0.6))
                    p3 = QPointF(mx - ux * arrow_size - px * (arrow_size * 0.6), my - uy * arrow_size - py * (arrow_size * 0.6))
                    arrow_brush = active_edge_color if is_connected else (path_edge_color if path_edge_color else edge_color)
                    painter.setBrush(QBrush(arrow_brush))
                    painter.setPen(QPen(arrow_brush, 1.0))
                    painter.drawPolygon(p1, p2, p3)

        degrees = dict(self.graph.degree())
        max_deg = max(degrees.values()) if degrees else 1

        label_pen = QColor(P.SLATE_100 if self.dark_mode else P.SLATE_800)
        font_label = QFont("Arial", 9, QFont.Bold)
        painter.setFont(font_label)
        fm = QFontMetrics(font_label)

        for node, (x, y) in self.positions.items():
            deg = degrees.get(node, 1)
            r = max(8.0, min(24.0, 8.0 + (deg / max(1, max_deg)) * 16.0))
            n_type = self.graph.nodes[node].get("type", "Entity")
            hex_color = NODE_COLORS.get(n_type, NODE_COLORS["Entity"])
            node_color = QColor(hex_color)

            is_type_highlighted = (n_type in self.highlighted_types)
            is_focus = (node in selected_set or node == self.hovered_node)
            is_neighbor = False
            if selected_set:
                is_neighbor = any(
                    self.graph.has_edge(sn, node) or self.graph.has_edge(node, sn)
                    for sn in selected_set
                )
            elif self.hovered_node:
                is_neighbor = self.graph.has_edge(self.hovered_node, node) or self.graph.has_edge(node, self.hovered_node)

            is_path_mode = self.graph.graph.get("is_shortest_path", False)
            start_node_name = self.graph.graph.get("start_node")
            finish_node_name = self.graph.graph.get("finish_node")
            is_start = is_path_mode and (node == start_node_name)
            is_finish = is_path_mode and (node == finish_node_name)

            if is_start:
                painter.setPen(QPen(QColor(16, 185, 129, 90), 8.0))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(QPointF(x, y), r + 4, r + 4)
                painter.setPen(QPen(QColor(P.EMERALD_500), 3.5))
                painter.setBrush(QBrush(node_color))
                painter.drawEllipse(QPointF(x, y), r + 2, r + 2)
            elif is_finish:
                painter.setPen(QPen(QColor(239, 68, 68, 90), 8.0))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(QPointF(x, y), r + 4, r + 4)
                painter.setPen(QPen(QColor(P.DANGER), 3.5))
                painter.setBrush(QBrush(node_color))
                painter.drawEllipse(QPointF(x, y), r + 2, r + 2)
            elif is_focus:
                painter.setPen(QPen(QColor(P.AMBER_500), 3.5))
                painter.setBrush(QBrush(node_color))
                painter.drawEllipse(QPointF(x, y), r + 3, r + 3)
            elif is_neighbor:
                painter.setPen(QPen(QColor(P.SKY_600), 2.5))
                painter.setBrush(QBrush(node_color))
                painter.drawEllipse(QPointF(x, y), r + 1, r + 1)
            elif not is_type_highlighted:
                painter.setPen(QPen(bg_color, 1.0))
                c = QColor(node_color)
                c.setAlpha(45)
                painter.setBrush(QBrush(c))
                painter.drawEllipse(QPointF(x, y), r * 0.8, r * 0.8)
            else:
                dim = has_focus
                painter.setPen(QPen(bg_color, 2.0))
                c = QColor(node_color)
                if dim:
                    c.setAlpha(90)
                painter.setBrush(QBrush(c))
                painter.drawEllipse(QPointF(x, y), r, r)

            if self.show_labels:
                role_tag = " [START]" if is_start else (" [FINISH]" if is_finish else "")
                lbl_text = f"{node}{role_tag}"
                tw = fm.horizontalAdvance(lbl_text)
                th = fm.height()
                lbl_rect = QRectF(x - tw / 2.0 - 4, y + r + 4, tw + 8, th + 2)

                bg_lbl = QColor(bg_color)
                bg_lbl.setAlpha(180)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(bg_lbl))
                painter.drawRoundedRect(lbl_rect, 3, 3)

                cur_label_pen = QPen(label_pen)
                if not is_type_highlighted and not (is_start or is_finish or is_focus or is_path_mode):
                    col = cur_label_pen.color()
                    col.setAlpha(110)
                    cur_label_pen.setColor(col)

                painter.setPen(cur_label_pen)
                painter.drawText(lbl_rect, Qt.AlignCenter, lbl_text)

        painter.restore()
