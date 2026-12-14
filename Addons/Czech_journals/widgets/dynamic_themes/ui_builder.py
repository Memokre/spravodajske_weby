from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QComboBox, QTreeWidget, QHeaderView, QAbstractItemView
)
from Orange.widgets import gui

from Addons.Czech_journals.widgets.common.toggle_dropdown import BaseToggleDropdown
from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer


def build_dynamic_themes_ui(widget):
    widget.resize(1200, 720)
    if widget.controlArea.layout() is not None:
        widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(290)
    widget.sidebar.setMaximumWidth(330)

    box_preset = gui.widgetBox(widget.sidebar, "News Categorizing Preset")
    widget.combo_preset = QComboBox()
    widget.combo_preset.addItems(["DAILY NEWS", "ONGOING THEMES", "SPARSE THEMES", "CUSTOM"])
    idx_p = widget.combo_preset.findText(widget.preset_name)
    if idx_p >= 0:
        widget.combo_preset.setCurrentIndex(idx_p)
    widget.combo_preset.currentTextChanged.connect(widget.on_preset_changed)
    box_preset.layout().addWidget(widget.combo_preset)

    box_fields = gui.widgetBox(widget.sidebar, "Compare Fields")
    widget.fields_dropdown = BaseToggleDropdown(options=[], selected=[])
    widget.fields_dropdown.changed.connect(widget.on_fields_changed)
    box_fields.layout().addWidget(widget.fields_dropdown)

    box_cols = gui.widgetBox(widget.sidebar, "Corpus Columns")
    dedup_row = QHBoxLayout()
    lbl_dedup = QLabel("Dedup Key:")
    lbl_dedup.setMinimumWidth(82)
    dedup_row.addWidget(lbl_dedup)
    widget.combo_dedup = QComboBox()
    widget.combo_dedup.currentTextChanged.connect(widget.on_dedup_col_changed)
    dedup_row.addWidget(widget.combo_dedup, 1)
    box_cols.layout().addLayout(dedup_row)

    source_row = QHBoxLayout()
    lbl_source = QLabel("Source:")
    lbl_source.setMinimumWidth(82)
    source_row.addWidget(lbl_source)
    widget.combo_source = QComboBox()
    widget.combo_source.currentTextChanged.connect(widget.on_source_col_changed)
    source_row.addWidget(widget.combo_source, 1)
    box_cols.layout().addLayout(source_row)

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
    box_cols.layout().addLayout(append_row)

    box_params = gui.widgetBox(widget.sidebar, "Clustering & Novelty")

    widget.lbl_cluster_thresh = QLabel("")
    box_params.layout().addWidget(widget.lbl_cluster_thresh)
    widget.slider_cluster = QSlider(Qt.Horizontal)
    widget.slider_cluster.setRange(10, 75)
    widget.slider_cluster.setValue(int(round(widget.cluster_threshold * 100)))
    widget.slider_cluster.valueChanged.connect(widget.on_cluster_slider_changed)
    box_params.layout().addWidget(widget.slider_cluster)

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

    widget.lbl_baseline_sim = QLabel("")
    box_params.layout().addWidget(widget.lbl_baseline_sim)
    widget.slider_baseline_sim = QSlider(Qt.Horizontal)
    widget.slider_baseline_sim.setRange(10, 60)
    widget.slider_baseline_sim.setValue(int(round(widget.baseline_match_similarity * 100)))
    widget.slider_baseline_sim.valueChanged.connect(widget.on_baseline_sim_slider_changed)
    box_params.layout().addWidget(widget.slider_baseline_sim)

    gui.separator(box_params)
    widget.spin_min_articles_box = gui.spin(
        box_params,
        widget,
        "min_articles",
        1,
        100,
        step=1,
        label="Min articles per theme:",
        callback=widget.on_manual_param_changed,
    )
    widget.spin_min_sources_box = gui.spin(
        box_params,
        widget,
        "min_sources",
        1,
        50,
        step=1,
        label="Min unique sources:",
        callback=widget.on_manual_param_changed,
    )
    widget.spin_min_term_df_box = gui.spin(
        box_params,
        widget,
        "min_term_df",
        1,
        20,
        step=1,
        label="Min term docs in theme:",
        callback=widget.on_manual_param_changed,
    )

    gui.separator(box_params)
    widget.chk_passed = gui.checkBox(
        box_params,
        widget,
        "detect_passed",
        "Decaying / Passed Lifecycle",
        callback=widget.on_passed_toggled,
    )
    widget.spin_fade_days_box = gui.spin(
        box_params,
        widget,
        "half_life_days",
        1,
        30,
        step=1,
        label="Half-life (days):",
        callback=widget.on_manual_param_changed,
    )

    tree_btns = QHBoxLayout()
    widget.btn_expand_all = QPushButton("Expand All")
    widget.btn_expand_all.clicked.connect(widget.expand_all_themes)
    widget.btn_collapse_all = QPushButton("Collapse All")
    widget.btn_collapse_all.clicked.connect(widget.collapse_all_themes)
    tree_btns.addWidget(widget.btn_expand_all)
    tree_btns.addWidget(widget.btn_collapse_all)
    box_params.layout().addLayout(tree_btns)

    widget.sidebar_layout.addStretch(1)
    widget.main_h_layout.addWidget(widget.sidebar)

    widget.vis_area = QWidget()
    widget.vis_layout = QVBoxLayout()
    widget.vis_layout.setContentsMargins(0, 0, 34, 0)
    widget.vis_area.setLayout(widget.vis_layout)

    widget.theme_tree = QTreeWidget()
    widget.theme_tree.setColumnCount(8)
    widget.theme_tree.setHeaderLabels([
        "Theme / Article", "Status", "Articles", "Sources", "Novelty / Sim", "Awareness", "Top NER", "Top Terms"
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
    for col, width in enumerate((320, 110, 90, 75, 95, 95, 280, 260)):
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
