import os
import hashlib

from AnyQt.QtWidgets import QPushButton, QProgressBar, QComboBox

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.widgets.core_ui import CzechJournalsTwoColumnWidget
from Addons.Czech_journals.utils.signals import Corpus, TopicModelConfig
from Addons.Czech_journals.utils.corpus import detect_corpus_attributes
from Addons.Czech_journals.widgets.topic_map_labeler.worker import LabelerWorker, TopicModelDownloadWorker
from Addons.Czech_journals.widgets.topic_map_labeler.topic_mapper import build_topic_labels_table
from Addons.Czech_journals.utils.models import (
    find_topic_model_file,
    get_topic_maps_dir,
    discover_topic_models,
    is_bert_topic_model,
    is_model_downloaded
)
from Addons.Czech_journals.widgets.common.download_worker import update_download_progress
from Addons.Czech_journals.widgets.common.style import P, style_combo, style_button_info, make_dot_icon

WIDGETS_DIR = os.path.dirname(__file__)
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..'))
DATA_MAPS_DIR = get_topic_maps_dir()



MODEL_TYPES = ("Statistical", "Vector", "Transformer")
MODEL_ORDER = {
    "lda": 0,
    "ctm": 1,
    "pam": 2,
    "word2vec": 0,
    "glove": 1,
}


def _classify_model_type(model_name):
    low = (model_name or "").lower()
    if any(k in low for k in ("lda", "ctm", "pam")):
        return "Statistical"
    if any(k in low for k in ("word2vec", "glove", "fasttext")):
        return "Vector"
    return "Transformer"


class OWTopicMapLabeler(CzechJournalsTwoColumnWidget):
    name = "Topic Map Labeler"
    help = "widgets/topic_map_labeler"
    description = "Assigns topic labels and exact probability distributions to articles using trained topic models."
    icon = "icons/topic_map_labeler.svg"
    priority = 30
    category = "Czech Journals"

    resizing_enabled = True
    width = 960
    height = 580

    model_idx = Setting(0, schema_only=True)
    model_key = Setting("", schema_only=True)
    model_type = Setting("", schema_only=True)
    threshold = Setting(15, schema_only=True)
    include_sidetopics = Setting(True, schema_only=True)
    is_multi = Setting(True, schema_only=True)
    num_threads = Setting(4, schema_only=True)

    topic_map_mode = Setting(0, schema_only=True)
    use_topic_map = Setting(True, schema_only=True)
    ignore_noise = Setting(True, schema_only=True)

    class Warning(CzechJournalsTwoColumnWidget.Warning):
        no_text = Msg("Input lacks a recognized text column (e.g. 'full_content', 'filtered_content', 'body').")
        raw_text_warning = Msg("Corpus is not cleaned ('filtered_content' missing). Connect Corpus Cleaner for better topic quality.")

    corpus_requirements = {"text": "required", "cleaned": "recommended", "text_state": "cleaned"}

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True) if Corpus else None
        topic_labels_data = Output("Topic Labels Data", Table)
        model_config = Output("Model Config", TopicModelConfig, auto_summary=False)

    def __init__(self):
        super().__init__()
        self.resize(self.width, self.height)
        self.corpus = None
        self.worker = None
        self.downloader = None
        self.cached_corpus_id = None
        self.cached_model_name = None
        self.cached_raw_results = None

        self.discovered_models = discover_topic_models()
        self.available_models = [m["model_name"] if isinstance(m, dict) else m for m in self.discovered_models] if self.discovered_models else ["LDA", "CTM", "PAM", "Word2Vec", "GloVe"]
        if self.model_key and self.model_key in self.available_models:
            self.model_idx = self.available_models.index(self.model_key)
        else:
            if self.available_models and not (0 <= self.model_idx < len(self.available_models)):
                self.Warning.no_text("Saved topic model index was out of range; reset to default.")
                self.model_idx = 0
            if self.available_models:
                self.model_key = self.available_models[self.model_idx]

        _, model_layout = self.add_sidebar_card("Topic Model")

        self.combo_model_type = QComboBox()
        self.combo_model_type.addItems([
            t for t in MODEL_TYPES
            if any(_classify_model_type(m) == t for m in self.available_models)
        ] or list(MODEL_TYPES))
        style_combo(self.combo_model_type)
        current_type = _classify_model_type(self.model_key) if self.model_key else (self.model_type or "Statistical")
        idx_type = self.combo_model_type.findText(current_type)
        self.combo_model_type.setCurrentIndex(idx_type if idx_type >= 0 else 0)
        self.model_type = self.combo_model_type.currentText()
        self.combo_model_type.currentTextChanged.connect(self.on_model_type_changed)
        model_layout.addWidget(self.combo_model_type)

        self.combo_model = QComboBox()
        style_combo(self.combo_model)
        self.combo_model.currentIndexChanged.connect(self.on_model_changed)
        model_layout.addWidget(self.combo_model)
        self._populate_model_combo(preferred_key=self.model_key)

        self.download_btn = QPushButton("Download Model")
        self.download_btn.setFixedHeight(30)
        style_button_info(self.download_btn, font_size=12)
        self.download_btn.clicked.connect(self.start_model_download)
        self.download_btn.setVisible(False)
        model_layout.addWidget(self.download_btn)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setVisible(False)
        model_layout.addWidget(self.download_progress)

        _, settings_layout = self.add_sidebar_card("Mapping & Performance")
        self.spin_threshold = gui.spin(
            None, self, "threshold", 1, 100, step=1,
            label="Confidence Threshold (%):", callback=self.on_setting_changed
        )
        settings_layout.addWidget(self.spin_threshold)

        self.chk_use_topic_map = gui.checkBox(
            None, self, "use_topic_map", "Use annotated topic maps",
            callback=self._on_use_topic_map_changed
        )
        settings_layout.addWidget(self.chk_use_topic_map)

        self.combo_topic_level = gui.comboBox(
            None, self, "topic_map_mode", items=["SPECIFIC", "GENERAL"],
            label="Topic Granularity:", callback=self.on_setting_changed
        )
        style_combo(self.combo_topic_level)
        settings_layout.addWidget(self.combo_topic_level)

        settings_layout.addWidget(gui.checkBox(
            None, self, "include_sidetopics", "Include secondary topics",
            callback=self.on_setting_changed
        ))
        self.chk_ignore_noise = gui.checkBox(
            None, self, "ignore_noise", "Ignore 'Datový šum' mapping",
            callback=self.on_setting_changed
        )
        settings_layout.addWidget(self.chk_ignore_noise)
        self.combo_topic_level.setEnabled(bool(self.use_topic_map))
        self.chk_ignore_noise.setEnabled(bool(self.use_topic_map))
        settings_layout.addWidget(gui.checkBox(
            None, self, "is_multi", "MULTITHREAD",
            callback=self.toggle_multithread
        ))
        self.spin_threads = gui.spin(
            None, self, "num_threads", 1, 16, step=1,
            label="THREADS:"
        )
        self.spin_threads.setEnabled(self.is_multi)
        settings_layout.addWidget(self.spin_threads)

        self.controls_layout.addStretch(1)

        self.apply_btn = self.build_action_button("APPLY MODEL")
        self.apply_btn.clicked.connect(self.commit)
        self.set_sidebar_action_button(self.apply_btn)

        self.preview_panel = self.add_preview_tab("Outputs Preview")
        self.ensure_log_tab()

        self.update_model_status_ui()
        self.log_activity("Component initialized. Ready for data.")

    def toggle_multithread(self):
        if hasattr(self, "spin_threads"):
            self.spin_threads.setEnabled(self.is_multi)

    def get_selected_model_name(self):
        if self.available_models and 0 <= self.model_idx < len(self.available_models):
            return self.available_models[self.model_idx]
        if self.available_models:
            self.model_idx = 0
            return self.available_models[0]
        return None

    def get_selected_model_meta(self):
        if self.discovered_models and 0 <= self.model_idx < len(self.discovered_models):
            return self.discovered_models[self.model_idx]
        if self.discovered_models:
            self.model_idx = 0
            return self.discovered_models[0]
        return None

    def _populate_model_combo(self, preferred_key=""):
        selected_type = self.combo_model_type.currentText()
        filtered = [m for m in self.available_models if _classify_model_type(m) == selected_type]
        filtered.sort(key=lambda m: (MODEL_ORDER.get(m.lower(), 99), m.lower()))
        self.combo_model.blockSignals(True)
        self.combo_model.clear()
        for m_name in filtered:
            self.combo_model.addItem(m_name.replace("_", " "), m_name)
        idx = self.combo_model.findData(preferred_key) if preferred_key else -1
        self.combo_model.setCurrentIndex(idx if idx >= 0 else (0 if filtered else -1))
        self.combo_model.blockSignals(False)

        chosen = self.combo_model.currentData()
        if chosen and chosen in self.available_models:
            self.model_key = chosen
            self.model_idx = self.available_models.index(chosen)

    def on_model_type_changed(self, type_name):
        self.model_type = type_name
        self._populate_model_combo(preferred_key=self.model_key)
        self.on_model_changed()

    def update_model_status_ui(self):
        for idx in range(self.combo_model.count()):
            m_name = self.combo_model.itemData(idx)
            ready = is_model_downloaded(m_name)
            self.combo_model.setItemIcon(idx, make_dot_icon(P.EMERALD_500 if ready else P.ACCENT))

        selected_name = self.get_selected_model_name()
        if not selected_name:
            self.download_btn.setVisible(False)
            return

        downloaded = is_model_downloaded(selected_name)
        if downloaded:
            self.combo_model.setToolTip("Model ready locally")
            self.download_btn.setVisible(False)
            self.apply_btn.setEnabled(True)
        else:
            self.combo_model.setToolTip("Model not downloaded")
            self.download_btn.setText(f"Download {selected_name}")
            self.download_btn.setVisible(True)
            self.apply_btn.setEnabled(False)

    def _get_corpus_requirements(self):
        selected_name = self.get_selected_model_name() or ""
        model_file = find_topic_model_file(selected_name) if selected_name else ""
        if is_bert_topic_model(selected_name, model_file):
            return {"text": "required", "text_state": "raw"}
        return self.corpus_requirements

    def on_model_changed(self, *_args):
        chosen = self.combo_model.currentData()
        if chosen and chosen in self.available_models:
            self.model_key = chosen
            self.model_idx = self.available_models.index(chosen)
            self.model_type = _classify_model_type(chosen)
        self.update_model_status_ui()
        self.on_setting_changed()
        if self.corpus is not None:
            self.validate_corpus(requirements=self._get_corpus_requirements(), clear_on_error=False)

    def start_model_download(self):
        meta = self.get_selected_model_meta()
        if not meta:
            return
        model_name = meta["model_name"]
        hf_repo = meta["hf_repo"]
        hf_folder = meta["hf_folder"]

        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)

        self.downloader = TopicModelDownloadWorker(model_name, hf_repo, hf_folder)
        self.downloader.progress.connect(
            lambda v, bar=self.download_progress: update_download_progress(bar, v)
        )
        self.downloader.log_msg.connect(self.log_activity)
        self.downloader.finished.connect(self.on_download_finished)
        self.downloader.start()

    def on_download_finished(self, model_name, success):
        self.download_btn.setEnabled(True)
        self.download_progress.setVisible(False)
        if success:
            self.log_activity(f"Download of {model_name} finished successfully!")
            self.discovered_models = discover_topic_models()
            self.update_model_status_ui()
            if self.corpus:
                self.commit()
        else:
            self.log_activity(f"Download of {model_name} failed.")
            self.update_model_status_ui()

    def _compute_corpus_hash(self, data):
        if not data: return None
        meta_names = [m.name for m in data.domain.metas]
        if "url" in meta_names:
            idx = meta_names.index("url")
            try:
                urls = "".join(str(data.metas[i, idx]) for i in range(len(data)))
                return hashlib.md5(urls.encode('utf-8')).hexdigest() + "_" + str(len(data))
            except:
                pass
        return id(data)

    @Inputs.data
    def set_data(self, data):
        new_hash = self._compute_corpus_hash(data)
        if getattr(self, "cached_corpus_id", None) != new_hash:
            self.cached_corpus_id = new_hash
            self.cached_raw_results = None

        self.corpus = data
        self.Warning.no_text.clear()
        self.Warning.raw_text_warning.clear()
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()
        if not self.validate_corpus(requirements=self._get_corpus_requirements()):
            return
        self.log_activity(f"Received {len(self.corpus)} articles.")
        self.commit()

    def _on_use_topic_map_changed(self):
        enabled = bool(self.use_topic_map)
        if hasattr(self, "combo_topic_level"):
            self.combo_topic_level.setEnabled(enabled)
        if hasattr(self, "chk_ignore_noise"):
            self.chk_ignore_noise.setEnabled(enabled)
        self.on_setting_changed()

    def on_setting_changed(self):
        if self.corpus:
            self._set_apply_pending()

    def commit(self):
        if not self.validate_corpus(requirements=self._get_corpus_requirements()):
            return
        selected_model = self.get_selected_model_name()
        if not selected_model:
            self._clear_outputs()
            self.Error.missing_upstream("No topic model selected.")
            self.log_activity("[C-14] ERROR: No model selected.")
            return

        if not is_model_downloaded(selected_model):
            self._clear_outputs()
            self.Error.missing_upstream(f"Topic model '{selected_model}' is not downloaded. Click Download Model first.")
            self.log_activity(f"[C-14] Cannot run inference: {selected_model} is not downloaded locally.")
            return

        model_file = find_topic_model_file(selected_model)
        if not model_file:
            self.Outputs.model_config.send(None)
            self.Outputs.corpus.send(None)
            self.Outputs.topic_labels_data.send(None)
            self.log_activity(f"ERROR: Model file not found for {selected_model}.")
            return

        map_file = ""
        if self.use_topic_map:
            if selected_model == "PAM" and self.topic_map_mode == 1:
                super_map = os.path.join(DATA_MAPS_DIR, "pam_super_topics_mapped.json")
                if os.path.exists(super_map):
                    map_file = super_map
            if not map_file:
                combined_map = os.path.join(DATA_MAPS_DIR, f"{selected_model}.json")
                if os.path.exists(combined_map):
                    map_file = combined_map
                elif os.path.isdir(DATA_MAPS_DIR):
                    prefix = selected_model + "_"
                    for fname in os.listdir(DATA_MAPS_DIR):
                        if fname.startswith(prefix) and fname.endswith(".json"):
                            map_file = os.path.join(DATA_MAPS_DIR, fname)
                            break
            if not map_file and selected_model == "PAM":
                map_file = os.path.join(DATA_MAPS_DIR, "PAM_K25_100_Merged.json")

        level_str = "super" if (selected_model == "PAM" and self.topic_map_mode == 1) else "sub"
        thresh_float = float(self.threshold) / 100.0
        mtime = os.path.getmtime(model_file) if os.path.exists(model_file) else 0
        hash_str = f"{os.path.basename(model_file)}_{mtime}_{level_str}_{thresh_float}"
        topic_hash = hashlib.md5(hash_str.encode('utf-8')).hexdigest()

        self.Outputs.model_config.send(TopicModelConfig({
            "model_name": selected_model,
            "model_file": model_file,
            "map_file": map_file,
            "map_mode": self.topic_map_mode,
            "level": level_str,
            "threshold": thresh_float,
            "model_hash": topic_hash,
            "num_threads": self.num_threads if self.is_multi else 1
        }))

        if self.corpus is None:
            self.log_activity("No data to process.")
            self.Outputs.corpus.send(None)
            self.Outputs.topic_labels_data.send(None)
            return
        if detect_corpus_attributes(self.corpus).get("body") is None:
            self.Warning.no_text()
            self.Outputs.corpus.send(None)
            self.Outputs.topic_labels_data.send(None)
            return

        if self.worker and self.worker.isRunning():
            self.log_activity("Stopping previous process...")
            self.stop_worker("worker")

        self.apply_btn.setEnabled(False)
        self.progressBarInit()
        
        cache_key = f"{selected_model}_{self.topic_map_mode}_{self.threshold}" if selected_model == "PAM" else f"{selected_model}_{self.threshold}"
        if getattr(self, "cached_model_key", None) != cache_key:
            self.cached_raw_results = None
            self.cached_model_key = cache_key

        threads_count = self.num_threads if self.is_multi else 1
        self.worker = LabelerWorker(
            self.corpus, selected_model, self.threshold, self.include_sidetopics,
            self.topic_map_mode, getattr(self, "cached_raw_results", None),
            clear_cache=False,
            num_threads=threads_count,
            ignore_noise=self.ignore_noise,
            use_topic_map=self.use_topic_map
        )
        self.worker.progress.connect(self.progressBarSet)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        self.worker.start()

    def _set_apply_pending(self):
        self.set_action_pending(self.apply_btn, "APPLY MODEL", font_size=12)

    def _set_applied(self):
        self.set_action_applied(self.apply_btn, "Applied", font_size=12)

    def on_worker_finished(self, result_tuple):
        if result_tuple and isinstance(result_tuple, tuple):
            new_corpus, raw_results = result_tuple
            self.cached_raw_results = raw_results
        else:
            new_corpus = result_tuple
        self.progressBarFinished()
        self._set_applied()
        if new_corpus:
            self.log_activity("Inference complete! Outputting mapped data.")
            self.preview_panel.set_table(
                new_corpus,
                priority_cols=["title", "topic", "topic_confidence", "side_topics"],
            )
            self.Outputs.corpus.send(new_corpus)

            topics_table = build_topic_labels_table(new_corpus)
            self.Outputs.topic_labels_data.send(topics_table)
        else:
            self.preview_panel.clear("Inference finished but no data returned.")
            self.log_activity("Inference finished but no data returned.")
            self.Outputs.topic_labels_data.send(None)

    def on_worker_error(self, message):
        self.progressBarFinished()
        self._set_apply_pending()
        self.log_activity(f"ERROR: {message}")
        self.Error.processing_error(f"Topic inference error: {message}")

