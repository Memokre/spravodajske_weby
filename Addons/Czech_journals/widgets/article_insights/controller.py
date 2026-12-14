import random
from AnyQt.QtCore import Qt, QUrl, QThread, pyqtSignal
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


class _FlattenTableWorker(QThread):
    finished = pyqtSignal(object)

    def __init__(self, corpus, schema_helper, articles_cache):
        super().__init__()
        self.corpus = corpus
        self.schema_helper = schema_helper
        self.articles_cache = articles_cache
        self._stopped = False

    def stop(self):
        self._stopped = True

    def run(self):
        try:
            n = len(self.corpus)
            records = []
            for i in range(n):
                if self._stopped:
                    return
                art = self.articles_cache[i] if i < len(self.articles_cache) else None
                if art is None:
                    art = self.schema_helper.extract_article(self.corpus, i)
                    if i < len(self.articles_cache):
                        self.articles_cache[i] = art
                records.append(art)
            if self._stopped:
                return
            tbl = build_flattened_table(self.corpus, records)
            if not self._stopped:
                self.finished.emit(tbl)
        except Exception:
            if not self._stopped:
                self.finished.emit(None)


def _get_article(widget, idx):
    if not widget.corpus or idx < 0 or idx >= len(widget.corpus):
        return {}
    if idx < len(widget.articles_cache) and widget.articles_cache[idx] is not None:
        return widget.articles_cache[idx]
    art = widget.schema_helper.extract_article(widget.corpus, idx)
    if idx < len(widget.articles_cache):
        widget.articles_cache[idx] = art
    return art


def handle_set_corpus(widget, corpus):
    if hasattr(widget, "stop_worker"):
        widget.stop_worker("_flatten_worker")
    widget.Warning.missing_features.clear()
    widget.corpus = corpus
    widget.article_list.clear()
    widget.articles_cache = []
    widget._last_selection_key = None
    widget.article_view.clear()
    widget.btn_random.setEnabled(False)

    if not widget.validate_corpus():
        return

    widget.schema_helper = CorpusSchemaHelper(corpus.domain)

    if hasattr(widget, "combo_body_field"):
        widget.combo_body_field.blockSignals(True)
        widget.combo_body_field.clear()
        str_vars = [v for v in (list(corpus.domain.variables) + list(corpus.domain.metas)) if getattr(v, "is_string", False)]
        for v in str_vars:
            widget.combo_body_field.addItem(v.name, v.name)
        idx_b = widget.combo_body_field.findData(getattr(widget, "body_field", ""))
        if idx_b < 0:
            for pref in ("filtered_content", "full_content", "body", "text"):
                idx_b = widget.combo_body_field.findData(pref)
                if idx_b >= 0:
                    break
        if idx_b >= 0:
            widget.combo_body_field.setCurrentIndex(idx_b)
            widget.body_field = widget.combo_body_field.currentData()
        widget.combo_body_field.setEnabled(bool(getattr(widget, "use_custom_body_field", False)))
        widget.combo_body_field.blockSignals(False)

    n_rows = len(corpus)
    widget.articles_cache = [None] * n_rows
    title_var = widget.schema_helper.title_var

    widget.article_list.blockSignals(True)
    widget.article_list.setUpdatesEnabled(False)
    widget.article_list.setUniformItemSizes(True)
    try:
        for i in range(n_rows):
            raw_t = corpus[i, title_var] if title_var is not None else None
            title = str(raw_t).strip() if raw_t is not None else ""
            if not title or title in ("?", "nan", "None"):
                title = f"Article {i + 1}"
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, i)
            widget.article_list.addItem(item)
    finally:
        widget.article_list.setUpdatesEnabled(True)
        widget.article_list.blockSignals(False)

    widget.btn_random.setEnabled(True)
    widget._last_selection_key = "all"

    if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
        widget.Outputs.corpus.send(corpus)
    if hasattr(widget.Outputs, "flattened_table") and widget.Outputs.flattened_table:
        if hasattr(widget, "stop_worker"):
            widget.stop_worker("_flatten_worker")
        worker = _FlattenTableWorker(corpus, widget.schema_helper, list(widget.articles_cache))
        widget._flatten_worker = worker
        worker.finished.connect(
            lambda tbl, w=worker: widget.Outputs.flattened_table.send(tbl)
            if getattr(widget, "_flatten_worker", None) is w
            else None,
            Qt.QueuedConnection,
        )
        worker.start()

    target = min(widget.selected_index, n_rows - 1)
    widget.article_list.setCurrentRow(target)

def handle_article_selected(widget, row):
    if not widget.corpus or row < 0 or row >= len(widget.corpus):
        widget.article_view.clear()
        return

    widget.selected_index = row
    art = _get_article(widget, row)
    if getattr(widget, "use_custom_body_field", False) and getattr(widget, "body_field", ""):
        custom_txt = art.get("raw_metadata", {}).get(widget.body_field, "")
        art = dict(art)
        art["body"] = custom_txt
    register_html_resources(widget.article_view.document())
    widget.article_view.setHtml(render_article_html(art, view_mode="article"))


def handle_selection_changed(widget):
    if not widget.corpus or len(widget.corpus) == 0:
        return
    selected_items = widget.article_list.selectedItems()
    if len(selected_items) > 1:
        indices = tuple(sorted({
            item.data(Qt.UserRole)
            for item in selected_items
            if item.data(Qt.UserRole) is not None and 0 <= item.data(Qt.UserRole) < len(widget.corpus)
        }))
        if indices:
            if getattr(widget, "_last_selection_key", None) == indices:
                return
            widget._last_selection_key = indices
            idx_list = list(indices)
            sub_corpus = widget.corpus[idx_list]
            sub_cache = [_get_article(widget, i) for i in idx_list]
            if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
                widget.Outputs.corpus.send(sub_corpus)
            if hasattr(widget.Outputs, "flattened_table") and widget.Outputs.flattened_table:
                widget.Outputs.flattened_table.send(build_flattened_table(sub_corpus, sub_cache))
            return

    if getattr(widget, "_last_selection_key", None) == "all":
        return
    widget._last_selection_key = "all"
    if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
        widget.Outputs.corpus.send(widget.corpus)
    if hasattr(widget.Outputs, "flattened_table") and widget.Outputs.flattened_table:
        if hasattr(widget, "stop_worker"):
            widget.stop_worker("_flatten_worker")
        worker = _FlattenTableWorker(widget.corpus, widget.schema_helper, list(widget.articles_cache))
        widget._flatten_worker = worker
        worker.finished.connect(
            lambda tbl, w=worker: widget.Outputs.flattened_table.send(tbl)
            if getattr(widget, "_flatten_worker", None) is w
            else None,
            Qt.QueuedConnection,
        )
        worker.start()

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
        art = _get_article(widget, widget.selected_index) if widget.corpus else {}
        if action == "topics":
            show_topics_popup(widget, art)
        elif action.startswith("ner"):
            show_entities_popup(widget, art)
        elif action == "emotion":
            show_emotion_popup(widget, art)
        elif action == "sentiment":
            show_sentiment_popup(widget, art)
    elif url.scheme().lower() in ("http", "https"):
        QDesktopServices.openUrl(url)
