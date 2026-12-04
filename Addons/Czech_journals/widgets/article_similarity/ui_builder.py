from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QTreeWidget, QHeaderView, QAbstractItemView
)
from Orange.widgets import gui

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
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(290)
    widget.sidebar.setMaximumWidth(330)

    box_fields = gui.widgetBox(widget.sidebar, "Compare Fields")
    widget.fields_dropdown = BaseToggleDropdown(options=[], selected=[])
    widget.fields_dropdown.changed.connect(widget.on_fields_changed)
    box_fields.layout().addWidget(widget.fields_dropdown)

    box_matching = gui.widgetBox(widget.sidebar, "Matching & Options")

    widget.lbl_dist = QLabel("")
    box_matching.layout().addWidget(widget.lbl_dist)
    widget.slider_dist = QSlider(Qt.Horizontal)
    widget.slider_dist.setRange(0, 38)
    widget.slider_dist.setValue(widget.max_dist)
    widget.slider_dist.setTickPosition(QSlider.TicksBelow)
    widget.slider_dist.setTickInterval(4)
    widget.slider_dist.valueChanged.connect(widget.on_dist_slider_changed)
    box_matching.layout().addWidget(widget.slider_dist)

    gui.separator(box_matching)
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
    gui.spin(
        box_matching,
        widget,
        "lead_words",
        50,
        500,
        step=25,
        label="Lead words:",
        callback=widget.on_recompute_param_changed,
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
    widget.btn_expand_all = QPushButton("Expand All")
    widget.btn_expand_all.clicked.connect(widget.expand_all_folders)
    widget.btn_collapse_all = QPushButton("Collapse All")
    widget.btn_collapse_all.clicked.connect(widget.collapse_all_folders)
    tree_btns.addWidget(widget.btn_expand_all)
    tree_btns.addWidget(widget.btn_collapse_all)
    box_matching.layout().addLayout(tree_btns)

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
    header.setSectionResizeMode(0, QHeaderView.Stretch)
    header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
    header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
    header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
    header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
    header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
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
