from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget,
    QLabel, QRadioButton, QComboBox, QSpinBox, QSizePolicy
)
from AnyQt.QtCore import Qt
from Orange.widgets import gui
from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer
from .distribution_diagram import UniversalDistributionDiagram
from Addons.Czech_journals.widgets.common.style import P, hover_color, build_card, style_combo
from Addons.Czech_journals.widgets.common.toggle_dropdown import BaseToggleDropdown


def build_distribution_ui(widget, vis_container_cls):
    widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)
    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(275)
    widget.sidebar.setMaximumWidth(310)

    box_mode, _ = build_card("View Mode", widget.sidebar)
    widget.sidebar_layout.addWidget(box_mode)
    hbox_mode = gui.hBox(box_mode)
    widget.radio_corpus = QRadioButton("CORPUS Level")
    widget.radio_article = QRadioButton("ARTICLE Level")
    if widget.view_mode == "CORPUS":
        widget.radio_corpus.setChecked(True)
    else:
        widget.radio_article.setChecked(True)
    widget.radio_corpus.toggled.connect(widget.on_mode_changed)
    hbox_mode.layout().addWidget(widget.radio_corpus)
    hbox_mode.layout().addWidget(widget.radio_article)

    box_target, target_layout = build_card("Distribution Target", widget.sidebar)
    widget.sidebar_layout.addWidget(box_target)
    widget.combo_target = QComboBox()
    style_combo(widget.combo_target)
    widget.combo_target.currentIndexChanged.connect(widget.on_target_changed)
    target_layout.addWidget(widget.combo_target)

    widget.custom_col_widget = QWidget()
    custom_col_layout = QHBoxLayout(widget.custom_col_widget)
    custom_col_layout.setContentsMargins(0, 4, 0, 0)
    lbl_custom_col = QLabel("Column:")
    lbl_custom_col.setStyleSheet(f"font-weight: normal; color: {P.SLATE_500};")
    widget.combo_custom_col = QComboBox()
    style_combo(widget.combo_custom_col)
    widget.combo_custom_col.currentIndexChanged.connect(widget.on_custom_col_changed)
    custom_col_layout.addWidget(lbl_custom_col)
    custom_col_layout.addWidget(widget.combo_custom_col, 1)
    widget.custom_col_widget.hide()
    target_layout.addWidget(widget.custom_col_widget)

    widget.box_sentiment_opts, _ = build_card("Sentiment Options", widget.sidebar)
    widget.sidebar_layout.addWidget(widget.box_sentiment_opts)
    hbox_sent = gui.hBox(widget.box_sentiment_opts)
    widget.radio_sent_prob = QRadioButton("Average Probs")
    widget.radio_sent_dom = QRadioButton("Dominant Class")
    if widget.sentiment_submode == "PROBABILITIES":
        widget.radio_sent_prob.setChecked(True)
    else:
        widget.radio_sent_dom.setChecked(True)
    widget.radio_sent_prob.toggled.connect(widget.on_sentiment_submode_changed)
    hbox_sent.layout().addWidget(widget.radio_sent_prob)
    hbox_sent.layout().addWidget(widget.radio_sent_dom)

    widget.box_ner_opts, _ = build_card("NER Options", widget.sidebar)
    widget.sidebar_layout.addWidget(widget.box_ner_opts)
    hbox_ner_mode = gui.hBox(widget.box_ner_opts)
    widget.radio_ner_cats = QRadioButton("Categories")
    widget.radio_ner_entities = QRadioButton("Top Entities")
    if widget.ner_submode == "CATEGORIES":
        widget.radio_ner_cats.setChecked(True)
    else:
        widget.radio_ner_entities.setChecked(True)
    widget.radio_ner_cats.toggled.connect(widget.on_ner_submode_changed)
    hbox_ner_mode.layout().addWidget(widget.radio_ner_cats)
    hbox_ner_mode.layout().addWidget(widget.radio_ner_entities)

    widget.ner_extra_widget = QWidget()
    ner_extra_layout = QVBoxLayout(widget.ner_extra_widget)
    ner_extra_layout.setContentsMargins(0, 4, 0, 0)
    ner_extra_layout.setSpacing(4)

    hbox_top_n = QHBoxLayout()
    lbl_top_n = QLabel("Top N:")
    lbl_top_n.setStyleSheet(f"font-weight: normal; color: {P.SLATE_500};")
    widget.spin_top_n = QSpinBox()
    widget.spin_top_n.setRange(3, 10000)
    widget.spin_top_n.setValue(widget.ner_top_n)
    widget.spin_top_n.valueChanged.connect(widget.on_ner_params_changed)
    hbox_top_n.addWidget(lbl_top_n)
    hbox_top_n.addWidget(widget.spin_top_n)
    ner_extra_layout.addLayout(hbox_top_n)

    hbox_filter = QHBoxLayout()
    lbl_filter = QLabel("Filter:")
    lbl_filter.setStyleSheet(f"font-weight: normal; color: {P.SLATE_500};")
    widget.ner_filter_dropdown = BaseToggleDropdown(
        options=["Person", "Organization", "Location", "Misc"],
        selected=list(widget.ner_filter_cats),
    )
    widget.ner_filter_dropdown.changed.connect(widget.on_ner_filter_changed)
    hbox_filter.addWidget(lbl_filter)
    hbox_filter.addWidget(widget.ner_filter_dropdown, 1)
    ner_extra_layout.addLayout(hbox_filter)

    widget.chk_minimise_other = gui.checkBox(
        widget.ner_extra_widget,
        widget,
        "ner_minimise_other",
        label="Minimise Other (max 10%)",
        callback=widget.on_minimise_other_toggled,
    )
    widget.chk_minimise_other.setToolTip(
        "Visually caps the 'Other' slice at 10% so top entities are easier to see and click.\n"
        "Hover tooltips and exported tables still show true shares."
    )

    widget.box_ner_opts.layout().addWidget(widget.ner_extra_widget)

    widget.btn_random = QPushButton("Choose Random Article")
    widget.btn_random.setStyleSheet(f"""
        QPushButton {{
            background-color: {P.INFO};
            color: white;
            font-size: 10pt;
            font-weight: bold;
            padding: 10px;
            border: none;
            border-radius: 6px;
        }}
        QPushButton:hover {{
            background-color: {hover_color(P.INFO)};
        }}
        QPushButton:pressed {{
            background-color: {hover_color(P.INFO, 0.24)};
        }}
        QPushButton:disabled {{
            background-color: {P.SLATE_300};
            color: {P.SLATE_100};
        }}
    """)
    widget.btn_random.setCursor(Qt.PointingHandCursor)
    widget.btn_random.clicked.connect(widget.select_random)
    widget.btn_random.setEnabled(widget.view_mode == "ARTICLE")
    widget.sidebar_layout.addWidget(widget.btn_random)

    widget.article_list = QListWidget()
    widget.article_list.setSpacing(2)
    widget.article_list.setStyleSheet(f"""
        QListWidget::item {{
            padding: 5px;
            border-bottom: 1px solid {P.SLATE_200};
        }}
        QListWidget::item:selected {{
            background-color: {P.TAG_PER_BG};
            color: {P.INDIGO_800};
            font-weight: bold;
        }}
    """)
    widget.article_list.currentRowChanged.connect(widget.on_article_selected)
    widget.article_list.setEnabled(widget.view_mode == "ARTICLE")
    widget.sidebar_layout.addWidget(widget.article_list)

    widget.vis_area = vis_container_cls()
    widget.vis_layout = widget.vis_area.layout

    widget.diagram = UniversalDistributionDiagram()
    widget.diagram.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    widget.diagram.setMinimumWidth(400)
    widget.vis_layout.addWidget(widget.diagram)
    widget.scroll_area = widget.diagram

    widget.lbl_empty = QLabel("Connect a Corpus to visualize distributions.")
    widget.lbl_empty.setAlignment(Qt.AlignCenter)
    widget.lbl_empty.setStyleSheet(f"color: {P.SLATE_300}; font-size: 14pt;")
    widget.vis_layout.addWidget(widget.lbl_empty)

    widget.drawer = UniversalDrawer(widget.vis_area)
    widget.vis_area.drawer = widget.drawer

    widget.main_h_layout.addWidget(widget.sidebar, stretch=1)
    widget.main_h_layout.addWidget(widget.vis_area, stretch=3)

    widget.scroll_area.hide()
    widget.drawer.hide()
