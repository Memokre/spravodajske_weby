import hashlib
from AnyQt.QtCore import Qt, QTimer, QRectF
from AnyQt.QtGui import QIcon, QPixmap, QPainter, QPen, QColor
from AnyQt.QtWidgets import (
    QPushButton, QListWidget, QLabel, QFrame, QVBoxLayout, QHBoxLayout,
    QTabWidget, QComboBox, QToolTip
)


def _mix_hex(hex_a: str, hex_b: str, t: float) -> str:
    a = hex_a.lstrip("#")
    b = hex_b.lstrip("#")
    r1, g1, b1 = int(a[0:2], 16), int(a[2:4], 16), int(a[4:6], 16)
    r2, g2, b2 = int(b[0:2], 16), int(b[2:4], 16), int(b[4:6], 16)
    r = round(r1 + (r2 - r1) * t)
    g = round(g1 + (g2 - g1) * t)
    bl = round(b1 + (b2 - b1) * t)
    return f"#{r:02x}{g:02x}{bl:02x}"


def color_branch(core_hex: str) -> dict:
    return {
        "tint": _mix_hex(core_hex, "#ffffff", 0.88),
        "soft": _mix_hex(core_hex, "#ffffff", 0.72),
        "base": core_hex,
        "dark": _mix_hex(core_hex, "#0f172a", 0.42),
    }


def hover_color(color: str, amount: float = 0.16) -> str:
    if not isinstance(color, str) or not color.startswith("#"):
        return color
    return _mix_hex(color, "#0f172a", amount)


CORE_GROUP_COLORS = {
    "blue": "#3b82f6",
    "emerald": "#10b981",
    "amber": "#f59e0b",
    "red": "#ef4444",
    "violet": "#8b5cf6",
    "pink": "#ec4899",
    "cyan": "#06b6d4",
    "orange": "#f97316",
    "teal": "#14b8a6",
    "indigo": "#6366f1",
    "lime": "#84cc16",
    "rose": "#e11d48",
    "sky": "#0284c7",
    "purple": "#a855f7",
    "fuchsia": "#c026d3",
    "slate": "#64748b",
}

GROUP_BRANCHES = {name: color_branch(hx) for name, hx in CORE_GROUP_COLORS.items()}
GROUP_COLORS = [b["base"] for b in GROUP_BRANCHES.values()]


def get_group_color(index: int, shade: str = "base") -> str:
    names = list(GROUP_BRANCHES.keys())
    branch = GROUP_BRANCHES[names[index % len(names)]]
    return branch.get(shade, branch["base"])


class _Palette:
    ACCENT = "#f97316"
    ACCENT_LIGHT = "palette(highlight)"
    ACCENT_LIGHT_HOVER = "palette(midlight)"

    BG_BASE = "palette(base)"
    BG_SURFACE = "palette(alternate-base)"
    BG_MUTED = "palette(button)"

    BORDER = "palette(mid)"
    BORDER_ROW = "palette(midlight)"

    TEXT_STRONG = "palette(window-text)"
    TEXT_BASE = "palette(text)"
    TEXT_MUTED = "palette(window-text)"
    TEXT_FAINT = "palette(mid)"
    TEXT_DISABLED = "palette(mid)"

    DANGER = "#ef4444"
    INFO = "#3b82f6"
    WARNING_BG = "#fff7ed"

    IGNORE_ICON = "palette(mid)"

    TAG_PER_BG = GROUP_BRANCHES["indigo"]["tint"]
    TAG_ORG_BG = GROUP_BRANCHES["emerald"]["tint"]

    DISABLED_BG = "palette(midlight)"
    DISABLED_FG = "palette(mid)"

    WHITE = "#ffffff"
    SLATE_100 = "#f1f5f9"
    SLATE_200 = "#e2e8f0"
    SLATE_300 = "#cbd5e1"
    SLATE_500 = "#64748b"
    SLATE_800 = "#1e293b"

    BLUE_100 = GROUP_BRANCHES["blue"]["tint"]
    BLUE_200 = GROUP_BRANCHES["blue"]["soft"]

    SKY_600 = CORE_GROUP_COLORS["sky"]

    TEAL_500 = CORE_GROUP_COLORS["teal"]

    INDIGO_500 = CORE_GROUP_COLORS["indigo"]
    INDIGO_800 = GROUP_BRANCHES["indigo"]["dark"]

    PURPLE_100 = GROUP_BRANCHES["purple"]["tint"]
    PURPLE_200 = GROUP_BRANCHES["purple"]["soft"]
    PURPLE_500 = CORE_GROUP_COLORS["purple"]

    FUCHSIA_800 = GROUP_BRANCHES["fuchsia"]["dark"]

    PINK_500 = CORE_GROUP_COLORS["pink"]

    RED_50 = GROUP_BRANCHES["red"]["tint"]
    RED_200 = GROUP_BRANCHES["red"]["soft"]
    RED_700 = GROUP_BRANCHES["red"]["dark"]

    AMBER_500 = CORE_GROUP_COLORS["amber"]
    AMBER_700 = GROUP_BRANCHES["amber"]["dark"]
    LIME_500 = CORE_GROUP_COLORS["lime"]

    EMERALD_500 = CORE_GROUP_COLORS["emerald"]

    GREEN_700 = GROUP_BRANCHES["emerald"]["dark"]


P = _Palette()

TAG_COLORS = {
    "PER": (P.TAG_PER_BG, P.INDIGO_800),
    "ORG": (P.TAG_ORG_BG, P.GREEN_700),
    "LOC": (P.WARNING_BG, P.AMBER_700),
    "MISC": (P.SLATE_100, P.SLATE_500),
}

TOPIC_COLORS = [
    b["soft"] for name, b in GROUP_BRANCHES.items() if name != "slate"
]


def get_color_for_topic(name: str) -> str:
    digest = hashlib.md5(str(name).encode("utf-8")).digest()
    idx = int.from_bytes(digest[:4], "little") % len(TOPIC_COLORS)
    return TOPIC_COLORS[idx]


def get_global_css() -> str:
    return """
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background-color: #eaf0f6;
            color: #1e293b;
            margin: 15px;
        }
        h1 { color: #1e293b; margin-top: 0; font-size: 24px; }
        p { font-size: 14px; opacity: 0.8; }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
            background-color: #ffffff;
            box-shadow: 0 1px 3px rgba(0,0,0,0.1);
        }
        th {
            background-color: #d2d6db;
            color: #1e293b;
            font-weight: bold;
            padding: 12px;
            text-align: left;
            border-bottom: 2px solid #cbd5e1;
        }
        td {
            padding: 12px;
            border-bottom: 1px solid #e2e8f0;
            vertical-align: top;
        }
        tr:hover { background-color: #f8fafc; }
        .topic-name {
            font-weight: bold;
            font-size: 15px;
            display: inline-block;
            padding: 6px 12px;
            border-radius: 6px;
            color: #1e293b;
            border: 1px solid rgba(0,0,0,0.05);
        }
        .topic-prob {
            font-size: 13px;
            font-weight: bold;
            margin-top: 6px;
            margin-left: 2px;
            opacity: 0.7;
        }
        .keyword-box {
            display: inline-block;
            color: #334155;
            margin: 2px 6px 2px 0px;
            font-size: 14px;
        }
        .keyword-weight {
            color: #94a3b8;
            font-size: 10px;
            vertical-align: super;
            margin-left: 1px;
        }
    """


def style_list_widget(widget: QListWidget, selected_bg: str = None) -> None:
    sel = selected_bg or P.ACCENT_LIGHT
    widget.setStyleSheet(f"""
        QListWidget {{
            border: 1px solid {P.BORDER};
            border-radius: 6px;
            background-color: {P.BG_BASE};
        }}
        QListWidget::item {{
            border-bottom: 1px solid {P.BORDER_ROW};
            border-radius: 4px;
        }}
        QListWidget::item:selected {{
            background-color: {sel};
        }}
        QListWidget::item:hover:!selected {{
            background-color: {P.BG_SURFACE};
        }}
    """)


def style_list_widget_no_select(widget: QListWidget) -> None:
    widget.setStyleSheet(f"""
        QListWidget {{
            border: 1px solid {P.BORDER};
            border-radius: 6px;
            background-color: {P.BG_BASE};
        }}
        QListWidget::item {{
            border-bottom: 1px solid {P.BORDER_ROW};
            border-radius: 4px;
        }}
        QListWidget::item:hover {{
            background-color: {P.BG_SURFACE};
        }}
    """)


def _adjust_hex(hex_color: str, factor: float) -> str:
    col = QColor(hex_color)
    if not col.isValid():
        return hex_color
    if factor >= 1.0:
        col = col.lighter(int(round(factor * 100)))
    else:
        col = col.darker(int(round((1.0 / max(0.05, factor)) * 100)))
    return col.name()


def _solid_button_qss(base_color: str, font_size: int = 13, pad_v: int = 6, pad_h: int = 16, radius: int = 4) -> str:
    top = _adjust_hex(base_color, 1.08)
    bot = _adjust_hex(base_color, 0.94)
    h_top = _adjust_hex(hover_color(base_color), 1.06)
    h_bot = _adjust_hex(hover_color(base_color), 0.95)
    p_top = _adjust_hex(base_color, 0.86)
    p_bot = _adjust_hex(base_color, 0.94)
    pad_top_p = pad_v + 1
    pad_bot_p = max(0, pad_v - 1)
    return f"""
        QPushButton {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top}, stop:1 {bot});
            color: white;
            font-weight: bold;
            font-size: {font_size}px;
            padding: {pad_v}px {pad_h}px;
            border-radius: {radius}px;
            border-top: 1px solid rgba(255, 255, 255, 0.35);
            border-bottom: 1px solid rgba(0, 0, 0, 0.24);
            border-left: 1px solid rgba(0, 0, 0, 0.08);
            border-right: 1px solid rgba(0, 0, 0, 0.08);
        }}
        QPushButton:hover {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {h_top}, stop:1 {h_bot});
        }}
        QPushButton:pressed {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {p_top}, stop:1 {p_bot});
            border-top: 1px solid rgba(0, 0, 0, 0.26);
            border-bottom: 1px solid rgba(255, 255, 255, 0.16);
            padding-top: {pad_top_p}px;
            padding-bottom: {pad_bot_p}px;
        }}
        QPushButton:disabled {{
            background: {P.DISABLED_BG};
            color: {P.DISABLED_FG};
            border: 1px solid {P.BORDER};
        }}
    """


def style_button_primary(btn: QPushButton, font_size: int = 14) -> None:
    btn.setCursor(Qt.PointingHandCursor)
    btn.setStyleSheet(_solid_button_qss(P.ACCENT, font_size=font_size, pad_v=8, pad_h=24, radius=4))


def style_button_disabled(btn: QPushButton, font_size: int = 12) -> None:
    btn.setStyleSheet(f"""
        QPushButton {{
            background-color: {P.DISABLED_BG};
            color: {P.DISABLED_FG};
            font-weight: bold;
            font-size: {font_size}px;
            padding: 8px 24px;
            border-radius: 4px;
            border: 1px solid {P.BORDER};
        }}
    """)


def style_button_secondary(btn: QPushButton, font_size: int | None = None) -> None:
    btn.setCursor(Qt.PointingHandCursor)
    font_rule = f"font-size: {int(font_size)}px;" if font_size is not None else ""
    compact = font_size is not None and font_size <= 11
    pad = "2px 10px" if compact else "7px 12px"
    pad_pressed_top = "3px" if compact else "8px"
    pad_pressed_bottom = "1px" if compact else "6px"
    btn.setStyleSheet(f"""
        QPushButton {{
            padding: {pad};
            font-weight: bold;
            {font_rule}
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {P.WHITE}, stop:1 {P.BG_MUTED});
            border: 1px solid {P.BORDER};
            border-top: 1px solid {P.WHITE};
            border-bottom: 1px solid {P.SLATE_300};
            border-radius: 4px;
            color: {P.TEXT_MUTED};
        }}
        QPushButton:hover {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {P.BG_MUTED}, stop:1 {P.BORDER});
            color: {P.TEXT_BASE};
        }}
        QPushButton:pressed {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {P.BORDER}, stop:1 {P.BG_MUTED});
            border-top: 1px solid {P.SLATE_300};
            border-bottom: 1px solid {P.WHITE};
            padding-top: {pad_pressed_top};
            padding-bottom: {pad_pressed_bottom};
        }}
        QPushButton:disabled {{
            background: {P.DISABLED_BG};
            color: {P.DISABLED_FG};
            border: 1px solid {P.BORDER};
        }}
    """)


def style_button_icon_add(btn: QPushButton) -> None:
    btn.setStyleSheet(f"""
        QPushButton {{
            font-weight: bold;
            font-size: 16px;
            background: {P.ACCENT};
            color: white;
            border-radius: 12px;
            padding-bottom: 2px;
            border: none;
        }}
        QPushButton:hover {{
            background: {hover_color(P.ACCENT)};
        }}
    """)


def style_button_ignore_active(btn: QPushButton) -> None:
    btn.setStyleSheet(f"""
        QPushButton {{
            color: {P.ACCENT};
            font-weight: bold;
            font-size: 13px;
            border: none;
            background: {P.ACCENT_LIGHT};
            border-radius: 10px;
            margin: 0;
        }}
        QPushButton:hover {{
            background: {P.ACCENT_LIGHT_HOVER};
        }}
    """)


def style_button_ignore_inactive(btn: QPushButton) -> None:
    btn.setStyleSheet(f"""
        QPushButton {{
            color: {P.IGNORE_ICON};
            font-size: 13px;
            border: none;
            background: transparent;
            border-radius: 10px;
            margin: 0;
        }}
        QPushButton:hover {{
            color: {P.ACCENT};
            background: {P.ACCENT_LIGHT};
        }}
    """)


def style_button_delete(btn: QPushButton) -> None:
    btn.setStyleSheet(f"""
        QPushButton {{
            color: {P.DANGER};
            font-weight: bold;
            font-size: 18px;
            border: none;
            background: transparent;
            margin: 0;
            padding-bottom: 3px;
        }}
        QPushButton:hover {{
            background: {P.RED_50};
            border-radius: 10px;
        }}
    """)


def label_style_section(lbl: QLabel) -> None:
    lbl.setStyleSheet(f"font-size: 13px; color: {P.TEXT_BASE};")


def label_style_caption(lbl: QLabel) -> None:
    lbl.setStyleSheet(f"font-size: 11px; color: {P.TEXT_MUTED};")


def style_button_info(btn: QPushButton, font_size: int = 13) -> None:
    btn.setCursor(Qt.PointingHandCursor)
    btn.setStyleSheet(_solid_button_qss(P.INFO, font_size=font_size, pad_v=6, pad_h=14, radius=4))


def style_button_danger(btn: QPushButton, font_size: int = 12) -> None:
    btn.setCursor(Qt.PointingHandCursor)
    btn.setStyleSheet(_solid_button_qss(P.DANGER, font_size=font_size, pad_v=6, pad_h=14, radius=4))


def style_button_outline_warning(btn: QPushButton) -> None:
    btn.setCursor(Qt.PointingHandCursor)
    btn.setStyleSheet(f"""
        QPushButton {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {P.WHITE}, stop:1 {P.WARNING_BG});
            border: 1px solid {P.ACCENT};
            border-radius: 4px;
            font-weight: 500;
            color: {P.ACCENT};
            padding: 4px 10px;
        }}
        QPushButton:hover {{
            background: {P.ACCENT_LIGHT_HOVER};
        }}
        QPushButton:pressed {{
            background: {P.ACCENT_LIGHT};
            padding-top: 5px;
            padding-bottom: 3px;
        }}
        QPushButton:disabled {{
            background: {P.DISABLED_BG};
            color: {P.DISABLED_FG};
            border: 1px solid {P.BORDER};
        }}
    """)


def style_button_utility(btn: QPushButton, font_size: int = 18) -> None:
    btn.setCursor(Qt.PointingHandCursor)
    btn.setStyleSheet(_solid_button_qss(P.SLATE_500, font_size=font_size, pad_v=4, pad_h=10, radius=4))


def build_card(title: str = None, parent=None, padding: int = 10, help_text: str = None):
    card = QFrame(parent)
    card.setObjectName("cjCard")
    card.setStyleSheet(
        f"QFrame#cjCard {{ border: 1px solid {P.SLATE_200}; border-radius: 6px; background: white; }}"
    )
    layout = QVBoxLayout(card)
    layout.setContentsMargins(padding, padding, padding, padding)
    layout.setSpacing(6)
    if title or help_text:
        hdr = QHBoxLayout()
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(6)
        if title:
            lbl = QLabel(title)
            lbl.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {P.SLATE_800}; border: none;")
            hdr.addWidget(lbl)
        hdr.addStretch(1)
        if help_text:
            hdr.addWidget(HelpButton(help_text, parent=card))
        layout.addLayout(hdr)
    return card, layout


def style_tab_widget(tabs: QTabWidget) -> None:
    tabs.setStyleSheet(
        f"""
        QTabWidget::pane {{
            border: 1px solid {P.SLATE_200};
            border-radius: 6px;
            background: white;
            top: -1px;
        }}
        QTabBar::tab {{
            background: {P.SLATE_100};
            color: {P.SLATE_500};
            border: 1px solid {P.SLATE_200};
            border-bottom: none;
            border-top-left-radius: 5px;
            border-top-right-radius: 5px;
            padding: 6px 14px;
            margin-right: 2px;
            font-weight: bold;
            font-size: 11px;
        }}
        QTabBar::tab:selected {{
            background: white;
            color: {P.SLATE_800};
            border-bottom: 2px solid {P.ACCENT};
        }}
        QTabBar::tab:hover:!selected {{
            background: {P.SLATE_200};
        }}
        """
    )


def style_combo(combo: QComboBox) -> None:
    combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
    combo.setStyleSheet(
        f"""
        QComboBox {{
            padding: 3px 8px;
            font-size: 11px;
            border: 1px solid {P.SLATE_300};
            border-radius: 4px;
            background-color: {P.SLATE_100};
            color: {P.SLATE_800};
        }}
        QComboBox:hover {{
            border-color: {P.SLATE_500};
            background-color: {P.SLATE_200};
        }}
        """
    )


def make_cli_icon(color: str = None, size: int = 20) -> QIcon:
    col = QColor(color or P.WHITE)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(col, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawRoundedRect(QRectF(2.0, 3.0, size - 4.0, size - 6.0), 2.5, 2.5)
    p.drawLine(5, 8, 9, 10)
    p.drawLine(9, 10, 5, 12)
    p.drawLine(10, 13, 15, 13)
    p.end()
    return QIcon(pm)


def make_clipboard_icon(color: str = None, size: int = 16) -> QIcon:
    col = QColor(color or P.WHITE)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(col, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawRoundedRect(QRectF(3.0, 3.5, size - 6.0, size - 5.0), 1.5, 1.5)
    p.drawRoundedRect(QRectF(5.5, 1.5, size - 11.0, 3.0), 1.0, 1.0)
    p.end()
    return QIcon(pm)


def make_dot_icon(color: str, size: int = 10) -> QIcon:
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return QIcon(pm)


def make_gear_icon(color: str = None, size: int = 16) -> QIcon:
    import math
    col = QColor(color or P.SLATE_800)
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(col, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    cx = size / 2.0
    cy = size / 2.0
    r_inner = size * 0.19
    r_mid = size * 0.34
    r_outer = size * 0.44
    p.drawEllipse(QRectF(cx - r_inner, cy - r_inner, r_inner * 2.0, r_inner * 2.0))
    p.drawEllipse(QRectF(cx - r_mid, cy - r_mid, r_mid * 2.0, r_mid * 2.0))
    for i in range(8):
        ang = i * (math.pi / 4.0)
        x1 = cx + r_mid * math.cos(ang)
        y1 = cy + r_mid * math.sin(ang)
        x2 = cx + r_outer * math.cos(ang)
        y2 = cy + r_outer * math.sin(ang)
        p.drawLine(int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2)))
    p.end()
    return QIcon(pm)


def style_pill_button(btn: QPushButton, checked: bool = False) -> None:
    btn.setCheckable(True)
    btn.setChecked(checked)
    btn.setStyleSheet(
        f"""
        QPushButton {{
            font-size: 10px;
            font-weight: bold;
            padding: 4px 8px;
            border: 1px solid {P.SLATE_300};
            border-radius: 4px;
            background: white;
            color: {P.SLATE_500};
        }}
        QPushButton:checked {{
            background: {P.ACCENT};
            color: white;
            border-color: {P.ACCENT};
        }}
        QPushButton:hover:!checked {{
            background: {P.SLATE_100};
        }}
        """
    )


class HelpButton(QPushButton):
    def __init__(self, text: str, parent=None, delay_ms: int = 400):
        super().__init__("?", parent)
        self._help_text = str(text or "")
        self.setFixedSize(18, 18)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet(
            f"""
            QPushButton {{
                border: 1px solid {P.SLATE_300};
                border-radius: 9px;
                background: {P.WHITE};
                color: {P.SLATE_500};
                font-size: 11px;
                font-weight: bold;
                padding: 0px;
            }}
            QPushButton:hover {{
                border-color: {P.ACCENT};
                color: {P.ACCENT};
                background: {P.SLATE_100};
            }}
            """
        )
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(delay_ms)
        self._hover_timer.timeout.connect(self.show_help)
        self.clicked.connect(self._on_clicked)

    def set_help_text(self, text: str) -> None:
        self._help_text = str(text or "")

    def show_help(self) -> None:
        if not self._help_text:
            return
        import html
        safe_html = "<div style='max-width: 260px;'>" + html.escape(self._help_text).replace("\n", "<br>") + "</div>"
        pos = self.mapToGlobal(self.rect().bottomLeft())
        win = self.window()
        if win is not None:
            w_rect = win.frameGeometry()
            x = max(w_rect.left() + 8, min(pos.x(), w_rect.right() - 280))
            y = max(w_rect.top() + 8, min(pos.y(), w_rect.bottom() - 80))
            pos.setX(x)
            pos.setY(y)
        QToolTip.showText(pos, safe_html, self)

    def _on_clicked(self) -> None:
        self._hover_timer.stop()
        self.show_help()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover_timer.start()

    def leaveEvent(self, event) -> None:
        self._hover_timer.stop()
        super().leaveEvent(event)
