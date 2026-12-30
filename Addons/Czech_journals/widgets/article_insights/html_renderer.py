import os
import html
import re
from AnyQt.QtGui import QIcon, QTextDocument
from AnyQt.QtCore import QUrl
from Addons.Czech_journals.widgets.common.style import P

def register_html_resources(text_document):
    icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icons", "link_external.svg")
    if os.path.exists(icon_path):
        pixmap = QIcon(icon_path).pixmap(14, 14)
        text_document.addResource(QTextDocument.ImageResource, QUrl("icon://link"), pixmap)

ENTITY_COLORS = {
    "PER": {"bg": P.BLUE_100, "text": P.INDIGO_800, "border": P.BLUE_200, "label": "PER"},
    "ORG": {"bg": P.TAG_ORG_BG, "text": P.GREEN_700, "border": P.TAG_ORG_BG, "label": "ORG"},
    "LOC": {"bg": P.WARNING_BG, "text": P.AMBER_700, "border": P.WARNING_BG, "label": "LOC"},
    "MISC": {"bg": P.PURPLE_100, "text": P.INDIGO_800, "border": P.PURPLE_200, "label": "MISC"}
}

def escape_text(text):
    if not text:
        return ""
    return html.escape(str(text))

from Addons.Czech_journals.utils.corpus import safe_float, POLARITY_PALETTE, EMOTION_PALETTE
from Addons.Czech_journals.widgets.common.style import P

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
    tab_style = (
        f"background: {P.BLUE_100}; color: {P.INDIGO_800}; border: 1px solid {P.BLUE_200}; "
        "padding: 3px 11px; border-radius: 12px; font-size: 11px; font-weight: 700; letter-spacing: 0.3px;"
    )

    has_topics = bool(article_data.get("primary_topic") or article_data.get("topics"))
    t_warn = "" if has_topics else f" <b style='color:{P.DANGER};'>!</b>"
    badges.append(f'<a href="action:topics" style="text-decoration:none;"><span style="{tab_style}">TOPICS{t_warn}</span></a>')

    entities = article_data.get("entities", {})
    total_ner = sum(len(entities.get(k, [])) for k in ("PER", "LOC", "ORG", "MISC"))
    n_warn = "" if total_ner > 0 else f" <b style='color:{P.DANGER};'>!</b>"
    badges.append(f'<a href="action:ner" style="text-decoration:none;"><span style="{tab_style}">NER{n_warn}</span></a>')

    sentiment = article_data.get("sentiment", {})
    polarity = str(sentiment.get("polarity") or "").strip()
    emotion = str(sentiment.get("emotion") or "").strip()
    if polarity or emotion:
        pol_dot = POLARITY_PALETTE.get(polarity.lower(), P.INDIGO_800) if polarity else P.INDIGO_800
        s_dot = f'<span style="color:{pol_dot};">&#9679;</span> '
        badges.append(f'<a href="action:sentiment" style="text-decoration:none;"><span style="{tab_style}">{s_dot}SENTIMENT</span></a>')
    else:
        badges.append(f'<a href="action:sentiment" style="text-decoration:none;"><span style="{tab_style}">SENTIMENT <b style="color:{P.DANGER};">!</b></span></a>')

    theme_label = str(article_data.get("theme_label") or "").strip()
    has_theme = bool(theme_label and theme_label.lower() not in ("nan", "none", "?"))
    th_warn = "" if has_theme else f" <b style='color:{P.DANGER};'>!</b>"
    badges.append(f'<a href="action:theme" style="text-decoration:none;"><span style="{tab_style}">THEMES{th_warn}</span></a>')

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
        meta_parts.append(f'<span style="color: {P.SLATE_800}; font-weight: bold; font-size: 12px;">{publisher}</span>')
    if category:
        meta_parts.append(f'<span style="color: {P.SLATE_500}; font-size: 12px;">{category}</span>')
    if author:
        meta_parts.append(f'<span style="color: {P.SLATE_500}; font-size: 12px;">Author: <b>{author}</b></span>')
    if date_str:
        meta_parts.append(f'<span style="color: {P.SLATE_500}; font-size: 12px;">Date: {date_str}</span>')
    if url:
        esc_url = escape_text(url)
        meta_parts.append(
            f'<a href="{esc_url}" title="{esc_url}" style="text-decoration: none; display: inline-block; background-color: {P.BLUE_100}; border: 1px solid {P.BLUE_200}; border-radius: 4px; padding: 2px 6px; vertical-align: middle;">'
            f'<img src="icon://link" width="13" height="13" style="vertical-align: middle;" alt="Link">'
            f'</a>'
        )

    raw_title = str(article_data.get("title", "") or "")
    t_len = len(raw_title)
    if t_len <= 42:
        title_px = 20
    elif t_len <= 60:
        title_px = 18
    elif t_len <= 80:
        title_px = 16
    else:
        title_px = 14

    if url:
        esc_url = escape_text(url)
        title_html = (
            f'<a href="{esc_url}" title="Open online article: {esc_url}" '
            f'style="color: {P.SLATE_800}; text-decoration: none;">{title} '
            f'<span style="font-size: 12px; color: {P.SKY_600};">&#8599;</span></a>'
        )
    else:
        title_html = title

    summary_parts = []
    primary_topic = str(article_data.get("primary_topic") or "").strip()
    topics_list = article_data.get("topics") or []
    main_topic = primary_topic or (str(topics_list[0].get("name", "")).strip() if topics_list else "")
    if main_topic:
        summary_parts.append(
            f'<span style="color:{P.GREEN_700}; font-size:12px;"><b>Topic:</b> {escape_text(main_topic)}</span>'
        )
    theme_label = str(article_data.get("theme_label") or "").strip()
    theme_status = str(article_data.get("theme_status") or "").strip()
    if theme_label and theme_label.lower() not in ("nan", "none", "?"):
        st_lbl = f" ({escape_text(theme_status.capitalize())})" if theme_status else ""
        summary_parts.append(
            f'<span style="color:{P.INDIGO_800}; font-size:12px;"><b>Theme:</b> {escape_text(theme_label)}{st_lbl}</span>'
        )
    summary_line = ""
    if summary_parts:
        summary_line = f'<div style="margin: 0 0 8px 0; line-height: 1.5;">{" &nbsp;•&nbsp; ".join(summary_parts)}</div>'

    meta_line = ' &nbsp;•&nbsp; '.join(meta_parts)

    perex_block = ""
    if perex:
        perex_block = (
            f'<div style="background-color: {P.SLATE_100}; border-left: 4px solid {P.SKY_600}; '
            f'padding: 12px 16px; margin: 16px 0; border-radius: 0 4px 4px 0; '
            f'font-size: 14px; font-weight: 500; color: {P.SLATE_800}; line-height: 1.6;">'
            f'{perex}</div>'
        )

    entity_drawer_html = ""
    if view_mode == "article":
        body_text = article_data.get("body", article_data.get("text", ""))
        paras = [line.strip() for line in str(body_text).splitlines() if line.strip()]
        if not paras:
            content_html = f'<p style="color: {P.SLATE_300}; font-style: italic;">No article body text available.</p>'
        else:
            escaped_paras = [f"<p style='margin: 0 0 10px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = f'<div style="font-size: 13px; color: {P.SLATE_800};">{"".join(escaped_paras)}</div>'
    elif view_mode == "filtered":
        content_text = article_data.get("filtered_content", "")
        paras = [line.strip() for line in str(content_text).splitlines() if line.strip()]
        if not paras:
            content_html = (
                f'<div style="background: {P.RED_50}; border: 1px solid {P.RED_200}; padding: 14px; border-radius: 6px; margin-top: 15px;">'
                f'<b style="color: {P.RED_700};">Filtered content is not available for this article.</b><br>'
                f'<span style="color: {P.RED_700}; font-size: 12px;">Add the <b>Corpus Cleaner</b> widget to generate filtered tokens.</span> '
                f'<a href="help:cleaner" style="color: {P.RED_700}; font-weight: bold;">Learn More</a>'
                '</div>'
            )
        else:
            escaped_paras = [f"<p style='margin: 0 0 8px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = (
                f'<div style="background: {P.SLATE_100}; padding: 6px 12px; border-radius: 4px; font-size: 11px; color: {P.SLATE_500}; margin-bottom: 10px;">'
                'Viewing Filtered / Sanitized Content'
                '</div>'
                f'<div style="font-size: 13px; line-height: 1.7; color: {P.SLATE_500};">{"".join(escaped_paras)}</div>'
            )
    elif view_mode == "raw":
        body_text = article_data.get("body", "")
        paras = [line.strip() for line in str(body_text).splitlines() if line.strip()]
        if not paras:
            content_html = f'<p style="color: {P.SLATE_300}; font-style: italic;">No article body text available.</p>'
        else:
            escaped_paras = [f"<p style='margin: 0 0 10px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = f'<div style="font-size: 14px; line-height: 1.7; color: {P.SLATE_800};">{"".join(escaped_paras)}</div>'
    else:
        body_text = article_data.get("body", "")
        if not body_text:
            content_html = f'<p style="color: {P.SLATE_300}; font-style: italic;">No article body text available.</p>'
        elif article_data.get("capabilities", {}).get("ner"):
            content_html = highlight_entities_in_text(body_text, article_data["entities"])
        else:
            paras = [line.strip() for line in str(body_text).splitlines() if line.strip()]
            escaped_paras = [f"<p style='margin: 0 0 10px 0; line-height: 1.7;'>{escape_text(p)}</p>" for p in paras]
            content_html = (
                f'<div style="background: {P.WARNING_BG}; border: 1px solid {P.WARNING_BG}; padding: 10px 14px; border-radius: 6px; margin-bottom: 12px; font-size: 12px; color: {P.AMBER_700};">'
                '<b>Named Entities not extracted.</b> Displaying raw body text. '
                f'<a href="help:ner" style="color: {P.AMBER_700}; font-weight: bold;">Add NER Labeler</a>'
                '</div>'
                f'<div style="font-size: 14px; line-height: 1.7; color: {P.SLATE_800};">{"".join(escaped_paras)}</div>'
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
        background-color: {P.WHITE};
        color: {P.SLATE_800};
      }}
      h1 {{
        font-size: {title_px}px;
        line-height: 1.25;
        margin: 0 0 6px 0;
        color: {P.SLATE_800};
      }}
      .status-container {{
        background: {P.SLATE_100};
        border: 1px solid {P.SLATE_200};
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
        border-top: 1px solid {P.SLATE_200};
        margin: 16px 0;
      }}
    </style>
    </head>
    <body>
      {status_box}
      <h1>{title_html}</h1>
      {summary_line}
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
            f'<div style="background: {P.SLATE_100}; border: 1px dashed {P.SLATE_300}; border-radius: 6px; padding: 12px 16px; margin-top: 16px;">'
            f'<span style="font-size: 12px; color: {P.SLATE_500};">Named Entities are not available for this corpus. </span>'
            f'<a href="help:ner" style="font-size: 12px; color: {P.SKY_600}; font-weight: bold; text-decoration: none;">Click to see how to add the NER Labeler widget</a>'
            '</div>'
        )

    entities = article_data.get("entities", {})
    entity_sentiment = article_data.get("entity_sentiment", {})
    sections = []

    cat_labels = [
        ("PER", "Persons", P.INDIGO_800, P.BLUE_100),
        ("ORG", "Organizations", P.GREEN_700, P.TAG_ORG_BG),
        ("LOC", "Locations", P.AMBER_700, P.WARNING_BG),
        ("MISC", "Miscellaneous", P.INDIGO_800, P.PURPLE_100)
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
                score_col = P.GREEN_700 if avg_score > 0.05 else (P.RED_700 if avg_score < -0.05 else P.SLATE_500)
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
        return f'<p style="color: {P.SLATE_300}; font-size: 12px;">No entities found in this article.</p>'

    return (
        f'<div style="background: {P.SLATE_100}; border: 1px solid {P.SLATE_200}; border-radius: 6px; padding: 12px 16px;">'
        f'<b style="font-size: 13px; color: {P.SLATE_800}; display: block; margin-bottom: 8px;">Extracted Entities in this Article</b>'
        + "".join(sections) +
        '</div>'
    )
