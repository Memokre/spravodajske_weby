from AnyQt.QtWidgets import QPushButton, QProgressBar, QLabel, QHBoxLayout
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import P

def build_entity_source_box(widget):
    box = gui.widgetBox(widget.controls_panel, "Data Sources & Format")

    widget.cb_text_col = gui.comboBox(
        box, widget, "text_col_name",
        items=["Auto-detect"],
        label="Article Text:",
        sendSelectedValue=True,
        callback=widget.on_text_col_changed
    )

    widget.cb_target_col = gui.comboBox(
        box, widget, "target_col_name",
        items=["Auto-detect"],
        label="Entity Column:",
        sendSelectedValue=True,
        callback=widget.on_target_col_changed
    )

    widget.cb_mentions_format = gui.comboBox(
        box, widget, "mentions_format_idx",
        items=["Per mention", "Per article"],
        label="Mentions Data Format:",
        callback=widget.on_settings_changed
    )

    widget.lbl_entity_stats = QLabel("Connect a Corpus and/or Entities Table.")
    widget.lbl_entity_stats.setStyleSheet(f"color: {P.SLATE_500}; font-size: 10px; margin-top: 2px; margin-bottom: 4px;")
    box.layout().addWidget(widget.lbl_entity_stats)
    return box

def build_analysis_options_box(widget):
    box = gui.widgetBox(widget.controls_panel, "Syntactic ABSA & Discourse")
    gui.checkBox(box, widget, "track_roles", "Distinguish Source vs. Target roles", callback=widget.on_settings_changed)
    gui.checkBox(box, widget, "track_anaphora", "Track discourse anaphora", callback=widget.on_settings_changed)
    return box

def build_model_status_box(widget):
    box = gui.widgetBox(widget.controls_panel, "Sentiment Model Status")
    widget.status_lbl = QLabel("Checking RobeCzech status...")
    widget.status_lbl.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px; padding: 2px 0;")
    box.layout().addWidget(widget.status_lbl)

    widget.download_btn = QPushButton("Download RobeCzech Model")
    widget.download_btn.setStyleSheet(
        f"background-color: {P.INFO}; color: white; padding: 6px; border-radius: 4px; font-weight: bold;"
    )
    widget.download_btn.clicked.connect(widget.start_manual_download)
    widget.download_btn.setVisible(False)
    box.layout().addWidget(widget.download_btn)

    widget.download_progress = QProgressBar()
    widget.download_progress.setRange(0, 100)
    widget.download_progress.setValue(0)
    widget.download_progress.setVisible(False)
    box.layout().addWidget(widget.download_progress)
    return box

def build_performance_box(widget):
    box = gui.widgetBox(widget.controls_panel, "Performance")
    gui.checkBox(box, widget, "is_multi", "MULTITHREAD", callback=widget.toggle_multithread)
    widget.spin_threads = gui.spin(
        box, widget, "num_threads", 1, 16, step=1,
        label="THREADS:"
    )
    widget.spin_threads.setEnabled(widget.is_multi)
    return box

def build_action_controls(widget):
    widget.controls_layout.addSpacing(15)
    widget.controls_layout.addStretch()
    widget.apply_btn = widget.build_action_button("ANALYZE ENTITY SENTIMENT")
    widget.apply_btn.setEnabled(False)
    widget.apply_btn.clicked.connect(widget.commit)
    widget.controls_layout.addWidget(widget.apply_btn)

def setup_entity_sentiment_ui(widget):
    build_entity_source_box(widget)
    build_analysis_options_box(widget)
    build_model_status_box(widget)
    build_performance_box(widget)
    build_action_controls(widget)
