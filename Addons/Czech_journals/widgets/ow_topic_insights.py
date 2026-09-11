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
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.topic_insights.worker import InsightWorker, VisContainer
from Addons.Czech_journals.widgets.topic_insights.data_processor import (
    get_cache_path,
    load_model_cache,
    save_model_cache,
    apply_topic_map,
    compute_corpus_matching,
    create_topic_words_table
)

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

    view_mode = Setting("CORPUS")
    top_words_limit = Setting(30)
    use_weighted = Setting(True)
    clear_insights_cache = Setting(False)
    sort_column = Setting("id")
    sort_reverse = Setting(False)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None
        model_config = Input("Model Config", dict, auto_summary=False)

    class Outputs:
        topic_words = Output("Topic Words", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.model_config = None
        self.worker = None
        self.current_article_idx = None
        self.global_topics = []
        self.matched_topics = []
        self._raw_topics = []
        self._stored_n = 0
        self._current_model_file = None

        self.resize(1100, 600)

        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(250)
        self.sidebar.setMaximumWidth(350)

        box_mode = gui.widgetBox(self.sidebar, "View Mode")
        hbox_mode = gui.hBox(box_mode)
        self.radio_corpus = QRadioButton("CORPUS Level")
        self.radio_article = QRadioButton("ARTICLE Level")

        if self.view_mode == "CORPUS":
            self.radio_corpus.setChecked(True)
        else:
            self.radio_article.setChecked(True)

        self.radio_corpus.toggled.connect(self.on_mode_changed)
        hbox_mode.layout().addWidget(self.radio_corpus)
        hbox_mode.layout().addWidget(self.radio_article)

        gui.separator(box_mode)
        gui.spin(box_mode, self, "top_words_limit", 1, 500, step=1,
                 label="Words from model:", callback=self.on_limit_changed)
        gui.checkBox(box_mode, self, "use_weighted", "Use weighted counts (probabilities)", callback=self.on_weighted_changed)
        gui.checkBox(box_mode, self, "clear_insights_cache", "Clear topic insights cache", callback=self.on_clear_cache_toggled)

        self.btn_random = QPushButton("Choose Random Article")
        self.btn_random.setStyleSheet("""
            QPushButton {
                background-color: #f1f5f9;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                padding: 8px;
                font-weight: bold;
                color: #334155;
            }
            QPushButton:hover { background-color: #e2e8f0; }
            QPushButton:disabled { color: #94a3b8; background-color: #f8fafc; }
        """)
        self.btn_random.clicked.connect(self.choose_random_article)
        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.sidebar_layout.addWidget(self.btn_random)

        self.article_list = QListWidget()
        self.article_list.setSpacing(2)
        self.article_list.setStyleSheet("""
            QListWidget::item {
                padding: 5px;
                border-bottom: 1px solid #e5e7eb;
            }
            QListWidget::item:selected {
                background-color: #e0e7ff;
                color: #3730a3;
                font-weight: bold;
            }
        """)
        self.article_list.setWordWrap(True)
        self.article_list.currentRowChanged.connect(self.on_article_selected)
        self.article_list.setEnabled(self.view_mode == "ARTICLE")
        self.sidebar_layout.addWidget(self.article_list)

        self.main_h_layout.addWidget(self.sidebar)

        from Addons.Czech_journals.utils.theme import get_global_css
        self.vis_area = VisContainer()
        self.vis_layout = self.vis_area.layout

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.setOpenLinks(False)
        self.browser.anchorClicked.connect(self.on_anchor_clicked)
        self.browser.document().setDefaultStyleSheet(get_global_css())
        self.vis_layout.addWidget(self.browser)

        from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer
        self.drawer = UniversalDrawer(self.vis_area)
        self.vis_area.drawer = self.drawer

        self.main_h_layout.addWidget(self.vis_area)
        self.drawer.hide()
        self.render_empty()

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

        if self.corpus and len(self.corpus) > 0:
            if self.current_article_idx is None or self.current_article_idx >= len(self.corpus):
                self.current_article_idx = 0

            all_vars = self.corpus.domain.variables + self.corpus.domain.metas
            var_names = [v.name for v in all_vars]

            def find_var(cands):
                for c in cands:
                    if c in var_names:
                        return all_vars[var_names.index(c)]
                lowers = [n.lower() for n in var_names]
                for c in cands:
                    if c.lower() in lowers:
                        return all_vars[lowers.index(c.lower())]
                return None

            self.var_title = find_var(['title', 'nadpis'])
            self.var_source = find_var(['source', 'zdroj', 'domain'])
            self.var_author = find_var(['author', 'autor', 'by'])
            self.var_date = find_var(['date_published', 'date', 'datum', 'published', 'time'])
            self.var_body = find_var(['full_content', 'filtered_content', 'text', 'content', 'body', 'obsah', 'clanek'])

            self.article_list.setUniformItemSizes(True)
            self.article_list.blockSignals(True)
            for i in range(len(self.corpus)):
                inst = self.corpus[i]
                val = inst[self.var_title] if self.var_title else None
                if val and not (isinstance(val, float) and __import__('math').isnan(val)) and str(val) != 'nan':
                    title = str(val)
                else:
                    title = f"Article {i+1}"

                item = QListWidgetItem(title)
                item.setData(Qt.UserRole, i)
                self.article_list.addItem(item)
            self.article_list.blockSignals(False)

            if self.article_list.count() > 0:
                self.article_list.setCurrentRow(self.current_article_idx)
        else:
            self.current_article_idx = None

        self.update_status()

    def on_clear_cache_toggled(self):
        if self.clear_insights_cache:
            cache_dir = os.path.join(ADDON_ROOT, "DATA", "topicinsight")
            if os.path.exists(cache_dir):
                for fname in os.listdir(cache_dir):
                    if fname.endswith(".json"):
                        try:
                            os.remove(os.path.join(cache_dir, fname))
                        except Exception:
                            pass
            self._raw_topics = []
            self._stored_n = 0
            self.clear_insights_cache = False
            if self.model_config:
                self.fetch_global_topics()

    @Inputs.model_config
    def set_model_config(self, config):
        if config is None:
            self.model_config = None
            self._raw_topics = []
            self._stored_n = 0
            self._current_model_file = None
            self.global_topics = []
            self.matched_topics = []
            self.update_status()
            return

        new_model_file = config.get("model_file")
        model_changed = (new_model_file != self._current_model_file)

        self.model_config = config

        if model_changed:
            self._raw_topics = []
            self._stored_n = 0
            self._current_model_file = new_model_file
            self.global_topics = []
            self.matched_topics = []
            self.update_status()
        else:
            if self._raw_topics:
                self.global_topics = apply_topic_map(self._raw_topics, self.model_config, self.top_words_limit)
                self.matched_topics = []
                self.update_corpus_matching()
            else:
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
        if self.global_topics:
            self.matched_topics = []
            self.update_corpus_matching()

    def on_mode_changed(self):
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

        entry = load_model_cache(ADDON_ROOT, model_name)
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
            self.worker.terminate()
            self.worker.wait()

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
        if model_file:
            save_model_cache(ADDON_ROOT, model_name, model_file, data, self.top_words_limit)

        self.global_topics = apply_topic_map(self._raw_topics, self.model_config, self.top_words_limit)
        self.matched_topics = []
        self.update_corpus_matching()

    def update_corpus_matching(self):
        if not self.corpus or not self.global_topics:
            self.matched_topics = self.global_topics
            self.render_anatomy()
            self.send_output_data()
            self.progressBarFinished()
            return

        self.matched_topics = compute_corpus_matching(self.corpus, self.global_topics, self.use_weighted)
        self.render_anatomy()
        self.send_output_data()
        self.progressBarFinished()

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
        if "tids" in topic and topic["tids"]:
            try:
                return min(int(x) for x in topic["tids"])
            except (ValueError, TypeError):
                pass
        if "tid" in topic and topic["tid"] is not None:
            try:
                return int(topic["tid"])
            except (ValueError, TypeError):
                pass
        name = topic.get("name", "")
        m = re.search(r'\d+', name)
        if m:
            try:
                return int(m.group(0))
            except (ValueError, TypeError):
                pass
        return 999999

    def _get_topic_id_display(self, topic):
        if "tids" in topic and topic["tids"]:
            return ", ".join(str(t) for t in sorted(topic["tids"]))
        if "tid" in topic and topic["tid"] is not None:
            return str(topic["tid"])
        name = topic.get("name", "")
        m = re.search(r'\d+', name)
        if m:
            return m.group(0)
        return "-"

    def send_output_data(self):
        active_topics = [
            t for t in self.matched_topics
            if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))
        ] if self.matched_topics else []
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

            inst = self.corpus[self.current_article_idx]

            val = inst[self.var_title] if self.var_title else None
            if val and not (isinstance(val, float) and __import__('math').isnan(val)) and str(val) != 'nan':
                title = str(val)
            else:
                title = f"Article {self.current_article_idx+1}"

            self.drawer.render_from_corpus(
                inst,
                self.var_title,
                self.var_source,
                self.var_author,
                self.var_date,
                self.var_body,
                title
            )
            self.drawer.show()
            self.drawer.update_geometry()

            all_vars = list(self.corpus.domain.metas) + list(self.corpus.domain.variables)
            topics_var = None
            for v in all_vars:
                if v.name.lower() in ("topics", "topics_json", "raw_topics_json", "topics_mapped"):
                    topics_var = v
                    break

            raw_article_topics = None
            if topics_var:
                t_val = inst[topics_var]
                if t_val is not None and not (isinstance(t_val, float) and __import__('math').isnan(t_val)):
                    raw_str = topics_var.str_val(t_val) if hasattr(topics_var, "str_val") else str(t_val)
                    if raw_str and raw_str not in ("nan", "Unknown", "?"):
                        try:
                            raw_article_topics = json.loads(raw_str)
                        except Exception:
                            try:
                                raw_article_topics = json.loads(str(t_val))
                            except Exception:
                                pass

            parsed_article_topics = []
            if isinstance(raw_article_topics, list):
                for item in raw_article_topics:
                    if isinstance(item, dict):
                        t_name = item.get("name") or item.get("topic") or item.get("label")
                        t_val = item.get("value") if "value" in item else item.get("score", item.get("weight", 0.0))
                        if t_name is not None:
                            try:
                                parsed_article_topics.append({"name": str(t_name), "value": float(t_val)})
                            except Exception:
                                pass
                    elif isinstance(item, (list, tuple)) and len(item) >= 2:
                        try:
                            parsed_article_topics.append({"name": str(item[0]), "value": float(item[1])})
                        except Exception:
                            pass
            elif isinstance(raw_article_topics, dict):
                for k, v in raw_article_topics.items():
                    try:
                        parsed_article_topics.append({"name": str(k), "value": float(v)})
                    except Exception:
                        pass

            if not parsed_article_topics:
                self.render_empty("No topics found for the selected article. Did you run Topic Map Labeler on this corpus first?")
                return

            source_topics = self.matched_topics if self.matched_topics else self.global_topics
            for at in parsed_article_topics:
                name = at.get("name", "")
                val = at.get("value", 0.0)
                norm_name = name.strip().lower()
                matched_gt = None
                for gt in source_topics:
                    gt_name = str(gt.get("name", "")).strip().lower()
                    gt_id = str(gt.get("id", "")).strip().lower()
                    gt_tid = str(gt.get("tid", "")).strip().lower()
                    if gt_name == norm_name or gt_id == norm_name or gt_tid == norm_name or f"topic {gt_tid}" == norm_name:
                        matched_gt = gt
                        break
                if matched_gt:
                    t_copy = matched_gt.copy()
                    t_copy["prob"] = val
                    topics_to_render.append(t_copy)

            if not topics_to_render:
                self.render_empty("The topics labeled on this article do not match the currently connected model.")
                return

            topics_to_render = [
                t for t in topics_to_render
                if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))
            ]

        if not topics_to_render:
            self.render_empty("No active topics found in the corpus.")
            return

        if self.sort_column == "id":
            topics_to_render.sort(key=self._get_topic_sort_id, reverse=self.sort_reverse)
        elif self.sort_column == "name":
            topics_to_render.sort(key=lambda x: str(x.get("name", "")).strip().lower(), reverse=self.sort_reverse)
        elif self.sort_column == "count":
            topics_to_render.sort(
                key=lambda x: (
                    sum(kw.get("weight", 0.0) for kw in x.get("keywords", [])),
                    len([kw for kw in x.get("keywords", []) if kw.get("weight", 0.0) > 0])
                ),
                reverse=self.sort_reverse
            )

        up_arr = " &#9650;"
        down_arr = " &#9660;"
        id_arr = (down_arr if self.sort_reverse else up_arr) if self.sort_column == "id" else ""
        name_arr = (down_arr if self.sort_reverse else up_arr) if self.sort_column == "name" else ""
        count_arr = (down_arr if self.sort_reverse else up_arr) if self.sort_column == "count" else ""

        html = "<table style='border-collapse: collapse; width: 100%; border: 1px solid #e2e8f0;'>"
        html += "<tr style='background-color: #334155; color: white;'>"
        html += f"<th width='10%' style='padding: 10px; text-align: left;'><a href='sort:id' style='color: white; text-decoration: none;'>Topic ID{id_arr}</a></th>"
        html += f"<th width='25%' style='padding: 10px; text-align: left;'><a href='sort:name' style='color: white; text-decoration: none;'>Topic{name_arr}</a></th>"
        html += f"<th width='15%' style='padding: 10px; text-align: left;'><a href='sort:count' style='color: white; text-decoration: none;'>Word Count{count_arr}</a></th>"
        html += "<th width='50%' style='padding: 10px; text-align: left;'>Keywords</th>"
        html += "</tr>"

        for idx, topic in enumerate(topics_to_render):
            name = topic.get("name", "Unknown")
            prob = topic.get("prob")
            id_str = self._get_topic_id_display(topic)
            row_bg = "#f1f5f9" if idx % 2 == 0 else "#ffffff"

            total_count = sum(kw.get("weight", 0.0) for kw in topic.get("keywords", []))
            active_words = [kw for kw in topic.get("keywords", []) if kw.get("weight", 0.0) > 0]
            num_words = len(active_words)

            if self.use_weighted:
                count_str = f"{total_count:.1f}"
            else:
                count_str = f"{int(round(total_count))}"

            id_col = f"<div style='font-family: monospace; font-weight: bold; color: #475569;'>{id_str}</div>"

            topic_col = f"<div class='topic-name' style='background: transparent; font-weight: bold;'>{name}</div>"
            if self.view_mode == "ARTICLE" and prob is not None:
                topic_col += f"<div class='topic-prob'>Weight: {(prob * 100):.1f}%</div>"

            count_col = f"<div style='font-weight: bold; color: #1e293b;'>{count_str}</div><div style='font-size: 11px; color: #64748b;'>{num_words} terms</div>"

            keywords_html = ""
            for kw in active_words:
                word = kw.get("word", "")
                weight = kw.get("weight", 0.0)
                keywords_html += f"<span class='keyword-box'>{word} <span class='keyword-weight'>({weight:.2f})</span></span>"

            html += (
                f"<tr style='background-color: {row_bg}; border-bottom: 1px solid #e2e8f0;'>"
                f"<td style='padding: 10px; vertical-align: top;'>{id_col}</td>"
                f"<td style='padding: 10px; vertical-align: top;'>{topic_col}</td>"
                f"<td style='padding: 10px; vertical-align: top;'>{count_col}</td>"
                f"<td style='padding: 10px; vertical-align: top;'>{keywords_html}</td>"
                f"</tr>"
            )

        html += "</table>"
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
