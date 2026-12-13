import hashlib
from AnyQt.QtWidgets import QPushButton, QListWidget, QLabel


class _Palette:
    ACCENT = "#ea580c"
    ACCENT_HOVER = "#c2410c"
    ACCENT_LIGHT = "palette(highlight)"
    ACCENT_LIGHT_HOVER = "palette(midlight)"

    BG_BASE = "palette(base)"
    BG_SURFACE = "palette(alternate-base)"
    BG_MUTED = "palette(button)"

    BORDER = "palette(mid)"
    BORDER_LIGHT = "palette(midlight)"
    BORDER_ROW = "palette(midlight)"

    TEXT_STRONG = "palette(window-text)"
    TEXT_BASE = "palette(text)"
    TEXT_MUTED = "palette(window-text)"
    TEXT_FAINT = "palette(mid)"
    TEXT_DISABLED = "palette(mid)"

    DANGER = "#ef4444"
    DANGER_HOVER = "#dc2626"
    DANGER_LIGHT = "#fee2e2"
    INFO = "#2563eb"
    INFO_HOVER = "#1d4ed8"
    WARNING_BG = "#fff7ed"
    UTILITY = "#475569"
    UTILITY_HOVER = "#334155"

    IGNORE_ICON = "palette(mid)"

    TAG_PER_BG = "#e0e7ff"
    TAG_PER_FG = "#4338ca"
    TAG_ORG_BG = "#d1fae5"
    TAG_ORG_FG = "#065f46"
    TAG_LOC_BG = "#fef3c7"
    TAG_LOC_FG = "#92400e"
    TAG_MISC_BG = "#f1f5f9"
    TAG_MISC_FG = "#475569"

    DISABLED_BG = "palette(midlight)"
    DISABLED_FG = "palette(mid)"


P = _Palette()

TAG_COLORS = {
    "PER": (P.TAG_PER_BG, P.TAG_PER_FG),
    "ORG": (P.TAG_ORG_BG, P.TAG_ORG_FG),
    "LOC": (P.TAG_LOC_BG, P.TAG_LOC_FG),
    "MISC": (P.TAG_MISC_BG, P.TAG_MISC_FG),
}

TOPIC_COLORS = [
    "#fecaca", "#fed7aa", "#fde68a", "#d9f99d",
    "#bbf7d0", "#a7f3d0", "#99f6e4", "#a5f3fc",
    "#bae6fd", "#bfdbfe", "#c7d2fe", "#ddd6fe",
    "#e9d5ff", "#fbcfe8", "#fecdd3", "#fef08a",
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


def style_button_info(btn: QPushButton, font_size: int = 13) -> None:
    btn.setStyleSheet(
        f"QPushButton {{ font-weight: bold; background-color: {P.INFO}; color: white; border-radius: 4px; font-size: {font_size}px; }} "
        f"QPushButton:hover {{ background-color: {P.INFO_HOVER}; }}"
    )


def style_button_danger(btn: QPushButton, font_size: int = 12) -> None:
    btn.setStyleSheet(
        f"QPushButton {{ font-weight: bold; background-color: {P.DANGER}; color: white; border-radius: 4px; font-size: {font_size}px; }} "
        f"QPushButton:hover {{ background-color: {P.DANGER_HOVER}; }}"
    )


def style_button_outline_warning(btn: QPushButton) -> None:
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {P.WARNING_BG}; border: 1px solid {P.ACCENT}; border-radius: 4px; "
        f"font-weight: 500; color: {P.ACCENT}; padding: 0 10px; }} "
        f"QPushButton:hover {{ background-color: {P.ACCENT_LIGHT_HOVER}; }}"
    )


def style_button_utility(btn: QPushButton, font_size: int = 18) -> None:
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {P.UTILITY}; color: white; border-radius: 4px; font-size: {font_size}px; }} "
        f"QPushButton:hover {{ background-color: {P.UTILITY_HOVER}; }}"
    )
