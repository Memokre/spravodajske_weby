from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QComboBox, QTreeWidget, QHeaderView, QAbstractItemView
)
from Orange.widgets import gui

from Addons.Czech_journals.widgets.common.style import build_card, style_combo, style_button_secondary
from Addons.Czech_journals.widgets.common.toggle_dropdown import BaseToggleDropdown
from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer


def build_article_similarity_ui(widget):
    widget.resize(1180, 700)
    if widget.controlArea.layout() is not None:
        widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar_layout.setSpacing(6)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(280)
    widget.sidebar.setMaximumWidth(315)

    box_setup, setup_layout = build_card("Method & Preset", widget.sidebar)
    widget.sidebar_layout.addWidget(box_setup)

    m_row = QHBoxLayout()
    lbl_m = QLabel("Method:")
    lbl_m.setMinimumWidth(54)
    m_row.addWidget(lbl_m)
    widget.combo_method = QComboBox()
    widget.combo_method.addItem("SimHash (Fast Copies)", "simhash")
    widget.combo_method.addItem("Shingle Verified (Jaccard + Contain)", "shingle")
    widget.combo_method.addItem("TF-IDF Cosine (Story Rewrites)", "tfidf")
    widget.combo_method.addItem("Embedding Cosine (MiniLM)", "embedding")
    style_combo(widget.combo_method)
    idx_m = widget.combo_method.findData(widget.similarity_method)
    if idx_m >= 0:
        widget.combo_method.setCurrentIndex(idx_m)
    widget.combo_method.currentIndexChanged.connect(widget.on_method_changed)
    m_row.addWidget(widget.combo_method, 1)
    setup_layout.addLayout(m_row)

    p_row = QHBoxLayout()
    lbl_p = QLabel("Preset:")
    lbl_p.setMinimumWidth(54)
    p_row.addWidget(lbl_p)
    widget.combo_preset = QComboBox()
    widget.combo_preset.addItems(["STRICT", "BALANCED", "LOOSE", "CUSTOM"])
    style_combo(widget.combo_preset)
    idx_p = widget.combo_preset.findText(widget.preset_name)
    if idx_p >= 0:
        widget.combo_preset.setCurrentIndex(idx_p)
    widget.combo_preset.currentTextChanged.connect(widget.on_preset_changed)
    p_row.addWidget(widget.combo_preset, 1)
    setup_layout.addLayout(p_row)

    box_fields, fields_layout = build_card("Compare Fields", widget.sidebar)
    widget.sidebar_layout.addWidget(box_fields)
    widget.fields_dropdown = BaseToggleDropdown(options=[], selected=[])
    widget.fields_dropdown.changed.connect(widget.on_fields_changed)
    fields_layout.addWidget(widget.fields_dropdown)

    box_matching, matching_layout = build_card(
        "Matching & Options",
        widget.sidebar,
        help_text=(
            "SimHash: fast 128-bit Hamming distance.\n"
            "Shingle Verified: checks 5-gram Jaccard + Containment (catches short briefs in long articles).\n"
            "TF-IDF Cosine: detects rewritten versions of the same story."
        ),
    )
    widget.sidebar_layout.addWidget(box_matching)

    widget.chk_simhash_prefilter = gui.checkBox(
        box_matching,
        widget,
        "shingle_simhash_prefilter",
        "Pre-filter with SimHash (runs before Jaccard)",
        callback=widget.on_simhash_prefilter_toggled,
    )
    widget.chk_simhash_prefilter.setToolTip(
        "Speeds up Shingle Verified on large corpora by skipping pairs above Max Bits before Jaccard/Containment.\n"
        "May miss short articles contained in much longer ones."
    )

    widget.panel_simhash = QWidget()
    sim_lay = QVBoxLayout(widget.panel_simhash)
    sim_lay.setContentsMargins(0, 0, 0, 0)
    sim_lay.setSpacing(4)
    widget.lbl_dist = QLabel("")
    sim_lay.addWidget(widget.lbl_dist)
    widget.slider_dist = QSlider(Qt.Horizontal)
    widget.slider_dist.setRange(0, 38)
    widget.slider_dist.setValue(widget.max_dist)
    widget.slider_dist.setTickPosition(QSlider.TicksBelow)
    widget.slider_dist.setTickInterval(4)
    widget.slider_dist.valueChanged.connect(widget.on_dist_slider_changed)
    sim_lay.addWidget(widget.slider_dist)
    widget.spin_lead_words = gui.spin(
        widget.panel_simhash,
        widget,
        "lead_words",
        50,
        500,
        step=25,
        label="SimHash lead words:",
        callback=widget.on_recompute_param_changed,
    )
    matching_layout.addWidget(widget.panel_simhash)

    widget.panel_shingle = QWidget()
    sh_lay = QVBoxLayout(widget.panel_shingle)
    sh_lay.setContentsMargins(0, 0, 0, 0)
    sh_lay.setSpacing(4)
    widget.lbl_jaccard = QLabel("")
    sh_lay.addWidget(widget.lbl_jaccard)
    widget.slider_jaccard = QSlider(Qt.Horizontal)
    widget.slider_jaccard.setRange(20, 90)
    widget.slider_jaccard.setValue(int(round(widget.jaccard_threshold * 100)))
    widget.slider_jaccard.valueChanged.connect(widget.on_jaccard_slider_changed)
    sh_lay.addWidget(widget.slider_jaccard)
    widget.lbl_containment = QLabel("")
    sh_lay.addWidget(widget.lbl_containment)
    widget.slider_containment = QSlider(Qt.Horizontal)
    widget.slider_containment.setRange(30, 95)
    widget.slider_containment.setValue(int(round(widget.containment_threshold * 100)))
    widget.slider_containment.valueChanged.connect(widget.on_containment_slider_changed)
    sh_lay.addWidget(widget.slider_containment)
    matching_layout.addWidget(widget.panel_shingle)

    widget.panel_tfidf = QWidget()
    tf_lay = QVBoxLayout(widget.panel_tfidf)
    tf_lay.setContentsMargins(0, 0, 0, 0)
    tf_lay.setSpacing(4)
    widget.lbl_tfidf = QLabel("")
    tf_lay.addWidget(widget.lbl_tfidf)
    widget.slider_tfidf = QSlider(Qt.Horizontal)
    widget.slider_tfidf.setRange(25, 90)
    widget.slider_tfidf.setValue(int(round(widget.tfidf_threshold * 100)))
    widget.slider_tfidf.valueChanged.connect(widget.on_tfidf_slider_changed)
    tf_lay.addWidget(widget.slider_tfidf)
    matching_layout.addWidget(widget.panel_tfidf)

    widget.panel_embedding = QWidget()
    em_lay = QVBoxLayout(widget.panel_embedding)
    em_lay.setContentsMargins(0, 0, 0, 0)
    em_lay.setSpacing(4)
    widget.lbl_embedding = QLabel("")
    em_lay.addWidget(widget.lbl_embedding)
    widget.slider_embedding = QSlider(Qt.Horizontal)
    widget.slider_embedding.setRange(40, 98)
    widget.slider_embedding.setValue(int(round(widget.embedding_threshold * 100)))
    widget.slider_embedding.valueChanged.connect(widget.on_embedding_slider_changed)
    em_lay.addWidget(widget.slider_embedding)
    matching_layout.addWidget(widget.panel_embedding)

    gui.separator(box_matching)
    c_row = QHBoxLayout()
    lbl_c = QLabel("Canonical article:")
    c_row.addWidget(lbl_c)
    widget.combo_canonical = QComboBox()
    widget.combo_canonical.addItem("Oldest", "oldest")
    widget.combo_canonical.addItem("Newest", "newest")
    widget.combo_canonical.addItem("Longest", "longest")
    widget.combo_canonical.addItem("Shortest", "shortest")
    style_combo(widget.combo_canonical)
    idx_c = widget.combo_canonical.findData(widget.canonical_mode)
    if idx_c >= 0:
        widget.combo_canonical.setCurrentIndex(idx_c)
    widget.combo_canonical.currentIndexChanged.connect(widget.on_canonical_mode_changed)
    c_row.addWidget(widget.combo_canonical, 1)
    matching_layout.addLayout(c_row)
    gui.spin(
        box_matching,
        widget,
        "min_cluster_size",
        2,
        100,
        step=1,
        label="Min articles in folder:",
        callback=widget.on_recluster_param_changed,
    )
    gui.checkBox(
        box_matching,
        widget,
        "cross_source_only",
        "Cross-source duplicates only",
        callback=widget.on_recluster_param_changed,
    )
    gui.checkBox(
        box_matching,
        widget,
        "omit_same_authors",
        "Unique authors only",
        callback=widget.on_recluster_param_changed,
    )
    gui.checkBox(
        box_matching,
        widget,
        "unique_co_authors",
        "Unique co-authors only",
        callback=widget.on_recluster_param_changed,
    )

    tree_btns = QHBoxLayout()
    tree_btns.setContentsMargins(0, 4, 0, 0)
    tree_btns.setSpacing(6)
    widget.btn_expand_all = QPushButton("Expand All")
    style_button_secondary(widget.btn_expand_all, font_size=11)
    widget.btn_expand_all.setMinimumHeight(28)
    widget.btn_expand_all.clicked.connect(widget.expand_all_folders)
    widget.btn_collapse_all = QPushButton("Collapse All")
    style_button_secondary(widget.btn_collapse_all, font_size=11)
    widget.btn_collapse_all.setMinimumHeight(28)
    widget.btn_collapse_all.clicked.connect(widget.collapse_all_folders)
    tree_btns.addWidget(widget.btn_expand_all)
    tree_btns.addWidget(widget.btn_collapse_all)
    matching_layout.addLayout(tree_btns)

    widget.btn_apply = widget.build_action_button("Recalculate")
    widget.btn_apply.clicked.connect(widget.on_apply_clicked)
    widget.sidebar_layout.addWidget(widget.btn_apply)

    widget.sidebar_layout.addStretch(1)
    widget.main_h_layout.addWidget(widget.sidebar)

    widget.vis_area = QWidget()
    widget.vis_layout = QVBoxLayout()
    widget.vis_layout.setContentsMargins(0, 0, 34, 0)
    widget.vis_area.setLayout(widget.vis_layout)

    widget.folder_tree = QTreeWidget()
    widget.folder_tree.setColumnCount(6)
    widget.folder_tree.setHeaderLabels(["Folder / Article", "Articles", "Source", "Author", "Date", "Bits"])
    widget.folder_tree.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.folder_tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
    widget.folder_tree.setAlternatingRowColors(True)
    widget.folder_tree.setUniformRowHeights(False)
    widget.folder_tree.setWordWrap(True)

    header = widget.folder_tree.header()
    header.setSectionResizeMode(QHeaderView.Interactive)
    header.setStretchLastSection(False)
    for col, width in enumerate((340, 75, 115, 140, 125, 115)):
        widget.folder_tree.setColumnWidth(col, width)
    widget.folder_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    header.setSectionsClickable(True)
    header.setSortIndicatorShown(True)
    header.setSortIndicator(widget._folder_sort_col, widget._folder_sort_order)
    header.sectionClicked.connect(widget.on_header_clicked)

    widget.folder_tree.itemSelectionChanged.connect(widget.on_tree_selection_changed)
    widget.folder_tree.itemClicked.connect(widget.on_tree_item_clicked)
    widget.vis_layout.addWidget(widget.folder_tree)

    widget.drawer = UniversalDrawer(widget.vis_area)
    widget.drawer.hide()

    widget.main_h_layout.addWidget(widget.vis_area, stretch=1)
