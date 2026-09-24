import os
import sys
import json
import random
import re
from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QLabel, QSizePolicy, QRadioButton, QMessageBox,
                             QTextBrowser, QListWidget, QListWidgetItem)

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.data import Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.topic_insights.worker import InsightWorker, CorpusMatchWorker, VisContainer
from Addons.Czech_journals.widgets.topic_insights.ui_builder import build_topic_insights_ui
from Addons.Czech_journals.widgets.topic_insights.article_helper import (
    find_corpus_variable,
    populate_article_list,
    prepare_article_topics_for_render
)
from Addons.Czech_journals.widgets.topic_insights.data_processor import (
    get_cache_path,
    load_model_cache,
    save_model_cache,
    apply_topic_map,
    compute_corpus_matching,
    create_topic_words_table,
    filter_unique_topics
)
from Addons.Czech_journals.widgets.topic_insights.html_generator import (
    get_topic_sort_id,
    get_topic_id_display,
    extract_raw_article_topics,
    parse_article_topics,
    match_article_topics_to_global,
    sort_topics_for_render,
    generate_topics_table_html
)
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..'))


class OWTopicInsights(OWWidget):
    name = "Topic Insights"
    help = "widgets/topic_insights"
    description = "Topic Anatomy based on connected models."
    icon = "icons/topic_insights.svg"
    priority = 50
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    view_mode = Setting("CORPUS", schema_only=True)
    top_words_limit = Setting(30, schema_only=True)
    use_weighted = Setting(True, schema_only=True)
    unique_words_only = Setting(False, schema_only=True)
    sort_column = Setting("id", schema_only=True)
    sort_reverse = Setting(False, schema_only=True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None
        model_config = Input("Model Config", dict, auto_summary=False)

    class Outputs:
        topic_words = Output("Topic-Term Matrix", Table)

    class Warning(OWWidget.Warning):
        no_topics = Msg("Input Corpus lacks 'TOPICS' metadata. Please connect a Topic Map Labeler.")

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.model_config = None
        self.worker = None
        self.match_worker = None
        self.current_article_idx = None
        self.global_topics = []
        self.matched_topics = []
        self._raw_topics = []
        self._stored_n = 0
        self._current_model_file = None
        self._current_model_sig = None
        self._current_map_sig = None

        build_topic_insights_ui(self, VisContainer)
        self.render_empty()

    def _stop_workers(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait()
            self.worker = None
        if self.match_worker and self.match_worker.isRunning():
            self.match_worker.stop()
            if not self.match_worker.wait(500):
                self.match_worker.terminate()
                self.match_worker.wait()
            self.match_worker = None

    def onDeleteWidget(self):
        self._stop_workers()
        super().onDeleteWidget()

    def render_empty(self, msg="Awaiting valid Model and Corpus..."):
        self.browser.setHtml(f"<h1>Topic Anatomy ({self.view_mode})</h1><p>{msg}</p>")

    def update_status(self):
        c_len = len(self.corpus) if self.corpus else 0
        has_model = bool(self.model_config and self.model_config.get("model_file"))
        m_count = 1 if has_model else 0

        if c_len > 0 or has_model:
            self.info.set_input_summary(f"{c_len} | {m_count}")
        else:
            self.info.set_input_summary("")

        if self.corpus and len(self.corpus) > 0 and has_model:
            self.fetch_global_topics()
        else:
            self._raw_topics = []
            self._stored_n = 0
            self.global_topics = []
            if not self.corpus and not has_model:
                self.render_empty("Awaiting Model and Corpus inputs...")
            elif not self.corpus:
                self.render_empty("Model connected. Awaiting Corpus input...")
            else:
                self.render_empty("Corpus connected. Awaiting Model Config input...")
            self.progressBarFinished()

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        self.article_list.clear()
        self.drawer.hide()
        self.Warning.no_topics.clear()

        if self.corpus and len(self.corpus) > 0:
            all_vars = list(self.corpus.domain.metas) + list(self.corpus.domain.variables)
            has_topics = any(v.name.lower() in ("topics", "topics_json", "raw_topics_json", "topics_mapped") for v in all_vars)
            if not has_topics:
                self.Warning.no_topics()

            if self.current_article_idx is None or self.current_article_idx >= len(self.corpus):
                self.current_article_idx = 0

            self.var_title = find_corpus_variable(self.corpus, ['title', 'nadpis'])
            self.var_source = find_corpus_variable(self.corpus, ['source', 'zdroj', 'domain'])
            self.var_author = find_corpus_variable(self.corpus, ['author', 'autor', 'by'])
            self.var_date = find_corpus_variable(self.corpus, ['date_published', 'date', 'datum', 'published', 'time'])
            self.var_body = find_corpus_variable(self.corpus, ['full_content', 'filtered_content', 'text', 'content', 'body', 'obsah', 'clanek'])

            populate_article_list(self.article_list, self.corpus, self.var_title)

            if self.article_list.count() > 0:
                self.article_list.setCurrentRow(self.current_article_idx)
        else:
            self.current_article_idx = None

        self.update_status()

    @Inputs.model_config
    def set_model_config(self, config):
        if config is None:
            self.model_config = None
            self._raw_topics = []
            self._stored_n = 0
            self._current_model_file = None
            self._current_model_sig = None
            self._current_map_sig = None
            self.global_topics = []
            self.matched_topics = []
            self.update_status()
            return

        new_model_file = config.get("model_file")
        new_model_sig = (config.get("model_name"), new_model_file, config.get("level", "sub"))
        new_map_sig = (config.get("map_file"), config.get("map_mode"))

        model_changed = (new_model_sig != getattr(self, "_current_model_sig", None))
        map_changed = (new_map_sig != getattr(self, "_current_map_sig", None))

        self.model_config = config
        self._current_model_file = new_model_file
        self._current_model_sig = new_model_sig
        self._current_map_sig = new_map_sig

        if model_changed:
            self._raw_topics = []
            self._stored_n = 0
            self.global_topics = []
            self.matched_topics = []
            self.update_status()
        elif map_changed:
            if self._raw_topics:
                self.global_topics = apply_topic_map(self._raw_topics, self.model_config, self.top_words_limit)
                self.matched_topics = []
                self.update_corpus_matching()
            else:
                self.update_status()
        else:
            if not self.global_topics:
                self.update_status()

    def choose_random_article(self):
        if self.article_list.count() > 0:
            idx = random.randint(0, self.article_list.count() - 1)
            if self.article_list.currentRow() == idx:
                self.on_article_selected(idx)
            else:
                self.article_list.setCurrentRow(idx)

    def on_article_selected(self, row):
        if row >= 0 and self.article_list.count() > row:
            item = self.article_list.item(row)
            if item:
                self.current_article_idx = item.data(Qt.UserRole)
            else:
                self.current_article_idx = row
            if self.view_mode == "ARTICLE":
                self.render_anatomy()

    def on_limit_changed(self):
        mark_workflow_unsaved(self)
        if not self._raw_topics:
            if self.model_config and self.model_config.get("model_file"):
                self.fetch_global_topics()
            return

        if self._stored_n >= self.top_words_limit:
            self.global_topics = apply_topic_map(self._raw_topics, self.model_config, self.top_words_limit)
            self.matched_topics = []
            self.update_corpus_matching()
        else:
            self.fetch_global_topics()

    def on_weighted_changed(self):
        mark_workflow_unsaved(self)
        if self.global_topics:
            self.matched_topics = []
            self.update_corpus_matching()

    def on_unique_words_changed(self):
        mark_workflow_unsaved(self)
        self.render_anatomy()
        self.send_output_data()

    def on_mode_changed(self):
        mark_workflow_unsaved(self)
        self.view_mode = "CORPUS" if self.radio_corpus.isChecked() else "ARTICLE"

        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.article_list.setEnabled(self.view_mode == "ARTICLE")

        if self.view_mode == "CORPUS":
            self.drawer.hide()
            if not self.matched_topics and self.corpus and self.global_topics:
                self.update_corpus_matching()
            else:
                self.render_anatomy()
        else:
            if not self.matched_topics and self.corpus and self.global_topics:
                self.update_corpus_matching()
            if self.article_list.count() > 0:
                cur = self.article_list.currentRow()
                if cur >= 0:
                    self.on_article_selected(cur)
                else:
                    self.article_list.setCurrentRow(0)
            else:
                self.render_anatomy()

    def fetch_global_topics(self):
        if not self.model_config or not self.model_config.get("model_file"):
            return

        self.progressBarInit()

        model_file = self.model_config.get("model_file")
        model_name = self.model_config.get("model_name", "unknown")
        level = self.model_config.get("level", "sub")

        entry = load_model_cache(ADDON_ROOT, model_name, level)
        if entry is not None:
            stored_n = entry.get("stored_n", 0)
            if stored_n >= self.top_words_limit:
                self._raw_topics = entry.get("raw_topics", [])
                self._stored_n = stored_n
                self.global_topics = apply_topic_map(self._raw_topics, self.model_config, self.top_words_limit)
                self.matched_topics = []
                self.update_corpus_matching()
                return

        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait()
            self.worker = None

        self.browser.setHtml(
            f"<h1>Processing Topics...</h1><p>Extracting data from "
            f"{model_name} in the background. Please wait...</p>"
        )

        self.worker = InsightWorker(model_config=self.model_config, top_words_limit=self.top_words_limit, widgets_dir=WIDGETS_DIR, addon_root=ADDON_ROOT)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        self.worker.start()

    def on_worker_finished(self, data):
        self._raw_topics = data
        self._stored_n = self.top_words_limit

        model_file = self.model_config.get("model_file")
        model_name = self.model_config.get("model_name", "unknown")
        level = self.model_config.get("level", "sub")
        if model_file:
            save_model_cache(ADDON_ROOT, model_name, model_file, data, self.top_words_limit, level)

        self.global_topics = apply_topic_map(self._raw_topics, self.model_config, self.top_words_limit)
        self.matched_topics = []
        self.update_corpus_matching()

    def update_corpus_matching(self):
        if self.match_worker and self.match_worker.isRunning():
            self.match_worker.stop()
            if not self.match_worker.wait(500):
                self.match_worker.terminate()
                self.match_worker.wait()
            self.match_worker = None

        if not self.corpus or not self.global_topics:
            self.matched_topics = self.global_topics
            self.render_anatomy()
            self.send_output_data()
            self.progressBarFinished()
            return

        self.progressBarInit()
        self.match_worker = CorpusMatchWorker(self.corpus, self.global_topics, self.use_weighted)
        self.match_worker.finished.connect(self._on_match_worker_finished)
        self.match_worker.error.connect(self._on_match_worker_error)
        self.match_worker.start()

    def _on_match_worker_finished(self, matched):
        self.matched_topics = matched
        self.render_anatomy()
        self.send_output_data()
        self.progressBarFinished()

    def _on_match_worker_error(self, err):
        self.progressBarFinished()
        self.matched_topics = self.global_topics
        self.render_anatomy()
        self.send_output_data()

    def on_anchor_clicked(self, url):
        url_str = url.toString()
        if url_str.startswith("sort:"):
            col = url_str.split(":", 1)[1]
            self.change_sort(col)

    def change_sort(self, col):
        if self.sort_column == col:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_column = col
            if col == "count":
                self.sort_reverse = True
            else:
                self.sort_reverse = False
        self.render_anatomy()

    def _get_topic_sort_id(self, topic):
        return get_topic_sort_id(topic)

    def _get_topic_id_display(self, topic):
        return get_topic_id_display(topic)

    def send_output_data(self):
        base_topics = self.matched_topics if self.matched_topics else self.global_topics
        active_topics = [
            t for t in base_topics
            if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))
        ] if base_topics else []
        if self.unique_words_only and active_topics:
            active_topics = filter_unique_topics(active_topics, base_topics)
        table = create_topic_words_table(active_topics)
        self.Outputs.topic_words.send(table)

    def render_anatomy(self):
        if not self.global_topics:
            return

        topics_to_render = []

        if self.view_mode == "CORPUS":
            base_topics = self.matched_topics if self.matched_topics else self.global_topics
            topics_to_render = [
                t for t in base_topics
                if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))
            ]
        else:
            if not self.corpus or self.current_article_idx is None:
                self.render_empty("Please connect a Corpus to view Article-level anatomy.")
                return

            if self.current_article_idx < 0 or self.current_article_idx >= len(self.corpus):
                self.render_empty("Selected article index is out of range.")
                return

            source_topics = self.matched_topics if self.matched_topics else self.global_topics
            topics_to_render, err_msg = prepare_article_topics_for_render(
                self.corpus, self.current_article_idx,
                self.var_title, self.var_source, self.var_author, self.var_date, self.var_body,
                self.drawer, source_topics
            )
            if err_msg:
                self.render_empty(err_msg)
                return

        if not topics_to_render:
            self.render_empty("No active topics found in the corpus.")
            return

        if self.unique_words_only:
            base_topics = self.matched_topics if self.matched_topics else self.global_topics
            topics_to_render = filter_unique_topics(topics_to_render, base_topics)

        topics_to_render = sort_topics_for_render(topics_to_render, self.sort_column, self.sort_reverse)
        html = generate_topics_table_html(
            topics_to_render, self.sort_column, self.sort_reverse, self.use_weighted, self.view_mode, self.unique_words_only
        )

        scroll_bar = self.browser.verticalScrollBar()
        scroll_val = scroll_bar.value()
        self.browser.setHtml(html)
        scroll_bar.setValue(scroll_val)

    def on_worker_error(self, err):
        self.progressBarFinished()
        self.browser.setHtml(f"<h1>Error Occurred</h1><pre style='color:red'>{err}</pre>")
        QMessageBox.critical(self, "Error", "An error occurred while extracting topics.\nPlease check the UI window for details.")


if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWTopicInsights()
    w.show()
    sys.exit(app.exec())
