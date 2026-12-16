import json
import numpy as np
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QScrollArea, QPushButton
from AnyQt.QtCore import Qt
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets import gui
from Orange.widgets.settings import Setting
from Orange.data import Table, Domain, ContinuousVariable, StringVariable

from Addons.Czech_journals.utils.signals import Corpus, to_corpus_and_table

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.widgets.common.style import build_card, style_combo, style_button_secondary
from .topic_filter.core import extract_and_update_settings, build_topic_ui_rows
from .topic_filter.workers import TopicExtractWorker, TopicFilterWorker

def build_selected_topics_table(active_rules, topic_settings=None):
    if not active_rules:
        return None
    var_topic = StringVariable("Topic")
    var_rule = StringVariable("Rule")
    var_threshold = ContinuousVariable("Threshold")
    var_avg = ContinuousVariable("Average_Ratio")
    domain = Domain([var_threshold, var_avg], metas=[var_topic, var_rule])
    items = list(active_rules.items())
    n = len(items)
    x_data = np.zeros((n, 2), dtype=np.float64)
    metas = np.empty((n, 2), dtype=object)
    for i, (t_name, rdata) in enumerate(items):
        rule = rdata.get("rule", "none")
        if rule == "top":
            rule_label = f"Top {rdata.get('top_x', 3)}"
            threshold_val = float(rdata.get("top_x", 3))
        elif rule == "ratio":
            ratio_pct = int(rdata.get("ratio", 0.5) * 100)
            rule_label = f"Ratio >= {ratio_pct}%"
            threshold_val = float(rdata.get("ratio", 0.5))
        else:
            rule_label = str(rule)
            threshold_val = 0.0
        avg_val = 0.0
        if topic_settings and t_name in topic_settings:
            avg_val = float(topic_settings[t_name].get("avg", 0.0))
        elif "avg" in rdata:
            avg_val = float(rdata.get("avg", 0.0))
        x_data[i, 0] = threshold_val
        x_data[i, 1] = avg_val
        metas[i, 0] = str(t_name)
        metas[i, 1] = str(rule_label)
    return Table.from_numpy(domain, x_data, metas=metas)

class OWTopicFilter(CzechJournalsWidgetBase):
    name = "Topic Filter"
    help = "widgets/topic_filter"
    description = "Filter corpus dynamically by discovered topics."
    icon = "icons/topic_filter.svg"
    priority = 60
    category = "Czech Journals"

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        matching_corpus = Output("Matches Filter (Corpus)", Corpus, default=True)
        matching_table = Output("Matches Filter (Table)", Table)
        selected_rules = Output("Selected Rules (Table)", Table)
        opposite_corpus = Output("Unmatched Filter (Corpus)", Corpus, replaces=["Opposite Filter (Corpus)", "Opposite Filter"])
        opposite_table = Output("Unmatched Filter (Table)", Table, replaces=["Opposite Filter (Table)", "Opposite Filter"])

    class Warning(CzechJournalsWidgetBase.Warning):
        no_topics = Msg("Input lacks 'TOPICS' metadata. Add a Topic Map Labeler widget before this step.")

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("Topic filtering failed: {}")

    corpus_requirements = {"topics": "required"}

    # Settings
    topic_settings = Setting({}, schema_only=True)  # { topic_name: {"rule": "none"|"top"|"ratio", "top_x": int, "ratio": float, "avg": float} }
    topic_memory = Setting({}, schema_only=True)     # { topic_name: {rule, top_x, ratio} }    — persists across corpus swaps
    filter_mode = Setting(0, schema_only=True) # 0 = OR, 1 = AND
    exclude_topicless = Setting(False, schema_only=True)
    sort_mode = Setting(0, schema_only=True) # 0: A-Z, 1: Z-A, 2: High Avg, 3: Low Avg
    show_all_rules = Setting(False, schema_only=True)

    def __init__(self):
        super().__init__()
        import traceback
        stack_names = [f.name for f in traceback.extract_stack()]
        if any(n in stack_names for n in ("__duplicateSelected", "__paste", "pasteFromClipboard", "copy_node", "__copySelected")):
            self.topic_settings = {}
            self.topic_memory = {}
        self.corpus = None
        self._is_new_topic = False
        self._extract_worker = None
        self._filter_worker = None

        self.mainArea.hide()

        # Build UI
        self.controlArea.layout().setContentsMargins(5, 5, 5, 5)

        box_mode, _ = build_card("Filtering Mode", self.controlArea, padding=8)
        self.controlArea.layout().addWidget(box_mode)
        gui.radioButtons(
            box_mode, self, "filter_mode", 
            btnLabels=["Match ANY active topic (OR)", "Match ALL active topics (AND)"],
            orientation=Qt.Horizontal,
            callback=self.set_apply_pending
        )
        gui.checkBox(
            box_mode, self, "exclude_topicless",
            label="Exclude topicless articles",
            callback=self.set_apply_pending
        )

        box_topics, topics_card_layout = build_card("Topics (average ratio)", self.controlArea, padding=8)
        self.controlArea.layout().addWidget(box_topics)
        
        sort_box = gui.hBox(box_topics)
        cb_sort = gui.comboBox(
            sort_box, self, "sort_mode",
            items=["Name (A to Z)", "Name (Z to A)", "Average (Highest to Lowest)", "Average (Lowest to Highest)"],
            callback=self.rebuild_topics_ui,
            label="Sort by:",
            orientation=Qt.Horizontal
        )
        style_combo(cb_sort)
        sort_box.layout().addStretch()
        gui.checkBox(
            sort_box, self, "show_all_rules",
            label="Show active rules",
            callback=self.rebuild_topics_ui
        )
        btn_clear = gui.button(
            sort_box, self, "Clear Rules",
            callback=self.clear_all_rules
        )
        style_button_secondary(btn_clear)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        
        self.topics_container = QWidget()
        self.topics_layout = QVBoxLayout(self.topics_container)
        self.topics_layout.setAlignment(Qt.AlignTop)
        
        self.scroll_area.setWidget(self.topics_container)
        topics_card_layout.addWidget(self.scroll_area)

        self.controlArea.layout().addStretch()
        self.apply_btn = self.build_action_button("Apply Filter")
        self.apply_btn.clicked.connect(self.commit)
        self.controlArea.layout().addWidget(self.apply_btn)

        self.set_applied()
        self.rebuild_topics_ui()

    def set_apply_pending(self):
        self.set_action_pending(self.apply_btn, "Apply Filter", font_size=12)

    def set_applied(self):
        self.set_action_applied(self.apply_btn, "Applied", font_size=12)

    def clear_all_rules(self):
        for t_name in self.topic_settings:
            self.topic_settings[t_name]["rule"] = "none"
        self.topic_settings = dict(self.topic_settings)
        self.topic_memory = {}
        self.rebuild_topics_ui()
        self.commit()

    def _forget_topic(self, topic_name):
        if topic_name in self.topic_memory:
            new_memory = dict(self.topic_memory)
            del new_memory[topic_name]
            self.topic_memory = new_memory
        self.rebuild_topics_ui()
        self.commit()

    def showEvent(self, event):
        super().showEvent(event)
        if self._is_new_topic:
            self._is_new_topic = False

    def _stop_workers(self):
        if self._extract_worker and self._extract_worker.isRunning():
            self._extract_worker.stop()
            if not self._extract_worker.wait(500):
                self._extract_worker.terminate()
                self._extract_worker.wait()
            self._extract_worker = None
        if self._filter_worker and self._filter_worker.isRunning():
            self._filter_worker.stop()
            if not self._filter_worker.wait(500):
                self._filter_worker.terminate()
                self._filter_worker.wait()
            self._filter_worker = None

    @Inputs.corpus
    def set_corpus(self, corpus):
        self._stop_workers()
        self.corpus = corpus
        self.Warning.no_topics.clear()
        self.Error.processing_error.clear()
        if not self.validate_corpus():
            self.topic_settings = {}
            self.rebuild_topics_ui()
            return

        self._extract_worker = TopicExtractWorker(self.corpus, self.topic_settings, self.topic_memory)
        self._extract_worker.finished.connect(self._on_extract_finished)
        self._extract_worker.error.connect(self._on_worker_error)
        self._extract_worker.start()

    def _on_worker_error(self, err_msg):
        self._clear_outputs()
        self.Error.worker_failed(f"Topic filtering failed: {err_msg}")

    def _on_extract_finished(self, res):
        updated_settings, updated_memory, is_changed, has_topics = res
        if not has_topics:
            self.Error.missing_upstream("Corpus has TOPICS metadata, but no valid topics could be parsed.")
            self.topic_settings = {}
            self.rebuild_topics_ui()
            self._clear_outputs()
            return
        self.Warning.no_topics.clear()

        self.topic_settings = updated_settings
        self.topic_memory = updated_memory

        if is_changed:
            self._is_new_topic = True

        self.rebuild_topics_ui()
        self.commit()

    def _clear_outputs(self):
        self.Outputs.matching_corpus.send(None)
        self.Outputs.matching_table.send(None)
        self.Outputs.opposite_corpus.send(None)
        self.Outputs.opposite_table.send(None)
        self.Outputs.selected_rules.send(None)

    def rebuild_topics_ui(self):
        build_topic_ui_rows(self)

    def _sync_memory(self):
        new_memory = dict(self.topic_memory)
        for t_name, data in self.topic_settings.items():
            rule = data.get("rule", "none")
            if rule != "none":
                new_memory[t_name] = {
                    "rule": rule,
                    "top_x": data.get("top_x", 3),
                    "ratio": data.get("ratio", 0.50),
                }
            elif t_name in new_memory:
                del new_memory[t_name]
        self.topic_memory = new_memory

    def _update_val(self, topic, key, val):
        self.topic_settings[topic][key] = val
        self.topic_settings = dict(self.topic_settings)
        self._sync_memory()
        self.set_apply_pending()

    def _send_data(self, data_slice, is_filtered=True):
        try:
            out_corpus, out_table = to_corpus_and_table(self.corpus, data_slice, empty_as_table=True)
            if is_filtered:
                self.Outputs.matching_corpus.send(out_corpus)
                self.Outputs.matching_table.send(out_table)
            else:
                self.Outputs.opposite_corpus.send(out_corpus)
                self.Outputs.opposite_table.send(out_table)
        except Exception:
            if is_filtered:
                self.Outputs.matching_corpus.send(None)
                self.Outputs.matching_table.send(None)
            else:
                self.Outputs.opposite_corpus.send(None)
                self.Outputs.opposite_table.send(None)

    def commit(self):
        self.set_applied()
        if not self.corpus:
            self._clear_outputs()
            return

        if self._filter_worker and self._filter_worker.isRunning():
            self._filter_worker.stop()
            if not self._filter_worker.wait(300):
                self._filter_worker.terminate()
                self._filter_worker.wait()
            self._filter_worker = None

        active_rules = {}
        for t, data in self.topic_memory.items():
            if data.get("rule", "none") != "none":
                active_rules[t] = data
        for t, data in self.topic_settings.items():
            if data.get("rule", "none") != "none":
                active_rules[t] = data
            elif t in active_rules:
                del active_rules[t]

        if not active_rules and not self.exclude_topicless:
            self.Warning.missing_upstream("No active topic rules; all articles pass as unmatched.")
        else:
            self.Warning.missing_upstream.clear()

        self._filter_worker = TopicFilterWorker(
            self.corpus,
            active_rules,
            self.filter_mode,
            self.exclude_topicless
        )
        self._filter_worker.finished.connect(self._on_filter_finished)
        self._filter_worker.error.connect(self._on_worker_error)
        self._filter_worker.start()

    def _on_filter_finished(self, res):
        matching_indices, opposite_indices = res
        self._send_data(matching_indices, is_filtered=True)
        self._send_data(opposite_indices, is_filtered=False)
        active_rules = {}
        for t, data in self.topic_memory.items():
            if data.get("rule", "none") != "none":
                active_rules[t] = data
        for t, data in self.topic_settings.items():
            if data.get("rule", "none") != "none":
                active_rules[t] = data
            elif t in active_rules:
                del active_rules[t]

        if not active_rules and not self.exclude_topicless:
            self.Warning.missing_upstream("No active topic rules; all articles pass as unmatched.")
        else:
            self.Warning.missing_upstream.clear()
        rules_table = build_selected_topics_table(active_rules, self.topic_settings)
        self.Outputs.selected_rules.send(rules_table)

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    ow = OWTopicFilter()
    ow.show()
    sys.exit(app.exec())
