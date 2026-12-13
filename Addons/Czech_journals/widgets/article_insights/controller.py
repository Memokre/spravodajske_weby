import random
from AnyQt.QtCore import Qt, QUrl
from AnyQt.QtGui import QDesktopServices
from AnyQt.QtWidgets import QListWidgetItem
from .parser import CorpusSchemaHelper
from .html_renderer import render_article_html, register_html_resources

from .popups import (
    show_topics_popup,
    show_entities_popup,
    show_emotion_popup,
    show_sentiment_popup
)

from .table_flattener import build_flattened_table

def handle_set_corpus(widget, corpus):
    widget.Warning.clear()
    widget.corpus = corpus
    widget.article_list.clear()
    widget.articles_cache = []
    widget.article_view.clear()
    widget.btn_random.setEnabled(False)

    if not corpus or len(corpus) == 0:
        if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
            widget.Outputs.corpus.send(None)
        if hasattr(widget.Outputs, "flattened_table") and widget.Outputs.flattened_table:
            widget.Outputs.flattened_table.send(None)
        return

    widget.schema_helper = CorpusSchemaHelper(corpus.domain)
    caps = widget.schema_helper.check_capabilities()
    widget_names = {
        "lemmas": "Lemmatizer",
        "cleaner": "Corpus Cleaner",
        "ner": "NER Labeler",
        "sentiment": "Sentiment Labeler",
        "topics": "Topic Map Labeler",
    }
    missing = [widget_names[k] for k in ("lemmas", "cleaner", "ner", "sentiment", "topics") if not caps.get(k)]
    if missing:
        widget.Warning.missing_features(", ".join(missing))
    widget.articles_cache = [
        widget.schema_helper.extract_article(corpus, i)
        for i in range(len(corpus))
    ]

    for i, art in enumerate(widget.articles_cache):
        title = art.get("title", "").strip() or f"Article {i + 1}"
        item = QListWidgetItem(title)
        item.setData(Qt.UserRole, i)
        widget.article_list.addItem(item)

    widget.btn_random.setEnabled(True)

    if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
        widget.Outputs.corpus.send(corpus)
    if hasattr(widget.Outputs, "flattened_table") and widget.Outputs.flattened_table:
        flat_table = build_flattened_table(corpus, widget.articles_cache)
        widget.Outputs.flattened_table.send(flat_table)

    target = min(widget.selected_index, len(widget.articles_cache) - 1)
    widget.article_list.setCurrentRow(target)

def handle_article_selected(widget, row):
    if row < 0 or row >= len(widget.articles_cache):
        widget.article_view.clear()
        return

    widget.selected_index = row
    art = widget.articles_cache[row]
    register_html_resources(widget.article_view.document())
    widget.article_view.setHtml(render_article_html(art, view_mode="article"))


def handle_selection_changed(widget):
    if not widget.corpus or len(widget.corpus) == 0:
        return
    selected_items = widget.article_list.selectedItems()
    if len(selected_items) > 1:
        indices = sorted({
            item.data(Qt.UserRole)
            for item in selected_items
            if item.data(Qt.UserRole) is not None and 0 <= item.data(Qt.UserRole) < len(widget.corpus)
        })
        if indices:
            sub_corpus = widget.corpus[indices]
            sub_cache = [widget.articles_cache[i] for i in indices if i < len(widget.articles_cache)]
            if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
                widget.Outputs.corpus.send(sub_corpus)
            if hasattr(widget.Outputs, "flattened_table") and widget.Outputs.flattened_table:
                widget.Outputs.flattened_table.send(build_flattened_table(sub_corpus, sub_cache))
            return

    if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
        widget.Outputs.corpus.send(widget.corpus)
    if hasattr(widget.Outputs, "flattened_table") and widget.Outputs.flattened_table:
        widget.Outputs.flattened_table.send(build_flattened_table(widget.corpus, widget.articles_cache))

def handle_select_random(widget):
    if widget.article_list.count() > 0:
        idx = random.randint(0, widget.article_list.count() - 1)
        widget.article_list.setCurrentRow(idx)

def handle_link_clicked(widget, url):
    if not isinstance(url, QUrl):
        url = QUrl(str(url))
    url_str = url.toString()
    if url_str.startswith("action:"):
        action = url_str.split(":", 1)[1]
        art = {}
        if widget.articles_cache and 0 <= widget.selected_index < len(widget.articles_cache):
            art = widget.articles_cache[widget.selected_index]
        if action == "topics":
            show_topics_popup(widget, art)
        elif action.startswith("ner"):
            show_entities_popup(widget, art)
        elif action == "emotion":
            show_emotion_popup(widget, art)
        elif action == "sentiment":
            show_sentiment_popup(widget, art)
    else:
        QDesktopServices.openUrl(url)
