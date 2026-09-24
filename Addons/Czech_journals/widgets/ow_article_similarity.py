import os
import sys
import numpy as np

from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QRadioButton,
    QButtonGroup,
    QSpinBox,
    QDoubleSpinBox
)

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output, OWWidget, Msg
from Orange.widgets.settings import Setting
from Orange.data import StringVariable, ContinuousVariable, DiscreteVariable, Domain, Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.utils.corpus import detect_corpus_attributes
from Addons.Czech_journals.widgets.article_similarity import (
    SIMILARITY_MODELS,
    is_similarity_model_downloaded,
    resolve_content_attribute,
    filter_article_groups,
    SimilarityWorker,
    SimilarityDownloadWorker,
    init_crash_handlers,
    log_trace,
    log_error
)

init_crash_handlers()

class SortableTableWidgetItem(QTableWidgetItem):
    def __lt__(self, other):
        if not isinstance(other, QTableWidgetItem):
            return super().__lt__(other)
        v1 = self.data(Qt.UserRole)
        v2 = other.data(Qt.UserRole)
        if v1 is not None and v2 is not None:
            try:
                return v1 < v2
            except TypeError:
                return str(v1) < str(v2)
        if v1 is not None:
            return True
        if v2 is not None:
            return False
        return super().__lt__(other)

class OWArticleSimilarity(CzechJournalsBaseWidget):
    name = "Article Similarity"
    description = "Calculates article similarity, clusters related news stories, and outputs top groups."
    icon = "icons/article_similarity.svg"
    priority = 45
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True
    width = 1180
    height = 680

    basis_idx = Setting(0, schema_only=True)

    model_idx = Setting(0, schema_only=True)
    text_attr_idx = Setting(0, schema_only=True)
    num_threads = Setting(4, schema_only=True)
    is_multi = Setting(True, schema_only=True)

    topic_attr_idx = Setting(0, schema_only=True)
    topic_metric_idx = Setting(0, schema_only=True)

    ner_include_per = Setting(True, schema_only=True)
    ner_include_org = Setting(True, schema_only=True)
    ner_include_loc = Setting(True, schema_only=True)
    ner_include_misc = Setting(False, schema_only=True)
    ner_metric_idx = Setting(0, schema_only=True)
    ner_min_shared = Setting(1, schema_only=True)

    method_idx = Setting(0, schema_only=True)
    threshold = Setting(92, schema_only=True)

    filter_mode_idx = Setting(1, schema_only=True)
    top_n = Setting(3, schema_only=True)
    exclude_singletons = Setting(True, schema_only=True)
    auto_emit = Setting(True, schema_only=True)

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        similar_corpus = Output("Similar Corpus", Corpus) if Corpus else None
        group_summary = Output("Group Summary", Table)

    class Warning(OWWidget.Warning):
        attr_fallback = Msg("Optimal text attribute was not found; using fallback.")
        no_articles = Msg("Corpus must contain at least 1 article.")
        no_topics = Msg("Corpus lacks detected Topic metadata.")
        no_ner = Msg("Corpus lacks detected NER metadata.")

    def __init__(self):
        super().__init__()
        try:
            self.corpus = None
            self.worker = None
            self.downloader = None
            self.calc_results = None
            self.v_info = {}
            self.available_text_attrs = []
            self.available_topic_attrs = []
            self.selected_group_ids = set()
            self._last_applied_settings = None

            self._setup_middle_panel()
            self._setup_controls_panel()
            self._setup_middle_ui()
            self._check_selected_model_status()
        except Exception as e:
            log_error("OWArticleSimilarity.__init__", e)

    def _setup_middle_panel(self):
        self.middle_panel = QWidget()
        self.middle_layout = QVBoxLayout()
        self.middle_layout.setContentsMargins(4, 0, 4, 0)
        self.middle_panel.setLayout(self.middle_layout)
        self.main_h_layout.insertWidget(1, self.middle_panel, stretch=2)
        self.main_h_layout.setStretch(0, 1)
        self.main_h_layout.setStretch(1, 2)
        self.main_h_layout.setStretch(2, 1)

    def _setup_controls_panel(self):
        box_basis = gui.widgetBox(self.controls_panel, "Similarity Basis")
        self.combo_basis = gui.comboBox(
            box_basis,
            self,
            "basis_idx",
            items=["Text Content (Embeddings)", "Topic Profiles", "Named Entities (NER)"],
            callback=self._on_basis_changed
        )

        self.box_content = gui.widgetBox(self.controls_panel, "Content & Model Settings")
        box_text = gui.widgetBox(self.box_content, "Text Content Source")
        self.combo_text_attr = gui.comboBox(
            box_text,
            self,
            "text_attr_idx",
            items=["Auto (Recommended)"],
            callback=self._on_text_attr_changed
        )

        box_model = gui.widgetBox(self.box_content, "Similarity Model")
        model_names = [m["name"] for m in SIMILARITY_MODELS]
        self.combo_model = gui.comboBox(
            box_model,
            self,
            "model_idx",
            items=model_names,
            callback=self._on_model_changed
        )

        self.lbl_model_status = QLabel("● Checking...")
        self.lbl_model_status.setStyleSheet("font-size: 11px; font-weight: bold; padding: 4px 0;")
        box_model.layout().addWidget(self.lbl_model_status)

        self.btn_download = QPushButton("Download Model")
        self.btn_download.setStyleSheet(
            "QPushButton { background-color: #0284c7; color: white; font-weight: bold; padding: 6px; border-radius: 4px; border: none; }"
            "QPushButton:hover { background-color: #0369a1; }"
        )
        self.btn_download.clicked.connect(self._start_model_download)
        self.btn_download.setVisible(False)
        box_model.layout().addWidget(self.btn_download)

        self.progress_download = QProgressBar()
        self.progress_download.setRange(0, 100)
        self.progress_download.setValue(0)
        self.progress_download.setVisible(False)
        box_model.layout().addWidget(self.progress_download)

        gui.checkBox(self.box_content, self, "is_multi", "Multithreading", callback=self._toggle_threads)
        self.spin_threads = gui.spin(
            self.box_content,
            self,
            "num_threads",
            1,
            16,
            step=1,
            label="Threads:",
            callback=self.on_settings_changed
        )

        self.box_topics = gui.widgetBox(self.controls_panel, "Topic Profile Settings")
        self.combo_topic_attr = gui.comboBox(
            self.box_topics,
            self,
            "topic_attr_idx",
            items=["Auto (TOPICS)"],
            callback=self.on_settings_changed
        )
        self.combo_topic_metric = gui.comboBox(
            self.box_topics,
            self,
            "topic_metric_idx",
            items=["Cosine Similarity", "Bhattacharyya Coefficient"],
            label="Metric:",
            callback=self.on_settings_changed
        )
        self.lbl_topic_info = QLabel("Topic metadata not detected.")
        self.lbl_topic_info.setStyleSheet("font-size: 11px; color: #64748b; padding-top: 4px;")
        self.box_topics.layout().addWidget(self.lbl_topic_info)

        self.box_ner = gui.widgetBox(self.controls_panel, "Named Entity Settings")
        box_cats = gui.widgetBox(self.box_ner, "Categories")
        gui.checkBox(box_cats, self, "ner_include_per", "Persons (PER)", callback=self.on_settings_changed)
        gui.checkBox(box_cats, self, "ner_include_org", "Organizations (ORG)", callback=self.on_settings_changed)
        gui.checkBox(box_cats, self, "ner_include_loc", "Locations (LOC)", callback=self.on_settings_changed)
        gui.checkBox(box_cats, self, "ner_include_misc", "Miscellaneous (MISC)", callback=self.on_settings_changed)

        self.combo_ner_metric = gui.comboBox(
            self.box_ner,
            self,
            "ner_metric_idx",
            items=["Jaccard Overlap Ratio", "Overlap Coefficient", "Entity TF-IDF Cosine"],
            label="Metric:",
            callback=self.on_settings_changed
        )
        self.spin_min_shared = gui.spin(
            self.box_ner,
            self,
            "ner_min_shared",
            1,
            10,
            step=1,
            label="Min Shared Entities:",
            callback=self.on_settings_changed
        )
        self.lbl_ner_info = QLabel("NER metadata not detected.")
        self.lbl_ner_info.setStyleSheet("font-size: 11px; color: #64748b; padding-top: 4px;")
        self.box_ner.layout().addWidget(self.lbl_ner_info)

        box_params = gui.widgetBox(self.controls_panel, "Clustering Parameters")
        methods = [
            "Complete Linkage (Strict Stories)"
        ]
        self.combo_method = gui.comboBox(
            box_params,
            self,
            "method_idx",
            items=methods,
            callback=self._on_method_changed
        )

        gui.widgetLabel(box_params, "Similarity Threshold (%):")
        self.slider_thresh = gui.hSlider(
            box_params,
            self,
            "threshold",
            minValue=10,
            maxValue=99,
            step=1,
            createLabel=False,
            callback=self._on_threshold_changed
        )
        self.lbl_thresh_val = QLabel(f"Threshold: {self.threshold}%")
        self.lbl_thresh_val.setStyleSheet("font-size: 11px; font-weight: bold; color: #1e293b;")
        box_params.layout().addWidget(self.lbl_thresh_val)

        self.controls_layout.addSpacing(10)
        self.btn_calc = self.build_action_button("CALCULATE SIMILARITY", color_hex="#ea580c")
        self.btn_calc.clicked.connect(self._run_calculation)
        self.controls_layout.addWidget(self.btn_calc)
        self.controls_layout.addStretch()

        self._toggle_threads()
        self._update_basis_panels()

    def _setup_middle_ui(self):
        box_filter = gui.widgetBox(self.middle_panel, "Group Selection & Output Mode")
        self.btn_group_mode = QButtonGroup(self)
        mode_layout = QHBoxLayout()

        self.rb_all = QRadioButton("All Groups")
        self.rb_top_size = QRadioButton("Top N by Size")
        self.rb_top_strength = QRadioButton("Top N by Strength")
        self.rb_manual = QRadioButton("Manual Selection")

        self.btn_group_mode.addButton(self.rb_all, 0)
        self.btn_group_mode.addButton(self.rb_top_size, 1)
        self.btn_group_mode.addButton(self.rb_top_strength, 2)
        self.btn_group_mode.addButton(self.rb_manual, 3)

        mode_layout.addWidget(self.rb_all)
        mode_layout.addWidget(self.rb_top_size)
        mode_layout.addWidget(self.rb_top_strength)
        mode_layout.addWidget(self.rb_manual)
        box_filter.layout().addLayout(mode_layout)

        if self.filter_mode_idx == 0:
            self.rb_all.setChecked(True)
        elif self.filter_mode_idx == 1:
            self.rb_top_size.setChecked(True)
        elif self.filter_mode_idx == 2:
            self.rb_top_strength.setChecked(True)
        else:
            self.rb_manual.setChecked(True)

        self.btn_group_mode.idClicked.connect(self._on_filter_mode_changed)

        row_opts = QHBoxLayout()
        lbl_top = QLabel("Top N Groups:")
        row_opts.addWidget(lbl_top)
        self.spin_top_n = QSpinBox()
        self.spin_top_n.setRange(1, 50)
        self.spin_top_n.setValue(self.top_n)
        self.spin_top_n.valueChanged.connect(self._on_top_n_changed)
        row_opts.addWidget(self.spin_top_n)
        row_opts.addSpacing(20)

        self.chk_singletons = gui.checkBox(
            None,
            self,
            "exclude_singletons",
            "Exclude Unclustered (Singletons)",
            callback=self._on_singletons_changed
        )
        row_opts.addWidget(self.chk_singletons)
        row_opts.addStretch()
        box_filter.layout().addLayout(row_opts)

        box_table = gui.widgetBox(self.middle_panel, "Discovered Article Groups")
        self.table_groups = QTableWidget()
        self.table_groups.setColumnCount(5)
        self.table_groups.setHorizontalHeaderLabels(["Select", "Group ID", "Size", "Avg Sim", "Representative Headline"])
        self.table_groups.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table_groups.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table_groups.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table_groups.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table_groups.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table_groups.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_groups.setSortingEnabled(True)
        self.table_groups.horizontalHeader().setSortIndicatorShown(True)
        self.table_groups.horizontalHeader().setSectionsClickable(True)
        self.table_groups.itemChanged.connect(self._on_table_item_changed)
        box_table.layout().addWidget(self.table_groups)

        btn_row = QHBoxLayout()
        self.btn_select_all = QPushButton("Select All")
        self.btn_select_all.clicked.connect(self._select_all_groups)
        btn_row.addWidget(self.btn_select_all)

        self.btn_deselect_all = QPushButton("Deselect All")
        self.btn_deselect_all.clicked.connect(self._deselect_all_groups)
        btn_row.addWidget(self.btn_deselect_all)

        self.lbl_selection_summary = QLabel("No groups computed.")
        self.lbl_selection_summary.setStyleSheet("font-size: 11px; font-weight: bold; color: #334155;")
        btn_row.addSpacing(15)
        btn_row.addWidget(self.lbl_selection_summary)
        btn_row.addStretch()
        box_table.layout().addLayout(btn_row)

        self.middle_layout.addSpacing(6)
        self.btn_emit = self.build_action_button("EMIT SELECTED GROUPS", color_hex="#16a34a")
        self.btn_emit.clicked.connect(self._emit_outputs)
        self.middle_layout.addWidget(self.btn_emit)

    def _compute_corpus_hash(self, corpus):
        if not corpus:
            return None
        import hashlib
        meta_names = [m.name for m in corpus.domain.metas]
        if "url" in meta_names:
            idx = meta_names.index("url")
            try:
                urls = "".join(str(corpus.metas[i, idx]) for i in range(min(50, len(corpus))))
                return hashlib.md5(urls.encode("utf-8")).hexdigest() + "_" + str(len(corpus))
            except Exception:
                pass
        return f"{id(corpus)}_{len(corpus)}"

    def get_current_settings(self):
        return {
            "basis_idx": self.basis_idx,
            "model_idx": self.model_idx,
            "text_attr_idx": self.text_attr_idx,
            "topic_attr_idx": self.topic_attr_idx,
            "topic_metric_idx": self.topic_metric_idx,
            "ner_include_per": self.ner_include_per,
            "ner_include_org": self.ner_include_org,
            "ner_include_loc": self.ner_include_loc,
            "ner_include_misc": self.ner_include_misc,
            "ner_metric_idx": self.ner_metric_idx,
            "ner_min_shared": self.ner_min_shared,
            "method_idx": self.method_idx,
            "threshold": self.threshold,
            "num_threads": self.num_threads if self.is_multi else 1,
            "corpus_hash": self._compute_corpus_hash(self.corpus)
        }

    def on_settings_changed(self):
        if not hasattr(self, "btn_calc"):
            return
        if not self.corpus or len(self.corpus) == 0:
            self.btn_calc.setEnabled(False)
            return
        if self.basis_idx == 0:
            meta = self._get_active_model_meta()
            if not is_similarity_model_downloaded(meta):
                self.btn_calc.setEnabled(False)
                return
        elif self.basis_idx == 1:
            if not getattr(self, "available_topic_attrs", None):
                self.btn_calc.setEnabled(False)
                return
        elif self.basis_idx == 2:
            if not (self.ner_include_per or self.ner_include_org or self.ner_include_loc or self.ner_include_misc):
                self.btn_calc.setEnabled(False)
                return
            has_ner = False
            for k, inc in [("ner_per", self.ner_include_per), ("ner_org", self.ner_include_org), ("ner_loc", self.ner_include_loc), ("ner_misc", self.ner_include_misc)]:
                if inc and self.v_info.get(k):
                    has_ner = True
                    break
            if not has_ner:
                self.btn_calc.setEnabled(False)
                return
        curr = self.get_current_settings()
        if not hasattr(self, "_last_applied_settings") or self._last_applied_settings != curr:
            self.btn_calc.setEnabled(True)
            self.btn_calc.setText("CALCULATE SIMILARITY")
        else:
            self.btn_calc.setEnabled(False)
            self.btn_calc.setText("CALCULATE SIMILARITY")

    def _update_basis_panels(self):
        self.box_content.setVisible(self.basis_idx == 0)
        self.box_topics.setVisible(self.basis_idx == 1)
        self.box_ner.setVisible(self.basis_idx == 2)

    def _on_basis_changed(self):
        self._update_basis_panels()
        if self.basis_idx == 0:
            if self.threshold < 75:
                self.threshold = 92
                self.slider_thresh.setValue(92)
        else:
            if self.threshold > 80:
                self.threshold = 50
                self.slider_thresh.setValue(50)
        self.lbl_thresh_val.setText(f"Threshold: {self.threshold}%")
        self.on_settings_changed()

    def _toggle_threads(self):
        self.spin_threads.setEnabled(self.is_multi)
        self.on_settings_changed()

    def _on_threshold_changed(self):
        self.lbl_thresh_val.setText(f"Threshold: {self.threshold}%")
        if self.calc_results and self.calc_results.get("similarity_matrix") is not None:
            self._recluster_locally()
        else:
            self.on_settings_changed()

    def _on_setting_changed(self):
        self.on_settings_changed()

    def _on_method_changed(self):
        self.on_settings_changed()

    def _on_filter_mode_changed(self, mode_id):
        self.filter_mode_idx = mode_id
        self._apply_group_filtering()

    def _on_top_n_changed(self, val):
        self.top_n = val
        if self.filter_mode_idx in (1, 2):
            self._apply_group_filtering()

    def _on_singletons_changed(self):
        self._populate_group_table()
        self._apply_group_filtering()

    def _on_text_attr_changed(self):
        self._check_text_attribute_fallback()
        self.on_settings_changed()

    def _on_model_changed(self):
        self._check_selected_model_status()
        self._check_text_attribute_fallback()
        self.on_settings_changed()

    def _get_active_model_meta(self):
        idx = max(0, min(self.model_idx, len(SIMILARITY_MODELS) - 1))
        return SIMILARITY_MODELS[idx]

    def _check_selected_model_status(self):
        meta = self._get_active_model_meta()
        downloaded = is_similarity_model_downloaded(meta)
        if downloaded:
            self.lbl_model_status.setText('<span style="color: #16a34a; font-size: 13px;">●</span> Model ready locally')
            self.btn_download.setVisible(False)
            self.on_settings_changed()
        else:
            self.lbl_model_status.setText('<span style="color: #dc2626; font-size: 13px;">●</span> Model not downloaded')
            self.btn_download.setText(f"Download {meta['name']}")
            self.btn_download.setVisible(True)
            if hasattr(self, "btn_calc"):
                self.btn_calc.setEnabled(False)

    def _check_text_attribute_fallback(self):
        if not self.corpus:
            self.Warning.attr_fallback.clear()
            return
        meta = self._get_active_model_meta()
        if self.text_attr_idx == 0:
            resolved, is_optimal, msg = resolve_content_attribute(self.corpus, meta)
            if resolved:
                if is_optimal:
                    self.Warning.attr_fallback.clear()
                else:
                    self.Warning.attr_fallback()
                    if msg:
                        self.log_activity(msg)
            else:
                self.Warning.attr_fallback()
        else:
            idx = self.text_attr_idx - 1
            if idx < len(self.available_text_attrs):
                chosen = self.available_text_attrs[idx]
                optimal_name = meta["preferred_attr"]
                is_opt = chosen.lower() in (optimal_name.lower(), "filtered_content" if optimal_name == "processed_content" else "full_content")
                if is_opt:
                    self.Warning.attr_fallback.clear()
                else:
                    self.Warning.attr_fallback()

    def _start_model_download(self):
        meta = self._get_active_model_meta()
        if not meta.get("hf_repo") or not meta.get("hf_folder"):
            return
        self.btn_download.setEnabled(False)
        self.progress_download.setVisible(True)
        self.progress_download.setValue(0)
        self.lbl_model_status.setText('<span style="color: #2563eb; font-size: 13px;">●</span> Downloading from Hugging Face...')
        self.downloader = SimilarityDownloadWorker(meta["key"], meta["hf_repo"], meta["hf_folder"])
        self.downloader.progress.connect(self.progress_download.setValue)
        self.downloader.log_msg.connect(self.log_activity)
        self.downloader.finished.connect(self._on_download_finished)
        self.downloader.start()

    def _on_download_finished(self, model_key, success):
        self.btn_download.setEnabled(True)
        self.progress_download.setVisible(False)
        if success:
            self.log_activity(f"Model '{model_key}' downloaded successfully.")
            self._check_selected_model_status()
            if self.corpus and len(self.corpus) > 0:
                self._run_calculation()
        else:
            self.log_activity(f"Failed to download model '{model_key}'.")
            self._check_selected_model_status()

    @Inputs.corpus
    def set_corpus(self, corpus):
        try:
            self.corpus = corpus
            self.calc_results = None
            self.selected_group_ids.clear()
            self.Warning.no_articles.clear()
            self.Warning.attr_fallback.clear()
            self.Warning.no_topics.clear()
            self.Warning.no_ner.clear()
            self._clear_table()
            if not self.corpus or len(self.corpus) == 0:
                self.available_text_attrs = []
                self.available_topic_attrs = []
                self.combo_text_attr.clear()
                self.combo_text_attr.addItem("Auto (Recommended)")
                self.combo_topic_attr.clear()
                self.combo_topic_attr.addItem("Auto (TOPICS)")
                self.btn_calc.setEnabled(False)
                self._last_applied_settings = None
                self.log_activity("Corpus disconnected.")
                self.Outputs.similar_corpus.send(None)
                self.Outputs.group_summary.send(None)
                return
            self.log_activity(f"Corpus received: {len(self.corpus)} articles.")
            self.v_info = detect_corpus_attributes(self.corpus)
            all_vars = self.corpus.domain.variables + self.corpus.domain.metas
            self.available_text_attrs = [v.name for v in all_vars if getattr(v, "is_string", False)]
            self.combo_text_attr.clear()
            self.combo_text_attr.addItem("Auto (Recommended)")
            for attr in self.available_text_attrs:
                self.combo_text_attr.addItem(attr)
            self.text_attr_idx = 0

            self.available_topic_attrs = []
            if self.v_info.get("topics"):
                self.available_topic_attrs.append(self.v_info["topics"].name)
            for v in all_vars:
                if getattr(v, "is_string", False) and "topic" in v.name.lower() and v.name not in self.available_topic_attrs:
                    self.available_topic_attrs.append(v.name)

            self.combo_topic_attr.clear()
            if self.v_info.get("topics"):
                self.combo_topic_attr.addItem(f"Auto ({self.v_info['topics'].name})")
                self.lbl_topic_info.setText(f'<span style="color: #16a34a;">●</span> Detected: {self.v_info["topics"].name}')
                self.Warning.no_topics.clear()
            else:
                self.combo_topic_attr.addItem("None detected")
                self.lbl_topic_info.setText('<span style="color: #dc2626;">●</span> Topic metadata not detected.')
                if self.basis_idx == 1:
                    self.Warning.no_topics()

            for attr in self.available_topic_attrs:
                if not (self.v_info.get("topics") and attr == self.v_info["topics"].name):
                    self.combo_topic_attr.addItem(attr)

            found_ner = []
            if self.v_info.get("ner_per"):
                found_ner.append("PER")
            if self.v_info.get("ner_org"):
                found_ner.append("ORG")
            if self.v_info.get("ner_loc"):
                found_ner.append("LOC")
            if self.v_info.get("ner_misc"):
                found_ner.append("MISC")

            if found_ner:
                self.lbl_ner_info.setText(f'<span style="color: #16a34a;">●</span> Detected: {", ".join(found_ner)}')
                self.Warning.no_ner.clear()
            else:
                self.lbl_ner_info.setText('<span style="color: #dc2626;">●</span> NER metadata not detected.')
                if self.basis_idx == 2:
                    self.Warning.no_ner()

            self._check_text_attribute_fallback()
            self._check_selected_model_status()
            self.on_settings_changed()
            if self.basis_idx == 0:
                meta = self._get_active_model_meta()
                if is_similarity_model_downloaded(meta):
                    self._run_calculation()
            elif self.basis_idx == 1:
                if self.available_topic_attrs:
                    self._run_calculation()
            elif self.basis_idx == 2:
                if found_ner:
                    self._run_calculation()
        except Exception as e:
            log_error("OWArticleSimilarity.set_corpus", e)
            self.log_activity(f"Error handling corpus: {e} (saved to playground/similarity_error.log)")

    def _clear_table(self):
        try:
            self.table_groups.blockSignals(True)
            self.table_groups.setSortingEnabled(False)
            self.table_groups.clearContents()
            self.table_groups.setRowCount(0)
            self.table_groups.blockSignals(False)
            self.lbl_selection_summary.setText("No groups computed.")
        except Exception as e:
            log_error("OWArticleSimilarity._clear_table", e)

    def _run_calculation(self):
        try:
            if not self.corpus or len(self.corpus) == 0:
                return
            basis = "content"
            if self.basis_idx == 1:
                basis = "topics"
            elif self.basis_idx == 2:
                basis = "ner"

            thresh_val = float(self.threshold) / 100.0
            n_threads = self.num_threads if self.is_multi else 1

            meta = None
            text_attr = ""
            topic_attr = ""
            topic_metric = "cosine"
            ner_attrs = []
            ner_metric = "jaccard"
            min_shared = 1

            if basis == "content":
                meta = self._get_active_model_meta()
                if not is_similarity_model_downloaded(meta):
                    self.log_activity(f"Cannot run: {meta['name']} is not downloaded.")
                    return
                if self.text_attr_idx == 0:
                    resolved, _, _ = resolve_content_attribute(self.corpus, meta)
                    text_attr = resolved
                else:
                    idx = self.text_attr_idx - 1
                    if idx < len(self.available_text_attrs):
                        text_attr = self.available_text_attrs[idx]
                if not text_attr:
                    self.log_activity("Error: No text attribute selected.")
                    return

            elif basis == "topics":
                if self.topic_attr_idx == 0 and self.v_info.get("topics"):
                    topic_attr = self.v_info["topics"].name
                elif len(self.available_topic_attrs) > 0:
                    idx = max(0, min(self.topic_attr_idx, len(self.available_topic_attrs) - 1))
                    topic_attr = self.available_topic_attrs[idx]
                if not topic_attr:
                    self.log_activity("Error: No topic attribute available.")
                    return
                topic_metric = "cosine" if self.topic_metric_idx == 0 else "bhattacharyya"

            elif basis == "ner":
                if self.ner_include_per and self.v_info.get("ner_per"):
                    ner_attrs.append(self.v_info["ner_per"].name)
                if self.ner_include_org and self.v_info.get("ner_org"):
                    ner_attrs.append(self.v_info["ner_org"].name)
                if self.ner_include_loc and self.v_info.get("ner_loc"):
                    ner_attrs.append(self.v_info["ner_loc"].name)
                if self.ner_include_misc and self.v_info.get("ner_misc"):
                    ner_attrs.append(self.v_info["ner_misc"].name)
                if not ner_attrs:
                    self.log_activity("Error: No NER categories selected or present in corpus.")
                    return
                metric_keys = ["jaccard", "overlap", "tfidf"]
                ner_metric = metric_keys[min(self.ner_metric_idx, len(metric_keys) - 1)]
                min_shared = max(1, int(self.ner_min_shared))

            self.selected_group_ids.clear()
            self._clear_table()
            self.btn_calc.setEnabled(False)
            self.btn_calc.setText("CALCULATING...")
            self.worker = SimilarityWorker(
                corpus=self.corpus,
                basis=basis,
                model_meta=meta,
                text_attr=text_attr,
                topic_attr=topic_attr,
                topic_metric=topic_metric,
                ner_attrs=ner_attrs,
                ner_metric=ner_metric,
                min_shared=min_shared,
                threshold=thresh_val,
                num_threads=n_threads
            )
            self.worker.log_msg.connect(self.log_activity)
            self.worker.finished.connect(self._on_calc_finished)
            self.worker.error.connect(self._on_calc_error)
            self.worker.start()
        except Exception as e:
            log_error("OWArticleSimilarity._run_calculation", e)
            self.btn_calc.setEnabled(True)
            self.btn_calc.setText("CALCULATE SIMILARITY")
            self.log_activity(f"Error starting calculation: {e} (saved to playground/similarity_error.log)")

    def _on_calc_finished(self, results):
        try:
            if not results:
                self.btn_calc.setEnabled(True)
                self.btn_calc.setText("CALCULATE SIMILARITY")
                return
            self._last_applied_settings = self.get_current_settings()
            self.btn_calc.setEnabled(False)
            self.btn_calc.setText("CALCULATE SIMILARITY")
            self.selected_group_ids.clear()
            self._clear_table()
            self.calc_results = results
            self.log_activity("Populating group table...")
            self._populate_group_table()
            self._apply_group_filtering()
        except Exception as e:
            log_error("OWArticleSimilarity._on_calc_finished", e)
            self.btn_calc.setEnabled(True)
            self.btn_calc.setText("CALCULATE SIMILARITY")
            self.log_activity(f"Error completing calculation: {e} (saved to playground/similarity_error.log)")

    def _on_calc_error(self, err_msg):
        try:
            self.btn_calc.setEnabled(True)
            self.btn_calc.setText("CALCULATE SIMILARITY")
            self.log_activity(f"Calculation error: {err_msg} (saved to playground/similarity_error.log)")
        except Exception as e:
            log_error("OWArticleSimilarity._on_calc_error", e)

    def _recluster_locally(self):
        try:
            if not self.calc_results or self.calc_results.get("similarity_matrix") is None:
                return
            from Addons.Czech_journals.widgets.article_similarity.clustering import cluster_articles, compute_group_statistics
            thresh_val = float(self.threshold) / 100.0
            sim_matrix = self.calc_results["similarity_matrix"]
            titles = self.calc_results.get("titles", [])
            new_labels = cluster_articles(sim_matrix, threshold=thresh_val)
            new_stats = compute_group_statistics(new_labels, sim_matrix, titles)
            self.selected_group_ids.clear()
            self._clear_table()
            self.calc_results["labels"] = new_labels
            self.calc_results["group_stats"] = new_stats
            self._populate_group_table()
            self._apply_group_filtering()
            self._last_applied_settings = self.get_current_settings()
            self.btn_calc.setEnabled(False)
        except Exception as e:
            log_error("OWArticleSimilarity._recluster_locally", e)
            self.log_activity(f"Error reclustering: {e} (saved to playground/similarity_error.log)")

    def _populate_group_table(self):
        if not self.calc_results:
            return
        all_stats = self.calc_results.get("group_stats", [])
        if self.exclude_singletons:
            stats = [g for g in all_stats if g["size"] > 1]
        else:
            stats = all_stats
        self.table_groups.blockSignals(True)
        self.table_groups.setSortingEnabled(False)
        self.table_groups.clearContents()
        self.table_groups.setRowCount(0)
        self.table_groups.setRowCount(len(stats))
        for row, g in enumerate(stats):
            gid = g["group_id"]
            is_checked = gid in self.selected_group_ids

            chk_item = SortableTableWidgetItem()
            chk_item.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk_item.setCheckState(Qt.Checked if is_checked else Qt.Unchecked)
            chk_item.setData(Qt.UserRole, 1 if is_checked else 0)
            chk_item.setData(Qt.UserRole + 1, gid)
            self.table_groups.setItem(row, 0, chk_item)

            id_item = SortableTableWidgetItem(f"Group {gid}")
            id_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            id_item.setData(Qt.UserRole, int(gid))
            self.table_groups.setItem(row, 1, id_item)

            size_item = SortableTableWidgetItem(str(g["size"]))
            size_item.setTextAlignment(Qt.AlignCenter)
            size_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            size_item.setData(Qt.UserRole, int(g["size"]))
            self.table_groups.setItem(row, 2, size_item)

            sim_item = SortableTableWidgetItem(f"{g['avg_similarity']:.2f}")
            sim_item.setTextAlignment(Qt.AlignCenter)
            sim_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            sim_item.setData(Qt.UserRole, float(g["avg_similarity"]))
            self.table_groups.setItem(row, 3, sim_item)

            title_item = SortableTableWidgetItem(str(g["medoid_title"]))
            title_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            title_item.setData(Qt.UserRole, str(g["medoid_title"]).lower())
            self.table_groups.setItem(row, 4, title_item)

        self.table_groups.setSortingEnabled(True)
        self.table_groups.blockSignals(False)

    def _apply_group_filtering(self):
        try:
            if not self.calc_results:
                return
            all_stats = self.calc_results.get("group_stats", [])
            mode_keys = ["all", "top_size", "top_strength", "manual"]
            chosen_mode = mode_keys[min(self.filter_mode_idx, len(mode_keys) - 1)]

            if chosen_mode == "manual":
                if self.exclude_singletons:
                    size_map = {g["group_id"]: g["size"] for g in all_stats}
                    self.selected_group_ids = set(gid for gid in self.selected_group_ids if size_map.get(gid, 0) > 1)
                active_ids = self.selected_group_ids
            else:
                filtered = filter_article_groups(
                    all_stats,
                    mode=chosen_mode,
                    top_n=self.top_n,
                    selected_group_ids=None,
                    exclude_singletons=self.exclude_singletons
                )
                active_ids = set(g["group_id"] for g in filtered)
                self.selected_group_ids = set(active_ids)

            self.table_groups.blockSignals(True)
            for row in range(self.table_groups.rowCount()):
                item = self.table_groups.item(row, 0)
                if item:
                    gid = item.data(Qt.UserRole + 1)
                    if gid is not None:
                        is_checked = gid in active_ids
                        item.setCheckState(Qt.Checked if is_checked else Qt.Unchecked)
                        item.setData(Qt.UserRole, 1 if is_checked else 0)
            self.table_groups.blockSignals(False)

            visible_stats = [g for g in all_stats if g["size"] > 1] if self.exclude_singletons else all_stats
            total_visible = len(visible_stats)
            selected_count = len(self.selected_group_ids)
            total_selected_articles = sum(g["size"] for g in all_stats if g["group_id"] in self.selected_group_ids)
            if self.exclude_singletons:
                singletons_count = len(all_stats) - total_visible
                self.lbl_selection_summary.setText(
                    f"Clusters: {total_visible} ({singletons_count} singletons omitted) | Selected: {selected_count} groups ({total_selected_articles} articles)"
                )
            else:
                self.lbl_selection_summary.setText(
                    f"Total Groups: {total_visible} | Selected: {selected_count} groups ({total_selected_articles} articles)"
                )
            if self.auto_emit:
                self._emit_outputs()
        except Exception as e:
            log_error("OWArticleSimilarity._apply_group_filtering", e)
            self.log_activity(f"Error in filtering: {e} (saved to playground/similarity_error.log)")

    def _on_table_item_changed(self, item):
        try:
            if item.column() != 0 or not self.calc_results:
                return
            gid = item.data(Qt.UserRole + 1)
            if gid is None:
                return
            all_stats = self.calc_results.get("group_stats", [])
            if item.checkState() == Qt.Checked:
                self.selected_group_ids.add(gid)
                item.setData(Qt.UserRole, 1)
            else:
                self.selected_group_ids.discard(gid)
                item.setData(Qt.UserRole, 0)
            if self.filter_mode_idx != 3:
                self.filter_mode_idx = 3
                self.rb_manual.setChecked(True)
            visible_stats = [g for g in all_stats if g["size"] > 1] if self.exclude_singletons else all_stats
            total_visible = len(visible_stats)
            selected_count = len(self.selected_group_ids)
            total_selected_articles = sum(g["size"] for g in all_stats if g["group_id"] in self.selected_group_ids)
            if self.exclude_singletons:
                singletons_count = len(all_stats) - total_visible
                self.lbl_selection_summary.setText(
                    f"Clusters: {total_visible} ({singletons_count} singletons omitted) | Selected: {selected_count} groups ({total_selected_articles} articles)"
                )
            else:
                self.lbl_selection_summary.setText(
                    f"Total Groups: {total_visible} | Selected: {selected_count} groups ({total_selected_articles} articles)"
                )
            if self.auto_emit:
                self._emit_outputs()
        except Exception as e:
            log_error("OWArticleSimilarity._on_table_item_changed", e)

    def _select_all_groups(self):
        try:
            if not self.calc_results:
                return
            all_stats = self.calc_results.get("group_stats", [])
            if self.exclude_singletons:
                stats = [g for g in all_stats if g["size"] > 1]
            else:
                stats = all_stats
            self.selected_group_ids = set(g["group_id"] for g in stats)
            self.filter_mode_idx = 3
            self.rb_manual.setChecked(True)
            self._apply_group_filtering()
        except Exception as e:
            log_error("OWArticleSimilarity._select_all_groups", e)

    def _deselect_all_groups(self):
        try:
            if not self.calc_results:
                return
            self.selected_group_ids.clear()
            self.filter_mode_idx = 3
            self.rb_manual.setChecked(True)
            self._apply_group_filtering()
        except Exception as e:
            log_error("OWArticleSimilarity._deselect_all_groups", e)

    def _emit_outputs(self):
        try:
            if not self.corpus or not self.calc_results:
                self.Outputs.similar_corpus.send(None)
                self.Outputs.group_summary.send(None)
                return
            all_stats = self.calc_results.get("group_stats", [])
            labels = self.calc_results.get("labels", [])
            sim_matrix = self.calc_results.get("similarity_matrix")
            active_stats = [g for g in all_stats if g["group_id"] in self.selected_group_ids]
            if not active_stats:
                self.Outputs.similar_corpus.send(None)
                self.Outputs.group_summary.send(None)
                self.log_activity("No groups selected; emitted empty outputs.")
                return

            selected_indices = []
            for g in active_stats:
                selected_indices.extend(g["member_indices"])
            selected_indices = sorted(list(set(selected_indices)))

            group_map = {g["group_id"]: g for g in active_stats}
            sub_corpus = self.corpus[selected_indices]

            var_group = StringVariable("Group_ID")
            var_sim = ContinuousVariable("Group_Avg_Sim")
            var_medoid = DiscreteVariable("Is_Medoid", values=["No", "Yes"])

            new_metas_vars = list(sub_corpus.domain.metas)
            for v in [var_group, var_sim, var_medoid]:
                if v not in new_metas_vars:
                    new_metas_vars.append(v)

            new_domain = Domain(sub_corpus.domain.attributes, sub_corpus.domain.class_vars, tuple(new_metas_vars))
            out_metas = np.zeros((len(sub_corpus), len(new_domain.metas)), dtype=object)

            for col_idx, orig_var in enumerate(sub_corpus.domain.metas):
                if orig_var in new_domain.metas:
                    target_col = new_domain.metas.index(orig_var)
                    out_metas[:, target_col] = sub_corpus.metas[:, col_idx]

            idx_grp = new_domain.metas.index(var_group)
            idx_sim = new_domain.metas.index(var_sim)
            idx_med = new_domain.metas.index(var_medoid)

            for local_row, global_idx in enumerate(selected_indices):
                gid = int(labels[global_idx])
                ginfo = group_map.get(gid)
                if ginfo:
                    out_metas[local_row, idx_grp] = f"Group {gid}"
                    out_metas[local_row, idx_sim] = float(ginfo["avg_similarity"])
                    is_med = "Yes" if global_idx == ginfo["medoid_idx"] else "No"
                    out_metas[local_row, idx_med] = is_med

            result_table = Table.from_numpy(
                new_domain,
                sub_corpus.X,
                sub_corpus.Y,
                out_metas,
                sub_corpus.W
            )
            if Corpus:
                try:
                    out_corpus = Corpus.from_table(new_domain, result_table)
                    if hasattr(sub_corpus, "tokens"):
                        out_corpus.tokens = sub_corpus.tokens
                except Exception:
                    out_corpus = result_table
            else:
                out_corpus = result_table

            t_gid = StringVariable("Group_ID")
            t_size = ContinuousVariable("Size")
            t_sim = ContinuousVariable("Avg_Similarity")
            t_medoid = StringVariable("Representative_Headline")

            summary_domain = Domain([t_size, t_sim], metas=[t_gid, t_medoid])
            n_groups = len(active_stats)
            summary_X = np.zeros((n_groups, 2), dtype=float)
            summary_M = np.zeros((n_groups, 2), dtype=object)

            for row, g in enumerate(active_stats):
                summary_X[row, 0] = float(g["size"])
                summary_X[row, 1] = float(g["avg_similarity"])
                summary_M[row, 0] = f"Group {g['group_id']}"
                summary_M[row, 1] = str(g["medoid_title"])

            summary_table = Table.from_numpy(summary_domain, summary_X, metas=summary_M)

            self.Outputs.similar_corpus.send(out_corpus)
            self.Outputs.group_summary.send(summary_table)
            self.log_activity(f"Emitted {len(out_corpus)} articles across {len(active_stats)} groups.")
        except Exception as e:
            log_error("OWArticleSimilarity._emit_outputs", e)
            self.log_activity(f"Error emitting outputs: {e} (saved to playground/similarity_error.log)")
