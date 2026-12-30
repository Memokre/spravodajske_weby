import html as _html_mod
from AnyQt.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTextBrowser,
    QGraphicsDropShadowEffect
)
from AnyQt.QtCore import Qt
from AnyQt.QtGui import QColor
from Addons.Czech_journals.widgets.common.style import P
from Addons.Czech_journals.utils.corpus import POLARITY_PALETTE, EMOTION_PALETTE


def hide_inline_overlay(parent):
    overlay = getattr(parent, "_insight_overlay", None)
    if overlay is not None:
        overlay.hide()
        parent._insight_overlay_title = None


def create_base_popup(parent, title, html_body):
    host = getattr(parent, "article_view", None) or parent
    existing = getattr(parent, "_insight_overlay", None)
    if existing is not None and existing.isVisible() and getattr(parent, "_insight_overlay_title", None) == title:
        hide_inline_overlay(parent)
        return

    if existing is None or existing.parent() is not host:
        overlay = QFrame(host)
        overlay.setObjectName("insightOverlay")
        overlay.setStyleSheet(
            f"#insightOverlay {{ background: {P.WHITE}; border: 1px solid {P.SLATE_300}; border-radius: 8px; }}"
        )
        shadow = QGraphicsDropShadowEffect(overlay)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(15, 23, 42, 48))
        overlay.setGraphicsEffect(shadow)

        layout = QVBoxLayout(overlay)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        lbl_title = QLabel("")
        lbl_title.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {P.SLATE_800}; border: none; background: transparent;")
        header.addWidget(lbl_title, 1)

        btn_close = QPushButton("×")
        btn_close.setFixedSize(22, 22)
        btn_close.setCursor(Qt.PointingHandCursor)
        btn_close.setStyleSheet(
            f"QPushButton {{ border: none; background: transparent; color: {P.SLATE_500}; font-size: 15px; font-weight: bold; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {P.SLATE_100}; color: {P.SLATE_800}; }}"
        )
        btn_close.clicked.connect(lambda: hide_inline_overlay(parent))
        header.addWidget(btn_close)
        layout.addLayout(header)

        browser = QTextBrowser(overlay)
        browser.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        browser.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        browser.setStyleSheet("border: none; background: transparent;")
        layout.addWidget(browser, 1)

        overlay._lbl_title = lbl_title
        overlay._browser = browser
        parent._insight_overlay = overlay
    else:
        overlay = existing

    overlay._lbl_title.setText(title)
    overlay._browser.setHtml(html_body)
    parent._insight_overlay_title = title

    margin_x = 14
    top_y = 38
    max_w = max(280, min(460, host.width() - margin_x * 2))
    overlay._browser.document().setTextWidth(max_w - 34)
    doc_h = int(overlay._browser.document().size().height()) + 54
    max_h = max(120, min(520, doc_h, host.height() - top_y - 16))
    overlay.setGeometry(margin_x, top_y, max_w, max_h)
    overlay.raise_()
    overlay.show()

def show_missing_popup(parent, feature_name, recommended_widget):
    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 8px;'>
      <h3 style='color: {P.DANGER}; margin: 0 0 10px 0;'>{feature_name} Not Available</h3>
      <p style='color: {P.SLATE_500}; font-size: 13px; line-height: 1.6;'>
        This article does not have <b>{feature_name}</b> data attached.
      </p>
      <div style='background: {P.SLATE_100}; border-left: 4px solid {P.SKY_600}; padding: 10px 14px; margin: 12px 0; border-radius: 0 4px 4px 0;'>
        <span style='font-size: 12px; color: {P.SLATE_500};'>How to attach:</span><br>
        <span style='font-size: 13px; color: {P.INDIGO_800}; font-weight: bold;'>
          Use the <u>{recommended_widget}</u> widget in your workflow before Article Insights.
        </span>
      </div>
    </div>
    """
    create_base_popup(parent, f"{feature_name} Missing", html)

def show_topics_popup(parent, article_data):
    primary = article_data.get("primary_topic", "")
    topics = article_data.get("topics", [])
    if not primary and not topics:
        show_missing_popup(parent, "Topics", "Topic Map Labeler")
        return
    rows = []
    if topics:
        for t in topics:
            name = _html_mod.escape(str(t.get("name", "")))
            score = t.get("score", 0.0)
            score_pct = int(score * 100) if score > 0 else 0
            rows.append(f"<tr style='border-bottom: 1px solid {P.SLATE_100};'><td style='padding: 7px 10px; font-weight: 600; color: {P.GREEN_700};'>{name}</td><td style='padding: 7px 10px; text-align: right; color: {P.SLATE_500};'>{score_pct}% ({score:.3f})</td></tr>")
    elif primary:
        safe_primary = _html_mod.escape(str(primary))
        rows.append(f"<tr style='border-bottom: 1px solid {P.SLATE_100};'><td style='padding: 7px 10px; font-weight: 600; color: {P.GREEN_700};'>{safe_primary}</td><td style='padding: 7px 10px; text-align: right; color: {P.SLATE_500};'>Primary</td></tr>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 6px;'>
      <h3 style='color: {P.GREEN_700}; margin: 0 0 10px 0;'>Assigned Topics</h3>
      <table style='width: 100%; border-collapse: collapse; font-size: 13px;'>
        {''.join(rows)}
      </table>
    </div>
    """
    create_base_popup(parent, "Article Topics", html)

def show_entities_popup(parent, article_data):
    entities = article_data.get("entities", {})
    total = sum(len(lst) for lst in entities.values())
    if total == 0:
        show_missing_popup(parent, "Named Entities", "NER Labeler")
        return
    sections = []
    labels = [
        ("PER", "Persons", P.INDIGO_800, P.BLUE_100),
        ("LOC", "Locations", P.AMBER_700, P.WARNING_BG),
        ("ORG", "Organizations", P.GREEN_700, P.TAG_ORG_BG),
        ("MISC", "Miscellaneous", P.INDIGO_800, P.PURPLE_100)
    ]
    for key, label, col, bg in labels:
        items = entities.get(key, [])
        if items:
            pills = "".join(f"<span style='background: {bg}; color: {col}; padding: 2px 8px; border-radius: 10px; margin: 2px 4px 2px 0; display: inline-block; font-size: 11px; font-weight: 500;'>{_html_mod.escape(str(name))}</span> " for name in items)
            sections.append(f"<div style='margin-bottom: 12px;'><b style='color: {col}; font-size: 12px;'>{label} ({len(items)}):</b><div style='margin-top: 4px;'>{pills}</div></div>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 6px;'>
      <h3 style='color: {P.SLATE_800}; margin: 0 0 10px 0;'>Extracted Entities ({total})</h3>
      {''.join(sections)}
    </div>
    """
    create_base_popup(parent, "Named Entities", html)

def show_emotion_popup(parent, article_data):
    sentiment = article_data.get("sentiment", {})
    emotion = sentiment.get("emotion", "")
    probs = sentiment.get("emotion_probs", {})
    if not emotion and not probs:
        show_missing_popup(parent, "Emotion", "Sentiment Labeler")
        return
    rows = []
    if probs:
        for emo_name, score in sorted(probs.items(), key=lambda x: x[1], reverse=True):
            pct = int(score * 100)
            safe_emo = _html_mod.escape(str(emo_name))
            emo_col = EMOTION_PALETTE.get(str(emo_name).lower(), P.FUCHSIA_800)
            rows.append(f"<tr style='border-bottom: 1px solid {P.SLATE_100};'><td style='padding: 4px 8px; text-transform: capitalize; color: {P.SLATE_800}; font-weight: 500;'><span style='color:{emo_col};'>&#9679;</span> {safe_emo}</td><td style='padding: 4px 8px; text-align: right; color: {emo_col}; font-weight: bold;'>{pct}%</td></tr>")
    elif emotion:
        score = sentiment.get("emotion_score", 0.0)
        pct = int(score * 100) if score > 0 else 100
        safe_emo = _html_mod.escape(str(emotion))
        emo_col = EMOTION_PALETTE.get(str(emotion).lower(), P.FUCHSIA_800)
        rows.append(f"<tr style='border-bottom: 1px solid {P.SLATE_100};'><td style='padding: 4px 8px; text-transform: capitalize; color: {P.SLATE_800}; font-weight: 500;'><span style='color:{emo_col};'>&#9679;</span> {safe_emo}</td><td style='padding: 4px 8px; text-align: right; color: {emo_col}; font-weight: bold;'>{pct}%</td></tr>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 2px;'>
      <table style='width: 100%; border-collapse: collapse; font-size: 12px;'>
        {''.join(rows)}
      </table>
    </div>
    """
    create_base_popup(parent, "Emotion Breakdown", html)

def show_sentiment_popup(parent, article_data):
    sentiment = article_data.get("sentiment", {})
    polarity = sentiment.get("polarity", "")
    probs = sentiment.get("polarity_probs", {})
    if not polarity and not probs:
        show_missing_popup(parent, "Sentiment", "Sentiment Labeler")
        return
    score = sentiment.get("polarity_score", 0.0)
    score_pct = int(score * 100) if score > 0 else 0
    col = POLARITY_PALETTE.get(str(polarity).lower(), P.SLATE_500)

    rows = []
    if probs:
        for pol_name, p_val in sorted(probs.items(), key=lambda x: x[1], reverse=True):
            pct = int(p_val * 100)
            safe_pol = _html_mod.escape(str(pol_name))
            p_col = POLARITY_PALETTE.get(str(pol_name).lower(), P.SLATE_500)
            rows.append(f"<tr style='border-bottom: 1px solid {P.SLATE_100};'><td style='padding: 4px 8px; text-transform: capitalize; color: {P.SLATE_800}; font-weight: 500;'><span style='color:{p_col};'>&#9679;</span> {safe_pol}</td><td style='padding: 4px 8px; text-align: right; color: {p_col}; font-weight: bold;'>{pct}%</td></tr>")
    else:
        safe_pol = _html_mod.escape(str(polarity))
        rows.append(f"<tr style='border-bottom: 1px solid {P.SLATE_100};'><td style='padding: 4px 8px; text-transform: capitalize; color: {P.SLATE_800}; font-weight: 500;'><span style='color:{col};'>&#9679;</span> {safe_pol}</td><td style='padding: 4px 8px; text-align: right; color: {col}; font-weight: bold;'>{score_pct}%</td></tr>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 2px;'>
      <table style='width: 100%; border-collapse: collapse; font-size: 12px;'>
        {''.join(rows)}
      </table>
    </div>
    """
    create_base_popup(parent, f"Sentiment: {_html_mod.escape(str(polarity).capitalize())}", html)

def show_sentiment_combined_popup(parent, article_data):
    sentiment = article_data.get("sentiment", {})
    polarity = str(sentiment.get("polarity") or "").strip()
    pol_probs = sentiment.get("polarity_probs") or {}
    emotion = str(sentiment.get("emotion") or "").strip()
    emo_probs = sentiment.get("emotion_probs") or {}
    if not polarity and not pol_probs and not emotion and not emo_probs:
        show_missing_popup(parent, "Sentiment", "Sentiment Labeler")
        return

    sections = []
    if polarity or pol_probs:
        pol_rows = []
        if pol_probs:
            for pol_name, p_val in sorted(pol_probs.items(), key=lambda x: x[1], reverse=True):
                pct = int(p_val * 100)
                p_col = POLARITY_PALETTE.get(str(pol_name).lower(), P.SLATE_500)
                pol_rows.append(
                    f"<tr style='border-bottom:1px solid {P.SLATE_100};'>"
                    f"<td style='padding:3px 6px; text-transform:capitalize; color:{P.SLATE_800};'><span style='color:{p_col};'>&#9679;</span> {_html_mod.escape(str(pol_name))}</td>"
                    f"<td style='padding:3px 6px; text-align:right; color:{p_col}; font-weight:bold;'>{pct}%</td></tr>"
                )
        else:
            p_col = POLARITY_PALETTE.get(polarity.lower(), P.SLATE_500)
            pct = int(sentiment.get("polarity_score", 0.0) * 100)
            pol_rows.append(
                f"<tr><td style='padding:3px 6px; text-transform:capitalize; color:{P.SLATE_800};'><span style='color:{p_col};'>&#9679;</span> {_html_mod.escape(polarity)}</td>"
                f"<td style='padding:3px 6px; text-align:right; color:{p_col}; font-weight:bold;'>{pct}%</td></tr>"
            )
        sections.append(
            f"<div style='margin-bottom:8px;'><div style='font-size:11px; font-weight:bold; color:{P.SLATE_500}; margin-bottom:2px;'>POLARITY</div>"
            f"<table style='width:100%; border-collapse:collapse; font-size:12px;'>{''.join(pol_rows)}</table></div>"
        )

    if emotion or emo_probs:
        emo_rows = []
        if emo_probs:
            for emo_name, score in sorted(emo_probs.items(), key=lambda x: x[1], reverse=True):
                pct = int(score * 100)
                e_col = EMOTION_PALETTE.get(str(emo_name).lower(), P.FUCHSIA_800)
                emo_rows.append(
                    f"<tr style='border-bottom:1px solid {P.SLATE_100};'>"
                    f"<td style='padding:3px 6px; text-transform:capitalize; color:{P.SLATE_800};'><span style='color:{e_col};'>&#9679;</span> {_html_mod.escape(str(emo_name))}</td>"
                    f"<td style='padding:3px 6px; text-align:right; color:{e_col}; font-weight:bold;'>{pct}%</td></tr>"
                )
        else:
            e_col = EMOTION_PALETTE.get(emotion.lower(), P.FUCHSIA_800)
            pct = int(sentiment.get("emotion_score", 0.0) * 100)
            emo_rows.append(
                f"<tr><td style='padding:3px 6px; text-transform:capitalize; color:{P.SLATE_800};'><span style='color:{e_col};'>&#9679;</span> {_html_mod.escape(emotion)}</td>"
                f"<td style='padding:3px 6px; text-align:right; color:{e_col}; font-weight:bold;'>{pct}%</td></tr>"
            )
        sections.append(
            f"<div><div style='font-size:11px; font-weight:bold; color:{P.SLATE_500}; margin-bottom:2px;'>EMOTION</div>"
            f"<table style='width:100%; border-collapse:collapse; font-size:12px;'>{''.join(emo_rows)}</table></div>"
        )

    html = f"<div style='font-family: Segoe UI, Arial, sans-serif; padding: 2px;'>{''.join(sections)}</div>"
    create_base_popup(parent, "Sentiment & Emotion", html)


def show_theme_popup(parent, article_data):
    theme_label = str(article_data.get("theme_label") or "").strip()
    theme_status = str(article_data.get("theme_status") or "").strip()
    if not theme_label or theme_label.lower() in ("nan", "none", "?"):
        show_missing_popup(parent, "Dynamic Themes", "Dynamic Themes")
        return
    status_display = _html_mod.escape(theme_status.capitalize()) if theme_status else "Unknown"
    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 4px; font-size: 12px;'>
      <div style='color: {P.SLATE_500}; margin-bottom: 2px;'>Theme:</div>
      <div style='font-weight: bold; color: {P.SLATE_800}; margin-bottom: 8px;'>{_html_mod.escape(theme_label)}</div>
      <div style='color: {P.SLATE_500}; margin-bottom: 2px;'>Status:</div>
      <div style='font-weight: bold; color: {P.INDIGO_800};'>{status_display}</div>
    </div>
    """
    create_base_popup(parent, "Dynamic Theme", html)
