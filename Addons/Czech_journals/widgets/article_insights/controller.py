import random
from AnyQt.QtCore import Qt, QUrl, QThread, pyqtSignal
from AnyQt.QtGui import QDesktopServices
from AnyQt.QtWidgets import QListWidgetItem
from .parser import CorpusSchemaHelper
from .html_renderer import render_article_html, register_html_resources

from .popups import (
    hide_inline_overlay,
    show_topics_popup,
    show_entities_popup,
    show_sentiment_combined_popup,
    show_theme_popup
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
    from Addons.Czech_journals.utils.corpus import find_corpus_variable, get_instance_value
    all_vars = list(widget.corpus.domain.variables) + list(widget.corpus.domain.metas)
    v_label = find_corpus_variable(all_vars, ["theme_label", "dynamic_theme"])
    v_status = find_corpus_variable(all_vars, ["theme_status", "dynamic_theme_status"])
    if v_label is not None:
        art["theme_label"] = get_instance_value(widget.corpus[idx], v_label, "")
    if v_status is not None:
        art["theme_status"] = get_instance_value(widget.corpus[idx], v_status, "")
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
    if hasattr(widget, "btn_field_settings"):
        widget.btn_field_settings.setEnabled(False)

    if not widget.validate_corpus():
        widget._cluster_map = {}
        widget._cluster_var = None
        if hasattr(widget, "chk_similar"):
            widget.chk_similar.setEnabled(False)
        if hasattr(widget, "similar_panel"):
            widget.similar_panel.setVisible(False)
        if hasattr(widget, "similar_list"):
            widget.similar_list.clear()
        return

    mapping = dict(getattr(widget, "field_mapping", {}) or {})
    if getattr(widget, "use_custom_body_field", False) and getattr(widget, "body_field", "") and "body" not in mapping:
        mapping["body"] = widget.body_field
    widget.schema_helper = CorpusSchemaHelper(corpus.domain, field_mapping=mapping)

    n_rows = len(corpus)
    widget.articles_cache = [None] * n_rows

    from Addons.Czech_journals.utils.corpus import find_corpus_variable, get_instance_value
    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
    cluster_var = find_corpus_variable(all_vars, ["Cluster_ID", "cluster_id", "Duplicate_Group", "simhash_cluster", "theme_label", "dynamic_theme"])
    widget._cluster_var = cluster_var
    cluster_map = {}
    if cluster_var is not None:
        for i in range(n_rows):
            cid = str(get_instance_value(corpus[i], cluster_var, "") or "").strip()
            if cid and cid.upper() not in ("UNIQUE", "NAN", "NONE", "?", "NOISE"):
                cluster_map.setdefault(cid, []).append(i)
    widget._cluster_map = cluster_map
    if hasattr(widget, "chk_similar"):
        has_clusters = cluster_var is not None and any(len(v) > 1 for v in cluster_map.values())
        widget.chk_similar.setEnabled(has_clusters)
        if has_clusters:
            src_name = cluster_var.name
            widget.chk_similar.setToolTip(f"Show other articles sharing the same {src_name}.")
        else:
            widget.chk_similar.setToolTip("Requires Cluster_ID (Article Similarity) or theme_label (Dynamic Themes).")
        if hasattr(widget, "similar_panel"):
            widget.similar_panel.setVisible(bool(getattr(widget, "show_similar_articles", False)) and has_clusters)

    _populate_article_list(widget)

    widget.btn_random.setEnabled(True)
    if hasattr(widget, "btn_field_settings"):
        widget.btn_field_settings.setEnabled(True)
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


def _article_title_at(widget, idx):
    title_var = widget.schema_helper.title_var if widget.schema_helper else None
    raw_t = widget.corpus[idx, title_var] if title_var is not None else None
    title = str(raw_t).strip() if raw_t is not None else ""
    if not title or title in ("?", "nan", "None"):
        return f"Article {idx + 1}"
    return title


def _populate_article_list(widget):
    corpus = widget.corpus
    if not corpus or len(corpus) == 0:
        widget.article_list.clear()
        return
    n_rows = len(corpus)
    mode = getattr(widget, "sort_mode", "default") or "default"
    titles = [_article_title_at(widget, i) for i in range(n_rows)]
    order = list(range(n_rows))

    if mode == "title_asc":
        order.sort(key=lambda i: titles[i].lower())
    elif mode == "title_desc":
        order.sort(key=lambda i: titles[i].lower(), reverse=True)
    elif mode in ("newest", "oldest"):
        from Addons.Czech_journals.utils.corpus import find_corpus_variable, get_instance_value, parse_date_value
        all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
        d_var = find_corpus_variable(all_vars, ["date_published", "date", "published", "scraped_at"])
        ts_map = {}
        for i in range(n_rows):
            dt = parse_date_value(get_instance_value(corpus[i], d_var, None)) if d_var is not None else None
            ts_map[i] = dt.timestamp() if dt is not None else None
        if mode == "newest":
            order.sort(key=lambda i: (0 if ts_map[i] is not None else 1, -(ts_map[i] or 0.0), i))
        else:
            order.sort(key=lambda i: (0 if ts_map[i] is not None else 1, ts_map[i] or 0.0, i))
    elif mode in ("longest", "shortest"):
        body_var = widget.schema_helper.body_var if widget.schema_helper else None
        lens = {}
        for i in range(n_rows):
            val = corpus[i, body_var] if body_var is not None else ""
            lens[i] = len(str(val or ""))
        order.sort(key=lambda i: lens[i], reverse=(mode == "longest"))
    elif mode in ("sent_pos", "sent_neg"):
        from Addons.Czech_journals.utils.corpus import find_corpus_variable, get_instance_value, safe_float
        all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
        p_pos_var = find_corpus_variable(all_vars, ["P_positive", "p_positive", "P_POS"])
        p_neg_var = find_corpus_variable(all_vars, ["P_negative", "p_negative", "P_NEG"])
        pol_var = find_corpus_variable(all_vars, ["Polarity", "polarity"])
        scores = {}
        for i in range(n_rows):
            if p_pos_var is not None and p_neg_var is not None:
                scores[i] = safe_float(get_instance_value(corpus[i], p_pos_var, 0.0)) - safe_float(get_instance_value(corpus[i], p_neg_var, 0.0))
            elif pol_var is not None:
                pv = str(get_instance_value(corpus[i], pol_var, "") or "").lower()
                scores[i] = 1.0 if pv == "positive" else (-1.0 if pv == "negative" else 0.0)
            else:
                scores[i] = 0.0
        order.sort(key=lambda i: scores[i], reverse=(mode == "sent_pos"))

    widget.article_list.blockSignals(True)
    widget.article_list.setUpdatesEnabled(False)
    widget.article_list.setUniformItemSizes(True)
    try:
        widget.article_list.clear()
        for i in order:
            item = QListWidgetItem(titles[i])
            item.setData(Qt.UserRole, i)
            widget.article_list.addItem(item)
    finally:
        widget.article_list.setUpdatesEnabled(True)
        widget.article_list.blockSignals(False)


def _refresh_similar_articles(widget, corpus_idx):
    if not hasattr(widget, "similar_list"):
        return
    widget.similar_list.blockSignals(True)
    widget.similar_list.clear()
    cluster_var = getattr(widget, "_cluster_var", None)
    cluster_map = getattr(widget, "_cluster_map", {}) or {}
    count = 0
    if widget.corpus is not None and cluster_var is not None and 0 <= corpus_idx < len(widget.corpus):
        from Addons.Czech_journals.utils.corpus import get_instance_value
        cid = str(get_instance_value(widget.corpus[corpus_idx], cluster_var, "") or "").strip()
        peers = [p for p in cluster_map.get(cid, []) if p != corpus_idx]
        count = len(peers)
        for p in peers:
            it = QListWidgetItem(_article_title_at(widget, p))
            it.setData(Qt.UserRole, p)
            widget.similar_list.addItem(it)
    if hasattr(widget, "lbl_similar"):
        widget.lbl_similar.setText(f"Similar Articles ({count})")
    widget.similar_list.blockSignals(False)


def handle_sort_changed(widget):
    if hasattr(widget, "combo_sort"):
        widget.sort_mode = widget.combo_sort.currentData() or "default"
    _populate_article_list(widget)
    if widget.article_list.count() > 0:
        widget.article_list.setCurrentRow(0)


def handle_similar_toggled(widget):
    if hasattr(widget, "similar_panel"):
        has_clusters = bool(getattr(widget, "_cluster_var", None) and getattr(widget, "_cluster_map", None))
        widget.similar_panel.setVisible(bool(getattr(widget, "show_similar_articles", False)) and has_clusters)
    if getattr(widget, "show_similar_articles", False):
        _refresh_similar_articles(widget, getattr(widget, "selected_index", -1))


def handle_similar_selected(widget, row):
    if row < 0 or not hasattr(widget, "similar_list"):
        return
    it = widget.similar_list.item(row)
    if it is None:
        return
    corpus_idx = it.data(Qt.UserRole)
    if corpus_idx is None or not widget.corpus or not (0 <= corpus_idx < len(widget.corpus)):
        return
    hide_inline_overlay(widget)
    art = _get_article(widget, corpus_idx)
    register_html_resources(widget.article_view.document())
    widget.article_view.setHtml(render_article_html(art, view_mode="article"))


def handle_article_selected(widget, row):
    hide_inline_overlay(widget)
    if not widget.corpus or row < 0 or row >= widget.article_list.count():
        widget.article_view.clear()
        return

    item = widget.article_list.item(row)
    corpus_idx = item.data(Qt.UserRole) if item is not None else row
    if corpus_idx is None or corpus_idx < 0 or corpus_idx >= len(widget.corpus):
        widget.article_view.clear()
        return

    widget.selected_index = corpus_idx
    art = _get_article(widget, corpus_idx)
    register_html_resources(widget.article_view.document())
    widget.article_view.setHtml(render_article_html(art, view_mode="article"))
    if getattr(widget, "show_similar_articles", False):
        _refresh_similar_articles(widget, corpus_idx)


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
        elif action in ("emotion", "sentiment"):
            show_sentiment_combined_popup(widget, art)
        elif action == "theme":
            show_theme_popup(widget, art)
    elif url.scheme().lower() in ("http", "https"):
        QDesktopServices.openUrl(url)
