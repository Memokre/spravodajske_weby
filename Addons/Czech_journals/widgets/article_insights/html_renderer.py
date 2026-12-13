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

from Addons.Czech_journals.utils.corpus import safe_float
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
            f'<span style="background: {P.BLUE_100}; color: {P.GREEN_700}; border: 1px solid {P.BLUE_200}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">{label}</span>'
            f'</a>'
        )
    else:
        badges.append(
            '<a href="action:topics" style="text-decoration:none;">'
            f'<span style="background: {P.RED_50}; color: {P.RED_700}; border: 1px solid {P.RED_200}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Topics: None <b style="color: {P.DANGER}; font-size: 11px;">!</b></span>'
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
            ("PER", per_count, P.INDIGO_800, P.BLUE_100, P.BLUE_200),
            ("LOC", loc_count, P.AMBER_700, P.WARNING_BG, P.WARNING_BG),
            ("ORG", org_count, P.GREEN_700, P.TAG_ORG_BG, P.TAG_ORG_BG),
            ("MISC", misc_count, P.INDIGO_800, P.PURPLE_100, P.PURPLE_200)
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
            f'<span style="background: {P.RED_50}; color: {P.RED_700}; border: 1px solid {P.RED_200}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Entities: 0 <b style="color: {P.DANGER}; font-size: 11px;">!</b></span>'
            '</a>'
        )

    sentiment = article_data.get("sentiment", {})
    emotion = sentiment.get("emotion", "")
    emo_score = safe_float(sentiment.get("emotion_score", 0.0))
    if emotion:
        score_str = f" ({int(emo_score * 100)}%)" if emo_score > 0 else ""
        badges.append(
            f'<a href="action:emotion" style="text-decoration:none;">'
            f'<span style="background: {P.PURPLE_100}; color: {P.FUCHSIA_800}; border: 1px solid {P.PURPLE_200}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Emotion: {escape_text(emotion.capitalize())}{score_str}</span>'
            f'</a>'
        )
    else:
        badges.append(
            '<a href="action:emotion" style="text-decoration:none;">'
            f'<span style="background: {P.RED_50}; color: {P.RED_700}; border: 1px solid {P.RED_200}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Emotion: None <b style="color: {P.DANGER}; font-size: 11px;">!</b></span>'
            '</a>'
        )

    polarity = sentiment.get("polarity", "")
    pol_score = safe_float(sentiment.get("polarity_score", 0.0))
    if polarity:
        score_str = f" ({int(pol_score * 100)}%)" if pol_score > 0 else ""
        pol_lower = polarity.lower()
        if pol_lower == "positive":
            bg, col, border = P.TAG_ORG_BG, P.GREEN_700, P.TAG_ORG_BG
        elif pol_lower == "negative":
            bg, col, border = P.RED_50, P.RED_700, P.RED_200
        else:
            bg, col, border = P.SLATE_100, P.SLATE_500, P.SLATE_200
        badges.append(
            f'<a href="action:sentiment" style="text-decoration:none;">'
            f'<span style="background: {bg}; color: {col}; border: 1px solid {border}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Sentiment: {escape_text(polarity.capitalize())}{score_str}</span>'
            f'</a>'
        )
    else:
        badges.append(
            '<a href="action:sentiment" style="text-decoration:none;">'
            f'<span style="background: {P.RED_50}; color: {P.RED_700}; border: 1px solid {P.RED_200}; padding: 3px 9px; border-radius: 12px; font-size: 11px; font-weight: 600;">Sentiment: None <b style="color: {P.DANGER}; font-size: 11px;">!</b></span>'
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
        meta_parts.append(f'<span style="background-color: {P.SKY_600}; color: white; padding: 2px 7px; border-radius: 3px; font-weight: bold; font-size: 11px;">{publisher}</span>')
    if category:
        meta_parts.append(f'<span style="background-color: {P.SLATE_200}; color: {P.SLATE_500}; padding: 2px 7px; border-radius: 3px; font-size: 11px;">{category}</span>')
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
        font-size: 20px;
        line-height: 1.35;
        margin: 0 0 10px 0;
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
