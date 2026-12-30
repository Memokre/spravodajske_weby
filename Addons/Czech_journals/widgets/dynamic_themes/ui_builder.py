from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QSlider, QSpinBox, QComboBox, QTreeWidget, QHeaderView, QAbstractItemView,
    QScrollArea, QFrame, QProgressBar
)
from Orange.widgets import gui

from Addons.Czech_journals.widgets.common.style import (
    build_card,
    style_combo,
    style_button_info,
    style_button_secondary,
)
from Addons.Czech_journals.widgets.common.toggle_dropdown import BaseToggleDropdown
from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer


def build_dynamic_themes_ui(widget):
    widget.resize(1160, 680)
    if widget.controlArea.layout() is not None:
        widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 6, 0)
    widget.sidebar_layout.setSpacing(6)
    widget.sidebar.setLayout(widget.sidebar_layout)

    widget.sidebar_scroll = QScrollArea()
    widget.sidebar_scroll.setWidgetResizable(True)
    widget.sidebar_scroll.setFrameShape(QFrame.NoFrame)
    widget.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    widget.sidebar_scroll.setMinimumWidth(275)
    widget.sidebar_scroll.setMaximumWidth(305)
    widget.sidebar_scroll.setWidget(widget.sidebar)

    box_setup, setup_layout = build_card("Method & Preset", widget.sidebar)
    widget.sidebar_layout.addWidget(box_setup)
    method_row = QHBoxLayout()
    lbl_method = QLabel("Method:")
    lbl_method.setMinimumWidth(56)
    method_row.addWidget(lbl_method)
    widget.combo_method = QComboBox()
    widget.combo_method.addItem("TF-IDF Agglomerative", "tfcluster")
    widget.combo_method.addItem("NMF Fast Mode", "nmf")
    widget.combo_method.addItem("BERTopic-Style (MiniLM)", "bertopic")
    style_combo(widget.combo_method)
    idx_m = widget.combo_method.findData(widget.theme_method)
    if idx_m >= 0:
        widget.combo_method.setCurrentIndex(idx_m)
    widget.combo_method.currentIndexChanged.connect(widget.on_method_changed)
    method_row.addWidget(widget.combo_method, 1)
    setup_layout.addLayout(method_row)

    preset_row = QHBoxLayout()
    lbl_preset = QLabel("Preset:")
    lbl_preset.setMinimumWidth(56)
    preset_row.addWidget(lbl_preset)
    widget.combo_preset = QComboBox()
    widget.combo_preset.addItems(["DAILY NEWS", "ONGOING THEMES", "SPARSE THEMES", "CUSTOM"])
    style_combo(widget.combo_preset)
    idx_p = widget.combo_preset.findText(widget.preset_name)
    if idx_p >= 0:
        widget.combo_preset.setCurrentIndex(idx_p)
    widget.combo_preset.currentTextChanged.connect(widget.on_preset_changed)
    preset_row.addWidget(widget.combo_preset, 1)
    setup_layout.addLayout(preset_row)

    box_fields, fields_layout = build_card("Compare Fields", widget.sidebar)
    widget.sidebar_layout.addWidget(box_fields)
    widget.fields_dropdown = BaseToggleDropdown(options=[], selected=[])
    widget.fields_dropdown.changed.connect(widget.on_fields_changed)
    fields_layout.addWidget(widget.fields_dropdown)

    box_cols, cols_layout = build_card("Corpus Columns", widget.sidebar)
    widget.sidebar_layout.addWidget(box_cols)
    dedup_row = QHBoxLayout()
    lbl_dedup = QLabel("Dedup Key:")
    lbl_dedup.setMinimumWidth(82)
    dedup_row.addWidget(lbl_dedup)
    widget.combo_dedup = QComboBox()
    style_combo(widget.combo_dedup)
    widget.combo_dedup.currentTextChanged.connect(widget.on_dedup_col_changed)
    dedup_row.addWidget(widget.combo_dedup, 1)
    cols_layout.addLayout(dedup_row)

    source_row = QHBoxLayout()
    lbl_source = QLabel("Source:")
    lbl_source.setMinimumWidth(82)
    source_row.addWidget(lbl_source)
    widget.combo_source = QComboBox()
    style_combo(widget.combo_source)
    widget.combo_source.currentTextChanged.connect(widget.on_source_col_changed)
    source_row.addWidget(widget.combo_source, 1)
    cols_layout.addLayout(source_row)

    gui.checkBox(
        box_cols,
        widget,
        "exclude_target_from_baseline",
        "Exclude target keys from baseline",
        callback=widget.on_baseline_param_changed,
    )
    append_row = QHBoxLayout()
    widget.chk_append_baseline = gui.checkBox(
        box_cols,
        widget,
        "append_baseline_related",
        "Append baseline:",
        callback=widget.on_append_baseline_toggled,
    )
    append_row.addWidget(widget.chk_append_baseline)
    widget.baseline_status_dropdown = BaseToggleDropdown(
        options=["ongoing", "resurfacing", "decaying", "passed", "emerging"],
        selected=list(widget.append_baseline_statuses),
    )
    widget.baseline_status_dropdown.changed.connect(widget.on_baseline_statuses_changed)
    append_row.addWidget(widget.baseline_status_dropdown, 1)
    cols_layout.addLayout(append_row)

    box_params, params_layout = build_card(
        "Clustering & Novelty",
        widget.sidebar,
        help_text=(
            "Cluster Similarity / NMF / HDBSCAN: controls how tightly articles are grouped.\n"
            "Novelty Threshold: distance from Baseline Corpus to flag emerging themes.\n"
            "NER Weight: boosts shared named entities.\n"
            "Half-life (days) & Kleinberg Bursts (s, gamma): tracks decay and sudden volume spikes."
        ),
    )
    widget.sidebar_layout.addWidget(box_params)

    widget.panel_tfcluster = QWidget()
    tf_layout = QVBoxLayout()
    tf_layout.setContentsMargins(0, 0, 0, 0)
    widget.panel_tfcluster.setLayout(tf_layout)
    widget.lbl_cluster_thresh = QLabel("")
    tf_layout.addWidget(widget.lbl_cluster_thresh)
    widget.slider_cluster = QSlider(Qt.Horizontal)
    widget.slider_cluster.setRange(10, 75)
    widget.slider_cluster.setValue(int(round(widget.cluster_threshold * 100)))
    widget.slider_cluster.valueChanged.connect(widget.on_cluster_slider_changed)
    tf_layout.addWidget(widget.slider_cluster)
    box_params.layout().addWidget(widget.panel_tfcluster)

    widget.panel_nmf = QWidget()
    nmf_layout = QVBoxLayout()
    nmf_layout.setContentsMargins(0, 0, 0, 0)
    widget.panel_nmf.setLayout(nmf_layout)
    widget.lbl_nmf_topics = QLabel("")
    nmf_layout.addWidget(widget.lbl_nmf_topics)
    widget.slider_nmf_topics = QSlider(Qt.Horizontal)
    widget.slider_nmf_topics.setRange(5, 80)
    widget.slider_nmf_topics.setValue(int(widget.nmf_topics))
    widget.slider_nmf_topics.valueChanged.connect(widget.on_nmf_topics_changed)
    nmf_layout.addWidget(widget.slider_nmf_topics)
    widget.lbl_nmf_min_weight = QLabel("")
    nmf_layout.addWidget(widget.lbl_nmf_min_weight)
    widget.slider_nmf_min_weight = QSlider(Qt.Horizontal)
    widget.slider_nmf_min_weight.setRange(5, 50)
    widget.slider_nmf_min_weight.setValue(int(round(widget.nmf_min_weight * 100)))
    widget.slider_nmf_min_weight.valueChanged.connect(widget.on_nmf_min_weight_changed)
    nmf_layout.addWidget(widget.slider_nmf_min_weight)
    box_params.layout().addWidget(widget.panel_nmf)

    widget.panel_bertopic = QWidget()
    bt_layout = QVBoxLayout()
    bt_layout.setContentsMargins(0, 0, 0, 0)
    widget.panel_bertopic.setLayout(bt_layout)
    widget.lbl_hdbscan_min = QLabel("")
    bt_layout.addWidget(widget.lbl_hdbscan_min)
    widget.slider_hdbscan_min = QSlider(Qt.Horizontal)
    widget.slider_hdbscan_min.setRange(2, 40)
    widget.slider_hdbscan_min.setValue(int(widget.hdbscan_min_cluster))
    widget.slider_hdbscan_min.valueChanged.connect(widget.on_hdbscan_min_changed)
    bt_layout.addWidget(widget.slider_hdbscan_min)
    widget.lbl_umap_neighbors = QLabel("")
    bt_layout.addWidget(widget.lbl_umap_neighbors)
    widget.slider_umap_neighbors = QSlider(Qt.Horizontal)
    widget.slider_umap_neighbors.setRange(5, 50)
    widget.slider_umap_neighbors.setValue(int(widget.umap_neighbors))
    widget.slider_umap_neighbors.valueChanged.connect(widget.on_umap_neighbors_changed)
    bt_layout.addWidget(widget.slider_umap_neighbors)
    widget.chk_cache_embeddings = gui.checkBox(
        widget.panel_bertopic,
        widget,
        "cache_embeddings",
        "Cache MiniLM embeddings",
        callback=widget.on_recompute_param_changed,
    )
    widget.lbl_bertopic_model_status = QLabel("")
    widget.lbl_bertopic_model_status.setWordWrap(True)
    bt_layout.addWidget(widget.lbl_bertopic_model_status)
    widget.btn_download_bertopic = QPushButton("Download MiniLM-L12-v2")
    style_button_info(widget.btn_download_bertopic)
    widget.btn_download_bertopic.clicked.connect(widget.start_bertopic_download)
    bt_layout.addWidget(widget.btn_download_bertopic)
    widget.bar_bertopic_download = QProgressBar()
    widget.bar_bertopic_download.setVisible(False)
    bt_layout.addWidget(widget.bar_bertopic_download)
    box_params.layout().addWidget(widget.panel_bertopic)

    widget.lbl_novelty_thresh = QLabel("")
    box_params.layout().addWidget(widget.lbl_novelty_thresh)
    widget.slider_novelty = QSlider(Qt.Horizontal)
    widget.slider_novelty.setRange(50, 98)
    widget.slider_novelty.setValue(int(round(widget.novelty_threshold * 100)))
    widget.slider_novelty.valueChanged.connect(widget.on_novelty_slider_changed)
    box_params.layout().addWidget(widget.slider_novelty)

    widget.lbl_ner_weight = QLabel("")
    box_params.layout().addWidget(widget.lbl_ner_weight)
    widget.slider_ner_weight = QSlider(Qt.Horizontal)
    widget.slider_ner_weight.setRange(0, 50)
    widget.slider_ner_weight.setValue(int(round(widget.ner_weight * 100)))
    widget.slider_ner_weight.valueChanged.connect(widget.on_ner_weight_changed)
    box_params.layout().addWidget(widget.slider_ner_weight)

    widget.panel_baseline_sim = QWidget()
    bsim_layout = QVBoxLayout()
    bsim_layout.setContentsMargins(0, 0, 0, 0)
    widget.panel_baseline_sim.setLayout(bsim_layout)
    widget.lbl_baseline_sim = QLabel("")
    bsim_layout.addWidget(widget.lbl_baseline_sim)
    widget.slider_baseline_sim = QSlider(Qt.Horizontal)
    widget.slider_baseline_sim.setRange(10, 60)
    widget.slider_baseline_sim.setValue(int(round(widget.baseline_match_similarity * 100)))
    widget.slider_baseline_sim.valueChanged.connect(widget.on_baseline_sim_slider_changed)
    bsim_layout.addWidget(widget.slider_baseline_sim)
    box_params.layout().addWidget(widget.panel_baseline_sim)

    gui.separator(box_params)
    spin_grid = QGridLayout()
    spin_grid.setContentsMargins(0, 0, 0, 0)
    spin_grid.setHorizontalSpacing(8)
    spin_grid.setVerticalSpacing(4)

    spin_grid.addWidget(QLabel("Min articles:"), 0, 0)
    widget.spin_min_articles_box = QSpinBox()
    widget.spin_min_articles_box.setRange(1, 100)
    widget.spin_min_articles_box.setValue(int(widget.min_articles))
    widget.spin_min_articles_box.valueChanged.connect(
        lambda v: widget.on_spin_param_changed("min_articles", v)
    )
    spin_grid.addWidget(widget.spin_min_articles_box, 0, 1)

    spin_grid.addWidget(QLabel("Min sources:"), 0, 2)
    widget.spin_min_sources_box = QSpinBox()
    widget.spin_min_sources_box.setRange(1, 50)
    widget.spin_min_sources_box.setValue(int(widget.min_sources))
    widget.spin_min_sources_box.valueChanged.connect(
        lambda v: widget.on_spin_param_changed("min_sources", v)
    )
    spin_grid.addWidget(widget.spin_min_sources_box, 0, 3)

    spin_grid.addWidget(QLabel("Min term df:"), 1, 0)
    widget.spin_min_term_df_box = QSpinBox()
    widget.spin_min_term_df_box.setRange(1, 20)
    widget.spin_min_term_df_box.setValue(int(widget.min_term_df))
    widget.spin_min_term_df_box.valueChanged.connect(
        lambda v: widget.on_spin_param_changed("min_term_df", v)
    )
    spin_grid.addWidget(widget.spin_min_term_df_box, 1, 1)

    widget.lbl_half_life = QLabel("Half-life (d):")
    spin_grid.addWidget(widget.lbl_half_life, 1, 2)
    widget.spin_fade_days_box = QSpinBox()
    widget.spin_fade_days_box.setRange(1, 30)
    widget.spin_fade_days_box.setValue(int(widget.half_life_days))
    widget.spin_fade_days_box.valueChanged.connect(
        lambda v: widget.on_spin_param_changed("half_life_days", v)
    )
    spin_grid.addWidget(widget.spin_fade_days_box, 1, 3)
    box_params.layout().addLayout(spin_grid)

    widget.chk_passed = gui.checkBox(
        box_params,
        widget,
        "detect_passed",
        "Decaying / Passed Lifecycle",
        callback=widget.on_passed_toggled,
    )

    gui.separator(box_params)
    widget.chk_detect_bursts = gui.checkBox(
        box_params,
        widget,
        "detect_bursts",
        "Detect Bursts & Regime Shifts",
        callback=widget.on_bursts_toggled,
    )
    widget.panel_bursts = QWidget()
    burst_layout = QHBoxLayout()
    burst_layout.setContentsMargins(0, 0, 0, 0)
    burst_layout.setSpacing(8)
    widget.panel_bursts.setLayout(burst_layout)

    b_col1 = QVBoxLayout()
    b_col1.setContentsMargins(0, 0, 0, 0)
    widget.lbl_burst_s = QLabel("")
    b_col1.addWidget(widget.lbl_burst_s)
    widget.slider_burst_s = QSlider(Qt.Horizontal)
    widget.slider_burst_s.setRange(12, 35)
    widget.slider_burst_s.setValue(int(round(widget.burst_s * 10)))
    widget.slider_burst_s.valueChanged.connect(widget.on_burst_s_changed)
    b_col1.addWidget(widget.slider_burst_s)
    burst_layout.addLayout(b_col1)

    b_col2 = QVBoxLayout()
    b_col2.setContentsMargins(0, 0, 0, 0)
    widget.lbl_burst_gamma = QLabel("")
    b_col2.addWidget(widget.lbl_burst_gamma)
    widget.slider_burst_gamma = QSlider(Qt.Horizontal)
    widget.slider_burst_gamma.setRange(3, 25)
    widget.slider_burst_gamma.setValue(int(round(widget.burst_gamma * 10)))
    widget.slider_burst_gamma.valueChanged.connect(widget.on_burst_gamma_changed)
    b_col2.addWidget(widget.slider_burst_gamma)
    burst_layout.addLayout(b_col2)

    box_params.layout().addWidget(widget.panel_bursts)

    widget.sidebar_layout.addStretch(1)
    sidebar_col = QWidget()
    sidebar_col_layout = QVBoxLayout(sidebar_col)
    sidebar_col_layout.setContentsMargins(0, 0, 0, 0)
    sidebar_col_layout.setSpacing(6)
    sidebar_col_layout.addWidget(widget.sidebar_scroll, stretch=1)
    widget.btn_apply = widget.build_action_button("Recalculate")
    widget.btn_apply.clicked.connect(widget.on_apply_clicked)
    sidebar_col_layout.addWidget(widget.btn_apply)
    sidebar_col.setMinimumWidth(275)
    sidebar_col.setMaximumWidth(305)
    widget.main_h_layout.addWidget(sidebar_col)

    widget.vis_area = QWidget()
    widget.vis_layout = QVBoxLayout()
    widget.vis_layout.setContentsMargins(0, 0, 34, 0)
    widget.vis_area.setLayout(widget.vis_layout)

    tree_btns = QHBoxLayout()
    tree_btns.setContentsMargins(0, 0, 0, 2)
    tree_btns.addStretch(1)
    widget.btn_expand_all = QPushButton("Expand All")
    style_button_secondary(widget.btn_expand_all)
    widget.btn_expand_all.clicked.connect(widget.expand_all_themes)
    widget.btn_collapse_all = QPushButton("Collapse All")
    style_button_secondary(widget.btn_collapse_all)
    widget.btn_collapse_all.clicked.connect(widget.collapse_all_themes)
    tree_btns.addWidget(widget.btn_expand_all)
    tree_btns.addWidget(widget.btn_collapse_all)
    widget.vis_layout.addLayout(tree_btns)

    widget.theme_tree = QTreeWidget()
    widget.theme_tree.setColumnCount(10)
    widget.theme_tree.setHeaderLabels([
        "Theme / Article", "Status", "Articles", "Sources", "Novelty / Sim", "Awareness", "Top NER", "Top Terms", "Bursts", "Regime Shift"
    ])
    widget.theme_tree.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.theme_tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
    widget.theme_tree.setAlternatingRowColors(True)
    widget.theme_tree.setUniformRowHeights(False)
    widget.theme_tree.setWordWrap(False)
    widget.theme_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    header = widget.theme_tree.header()
    header.setSectionResizeMode(QHeaderView.Interactive)
    header.setStretchLastSection(False)
    for col, width in enumerate((320, 110, 90, 75, 95, 95, 240, 240, 180, 220)):
        widget.theme_tree.setColumnWidth(col, width)
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)
    header.setSortIndicator(widget._sort_col, widget._sort_order)
    header.sectionClicked.connect(widget.on_header_clicked)

    widget.theme_tree.itemSelectionChanged.connect(widget.on_tree_selection_changed)
    widget.theme_tree.itemClicked.connect(widget.on_tree_item_clicked)
    widget.vis_layout.addWidget(widget.theme_tree)

    widget.drawer = UniversalDrawer(widget.vis_area)
    widget.drawer.hide()

    widget.main_h_layout.addWidget(widget.vis_area, stretch=1)
