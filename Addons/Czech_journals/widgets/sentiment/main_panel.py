from AnyQt.QtWidgets import QPushButton, QProgressBar, QLabel
from Orange.widgets import gui


def build_tasks_box(widget):
    box_tasks = gui.widgetBox(widget.controls_panel, "Sentiment Tasks")
    gui.checkBox(
        box_tasks, widget, "analyze_polarity",
        "Analyze Polarity (Positive / Neutral / Negative)",
        callback=widget.on_settings_changed
    )
    widget.combo_polarity = gui.comboBox(
        box_tasks, widget, "polarity_model_idx",
        items=widget.polarity_options,
        label="Polarity Engine:",
        sendSelectedValue=False,
        callback=widget.on_settings_changed
    )
    gui.checkBox(
        box_tasks, widget, "analyze_emotion",
        "Analyze Emotions (Joy, Anger, Fear, Sadness, Disgust, Neutral)",
        callback=widget.on_settings_changed
    )
    widget.combo_emotion = gui.comboBox(
        box_tasks, widget, "emotion_model_idx",
        items=widget.emotion_options,
        label="Emotion Engine:",
        sendSelectedValue=False,
        callback=widget.on_settings_changed
    )
    return box_tasks


def build_model_status_box(widget):
    box_model_status = gui.widgetBox(widget.controls_panel, "Model Status & Download")
    widget.status_lbl = QLabel("Checking model status...")
    widget.status_lbl.setStyleSheet("color: #555; font-size: 11px; padding: 4px 0;")
    box_model_status.layout().addWidget(widget.status_lbl)

    widget.download_btn = QPushButton("Download Missing Models")
    widget.download_btn.setStyleSheet(
        "background-color: #2b5797; color: white; padding: 6px; border-radius: 4px; font-weight: bold;"
    )
    widget.download_btn.clicked.connect(widget.start_manual_download)
    widget.download_btn.setVisible(False)
    box_model_status.layout().addWidget(widget.download_btn)

    widget.download_progress = QProgressBar()
    widget.download_progress.setRange(0, 100)
    widget.download_progress.setValue(0)
    widget.download_progress.setVisible(False)
    box_model_status.layout().addWidget(widget.download_progress)
    return box_model_status


def build_performance_box(widget):
    box_perf = gui.widgetBox(widget.controls_panel, "Performance & Caching")
    gui.checkBox(box_perf, widget, "is_multi", "MULTITHREAD", callback=widget.toggle_multithread)
    widget.spin_threads = gui.spin(
        box_perf, widget, "num_threads", 1, 16, step=1,
        label="THREADS:", callback=widget.on_settings_changed
    )
    gui.checkBox(
        box_perf, widget, "clear_article_cache",
        "Clear sentiment article cache", callback=widget.on_settings_changed
    )
    return box_perf


def build_action_controls(widget):
    widget.controls_layout.addSpacing(15)
    widget.apply_btn = widget.build_action_button("START SENTIMENT ANALYSIS")
    widget.apply_btn.setEnabled(False)
    widget.apply_btn.clicked.connect(widget.commit)
    widget.controls_layout.addWidget(widget.apply_btn)

    widget.progress_bar = QProgressBar()
    widget.progress_bar.setRange(0, 100)
    widget.progress_bar.setValue(0)
    widget.progress_bar.setVisible(False)
    widget.controls_layout.addWidget(widget.progress_bar)
    widget.controls_layout.addStretch()


def setup_sentiment_ui(widget):
    build_tasks_box(widget)
    build_model_status_box(widget)
    build_performance_box(widget)
    build_action_controls(widget)
