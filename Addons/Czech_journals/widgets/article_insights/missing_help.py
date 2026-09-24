from AnyQt.QtWidgets import QMessageBox, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
from AnyQt.QtCore import Qt

FEATURE_INFO = {
    "ner": {
        "title": "Named Entities (NER)",
        "widget": "NER Labeler",
        "description": "Extracts named entities such as Persons (PER), Organizations (ORG), Locations (LOC), and Miscellaneous (MISC) using NameTag 2 or RobeCzech Transformer.",
        "placement": "Connect between 'News Scraper' (or 'Corpus Cleaner') and 'Article Insights'.",
        "benefits": "Enables inline color-coded entity highlighting and entity frequency catalog."
    },
    "sentiment": {
        "title": "Document Sentiment & Emotion",
        "widget": "Sentiment Labeler",
        "description": "Computes polarity (positive, neutral, negative) and 6 emotional tones (joy, sadness, anger, fear, disgust, neutral) using RobeCzech and RoBERTa models.",
        "placement": "Connect after 'News Scraper' and before 'Article Insights'.",
        "benefits": "Displays document polarity gauge, confidence score, and emotional breakdown."
    },
    "entity_sentiment": {
        "title": "Aspect-based Entity Sentiment",
        "widget": "Entity Sentiment Labeler",
        "description": "Analyzes the exact sentiment polarity directed at specific entities using syntax-guided clausal parsing or context windows.",
        "placement": "Connect after 'NER Labeler' and before 'Article Insights'.",
        "benefits": "Reveals how positively or negatively individual persons or organizations are portrayed."
    },
    "topics": {
        "title": "Topic Modeling",
        "widget": "Topic Map Labeler",
        "description": "Assigns primary and secondary topics along with probability distributions using pretrained models (LDA, CTM, PAM, Word2Vec, GloVe).",
        "placement": "Connect after 'Corpus Cleaner' (or 'News Scraper') and before 'Article Insights'.",
        "benefits": "Categorizes articles by theme with confidence percentage bars."
    },
    "cleaner": {
        "title": "Cleaned / Filtered Text",
        "widget": "Corpus Cleaner",
        "description": "Performs text sanitization, stopword removal, word length filtering, and POS-based word retention.",
        "placement": "Connect after 'Lemmatizer' (or 'News Scraper') and before 'Article Insights'.",
        "benefits": "Provides filtered content view and cleans noisy press artifacts."
    },
    "lemmas": {
        "title": "Lemmatization & Morphological Tags",
        "widget": "Lemmatizer",
        "description": "Applies the Stanza Czech NLP pipeline to tag every token with Universal POS (UPOS) tags and base lemma forms.",
        "placement": "Connect after 'News Scraper' and before 'Corpus Cleaner'.",
        "benefits": "Populates the token morphology inspector with lemmas and grammatical tags."
    }
}

def show_missing_feature_dialog(parent, feature_key):
    info = FEATURE_INFO.get(feature_key)
    if not info:
        return
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"Workflow Guide: {info['title']}")
    dialog.setWindowFlags(dialog.windowFlags() & ~Qt.WindowContextHelpButtonHint)
    dialog.setMinimumWidth(480)
    layout = QVBoxLayout(dialog)
    layout.setSpacing(12)
    layout.setContentsMargins(18, 18, 18, 18)

    header_layout = QVBoxLayout()
    title_lbl = QLabel(f"<b>{info['title']} is Missing</b>")
    title_lbl.setStyleSheet("font-size: 15px; color: #1e293b;")
    subtitle_lbl = QLabel(f"Recommended Widget: <b style='color: #0284c7;'>{info['widget']}</b>")
    subtitle_lbl.setStyleSheet("font-size: 12px; color: #475569;")
    header_layout.addWidget(title_lbl)
    header_layout.addWidget(subtitle_lbl)
    layout.addLayout(header_layout)

    desc_box = QLabel(info["description"])
    desc_box.setWordWrap(True)
    desc_box.setStyleSheet("color: #334155; font-size: 12px; line-height: 1.4; padding: 6px 0;")
    layout.addWidget(desc_box)

    pipe_card = QLabel(f"<b>Recommended Workflow Placement:</b><br>{info['placement']}")
    pipe_card.setWordWrap(True)
    pipe_card.setStyleSheet("background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 10px; color: #0f172a; font-size: 12px;")
    layout.addWidget(pipe_card)

    benefits_card = QLabel(f"<b>What this adds:</b><br>{info['benefits']}")
    benefits_card.setWordWrap(True)
    benefits_card.setStyleSheet("background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 10px; color: #166534; font-size: 12px;")
    layout.addWidget(benefits_card)

    btn_layout = QHBoxLayout()
    btn_layout.addStretch()
    ok_btn = QPushButton("Got it")
    ok_btn.setStyleSheet("background-color: #0284c7; color: white; font-weight: bold; padding: 6px 18px; border-radius: 4px; border: none;")
    ok_btn.clicked.connect(dialog.accept)
    btn_layout.addWidget(ok_btn)
    layout.addLayout(btn_layout)

    dialog.exec()
