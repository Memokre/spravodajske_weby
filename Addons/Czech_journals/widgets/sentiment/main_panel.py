from AnyQt.QtWidgets import QPushButton, QProgressBar, QLabel, QComboBox, QHBoxLayout, QDoubleSpinBox, QWidget
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import P, style_combo, style_button_info


def build_method_box(widget):
    box_method, layout_m = widget.add_sidebar_card("Analysis Method")
    row_m = QHBoxLayout()
    lbl_m = QLabel("Method:")
    lbl_m.setMinimumWidth(68)
    row_m.addWidget(lbl_m)
    widget.combo_method = QComboBox()
    widget.combo_method.addItem("BERT models", "transformer")
    widget.combo_method.addItem("Lexicon", "lexicon")
    widget.combo_method.addItem("Classic methods", "classical_ml")
    style_combo(widget.combo_method)
    idx_m = widget.combo_method.findData(widget.sentiment_method)
    if idx_m >= 0:
        widget.combo_method.setCurrentIndex(idx_m)
    widget.combo_method.currentIndexChanged.connect(widget.on_method_changed)
    row_m.addWidget(widget.combo_method, 1)
    layout_m.addLayout(row_m)

    widget.ml_row_widget = QWidget()
    row_ml = QHBoxLayout(widget.ml_row_widget)
    row_ml.setContentsMargins(0, 2, 0, 0)
    lbl_ml = QLabel("Classifier:")
    lbl_ml.setMinimumWidth(68)
    row_ml.addWidget(lbl_ml)
    widget.combo_ml_classifier = QComboBox()
    widget.combo_ml_classifier.addItem("Logistic Regression", "logreg")
    widget.combo_ml_classifier.addItem("Linear SVM (Platt)", "svm")
    style_combo(widget.combo_ml_classifier)
    idx_ml = widget.combo_ml_classifier.findData(widget.ml_classifier)
    if idx_ml >= 0:
        widget.combo_ml_classifier.setCurrentIndex(idx_ml)
    widget.combo_ml_classifier.currentIndexChanged.connect(widget.on_ml_classifier_changed)
    row_ml.addWidget(widget.combo_ml_classifier, 1)
    layout_m.addWidget(widget.ml_row_widget)
    widget.ml_row_widget.setVisible(widget.sentiment_method == "classical_ml")
    return box_method


def build_tasks_box(widget):
    box_tasks, _ = widget.add_sidebar_card("Sentiment Tasks")
    gui.checkBox(
        box_tasks,
        widget,
        "analyze_polarity",
        "Analyze Polarity (Positive / Neutral / Negative)",
        callback=widget.on_settings_changed,
    )
    widget.combo_polarity = gui.comboBox(
        box_tasks,
        widget,
        "polarity_model_idx",
        items=widget.polarity_options,
        label="Polarity Engine:",
        sendSelectedValue=False,
        callback=widget.on_settings_changed,
    )
    style_combo(widget.combo_polarity)
    gui.checkBox(
        box_tasks,
        widget,
        "analyze_emotion",
        "Analyze Emotions (Joy, Anger, Fear, Sadness, Disgust, Neutral)",
        callback=widget.on_settings_changed,
    )
    widget.combo_emotion = gui.comboBox(
        box_tasks,
        widget,
        "emotion_model_idx",
        items=widget.emotion_options,
        label="Emotion Engine:",
        sendSelectedValue=False,
        callback=widget.on_settings_changed,
    )
    style_combo(widget.combo_emotion)
    return box_tasks


def build_model_status_box(widget):
    widget.box_model_status, layout_s = widget.add_sidebar_card("Model Status & Download")
    widget.status_lbl = QLabel("Checking model status...")
    widget.status_lbl.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px; padding: 2px 0;")
    layout_s.addWidget(widget.status_lbl)

    widget.download_btn = QPushButton("Download Missing Models")
    style_button_info(widget.download_btn)
    widget.download_btn.clicked.connect(widget.start_manual_download)
    widget.download_btn.setVisible(False)
    layout_s.addWidget(widget.download_btn)

    widget.download_progress = QProgressBar()
    widget.download_progress.setRange(0, 100)
    widget.download_progress.setValue(0)
    widget.download_progress.setVisible(False)
    layout_s.addWidget(widget.download_progress)
    return widget.box_model_status


def build_calibration_box(widget):
    box_cal, layout_c = widget.add_sidebar_card(
        "Calibration & News Adaptation",
        help_text=(
            "Temperature (T): >1 softens overconfident scores.\n"
            "Neutral Prior Boost: shifts borderline news text toward neutral.\n"
            "Uncertain Band (<): labels low-confidence items as uncertain.\n"
            "Subjectivity pre-filter: marks objective statements neutral."
        ),
    )

    widget.row_temperature_widget = QWidget()
    row_t = QHBoxLayout(widget.row_temperature_widget)
    row_t.setContentsMargins(0, 0, 0, 0)
    lbl_t = QLabel("Temperature (T):")
    lbl_t.setMinimumWidth(120)
    row_t.addWidget(lbl_t)
    widget.spin_temperature = QDoubleSpinBox()
    widget.spin_temperature.setRange(0.20, 5.00)
    widget.spin_temperature.setSingleStep(0.10)
    widget.spin_temperature.setValue(float(widget.temperature))
    widget.spin_temperature.valueChanged.connect(widget.on_calibration_changed)
    row_t.addWidget(widget.spin_temperature, 1)
    layout_c.addWidget(widget.row_temperature_widget)

    row_p = QHBoxLayout()
    lbl_p = QLabel("Neutral Prior Boost:")
    lbl_p.setMinimumWidth(120)
    row_p.addWidget(lbl_p)
    widget.spin_neutral_boost = QDoubleSpinBox()
    widget.spin_neutral_boost.setRange(0.50, 3.00)
    widget.spin_neutral_boost.setSingleStep(0.10)
    widget.spin_neutral_boost.setValue(float(widget.neutral_prior_boost))
    widget.spin_neutral_boost.valueChanged.connect(widget.on_calibration_changed)
    row_p.addWidget(widget.spin_neutral_boost, 1)
    layout_c.addLayout(row_p)

    row_u = QHBoxLayout()
    lbl_u = QLabel("Uncertain Band (<):")
    lbl_u.setMinimumWidth(120)
    row_u.addWidget(lbl_u)
    widget.spin_uncertain = QDoubleSpinBox()
    widget.spin_uncertain.setRange(0.00, 0.90)
    widget.spin_uncertain.setSingleStep(0.05)
    widget.spin_uncertain.setValue(float(widget.uncertain_threshold))
    widget.spin_uncertain.valueChanged.connect(widget.on_calibration_changed)
    row_u.addWidget(widget.spin_uncertain, 1)
    layout_c.addLayout(row_u)

    gui.checkBox(
        box_cal,
        widget,
        "use_subjectivity_filter",
        "Subjectivity pre-filter (objective -> neutral)",
        callback=widget.on_settings_changed,
    )
    gui.checkBox(
        box_cal,
        widget,
        "include_sentence_evidence",
        "Sentence-level evidence (author vs. quoted)",
        callback=widget.on_settings_changed,
    )
    return box_cal


def build_performance_box(widget):
    widget.box_perf, _ = widget.add_sidebar_card("Performance")
    gui.checkBox(widget.box_perf, widget, "is_multi", "MULTITHREAD", callback=widget.toggle_multithread)
    widget.spin_threads = gui.spin(
        widget.box_perf,
        widget,
        "num_threads",
        1,
        16,
        step=1,
        label="THREADS:",
    )
    return widget.box_perf


def build_action_controls(widget):
    widget.apply_btn = widget.build_action_button("START SENTIMENT ANALYSIS")
    widget.apply_btn.setEnabled(False)
    widget.apply_btn.clicked.connect(widget.commit)
    widget.set_sidebar_action_button(widget.apply_btn)


def setup_sentiment_ui(widget):
    build_method_box(widget)
    build_tasks_box(widget)
    build_calibration_box(widget)
    build_model_status_box(widget)
    build_performance_box(widget)
    build_action_controls(widget)
    widget.preview_panel = widget.add_preview_tab("Outputs Preview")
    widget.ensure_log_tab()
