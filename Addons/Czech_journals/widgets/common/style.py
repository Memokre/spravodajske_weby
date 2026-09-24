from AnyQt.QtWidgets import QPushButton, QListWidget, QLabel


class _Palette:
    ACCENT = "#ea580c"
    ACCENT_HOVER = "#c2410c"
    ACCENT_LIGHT = "#fff7ed"
    ACCENT_LIGHT_HOVER = "#fed7aa"

    BG_BASE = "#ffffff"
    BG_SURFACE = "#f8fafc"
    BG_MUTED = "#f1f5f9"

    BORDER = "#cbd5e1"
    BORDER_LIGHT = "#e2e8f0"
    BORDER_ROW = "#f1f5f9"

    TEXT_STRONG = "#1e293b"
    TEXT_BASE = "#334155"
    TEXT_MUTED = "#475569"
    TEXT_FAINT = "#64748b"
    TEXT_DISABLED = "#94a3b8"

    DANGER = "#ef4444"
    DANGER_LIGHT = "#fee2e2"

    IGNORE_ICON = "#cbd5e1"

    TAG_PER_BG = "#e0e7ff"
    TAG_PER_FG = "#4338ca"
    TAG_ORG_BG = "#d1fae5"
    TAG_ORG_FG = "#065f46"
    TAG_LOC_BG = "#fef3c7"
    TAG_LOC_FG = "#92400e"
    TAG_MISC_BG = "#f1f5f9"
    TAG_MISC_FG = "#475569"

    DISABLED_BG = "#cbd5e1"
    DISABLED_FG = "#94a3b8"


P = _Palette()

TAG_COLORS = {
    "PER": (P.TAG_PER_BG, P.TAG_PER_FG),
    "ORG": (P.TAG_ORG_BG, P.TAG_ORG_FG),
    "LOC": (P.TAG_LOC_BG, P.TAG_LOC_FG),
    "MISC": (P.TAG_MISC_BG, P.TAG_MISC_FG),
}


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


def style_button_primary(btn: QPushButton, font_size: int = 14) -> None:
    btn.setStyleSheet(f"""
        QPushButton {{
            background-color: {P.ACCENT};
            color: white;
            font-weight: bold;
            font-size: {font_size}px;
            padding: 8px 24px;
            border-radius: 4px;
            border: none;
        }}
        QPushButton:hover {{
            background-color: {P.ACCENT_HOVER};
        }}
        QPushButton:disabled {{
            background-color: {P.DISABLED_BG};
            color: {P.DISABLED_FG};
        }}
    """)


def style_button_secondary(btn: QPushButton) -> None:
    btn.setStyleSheet(f"""
        QPushButton {{
            padding: 8px;
            font-weight: bold;
            background: {P.BG_MUTED};
            border: 1px solid {P.BORDER};
            border-radius: 4px;
            color: {P.TEXT_MUTED};
        }}
        QPushButton:hover {{
            background: {P.BORDER};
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
            background: {P.ACCENT_HOVER};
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
            background: {P.DANGER_LIGHT};
            border-radius: 10px;
        }}
    """)


def label_style_section(lbl: QLabel) -> None:
    lbl.setStyleSheet(f"font-size: 13px; color: {P.TEXT_BASE};")


def label_style_caption(lbl: QLabel) -> None:
    lbl.setStyleSheet(f"font-size: 11px; color: {P.TEXT_MUTED};")
