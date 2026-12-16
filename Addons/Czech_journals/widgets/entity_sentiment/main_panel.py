from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QPushButton,
    QProgressBar,
    QLabel,
    QHBoxLayout,
    QVBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QLineEdit,
    QCheckBox,
    QWidget,
    QAbstractItemView,
)
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import P, style_combo, style_button_info

def build_method_box(widget):
    _, layout = widget.add_sidebar_card("Analysis Method")
    widget.cb_method = gui.comboBox(
        None, widget, "analysis_mode_idx",
        items=[
            "BERT (RobeCzech)",
            "Lexicon",
            "Hybrid (Both)",
        ],
        callback=widget.on_method_changed
    )
    style_combo(widget.cb_method)
    layout.addWidget(widget.cb_method)


def build_entity_source_box(widget):
    _, layout = widget.add_sidebar_card("Data Sources & Format")

    widget.cb_text_col = gui.comboBox(
        None, widget, "text_col_name",
        items=["Auto-detect"],
        label="Article Text:",
        sendSelectedValue=True,
        callback=widget.on_text_col_changed
    )
    style_combo(widget.cb_text_col)
    layout.addWidget(widget.cb_text_col)

    widget.cb_target_col = gui.comboBox(
        None, widget, "target_col_name",
        items=["Auto-detect"],
        label="Entity Column:",
        sendSelectedValue=True,
        callback=widget.on_target_col_changed
    )
    style_combo(widget.cb_target_col)
    layout.addWidget(widget.cb_target_col)

    widget.cb_mentions_format = gui.comboBox(
        None, widget, "mentions_format_idx",
        items=["Per mention", "Per article"],
        label="Mentions Data Format:",
        callback=widget.on_settings_changed
    )
    style_combo(widget.cb_mentions_format)
    layout.addWidget(widget.cb_mentions_format)

    widget.lbl_entity_stats = QLabel("Connect a Corpus and/or Entities Table.")
    widget.lbl_entity_stats.setStyleSheet(f"color: {P.SLATE_500}; font-size: 10px; margin-top: 2px;")
    widget.lbl_entity_stats.setWordWrap(True)
    layout.addWidget(widget.lbl_entity_stats)


def build_analysis_options_box(widget):
    widget.box_syntax_options, layout = widget.add_sidebar_card(
        "Syntactic ABSA & Discourse",
        help_text=(
            "Source vs. Target roles: separates who expresses sentiment from who receives it.\n"
            "Track discourse anaphora: resolves pronouns and implicit subjects across sentences to the active entity."
        ),
    )
    layout.addWidget(gui.checkBox(None, widget, "track_roles", "Distinguish Source vs. Target roles", callback=widget.on_settings_changed))
    layout.addWidget(gui.checkBox(None, widget, "track_anaphora", "Track discourse anaphora", callback=widget.on_settings_changed))


def build_model_status_box(widget):
    widget.box_model_status, layout = widget.add_sidebar_card("Sentiment Model Download")
    widget.status_lbl = QLabel("Checking RobeCzech status...")
    widget.status_lbl.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px;")
    layout.addWidget(widget.status_lbl)

    widget.download_btn = QPushButton("Download RobeCzech Model")
    widget.download_btn.setFixedHeight(30)
    style_button_info(widget.download_btn, font_size=12)
    widget.download_btn.clicked.connect(widget.start_manual_download)
    widget.download_btn.setVisible(False)
    layout.addWidget(widget.download_btn)

    widget.download_progress = QProgressBar()
    widget.download_progress.setRange(0, 100)
    widget.download_progress.setValue(0)
    widget.download_progress.setVisible(False)
    layout.addWidget(widget.download_progress)


def build_performance_box(widget):
    widget.box_performance, layout = widget.add_sidebar_card("Performance")
    layout.addWidget(gui.checkBox(None, widget, "is_multi", "MULTITHREAD", callback=widget.toggle_multithread))
    widget.spin_threads = gui.spin(
        None, widget, "num_threads", 1, 16, step=1,
        label="THREADS:"
    )
    widget.spin_threads.setEnabled(widget.is_multi)
    layout.addWidget(widget.spin_threads)


def build_action_controls(widget):
    widget.controls_layout.addStretch(1)
    widget.apply_btn = widget.build_action_button("ANALYZE ENTITY SENTIMENT")
    widget.apply_btn.setEnabled(False)
    widget.apply_btn.clicked.connect(widget.commit)
    widget.set_sidebar_action_button(widget.apply_btn)


def build_evidence_tabs(widget):
    tab_ent = QWidget()
    ent_layout = QVBoxLayout(tab_ent)
    ent_layout.setContentsMargins(6, 6, 6, 6)
    widget.tbl_entity_summary = QTableWidget(0, 12)
    widget.tbl_entity_summary.setHorizontalHeaderLabels([
        "Entity", "Type", "N", "Art", "Pos%", "Neu%", "Neg%",
        "Subj%", "SD", "RawNet", "EB_Net", "Role"
    ])
    widget.tbl_entity_summary.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.tbl_entity_summary.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.tbl_entity_summary.setAlternatingRowColors(True)
    widget.tbl_entity_summary.setSortingEnabled(True)
    widget.tbl_entity_summary.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    widget.tbl_entity_summary.horizontalHeader().setStretchLastSection(True)
    ent_layout.addWidget(widget.tbl_entity_summary)
    widget.right_tabs.addTab(tab_ent, "Entity Summary")

    tab_ment = QWidget()
    ment_layout = QVBoxLayout(tab_ment)
    ment_layout.setContentsMargins(6, 6, 6, 6)

    filter_row = QHBoxLayout()
    widget.txt_mention_filter = QLineEdit()
    widget.txt_mention_filter.setPlaceholderText("Filter by entity or text...")
    widget.txt_mention_filter.textChanged.connect(widget.refresh_evidence_tables)
    filter_row.addWidget(widget.txt_mention_filter, 1)

    widget.chk_disagree_only = QCheckBox("Disagreements only")
    widget.chk_disagree_only.toggled.connect(widget.refresh_evidence_tables)
    filter_row.addWidget(widget.chk_disagree_only)
    ment_layout.addLayout(filter_row)

    widget.tbl_mention_evidence = QTableWidget(0, 7)
    widget.tbl_mention_evidence.setHorizontalHeaderLabels([
        "Entity", "Role", "Transformer", "Lexicon", "Disagree", "Evidence", "Clause"
    ])
    widget.tbl_mention_evidence.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.tbl_mention_evidence.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.tbl_mention_evidence.setAlternatingRowColors(True)
    widget.tbl_mention_evidence.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    widget.tbl_mention_evidence.horizontalHeader().setStretchLastSection(True)
    ment_layout.addWidget(widget.tbl_mention_evidence)
    widget.right_tabs.addTab(tab_ment, "Mention Evidence")

    widget.ensure_log_tab()


def setup_entity_sentiment_ui(widget):
    build_method_box(widget)
    build_entity_source_box(widget)
    build_analysis_options_box(widget)
    build_model_status_box(widget)
    build_performance_box(widget)
    build_action_controls(widget)
    build_evidence_tabs(widget)
