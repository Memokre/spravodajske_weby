import random
import numpy as np
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget,
    QListWidgetItem, QLabel, QSizePolicy, QScrollArea, QRadioButton,
    QComboBox, QSpinBox
)
from AnyQt.QtCore import Qt, QTimer
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.widgets.settings import Setting
from Orange.data import Table, Domain, ContinuousVariable, StringVariable

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    from Orange.data import Table as Corpus

from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved

from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer
from .universal_distribution_diagram.distribution_diagram import UniversalDistributionDiagram
from .universal_distribution_diagram.ui_builder import build_distribution_ui
from .universal_distribution_diagram.data_adapter import (
    detect_corpus_variables,
    get_available_targets,
    get_inst_val,
    extract_topics,
    extract_polarity,
    extract_emotion,
    extract_ner
)
from .universal_distribution_diagram.workers import DistributionComputeWorker

class VisContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 30, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'drawer') and self.drawer.isVisible():
            w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
            self.drawer.setGeometry(self.width() - w, 0, w, self.height())
            self.drawer.raise_()

class OWUniversalDistributionDiagram(OWWidget):
    name = "Universal Distribution Diagram"
    help = "widgets/universal_distribution_diagram"
    description = "Visualizes topic, sentiment, emotion, and entity distributions as a stylish stacked bar."
    icon = "icons/distribution_diagram.svg"
    priority = 70
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    view_mode = Setting("CORPUS", schema_only=True)
    target_type = Setting("TOPICS", schema_only=True)
    sentiment_submode = Setting("PROBABILITIES", schema_only=True)
    ner_submode = Setting("CATEGORIES", schema_only=True)
    ner_top_n = Setting(10, schema_only=True)
    ner_filter = Setting("ALL", schema_only=True)
    selected_by_target = Setting({}, schema_only=True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None
        table = Input("Table", Table)

    class Outputs:
        selected_corpus = Output("Selected Corpus", Corpus, default=True) if Corpus else None
        distribution_table = Output("Distribution Table", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self._corpus_input = None
        self._table_input = None
        self._last_input_kind = None
        self.v_info = {}
        self.available_targets = []
        self._last_segments = []
        self._last_heading = ""
        self._active_selection = []

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(250)
        self._debounce_timer.timeout.connect(self.render_visualization)
        self.worker = None

        self.resize(1150, 620)
        build_distribution_ui(self, VisContainer)
        self.diagram.selectionChanged.connect(self._on_selection_changed)
        self.update_subcontrols_visibility()

    def _stop_workers(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait()
            self.worker = None

    def onDeleteWidget(self):
        self._stop_workers()
        super().onDeleteWidget()

    @Inputs.data
    def set_data(self, data):
        self._corpus_input = data
        if data is not None:
            self._last_input_kind = "corpus"
        elif self._table_input is not None:
            self._last_input_kind = "table"
        self._apply_active_input()

    @Inputs.table
    def set_table(self, table):
        self._table_input = table
        if table is not None:
            self._last_input_kind = "table"
        elif self._corpus_input is not None:
            self._last_input_kind = "corpus"
        self._apply_active_input()

    def _apply_active_input(self):
        if self._last_input_kind == "table" and self._table_input is not None:
            active = self._table_input
        elif self._last_input_kind == "corpus" and self._corpus_input is not None:
            active = self._corpus_input
        elif self._table_input is not None:
            active = self._table_input
        else:
            active = self._corpus_input

        self.corpus = active
        self.article_list.clear()
        self.drawer.hide()
        self.v_info = detect_corpus_variables(self.corpus)
        self.available_targets = get_available_targets(self.v_info, self.corpus)

        self.combo_target.blockSignals(True)
        self.combo_target.clear()
        selected_idx = 0
        for i, (key, label) in enumerate(self.available_targets):
            self.combo_target.addItem(label, key)
            if key == self.target_type:
                selected_idx = i
        if self.available_targets:
            self.combo_target.setCurrentIndex(selected_idx)
            self.target_type = self.available_targets[selected_idx][0]
        self.combo_target.blockSignals(False)

        if not self.corpus or len(self.corpus) == 0:
            self._last_segments = []
            self._active_selection = []
            self.scroll_area.hide()
            self.lbl_empty.setText("Connect a Corpus to visualize distributions.")
            self.lbl_empty.show()
            self.update_subcontrols_visibility()
            self._clear_outputs()
            return

        if not self.available_targets:
            self._last_segments = []
            self._active_selection = []
            self.scroll_area.hide()
            self.lbl_empty.setText("No supported distribution features found in Corpus (Topics, Sentiment, or NER).")
            self.lbl_empty.show()
            self.update_subcontrols_visibility()
            self._clear_outputs()
            return

        var_title = self.v_info.get("title")
        for i in range(len(self.corpus)):
            inst = self.corpus[i]
            val = get_inst_val(inst, var_title)
            title = str(val) if val else f"Article {i+1}"
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, i)
            self.article_list.addItem(item)

        self.update_subcontrols_visibility()

        if self.view_mode == "CORPUS":
            self.render_visualization()
        else:
            self.select_random()

    def update_subcontrols_visibility(self):
        is_sentiment = self.target_type in ("POLARITY", "EMOTION")
        is_ner = self.target_type == "NER"
        is_corpus = self.view_mode == "CORPUS"

        self.box_sentiment_opts.setVisible(is_sentiment and is_corpus)
        self.box_ner_opts.setVisible(is_ner)
        self.ner_extra_widget.setVisible(self.ner_submode == "TOP_ENTITIES")

    def on_mode_changed(self):
        self.view_mode = "CORPUS" if self.radio_corpus.isChecked() else "ARTICLE"
        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.article_list.setEnabled(self.view_mode == "ARTICLE")
        self.update_subcontrols_visibility()
        if self.view_mode == "CORPUS":
            self.drawer.hide()
            self.render_visualization()
        else:
            if self.article_list.currentRow() >= 0:
                self.on_article_selected(self.article_list.currentRow())
            else:
                self.select_random()

    def on_target_changed(self, idx):
        if idx < 0:
            return
        self.target_type = self.combo_target.currentData()
        self.update_subcontrols_visibility()
        self.render_visualization()

    def on_sentiment_submode_changed(self):
        self.sentiment_submode = "PROBABILITIES" if self.radio_sent_prob.isChecked() else "DOMINANT"
        self._debounce_timer.start()

    def on_ner_submode_changed(self):
        self.ner_submode = "CATEGORIES" if self.radio_ner_cats.isChecked() else "TOP_ENTITIES"
        self.update_subcontrols_visibility()
        self._debounce_timer.start()

    def on_ner_params_changed(self):
        self.ner_top_n = self.spin_top_n.value()
        self.ner_filter = self.combo_ner_filter.currentData()
        self._debounce_timer.start()

    def select_random(self):
        if self.article_list.count() > 0:
            idx = random.randint(0, self.article_list.count() - 1)
            self.article_list.setCurrentRow(idx)

    def on_article_selected(self, row):
        if not self.corpus or row < 0 or self.view_mode == "CORPUS":
            return
        item = self.article_list.item(row)
        corpus_idx = item.data(Qt.UserRole)
        inst = self.corpus[corpus_idx]
        title = item.text()

        self.drawer.render_from_corpus(
            inst,
            self.v_info.get("title"),
            self.v_info.get("source"),
            self.v_info.get("author"),
            self.v_info.get("date"),
            self.v_info.get("body"),
            title
        )
        self.drawer.show()
        self.drawer.update_geometry()
        self.render_visualization(inst, title)

    def render_visualization(self, inst=None, title=None):
        if not self.corpus or len(self.corpus) == 0:
            self.scroll_area.hide()
            self.lbl_empty.setText("No data available.")
            self.lbl_empty.show()
            return

        if not self.available_targets:
            self.scroll_area.hide()
            self.lbl_empty.setText("No supported distribution features found.")
            self.lbl_empty.show()
            return

        if self.view_mode == "ARTICLE" and inst is None:
            cur_row = self.article_list.currentRow()
            if cur_row >= 0:
                item = self.article_list.item(cur_row)
                corpus_idx = item.data(Qt.UserRole)
                inst = self.corpus[corpus_idx]
                title = item.text()
            else:
                self.scroll_area.hide()
                self.lbl_empty.setText("No article selected.")
                self.lbl_empty.show()
                return

        self._stop_workers()
        self.worker = DistributionComputeWorker(
            self.corpus,
            self.v_info,
            self.target_type,
            self.view_mode,
            self.sentiment_submode,
            self.ner_submode,
            self.ner_top_n,
            self.ner_filter,
            inst,
            title
        )
        self.worker.finished.connect(self._on_distribution_computed)
        self.worker.start()

    def _clear_outputs(self):
        if Corpus and self.Outputs.selected_corpus:
            self.Outputs.selected_corpus.send(None)
        self.Outputs.distribution_table.send(None)

    def _on_selection_changed(self, names):
        self._active_selection = list(names)
        updated = dict(self.selected_by_target or {})
        updated[self.target_type] = list(names)
        self.selected_by_target = updated
        mark_workflow_unsaved(self)
        self._emit_outputs(self._active_selection)

    def _emit_outputs(self, selected_names):
        segments = self._last_segments or []
        if not segments:
            self._clear_outputs()
            return

        sel_set = set(selected_names or [])

        data_rows = []
        meta_rows = []
        for seg in segments:
            name = str(seg.get("name", ""))
            share = round(float(seg.get("value", 0.0)) * 100.0, 2)
            cnt = float(seg.get("count", 0) or 0)
            is_sel = "Yes" if name in sel_set else "No"
            data_rows.append([share, cnt])
            meta_rows.append([name, is_sel])

        domain = Domain(
            attributes=[ContinuousVariable("Share (%)"), ContinuousVariable("Count")],
            metas=[StringVariable("Category"), StringVariable("Selected")],
        )
        dist_table = Table.from_numpy(
            domain,
            np.array(data_rows, dtype=float),
            metas=np.array(meta_rows, dtype=object),
        )
        self.Outputs.distribution_table.send(dist_table)

        if not Corpus or not self.Outputs.selected_corpus:
            return
        if not self.corpus or not sel_set:
            self.Outputs.selected_corpus.send(None)
            return

        if self.view_mode == "ARTICLE":
            item = self.article_list.currentItem()
            if item is not None:
                corpus_idx = item.data(Qt.UserRole)
                if corpus_idx is not None and 0 <= corpus_idx < len(self.corpus):
                    self.Outputs.selected_corpus.send(self.corpus[[corpus_idx]])
                    return
            self.Outputs.selected_corpus.send(None)
            return

        selected_indices = set()
        for seg in segments:
            if seg.get("name") in sel_set:
                for idx in seg.get("article_indices", []):
                    if 0 <= idx < len(self.corpus):
                        selected_indices.add(idx)

        if selected_indices:
            self.Outputs.selected_corpus.send(self.corpus[sorted(selected_indices)])
        else:
            self.Outputs.selected_corpus.send(None)

    def _on_distribution_computed(self, segments, heading):
        self._last_segments = segments or []
        self._last_heading = heading or ""
        if not segments:
            self._active_selection = []
            self.scroll_area.hide()
            self.lbl_empty.setText("No distribution data available for current selection.")
            self.lbl_empty.show()
            self._clear_outputs()
            return

        present_names = {seg.get("name") for seg in segments}
        saved_for_target = (self.selected_by_target or {}).get(self.target_type, [])
        active_sel = [n for n in saved_for_target if n in present_names]
        self._active_selection = active_sel

        self.lbl_empty.hide()
        self.diagram.set_data(heading, segments, selected_names=active_sel)
        self.scroll_area.show()
        self._emit_outputs(active_sel)

    def send_report(self):
        self.report_items("Settings", [
            ("View Mode", self.view_mode),
            ("Target", self.target_type),
            ("Articles", len(self.corpus) if self.corpus else 0),
        ])
        segments = getattr(self, "_last_segments", None)
        if not segments:
            return
        rows_html = []
        for seg in segments[:30]:
            name = seg.get("name", "")
            val = seg.get("value", 0.0)
            cnt = seg.get("count", "")
            rows_html.append(f"<tr><td>{name}</td><td>{val:.4f}</td><td>{cnt}</td></tr>")
        heading = getattr(self, "_last_heading", "Distribution")
        table_html = (
            f"<h4>{heading}</h4>"
            "<table><thead><tr><th>Category</th><th>Value</th><th>Count</th></tr></thead>"
            f"<tbody>{''.join(rows_html)}</tbody></table>"
        )
        self.report_raw(table_html)
