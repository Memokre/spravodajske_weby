# Addons/Czech_journals/utils/theme.py

# --- Base UI Colors ---
UI_COLORS = {
    "bg": "#eaf0f6",            # Background
    "text": "#1e293b",          # Main Text
    "table_header": "#d2d6db",  # Table Header
    "action": "#FF9800",        # Action Button
    "border": "#cbd5e1",        # Default border
    "hover": "#f8fafc",         # Row hover
    "pill_bg": "#f1f5f9",       # Keyword pill background
    "pill_text": "#334155",     # Keyword text
    "pill_border": "#e2e8f0",   # Keyword border
    "pill_weight": "#94a3b8"    # Keyword weight text
}

# --- Topic Pastel Palette ---
TOPIC_COLORS = [
    '#fecaca', '#fed7aa', '#fde68a', '#d9f99d', 
    '#bbf7d0', '#a7f3d0', '#99f6e4', '#a5f3fc', 
    '#bae6fd', '#bfdbfe', '#c7d2fe', '#ddd6fe', 
    '#e9d5ff', '#fbcfe8', '#fecdd3', '#fef08a'
]

def get_color_for_topic(name: str) -> str:
    """Returns a deterministic pastel color for a given topic name."""
    h = hash(name) % len(TOPIC_COLORS)
    return TOPIC_COLORS[h]

def get_global_css() -> str:
    """Returns the master CSS string injected into all HTML-based widgets."""
    return f"""
        body {{ 
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; 
            background-color: {UI_COLORS['bg']}; 
            color: {UI_COLORS['text']}; 
            margin: 15px; 
        }}
        h1 {{ color: {UI_COLORS['text']}; margin-top: 0; font-size: 24px; }}
        p {{ font-size: 14px; opacity: 0.8; }}
        table {{ 
            width: 100%; 
            border-collapse: collapse; 
            margin-top: 20px; 
            background-color: #ffffff; 
            box-shadow: 0 1px 3px rgba(0,0,0,0.1); 
        }}
        th {{ 
            background-color: {UI_COLORS['table_header']}; 
            color: {UI_COLORS['text']}; 
            font-weight: bold; 
            padding: 12px; 
            text-align: left; 
            border-bottom: 2px solid {UI_COLORS['border']}; 
        }}
        td {{ 
            padding: 12px; 
            border-bottom: 1px solid {UI_COLORS['pill_border']}; 
            vertical-align: top; 
        }}
        tr:hover {{ background-color: {UI_COLORS['hover']}; }}
        
        .topic-name {{ 
            font-weight: bold; 
            font-size: 15px; 
            display: inline-block; 
            padding: 6px 12px; 
            border-radius: 6px; 
            color: {UI_COLORS['text']}; 
            border: 1px solid rgba(0,0,0,0.05); 
        }}
        .topic-prob {{ 
            font-size: 13px; 
            font-weight: bold; 
            margin-top: 6px; 
            margin-left: 2px;
            opacity: 0.7;
        }}
        .keyword-box {{ 
            display: inline-block; 
            color: {UI_COLORS['pill_text']}; 
            margin: 2px 6px 2px 0px; 
            font-size: 14px; 
        }}
        .keyword-weight {{ 
            color: {UI_COLORS['pill_weight']}; 
            font-size: 10px; 
            vertical-align: super;
            margin-left: 1px; 
        }}
    """
