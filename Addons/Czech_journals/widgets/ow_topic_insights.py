import random
from AnyQt.QtCore import Qt

from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.widgets.common.web_utils import VisContainer
from Addons.Czech_journals.widgets.topic_insights.ui_builder import build_topic_insights_ui
from Addons.Czech_journals.widgets.topic_insights.data_processor import apply_topic_map
from Addons.Czech_journals.widgets.topic_insights.html_generator import (
    get_topic_sort_id,
    get_topic_id_display,
)
from Addons.Czech_journals.widgets.topic_insights.controller import (
    stop_workers,
    handle_set_data,
    handle_set_model_config,
    fetch_global_topics,
    handle_worker_finished,
    update_corpus_matching,
    send_output_data,
    render_anatomy,
)
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from Addons.Czech_journals.utils.signals import TopicModelConfig


class OWTopicInsights(CzechJournalsWidgetBase):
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
        model_config = Input("Model Config", TopicModelConfig, auto_summary=False)

    class Outputs:
        topic_keywords = Output("Topic Keywords", Table, default=True)
        term_topic_matrix = Output("Term-Topic Matrix", Table)
        topic_summary = Output("Topic Summary", Table)

    class Warning(CzechJournalsWidgetBase.Warning):
        no_topics = Msg("Input Corpus lacks 'TOPICS' metadata. Please connect a Topic Map Labeler.")

    class Error(CzechJournalsWidgetBase.Error):
        extraction_error = Msg("Topic extraction failed: {}")

    corpus_requirements = {"topics": "required", "text": "recommended", "check_configdata": False}

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.model_config = None
        self.worker = None
        self.match_worker = None
        self.current_article_idx = None
        self.selected_article_indices = []
        self._rendered_topics = []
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
        stop_workers(self)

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

        if self.corpus is not None and has_model:
            if not self.validate_corpus():
                self.render_empty("Input Corpus lacks required topic annotations.")
                return
            self.fetch_global_topics()
        else:
            if self.corpus is not None:
                self.validate_corpus()
            self._raw_topics = []
            self._stored_n = 0
            self.global_topics = []
            if not self.corpus and not has_model:
                self.render_empty("Awaiting Model and Corpus inputs...")
            elif not self.corpus:
                self.render_empty("Model connected. Awaiting Corpus input...")
            else:
                self.render_empty("Corpus connected. Awaiting Model Config input...")
            self.Outputs.topic_keywords.send(None)
            self.Outputs.term_topic_matrix.send(None)
            self.Outputs.topic_summary.send(None)
            self.progressBarFinished()

    @Inputs.data
    def set_data(self, data):
        handle_set_data(self, data)

    @Inputs.model_config
    def set_model_config(self, config):
        handle_set_model_config(self, config)

    def choose_random_article(self):
        if self.article_list.count() > 0:
            idx = random.randint(0, self.article_list.count() - 1)
            self.article_list.clearSelection()
            self.article_list.setCurrentRow(idx)
            self.on_article_selection_changed()

    def on_article_selected(self, row):
        if row >= 0 and self.article_list.count() > row:
            item = self.article_list.item(row)
            idx = item.data(Qt.UserRole) if item else row
            self.current_article_idx = idx
            self.selected_article_indices = [idx]
            if self.view_mode == "ARTICLE":
                self.render_anatomy()

    def on_article_selection_changed(self):
        selected_items = self.article_list.selectedItems()
        indices = []
        for item in selected_items:
            idx = item.data(Qt.UserRole)
            if idx is None:
                idx = self.article_list.row(item)
            indices.append(idx)
        self.selected_article_indices = sorted(set(indices))
        self.current_article_idx = self.selected_article_indices[0] if self.selected_article_indices else None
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
                if self.article_list.selectedItems():
                    self.on_article_selection_changed()
                else:
                    cur = self.article_list.currentRow()
                    self.article_list.setCurrentRow(cur if cur >= 0 else 0)
            else:
                self.render_anatomy()

    def fetch_global_topics(self):
        fetch_global_topics(self)

    def on_worker_finished(self, data):
        handle_worker_finished(self, data)

    def update_corpus_matching(self):
        update_corpus_matching(self)

    def _on_match_worker_finished(self, matched):
        self.matched_topics = matched
        self.render_anatomy()
        self.send_output_data()
        self.progressBarFinished()

    def _on_match_worker_error(self, err):
        self.progressBarFinished()
        self.Error.worker_failed(f"Topic matching failed: {err}")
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
            self.sort_reverse = col == "count"
        self.render_anatomy()

    def _get_topic_sort_id(self, topic):
        return get_topic_sort_id(topic)

    def _get_topic_id_display(self, topic):
        return get_topic_id_display(topic)

    def send_output_data(self):
        send_output_data(self)

    def render_anatomy(self):
        render_anatomy(self)

    def on_worker_error(self, err):
        import html
        self.progressBarFinished()
        self.Error.extraction_error(str(err))
        self.browser.setHtml(f"<h1>Error Occurred</h1><pre style='color:red'>{html.escape(str(err))}</pre>")

    def send_report(self):
        model_name = self.model_config.get("model_name", "None") if isinstance(self.model_config, dict) else "None"
        self.report_items("Topic Insights", [
            ("Model", model_name),
            ("View Mode", self.view_mode),
            ("Top Words Limit", self.top_words_limit),
            ("Articles", len(self.corpus) if self.corpus else 0),
        ])
        html = getattr(self, "_last_report_html", None)
        if html:
            self.report_raw(html)


if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWTopicInsights()
    w.show()
    sys.exit(app.exec())
