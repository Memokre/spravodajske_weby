import hashlib
from AnyQt.QtWidgets import QPushButton, QListWidget, QLabel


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
            background-color: {hover_color(P.ACCENT)};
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
    btn.setStyleSheet(
        f"QPushButton {{ font-weight: bold; background-color: {P.INFO}; color: white; border-radius: 4px; font-size: {font_size}px; }} "
        f"QPushButton:hover {{ background-color: {hover_color(P.INFO)}; }}"
    )


def style_button_danger(btn: QPushButton, font_size: int = 12) -> None:
    btn.setStyleSheet(
        f"QPushButton {{ font-weight: bold; background-color: {P.DANGER}; color: white; border-radius: 4px; font-size: {font_size}px; }} "
        f"QPushButton:hover {{ background-color: {hover_color(P.DANGER)}; }}"
    )


def style_button_outline_warning(btn: QPushButton) -> None:
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {P.WARNING_BG}; border: 1px solid {P.ACCENT}; border-radius: 4px; "
        f"font-weight: 500; color: {P.ACCENT}; padding: 0 10px; }} "
        f"QPushButton:hover {{ background-color: {P.ACCENT_LIGHT_HOVER}; }}"
    )


def style_button_utility(btn: QPushButton, font_size: int = 18) -> None:
    btn.setStyleSheet(
        f"QPushButton {{ background-color: {P.SLATE_500}; color: white; border-radius: 4px; font-size: {font_size}px; }} "
        f"QPushButton:hover {{ background-color: {hover_color(P.SLATE_500)}; }}"
    )
