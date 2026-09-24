from AnyQt.QtWidgets import QDialog, QVBoxLayout, QPushButton, QTextBrowser
from AnyQt.QtCore import Qt

def create_base_popup(parent, title, html_body):
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowContextHelpButtonHint)
    dialog.resize(420, 320)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(12)

    browser = QTextBrowser()
    browser.setHtml(html_body)
    browser.setStyleSheet("border: 1px solid #e2e8f0; border-radius: 6px; background: #ffffff;")
    layout.addWidget(browser, 1)

    btn_close = QPushButton("Close")
    btn_close.setStyleSheet("padding: 6px 16px; font-weight: bold; background: #0284c7; color: white; border: none; border-radius: 4px;")
    btn_close.clicked.connect(dialog.accept)
    layout.addWidget(btn_close)

    dialog.exec()

def show_missing_popup(parent, feature_name, recommended_widget):
    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 8px;'>
      <h3 style='color: #dc2626; margin: 0 0 10px 0;'>{feature_name} Not Available</h3>
      <p style='color: #334155; font-size: 13px; line-height: 1.6;'>
        This article does not have <b>{feature_name}</b> data attached.
      </p>
      <div style='background: #f8fafc; border-left: 4px solid #0284c7; padding: 10px 14px; margin: 12px 0; border-radius: 0 4px 4px 0;'>
        <span style='font-size: 12px; color: #64748b;'>How to attach:</span><br>
        <span style='font-size: 13px; color: #0369a1; font-weight: bold;'>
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
            name = t.get("name", "")
            score = t.get("score", 0.0)
            score_pct = int(score * 100) if score > 0 else 0
            rows.append(f"<tr style='border-bottom: 1px solid #f1f5f9;'><td style='padding: 7px 10px; font-weight: 600; color: #0f766e;'>{name}</td><td style='padding: 7px 10px; text-align: right; color: #64748b;'>{score_pct}% ({score:.3f})</td></tr>")
    elif primary:
        rows.append(f"<tr style='border-bottom: 1px solid #f1f5f9;'><td style='padding: 7px 10px; font-weight: 600; color: #0f766e;'>{primary}</td><td style='padding: 7px 10px; text-align: right; color: #64748b;'>Primary</td></tr>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 6px;'>
      <h3 style='color: #0f766e; margin: 0 0 10px 0;'>Assigned Topics</h3>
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
        ("PER", "Persons", "#1e40af", "#dbeafe"),
        ("LOC", "Locations", "#92400e", "#fef3c7"),
        ("ORG", "Organizations", "#065f46", "#d1fae5"),
        ("MISC", "Miscellaneous", "#6b21a8", "#f3e8ff")
    ]
    for key, label, col, bg in labels:
        items = entities.get(key, [])
        if items:
            pills = "".join(f"<span style='background: {bg}; color: {col}; padding: 2px 8px; border-radius: 10px; margin: 2px 4px 2px 0; display: inline-block; font-size: 11px; font-weight: 500;'>{name}</span> " for name in items)
            sections.append(f"<div style='margin-bottom: 12px;'><b style='color: {col}; font-size: 12px;'>{label} ({len(items)}):</b><div style='margin-top: 4px;'>{pills}</div></div>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 6px;'>
      <h3 style='color: #1e293b; margin: 0 0 10px 0;'>Extracted Entities ({total})</h3>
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
            rows.append(f"<tr style='border-bottom: 1px solid #f1f5f9;'><td style='padding: 6px 10px; text-transform: capitalize; color: #1e293b; font-weight: 500;'>{emo_name}</td><td style='padding: 6px 10px; text-align: right; color: #86198f; font-weight: bold;'>{pct}%</td></tr>")
    elif emotion:
        score = sentiment.get("emotion_score", 0.0)
        pct = int(score * 100) if score > 0 else 100
        rows.append(f"<tr style='border-bottom: 1px solid #f1f5f9;'><td style='padding: 6px 10px; text-transform: capitalize; color: #1e293b; font-weight: 500;'>{emotion}</td><td style='padding: 6px 10px; text-align: right; color: #86198f; font-weight: bold;'>{pct}%</td></tr>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 6px;'>
      <h3 style='color: #86198f; margin: 0 0 8px 0;'>Document Emotion Breakdown</h3>
      <table style='width: 100%; border-collapse: collapse; font-size: 13px;'>
        {''.join(rows)}
      </table>
    </div>
    """
    create_base_popup(parent, "Emotion Analysis", html)

def show_sentiment_popup(parent, article_data):
    sentiment = article_data.get("sentiment", {})
    polarity = sentiment.get("polarity", "")
    probs = sentiment.get("polarity_probs", {})
    if not polarity and not probs:
        show_missing_popup(parent, "Sentiment", "Sentiment Labeler")
        return
    score = sentiment.get("polarity_score", 0.0)
    score_pct = int(score * 100) if score > 0 else 0
    col = "#15803d" if polarity.lower() == "positive" else ("#b91c1c" if polarity.lower() == "negative" else "#475569")

    rows = []
    if probs:
        for pol_name, p_val in sorted(probs.items(), key=lambda x: x[1], reverse=True):
            pct = int(p_val * 100)
            rows.append(f"<tr style='border-bottom: 1px solid #f1f5f9;'><td style='padding: 6px 10px; text-transform: capitalize; color: #1e293b; font-weight: 500;'>{pol_name}</td><td style='padding: 6px 10px; text-align: right; font-weight: bold;'>{pct}%</td></tr>")
    else:
        rows.append(f"<tr style='border-bottom: 1px solid #f1f5f9;'><td style='padding: 6px 10px; text-transform: capitalize; color: #1e293b; font-weight: 500;'>{polarity}</td><td style='padding: 6px 10px; text-align: right; font-weight: bold;'>{score_pct}%</td></tr>")

    html = f"""
    <div style='font-family: Segoe UI, Arial, sans-serif; padding: 6px;'>
      <h3 style='color: {col}; margin: 0 0 8px 0;'>Sentiment Polarity: {polarity.capitalize()}</h3>
      <table style='width: 100%; border-collapse: collapse; font-size: 13px;'>
        {''.join(rows)}
      </table>
    </div>
    """
    create_base_popup(parent, "Sentiment Polarity", html)
