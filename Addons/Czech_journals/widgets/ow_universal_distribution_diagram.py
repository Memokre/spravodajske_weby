import random
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget,
    QListWidgetItem, QLabel, QSizePolicy, QScrollArea, QRadioButton,
    QComboBox, QSpinBox
)
from AnyQt.QtCore import Qt, QTimer
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input
from Orange.widgets.settings import Setting

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    from Orange.data import Table as Corpus

from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer
from .universal_distribution_diagram.distribution_diagram import UniversalDistributionDiagram
from .universal_distribution_diagram.data_adapter import (
    detect_corpus_variables,
    get_available_targets,
    get_inst_val,
    extract_topics,
    extract_polarity,
    extract_emotion,
    extract_ner
)

class VisContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 30, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'drawer') and self.drawer.isVisible():
            w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
            self.drawer.setGeometry(self.width() - w, 0, w, self.height())
            self.drawer.raise_()

class OWUniversalDistributionDiagram(OWWidget):
    name = "Universal Distribution Diagram"
    help = "widgets/universal_distribution_diagram"
    description = "Visualizes topic, sentiment, emotion, and entity distributions as a stylish stacked bar."
    icon = "icons/distribution_diagram.svg"
    priority = 70
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    view_mode = Setting("CORPUS")
    target_type = Setting("TOPICS")
    sentiment_submode = Setting("PROBABILITIES")
    ner_submode = Setting("CATEGORIES")
    ner_top_n = Setting(10)
    ner_filter = Setting("ALL")

    class Inputs:
        data = Input("Corpus", Corpus)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.v_info = {}
        self.available_targets = []

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(250)
        self._debounce_timer.timeout.connect(self.render_visualization)

        self.resize(1150, 620)

        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(260)
        self.sidebar.setMaximumWidth(340)

        box_mode = gui.widgetBox(self.sidebar, "View Mode")
        hbox_mode = gui.hBox(box_mode)
        self.radio_corpus = QRadioButton("CORPUS Level")
        self.radio_article = QRadioButton("ARTICLE Level")
        if self.view_mode == "CORPUS":
            self.radio_corpus.setChecked(True)
        else:
            self.radio_article.setChecked(True)
        self.radio_corpus.toggled.connect(self.on_mode_changed)
        hbox_mode.layout().addWidget(self.radio_corpus)
        hbox_mode.layout().addWidget(self.radio_article)

        box_target = gui.widgetBox(self.sidebar, "Distribution Target")
        self.combo_target = QComboBox()
        self.combo_target.setStyleSheet("""
            QComboBox {
                padding: 6px;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                background: white;
                font-weight: bold;
                color: #1e293b;
            }
        """)
        self.combo_target.currentIndexChanged.connect(self.on_target_changed)
        box_target.layout().addWidget(self.combo_target)

        self.box_sentiment_opts = gui.widgetBox(self.sidebar, "Sentiment Options")
        hbox_sent = gui.hBox(self.box_sentiment_opts)
        self.radio_sent_prob = QRadioButton("Average Probs")
        self.radio_sent_dom = QRadioButton("Dominant Class")
        if self.sentiment_submode == "PROBABILITIES":
            self.radio_sent_prob.setChecked(True)
        else:
            self.radio_sent_dom.setChecked(True)
        self.radio_sent_prob.toggled.connect(self.on_sentiment_submode_changed)
        hbox_sent.layout().addWidget(self.radio_sent_prob)
        hbox_sent.layout().addWidget(self.radio_sent_dom)

        self.box_ner_opts = gui.widgetBox(self.sidebar, "NER Options")
        hbox_ner_mode = gui.hBox(self.box_ner_opts)
        self.radio_ner_cats = QRadioButton("Categories")
        self.radio_ner_entities = QRadioButton("Top Entities")
        if self.ner_submode == "CATEGORIES":
            self.radio_ner_cats.setChecked(True)
        else:
            self.radio_ner_entities.setChecked(True)
        self.radio_ner_cats.toggled.connect(self.on_ner_submode_changed)
        hbox_ner_mode.layout().addWidget(self.radio_ner_cats)
        hbox_ner_mode.layout().addWidget(self.radio_ner_entities)

        self.ner_extra_widget = QWidget()
        ner_extra_layout = QVBoxLayout(self.ner_extra_widget)
        ner_extra_layout.setContentsMargins(0, 4, 0, 0)
        ner_extra_layout.setSpacing(4)

        hbox_top_n = QHBoxLayout()
        lbl_top_n = QLabel("Top N:")
        lbl_top_n.setStyleSheet("font-weight: normal; color: #475569;")
        self.spin_top_n = QSpinBox()
        self.spin_top_n.setRange(3, 30)
        self.spin_top_n.setValue(self.ner_top_n)
        self.spin_top_n.valueChanged.connect(self.on_ner_params_changed)
        hbox_top_n.addWidget(lbl_top_n)
        hbox_top_n.addWidget(self.spin_top_n)
        ner_extra_layout.addLayout(hbox_top_n)

        hbox_filter = QHBoxLayout()
        lbl_filter = QLabel("Filter:")
        lbl_filter.setStyleSheet("font-weight: normal; color: #475569;")
        self.combo_ner_filter = QComboBox()
        self.combo_ner_filter.addItem("All Categories", "ALL")
        self.combo_ner_filter.addItem("Persons (PER)", "Person")
        self.combo_ner_filter.addItem("Organizations (ORG)", "Organization")
        self.combo_ner_filter.addItem("Locations (LOC)", "Location")
        self.combo_ner_filter.addItem("Misc (MISC)", "Misc")
        filter_idx = self.combo_ner_filter.findData(self.ner_filter)
        if filter_idx >= 0:
            self.combo_ner_filter.setCurrentIndex(filter_idx)
        self.combo_ner_filter.currentIndexChanged.connect(self.on_ner_params_changed)
        hbox_filter.addWidget(lbl_filter)
        hbox_filter.addWidget(self.combo_ner_filter)
        ner_extra_layout.addLayout(hbox_filter)

        self.box_ner_opts.layout().addWidget(self.ner_extra_widget)

        self.btn_random = QPushButton("Choose Random Article")
        self.btn_random.setStyleSheet("""
            QPushButton {
                background-color: #3B82F6;
                color: white;
                font-size: 10pt;
                font-weight: bold;
                padding: 10px;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #2563EB;
            }
            QPushButton:pressed {
                background-color: #1D4ED8;
            }
            QPushButton:disabled {
                background-color: #94a3b8;
                color: #f8fafc;
            }
        """)
        self.btn_random.setCursor(Qt.PointingHandCursor)
        self.btn_random.clicked.connect(self.select_random)
        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.sidebar_layout.addWidget(self.btn_random)

        self.article_list = QListWidget()
        self.article_list.setSpacing(2)
        self.article_list.setStyleSheet("""
            QListWidget::item {
                padding: 5px;
                border-bottom: 1px solid #e5e7eb;
            }
            QListWidget::item:selected {
                background-color: #e0e7ff;
                color: #3730a3;
                font-weight: bold;
            }
        """)
        self.article_list.currentRowChanged.connect(self.on_article_selected)
        self.article_list.setEnabled(self.view_mode == "ARTICLE")
        self.sidebar_layout.addWidget(self.article_list)

        self.vis_area = VisContainer()
        self.vis_layout = self.vis_area.layout

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.NoFrame)
        self.scroll_area.setStyleSheet("background-color: transparent;")

        self.diagram = UniversalDistributionDiagram()
        self.diagram.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.diagram.setMinimumWidth(400)
        self.scroll_area.setWidget(self.diagram)
        self.vis_layout.addWidget(self.scroll_area)

        self.lbl_empty = QLabel("Connect a Corpus to visualize distributions.")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #9ca3af; font-size: 14pt;")
        self.vis_layout.addWidget(self.lbl_empty)

        self.drawer = UniversalDrawer(self.vis_area)
        self.vis_area.drawer = self.drawer

        self.main_h_layout.addWidget(self.sidebar, stretch=1)
        self.main_h_layout.addWidget(self.vis_area, stretch=3)

        self.scroll_area.hide()
        self.drawer.hide()
        self.update_subcontrols_visibility()

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        self.article_list.clear()
        self.drawer.hide()
        self.v_info = detect_corpus_variables(self.corpus)
        self.available_targets = get_available_targets(self.v_info)

        self.combo_target.blockSignals(True)
        self.combo_target.clear()
        selected_idx = 0
        for i, (key, label) in enumerate(self.available_targets):
            self.combo_target.addItem(label, key)
            if key == self.target_type:
                selected_idx = i
        if self.available_targets:
            self.combo_target.setCurrentIndex(selected_idx)
            self.target_type = self.available_targets[selected_idx][0]
        self.combo_target.blockSignals(False)

        if not self.corpus or len(self.corpus) == 0:
            self.scroll_area.hide()
            self.lbl_empty.setText("Connect a Corpus to visualize distributions.")
            self.lbl_empty.show()
            self.update_subcontrols_visibility()
            return

        if not self.available_targets:
            self.scroll_area.hide()
            self.lbl_empty.setText("No supported distribution features found in Corpus (Topics, Sentiment, or NER).")
            self.lbl_empty.show()
            self.update_subcontrols_visibility()
            return

        var_title = self.v_info.get("title")
        for i in range(len(self.corpus)):
            inst = self.corpus[i]
            val = get_inst_val(inst, var_title)
            title = str(val) if val else f"Article {i+1}"
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, i)
            self.article_list.addItem(item)

        self.update_subcontrols_visibility()

        if self.view_mode == "CORPUS":
            self.render_visualization()
        else:
            self.select_random()

    def update_subcontrols_visibility(self):
        is_sentiment = self.target_type in ("POLARITY", "EMOTION")
        is_ner = self.target_type == "NER"
        is_corpus = self.view_mode == "CORPUS"

        self.box_sentiment_opts.setVisible(is_sentiment and is_corpus)
        self.box_ner_opts.setVisible(is_ner)
        self.ner_extra_widget.setVisible(self.ner_submode == "TOP_ENTITIES")

    def on_mode_changed(self):
        self.view_mode = "CORPUS" if self.radio_corpus.isChecked() else "ARTICLE"
        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.article_list.setEnabled(self.view_mode == "ARTICLE")
        self.update_subcontrols_visibility()
        if self.view_mode == "CORPUS":
            self.drawer.hide()
            self.render_visualization()
        else:
            if self.article_list.currentRow() >= 0:
                self.on_article_selected(self.article_list.currentRow())
            else:
                self.select_random()

    def on_target_changed(self, idx):
        if idx < 0:
            return
        self.target_type = self.combo_target.currentData()
        self.update_subcontrols_visibility()
        self.render_visualization()

    def on_sentiment_submode_changed(self):
        self.sentiment_submode = "PROBABILITIES" if self.radio_sent_prob.isChecked() else "DOMINANT"
        self._debounce_timer.start()

    def on_ner_submode_changed(self):
        self.ner_submode = "CATEGORIES" if self.radio_ner_cats.isChecked() else "TOP_ENTITIES"
        self.update_subcontrols_visibility()
        self._debounce_timer.start()

    def on_ner_params_changed(self):
        self.ner_top_n = self.spin_top_n.value()
        self.ner_filter = self.combo_ner_filter.currentData()
        self._debounce_timer.start()

    def select_random(self):
        if self.article_list.count() > 0:
            idx = random.randint(0, self.article_list.count() - 1)
            self.article_list.setCurrentRow(idx)

    def on_article_selected(self, row):
        if not self.corpus or row < 0 or self.view_mode == "CORPUS":
            return
        item = self.article_list.item(row)
        corpus_idx = item.data(Qt.UserRole)
        inst = self.corpus[corpus_idx]
        title = item.text()

        self.drawer.render_from_corpus(
            inst,
            self.v_info.get("title"),
            self.v_info.get("source"),
            self.v_info.get("author"),
            self.v_info.get("date"),
            self.v_info.get("body"),
            title
        )
        self.drawer.show()
        self.drawer.update_geometry()
        self.render_visualization(inst, title)

    def render_visualization(self, inst=None, title=None):
        if not self.corpus or len(self.corpus) == 0:
            self.scroll_area.hide()
            self.lbl_empty.setText("No data available.")
            self.lbl_empty.show()
            return

        if not self.available_targets:
            self.scroll_area.hide()
            self.lbl_empty.setText("No supported distribution features found.")
            self.lbl_empty.show()
            return

        if self.view_mode == "ARTICLE" and inst is None:
            cur_row = self.article_list.currentRow()
            if cur_row >= 0:
                item = self.article_list.item(cur_row)
                corpus_idx = item.data(Qt.UserRole)
                inst = self.corpus[corpus_idx]
                title = item.text()
            else:
                self.scroll_area.hide()
                self.lbl_empty.setText("No article selected.")
                self.lbl_empty.show()
                return

        segments = []
        heading = ""

        if self.target_type == "TOPICS":
            segments = extract_topics(self.corpus, self.v_info, self.view_mode, inst)
            heading = title if self.view_mode == "ARTICLE" else "Corpus Topic Distribution"
        elif self.target_type == "POLARITY":
            segments = extract_polarity(self.corpus, self.v_info, self.view_mode, self.sentiment_submode, inst)
            heading = title if self.view_mode == "ARTICLE" else f"Corpus Polarity ({'Average' if self.sentiment_submode == 'PROBABILITIES' else 'Dominant'})"
        elif self.target_type == "EMOTION":
            segments = extract_emotion(self.corpus, self.v_info, self.view_mode, self.sentiment_submode, inst)
            heading = title if self.view_mode == "ARTICLE" else f"Corpus Emotion ({'Average' if self.sentiment_submode == 'PROBABILITIES' else 'Dominant'})"
        elif self.target_type == "NER":
            segments = extract_ner(self.corpus, self.v_info, self.view_mode, self.ner_submode, self.ner_top_n, self.ner_filter, inst)
            ner_mode_label = "Categories" if self.ner_submode == "CATEGORIES" else f"Top {self.ner_top_n} Entities"
            heading = title if self.view_mode == "ARTICLE" else f"Corpus NER ({ner_mode_label})"

        if not segments:
            self.scroll_area.hide()
            self.lbl_empty.setText("No distribution data available for current selection.")
            self.lbl_empty.show()
        else:
            self.lbl_empty.hide()
            self.diagram.set_data(heading, segments)
            self.scroll_area.show()
