import os
import html
import re
from AnyQt.QtGui import QIcon, QTextDocument
from AnyQt.QtCore import QUrl

def register_html_resources(text_document):
    icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icons", "link_external.svg")
    if os.path.exists(icon_path):
        pixmap = QIcon(icon_path).pixmap(14, 14)
        text_document.addResource(QTextDocument.ImageResource, QUrl("icon://link"), pixmap)

ENTITY_COLORS = {
    "PER": {"bg": "#dbeafe", "text": "#1e40af", "border": "#bfdbfe", "label": "PER"},
    "ORG": {"bg": "#d1fae5", "text": "#065f46", "border": "#a7f3d0", "label": "ORG"},
    "LOC": {"bg": "#fef3c7", "text": "#92400e", "border": "#fde68a", "label": "LOC"},
    "MISC": {"bg": "#f3e8ff", "text": "#6b21a8", "border": "#e9d5ff", "label": "MISC"}
}

def escape_text(text):
    if not text:
        return ""
    return html.escape(str(text))

def safe_float(val, default=0.0):
    if val is None:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default

def highlight_entities_in_text(raw_text, entities_dict):
    if not raw_text:
        return ""
    paras = [line.strip() for line in str(raw_text).splitlines() if line.strip()]
    if not paras:
        return ""
    escaped_body = "\n\n".join(escape_text(p) for p in paras)

    all_ents = []
    for etype, names in entities_dict.items():
        for name in names:
            name_clean = name.strip()
            if len(name_clean) > 1:
                all_ents.append((name_clean, etype))

    all_ents.sort(key=lambda x: len(x[0]), reverse=True)

    seen = set()
    unique_ents = []
    for name, etype in all_ents:
        lower_name = name.lower()
        if lower_name not in seen:
            seen.add(lower_name)
            unique_ents.append((name, etype))

    for name, etype in unique_ents:
        cfg = ENTITY_COLORS.get(etype, ENTITY_COLORS["MISC"])
        pattern = re.compile(r'\b(' + re.escape(escape_text(name)) + r')\b', re.IGNORECASE)
        replacement = (
            f'<span style="background-color: {cfg["bg"]}; color: {cfg["text"]}; '
            f'border: 1px solid {cfg["border"]}; padding: 1px 4px; border-radius: 3px; '
            f'font-weight: 600;">\\1 <span style="font-size: 9px; opacity: 0.8; font-weight: normal;">{cfg["label"]}</span></span>'
        )
        escaped_body = pattern.sub(replacement, escaped_body)

    escaped_body = escaped_body.replace("\n\n", "</p><p style='margin: 0 0 10px 0; line-height: 1.7;'>")
    return f"<p style='margin: 0 0 10px 0; line-height: 1.7;'>{escaped_body}</p>"

def render_status_badges_html(article_data, corpus_caps=None):
    badges = []

    primary_topic = article_data.get("primary_topic", "")
    topics = article_data.get("topics", [])
    if primary_topic or topics:
        major = primary_topic or (topics[0]["name"] if topics else "")
        total_topics = len(topics) if topics else 1
        extra = total_topics - 1
        extra_str = f" (+{extra})" if extra > 0 else ""
        label = f"Topics: {escape_text(major)}{extra_str}"
        badges.append(
            f'<a href="action:topics" style="text-decoration:none;">'
            f'<span style="background: #f0fdfa; color: #0f766e; border: 1px solid #ccfbf1; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">{label}</span>'
            f'</a>'
        )
    else:
        badges.append(
            '<a href="action:topics" style="text-decoration:none;">'
            '<span style="background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Topics: None <b style="color: #ef4444; font-size: 11px;">!</b></span>'
            '</a>'
        )

    entities = article_data.get("entities", {})
    per_count = len(entities.get("PER", []))
    loc_count = len(entities.get("LOC", []))
    org_count = len(entities.get("ORG", []))
    misc_count = len(entities.get("MISC", []))
    total_ner = per_count + loc_count + org_count + misc_count

    if total_ner > 0:
        ner_items = [
            ("PER", per_count, "#1e40af", "#dbeafe", "#bfdbfe"),
            ("LOC", loc_count, "#92400e", "#fef3c7", "#fde68a"),
            ("ORG", org_count, "#065f46", "#d1fae5", "#a7f3d0"),
            ("MISC", misc_count, "#6b21a8", "#f3e8ff", "#e9d5ff")
        ]
        for cat_name, cnt, text_col, bg_col, border_col in ner_items:
            if cnt > 0:
                badges.append(
                    f'<a href="action:ner_{cat_name}" style="text-decoration:none;">'
                    f'<span style="background: {bg_col}; color: {text_col}; border: 1px solid {border_col}; padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 600;">{cat_name} {cnt}</span>'
                    f'</a>'
                )
    else:
        badges.append(
            '<a href="action:ner" style="text-decoration:none;">'
            '<span style="background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Entities: 0 <b style="color: #ef4444; font-size: 11px;">!</b></span>'
            '</a>'
        )

    sentiment = article_data.get("sentiment", {})
    emotion = sentiment.get("emotion", "")
    emo_score = safe_float(sentiment.get("emotion_score", 0.0))
    if emotion:
        score_str = f" ({int(emo_score * 100)}%)" if emo_score > 0 else ""
        badges.append(
            f'<a href="action:emotion" style="text-decoration:none;">'
            f'<span style="background: #fdf4ff; color: #86198f; border: 1px solid #f5d0fe; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Emotion: {escape_text(emotion.capitalize())}{score_str}</span>'
            f'</a>'
        )
    else:
        badges.append(
            '<a href="action:emotion" style="text-decoration:none;">'
            '<span style="background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Emotion: None <b style="color: #ef4444; font-size: 11px;">!</b></span>'
            '</a>'
        )

    polarity = sentiment.get("polarity", "")
    pol_score = safe_float(sentiment.get("polarity_score", 0.0))
    if polarity:
        score_str = f" ({int(pol_score * 100)}%)" if pol_score > 0 else ""
        pol_lower = polarity.lower()
        if pol_lower == "positive":
            bg, col, border = "#f0fdf4", "#15803d", "#bbf7d0"
        elif pol_lower == "negative":
            bg, col, border = "#fef2f2", "#b91c1c", "#fecaca"
        else:
            bg, col, border = "#f8fafc", "#334155", "#e2e8f0"
        badges.append(
            f'<a href="action:sentiment" style="text-decoration:none;">'
            f'<span style="background: {bg}; color: {col}; border: 1px solid {border}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Sentiment: {escape_text(polarity.capitalize())}{score_str}</span>'
            f'</a>'
        )
    else:
        badges.append(
            '<a href="action:sentiment" style="text-decoration:none;">'
            '<span style="background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Sentiment: None <b style="color: #ef4444; font-size: 11px;">!</b></span>'
            '</a>'
        )

    return ' &nbsp; '.join(badges)

def render_article_html(article_data, corpus_caps=None, view_mode="article"):
    title = escape_text(article_data.get("title", ""))
    date_str = escape_text(
        article_data.get("date") or
        article_data.get("datepublished") or
        article_data.get("date_published") or
        article_data.get("published") or
        ""
    )
    author = escape_text(article_data.get("author") or article_data.get("autor") or "")
    publisher = escape_text(article_data.get("publisher") or article_data.get("source") or article_data.get("zdroj") or "")
    url = article_data.get("url") or article_data.get("link") or ""
    perex = escape_text(article_data.get("perex", ""))
    category = escape_text(article_data.get("category") or article_data.get("section") or "")

    status_strip = render_status_badges_html(article_data, corpus_caps)

    meta_parts = []
    if publisher:
        meta_parts.append(f'<span style="background-color: #0284c7; color: white; padding: 2px 7px; border-radius: 3px; font-weight: bold; font-size: 11px;">{publisher}</span>')
    if category:
        meta_parts.append(f'<span style="background-color: #e2e8f0; color: #334155; padding: 2px 7px; border-radius: 3px; font-size: 11px;">{category}</span>')
    if author:
        meta_parts.append(f'<span style="color: #475569; font-size: 12px;">Author: <b>{author}</b></span>')
    if date_str:
        meta_parts.append(f'<span style="color: #64748b; font-size: 12px;">Date: {date_str}</span>')
    if url:
        esc_url = escape_text(url)
        meta_parts.append(
            f'<a href="{esc_url}" title="{esc_url}" style="text-decoration: none; display: inline-block; background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 4px; padding: 2px 6px; vertical-align: middle;">'
            f'<img src="icon://link" width="13" height="13" style="vertical-align: middle;" alt="Link">'
            f'</a>'
        )

    meta_line = ' &nbsp;•&nbsp; '.join(meta_parts)

    perex_block = ""
    if perex:
        perex_block = (
            f'<div style="background-color: #f8fafc; border-left: 4px solid #0284c7; '
            f'padding: 12px 16px; margin: 16px 0; border-radius: 0 4px 4px 0; '
            f'font-size: 14px; font-weight: 500; color: #1e293b; line-height: 1.6;">'
            f'{perex}</div>'
        )

    entity_drawer_html = ""
    if view_mode == "article":
        body_text = article_data.get("body", article_data.get("text", ""))
        paras = [line.strip() for line in str(body_text).splitlines() if line.strip()]
        if not paras:
            content_html = '<p style="color: #94a3b8; font-style: italic;">No article body text available.</p>'
        else:
            escaped_paras = [f"<p style='margin: 0 0 10px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = f'<div style="font-size: 13px; color: #1e293b;">{"".join(escaped_paras)}</div>'
    elif view_mode == "filtered":
        content_text = article_data.get("filtered_content", "")
        paras = [line.strip() for line in str(content_text).splitlines() if line.strip()]
        if not paras:
            content_html = (
                '<div style="background: #fef2f2; border: 1px solid #fecaca; padding: 14px; border-radius: 6px; margin-top: 15px;">'
                '<b style="color: #991b1b;">Filtered content is not available for this article.</b><br>'
                '<span style="color: #7f1d1d; font-size: 12px;">Add the <b>Corpus Cleaner</b> widget to generate filtered tokens.</span> '
                '<a href="help:cleaner" style="color: #b91c1c; font-weight: bold;">Learn More</a>'
                '</div>'
            )
        else:
            escaped_paras = [f"<p style='margin: 0 0 8px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = (
                '<div style="background: #f1f5f9; padding: 6px 12px; border-radius: 4px; font-size: 11px; color: #475569; margin-bottom: 10px;">'
                'Viewing Filtered / Sanitized Content'
                '</div>'
                f'<div style="font-size: 13px; line-height: 1.7; color: #334155;">{"".join(escaped_paras)}</div>'
            )
    elif view_mode == "raw":
        body_text = article_data.get("body", "")
        paras = [line.strip() for line in str(body_text).splitlines() if line.strip()]
        if not paras:
            content_html = '<p style="color: #94a3b8; font-style: italic;">No article body text available.</p>'
        else:
            escaped_paras = [f"<p style='margin: 0 0 10px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = f'<div style="font-size: 14px; line-height: 1.7; color: #1e293b;">{"".join(escaped_paras)}</div>'
    else:
        body_text = article_data.get("body", "")
        if not body_text:
            content_html = '<p style="color: #94a3b8; font-style: italic;">No article body text available.</p>'
        elif article_data.get("capabilities", {}).get("ner"):
            content_html = highlight_entities_in_text(body_text, article_data["entities"])
        else:
            paras = [line.strip() for line in str(body_text).splitlines() if line.strip()]
            escaped_paras = [f"<p style='margin: 0 0 10px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = (
                '<div style="background: #fffbeb; border: 1px solid #fef3c7; padding: 10px 14px; border-radius: 6px; margin-bottom: 12px; font-size: 12px; color: #92400e;">'
                '<b>Named Entities not extracted.</b> Displaying raw body text. '
                '<a href="help:ner" style="color: #b45309; font-weight: bold;">Add NER Labeler</a>'
                '</div>'
                f'<div style="font-size: 14px; line-height: 1.7; color: #1e293b;">{"".join(escaped_paras)}</div>'
            )
        entity_drawer_html = render_entity_pills_html(article_data)

    status_box = f'<div class="status-container">{status_strip}</div>' if status_strip else ""
    drawer_section = f'<hr>{entity_drawer_html}' if entity_drawer_html else ""

    html_doc = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
      body {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        margin: 18px 24px;
        background-color: #ffffff;
        color: #0f172a;
      }}
      h1 {{
        font-size: 20px;
        line-height: 1.35;
        margin: 0 0 10px 0;
        color: #0f172a;
      }}
      .status-container {{
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 8px 12px;
        margin-bottom: 16px;
      }}
      .meta-line {{
        margin-bottom: 14px;
        line-height: 1.6;
      }}
      hr {{
        border: none;
        border-top: 1px solid #e2e8f0;
        margin: 16px 0;
      }}
    </style>
    </head>
    <body>
      {status_box}
      <h1>{title}</h1>
      <div class="meta-line">
        {meta_line}
      </div>
      {perex_block}
      <div style="margin-top: 12px;">
        {content_html}
      </div>
      {drawer_section}
    </body>
    </html>
    """
    return html_doc

def render_entity_pills_html(article_data):
    caps = article_data.get("capabilities", {})
    if not caps.get("ner"):
        return (
            '<div style="background: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 6px; padding: 12px 16px; margin-top: 16px;">'
            '<span style="font-size: 12px; color: #64748b;">Named Entities are not available for this corpus. </span>'
            '<a href="help:ner" style="font-size: 12px; color: #0284c7; font-weight: bold; text-decoration: none;">Click to see how to add the NER Labeler widget</a>'
            '</div>'
        )

    entities = article_data.get("entities", {})
    entity_sentiment = article_data.get("entity_sentiment", {})
    sections = []

    cat_labels = [
        ("PER", "Persons", "#1e40af", "#dbeafe"),
        ("ORG", "Organizations", "#065f46", "#d1fae5"),
        ("LOC", "Locations", "#92400e", "#fef3c7"),
        ("MISC", "Miscellaneous", "#6b21a8", "#f3e8ff")
    ]

    has_any = False
    for c_code, c_name, text_col, bg_col in cat_labels:
        items = entities.get(c_code, [])
        if not items:
            continue
        has_any = True
        pills = []
        for name in items:
            sent_badge = ""
            if name in entity_sentiment:
                s_info = entity_sentiment[name]
                avg_score = s_info.get("avg", 0.0)
                score_col = "#15803d" if avg_score > 0.05 else ("#b91c1c" if avg_score < -0.05 else "#64748b")
                sent_badge = f' <span style="font-size: 9px; color: {score_col}; font-weight: bold;">({avg_score:+.2f})</span>'
            pills.append(
                f'<span style="background: {bg_col}; color: {text_col}; border-radius: 12px; '
                f'padding: 3px 9px; font-size: 11px; font-weight: 500; display: inline-block; margin: 2px 4px 2px 0;">'
                f'{escape_text(name)}{sent_badge}</span>'
            )
        sections.append(
            f'<div style="margin-bottom: 8px;">'
            f'<b style="font-size: 11px; text-transform: uppercase; color: {text_col};">{c_name} ({len(items)}):</b><br>'
            f'<div style="margin-top: 4px;">{" ".join(pills)}</div>'
            f'</div>'
        )

    if not has_any:
        return '<p style="color: #94a3b8; font-size: 12px;">No entities found in this article.</p>'

    return (
        '<div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px 16px;">'
        '<b style="font-size: 13px; color: #1e293b; display: block; margin-bottom: 8px;">Extracted Entities in this Article</b>'
        + "".join(sections) +
        '</div>'
    )
