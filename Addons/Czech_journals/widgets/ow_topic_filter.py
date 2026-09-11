import json
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QScrollArea
from AnyQt.QtCore import Qt
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets import gui
from Orange.widgets.settings import Setting

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from .topic_filter.core import extract_and_update_settings, build_topic_ui_rows

class OWTopicFilter(OWWidget):
    name = "Topic Filter"
    help = "widgets/topic_filter"
    description = "Filter corpus dynamically by discovered topics."
    icon = "icons/topic_filter.svg"
    priority = 60

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        matching_corpus = Output("Matches Filter (Corpus)", Corpus) if Corpus else None
        opposite_corpus = Output("Opposite Filter (Corpus)", Corpus) if Corpus else None

    class Information(OWWidget.Information):
        new_topics = Msg("New topics discovered. Filter rules were set to default.")

    class Warning(OWWidget.Warning):
        no_topics = Msg("Input Corpus lacks 'TOPICS' metadata. Please connect to a Topic Map Labeler.")

    # Settings
    topic_settings = Setting({}, schema_only=True)  # { topic_name: {"rule": "none"|"top"|"ratio", "top_x": int, "ratio": float, "avg": float} }
    topic_memory = Setting({}, schema_only=True)     # { topic_name: {rule, top_x, ratio} }    — persists across corpus swaps
    filter_mode = Setting(0) # 0 = OR, 1 = AND
    exclude_topicless = Setting(False)
    sort_mode = Setting(0) # 0: A-Z, 1: Z-A, 2: High Avg, 3: Low Avg
    show_all_rules = Setting(False)
    auto_apply = Setting(True)

    def __init__(self):
        super().__init__()
        import traceback
        stack_names = [f.name for f in traceback.extract_stack()]
        if any(n in stack_names for n in ("__duplicateSelected", "__paste", "pasteFromClipboard", "copy_node", "__copySelected")):
            self.topic_settings = {}
            self.topic_memory = {}
        self.corpus = None
        self._is_new_topic = False

        self.mainArea.hide()

        # Build UI
        self.controlArea.layout().setContentsMargins(5, 5, 5, 5)

        # Mode Selection
        box_mode = gui.widgetBox(self.controlArea, "Filtering Mode")
        gui.radioButtons(
            box_mode, self, "filter_mode", 
            btnLabels=["Match ANY active topic (OR)", "Match ALL active topics (AND)"],
            orientation=Qt.Horizontal,
            callback=self.commit.deferred
        )
        gui.checkBox(
            box_mode, self, "exclude_topicless",
            label="Exclude topicless articles",
            callback=self.commit.deferred
        )

        # Scroll area for dynamic topics
        box_topics = gui.widgetBox(self.controlArea, "Topics (average ratio)")
        
        # Sorting dropdown + show-all checkbox
        sort_box = gui.hBox(box_topics)
        gui.comboBox(
            sort_box, self, "sort_mode",
            items=["Name (A to Z)", "Name (Z to A)", "Average (Highest to Lowest)", "Average (Lowest to Highest)"],
            callback=self.rebuild_topics_ui,
            label="Sort by:",
            orientation=Qt.Horizontal
        )
        sort_box.layout().addStretch()
        gui.checkBox(
            sort_box, self, "show_all_rules",
            label="Show active rules",
            callback=self.rebuild_topics_ui
        )
        gui.button(
            sort_box, self, "Clear Rules",
            callback=self.clear_all_rules
        )
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        
        self.topics_container = QWidget()
        self.topics_layout = QVBoxLayout(self.topics_container)
        self.topics_layout.setAlignment(Qt.AlignTop)
        
        self.scroll_area.setWidget(self.topics_container)
        box_topics.layout().addWidget(self.scroll_area)

        # Auto-apply
        gui.auto_commit(self.controlArea, self, "auto_apply", "Apply Filter", box=False)

        self.rebuild_topics_ui()

    def clear_all_rules(self):
        for t_name in self.topic_settings:
            self.topic_settings[t_name]["rule"] = "none"
        self.topic_settings = dict(self.topic_settings)
        self.topic_memory = {}
        self.rebuild_topics_ui()
        self.commit.deferred()

    def _forget_topic(self, topic_name):
        if topic_name in self.topic_memory:
            new_memory = dict(self.topic_memory)
            del new_memory[topic_name]
            self.topic_memory = new_memory
        self.rebuild_topics_ui()
        self.commit.deferred()

    def showEvent(self, event):
        super().showEvent(event)
        if self._is_new_topic:
            self.Information.clear()
            self._is_new_topic = False

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        if not self.corpus:
            self.topic_settings = {}
            self.rebuild_topics_ui()
            self._clear_outputs()
            return


        updated_settings, updated_memory, is_changed, has_topics = extract_and_update_settings(
            self.corpus, self.topic_settings, self.topic_memory
        )

        if not has_topics:
            self.Warning.no_topics()
            self._clear_outputs()
            return
        else:
            self.Warning.clear()

        self.topic_settings = updated_settings
        self.topic_memory = updated_memory

        if is_changed:
            self._is_new_topic = True
            self.Information.new_topics()

        self.rebuild_topics_ui()
        self.commit.now()

    def _clear_outputs(self):
        if Corpus:
            self.Outputs.matching_corpus.send(None)
            self.Outputs.opposite_corpus.send(None)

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
        self.commit.deferred()


    def _send_data(self, data_slice, is_filtered=True):
        if not Corpus: return
        try:
            if not data_slice:
                out_corpus = None
            else:
                out_corpus = Corpus.from_table(self.corpus.domain, self.corpus[data_slice])
            
            if is_filtered:
                self.Outputs.matching_corpus.send(out_corpus)
            else:
                self.Outputs.opposite_corpus.send(out_corpus)
        except Exception:
            if is_filtered:
                self.Outputs.matching_corpus.send(None)
            else:
                self.Outputs.opposite_corpus.send(None)

    @gui.deferred
    def commit(self):
        if not self.corpus:
            self._clear_outputs()
            return

        all_vars = self.corpus.domain.variables + self.corpus.domain.metas
        topics_var = next((m for m in all_vars if m.name in ("TOPICS", "topics_json", "topics")), None)

        if not topics_var:
            self._clear_outputs()
            return

        matching_indices = []
        opposite_indices = []
        
        active_rules = {}
        for t, data in self.topic_memory.items():
            if data.get("rule", "none") != "none":
                active_rules[t] = data
        for t, data in self.topic_settings.items():
            if data.get("rule", "none") != "none":
                active_rules[t] = data
            elif t in active_rules:
                del active_rules[t]

        for i, row in enumerate(self.corpus):
            val = row[topics_var]
            is_topicless = False
            parsed_sorted = []
            topic_ratios = {}
            top_topics = []

            if val is None or (isinstance(val, float) and __import__('numpy').isnan(val)):
                is_topicless = True
            else:
                str_val = topics_var.str_val(val)
                if not str_val or str_val.strip() in ["nan", "Unknown"]:
                    is_topicless = True
                else:
                    try:
                        parsed = json.loads(str_val)
                        if not isinstance(parsed, list):
                            is_topicless = True
                        else:
                            valid_items = [
                                item for item in parsed
                                if isinstance(item, dict) and item.get("name") and item.get("value", 0.0) > 0
                            ]
                            if not valid_items:
                                is_topicless = True
                            else:
                                parsed_sorted = sorted(valid_items, key=lambda x: x.get("value", 0.0), reverse=True)
                                topic_ratios = {item.get("name"): item.get("value", 0.0) for item in parsed_sorted}
                                top_topics = [item.get("name") for item in parsed_sorted]
                    except Exception:
                        is_topicless = True

            if is_topicless:
                if self.exclude_topicless:
                    opposite_indices.append(i)
                    continue
                if not active_rules:
                    matching_indices.append(i)
                    continue
                opposite_indices.append(i)
                continue

            matches_any = False
            matches_all = True

            if not active_rules:
                matches_any = True
            else:
                for t_name, settings in active_rules.items():
                    rule = settings["rule"]
                    is_match = False

                    if rule == "top":
                        top_x = settings.get("top_x", 3)
                        is_match = t_name in top_topics[:top_x] and topic_ratios.get(t_name, 0.0) > 0
                    elif rule == "ratio":
                        thresh = settings.get("ratio", 0.50)
                        is_match = topic_ratios.get(t_name, 0.0) >= thresh

                    if is_match:
                        matches_any = True
                    else:
                        matches_all = False

            if (self.filter_mode == 0 and matches_any) or (self.filter_mode == 1 and matches_all):
                matching_indices.append(i)
            else:
                opposite_indices.append(i)

        self._send_data(matching_indices, is_filtered=True)
        self._send_data(opposite_indices, is_filtered=False)

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    ow = OWTopicFilter()
    ow.show()
    sys.exit(app.exec())
