import calendar
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QDateEdit, QStackedWidget, QPushButton,
    QLineEdit, QListWidget, QListWidgetItem
)
from AnyQt.QtCore import QDate, Qt, pyqtSignal
from Orange.widgets import gui
from Addons.Czech_journals.widgets.database_insights.toggle_dropdown import ToggleDropdown
from Addons.Czech_journals.widgets.common.style import style_button_primary, style_button_info, style_button_utility, P


class SearchableChecklist(QWidget):
    changed = pyqtSignal(list)

    def __init__(self, title, parent=None, toggle_master=None, toggle_setting=None, toggle_callback=None):
        super().__init__(parent)
        self._updating = False
        self._options = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        hdr = QHBoxLayout()
        hdr.setSpacing(4)
        self.chk_enabled = None
        if toggle_master is not None and toggle_setting:
            self.chk_enabled = gui.checkBox(
                None,
                toggle_master,
                toggle_setting,
                "",
                callback=toggle_callback,
            )
            hdr.addWidget(self.chk_enabled)
        self.lbl_title = QLabel(f"<b>{title}</b>")
        self.lbl_count = QLabel("0 / 0")
        self.lbl_count.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px;")
        self.btn_all = QPushButton("All")
        self.btn_all.setFixedHeight(20)
        self.btn_all.clicked.connect(lambda: self._set_all(True))
        self.btn_none = QPushButton("None")
        self.btn_none.setFixedHeight(20)
        self.btn_none.clicked.connect(lambda: self._set_all(False))
        hdr.addWidget(self.lbl_title)
        hdr.addWidget(self.lbl_count)
        hdr.addStretch()
        hdr.addWidget(self.btn_all)
        hdr.addWidget(self.btn_none)
        layout.addLayout(hdr)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(f"Filter {title.lower()}...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self._apply_filter)
        layout.addWidget(self.search_edit)

        self.list_widget = QListWidget()
        self.list_widget.setMinimumHeight(145)
        self.list_widget.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.list_widget)

    def set_options(self, options, selected=None):
        self._updating = True
        self._options = list(options or [])
        sel_set = set(selected) if selected is not None else {k for k, _ in self._options}
        self.list_widget.clear()
        for key, label in self._options:
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setData(Qt.UserRole, key)
            item.setCheckState(Qt.Checked if key in sel_set else Qt.Unchecked)
            self.list_widget.addItem(item)
        self._updating = False
        self._apply_filter(self.search_edit.text())
        self._update_count()

    def _apply_filter(self, text):
        q = (text or "").strip().lower()
        for i in range(self.list_widget.count()):
            it = self.list_widget.item(i)
            key = str(it.data(Qt.UserRole) or "").lower()
            lbl = it.text().lower()
            it.setHidden(bool(q) and (q not in key) and (q not in lbl))

    def _set_all(self, checked):
        self._updating = True
        state = Qt.Checked if checked else Qt.Unchecked
        for i in range(self.list_widget.count()):
            self.list_widget.item(i).setCheckState(state)
        self._updating = False
        self._update_count()
        self.changed.emit(self.get_selected())

    def _on_item_changed(self, _item):
        if self._updating:
            return
        self._update_count()
        self.changed.emit(self.get_selected())

    def _update_count(self):
        total = self.list_widget.count()
        checked = sum(1 for i in range(total) if self.list_widget.item(i).checkState() == Qt.Checked)
        self.lbl_count.setText(f"{checked}/{total}")

    def get_selected(self):
        return [
            self.list_widget.item(i).data(Qt.UserRole)
            for i in range(self.list_widget.count())
            if self.list_widget.item(i).checkState() == Qt.Checked
        ]

    def total_count(self):
        return self.list_widget.count()

    def set_filtering_enabled(self, enabled):
        self.lbl_title.setEnabled(enabled)
        self.lbl_count.setEnabled(enabled)
        self.btn_all.setEnabled(enabled)
        self.btn_none.setEnabled(enabled)
        self.search_edit.setEnabled(enabled)
        self.list_widget.setEnabled(enabled)


def build_export_tab_ui(tab):
    layout = QVBoxLayout()
    layout.setContentsMargins(10, 10, 10, 10)
    layout.setSpacing(10)
    tab.setLayout(layout)

    box_table_sel = gui.widgetBox(tab, "Database Table Selection")
    tab.combo_table = gui.comboBox(
        box_table_sel,
        tab.main,
        "db_selected_table",
        items=["Articles (articles)", "Stanza Lemma Cache (stanza_cache)", "Model Predictions Cache (model_cache)"],
        callback=tab.on_table_changed,
    )

    tab.table_stack = QStackedWidget()
    layout.addWidget(tab.table_stack)

    tab.table_stack.addWidget(_build_articles_panel(tab))
    tab.table_stack.addWidget(_build_stanza_panel(tab))
    tab.table_stack.addWidget(_build_model_panel(tab))


def _build_articles_panel(tab):
    p_articles = QWidget()
    l_articles = QVBoxLayout(p_articles)
    l_articles.setContentsMargins(0, 0, 0, 0)
    l_articles.setSpacing(10)

    box_articles_filter = gui.widgetBox(p_articles, "Articles Filter & Output Options")

    a_row1 = QHBoxLayout()
    tab.chk_limit = gui.checkBox(
        None,
        tab.main,
        "db_limit_enabled",
        "Limit:",
        callback=tab.on_limit_toggle_changed,
    )
    a_row1.addWidget(tab.chk_limit)
    tab.spin_limit = gui.spin(None, tab.main, "db_limit", 1, 100000)
    a_row1.addWidget(tab.spin_limit)
    tab.combo_articles_limit_mode = gui.comboBox(
        None,
        tab.main,
        "db_articles_limit_mode",
        items=["Per Whole Corpus", "Per Source (Domain)", "Per Author"],
    )
    a_row1.addWidget(tab.combo_articles_limit_mode)
    a_row1.addSpacing(10)
    tab.chk_coauthors = gui.checkBox(
        None,
        tab.main,
        "db_allow_coauthors",
        "Allow co-authors",
    )
    a_row1.addWidget(tab.chk_coauthors)
    a_row1.addStretch()
    box_articles_filter.layout().addLayout(a_row1)

    filter_cols = QHBoxLayout()
    filter_cols.setSpacing(10)
    tab.list_domain = SearchableChecklist(
        "Domains",
        parent=tab,
        toggle_master=tab.main,
        toggle_setting="db_domains_enabled",
        toggle_callback=tab.on_domains_toggle_changed,
    )
    tab.list_domain.changed.connect(tab.on_domain_changed)
    tab.list_author = SearchableChecklist(
        "Authors",
        parent=tab,
        toggle_master=tab.main,
        toggle_setting="db_authors_enabled",
        toggle_callback=tab.on_authors_toggle_changed,
    )
    tab.list_author.changed.connect(tab.on_author_changed)
    filter_cols.addWidget(tab.list_domain, 1)
    filter_cols.addWidget(tab.list_author, 1)
    box_articles_filter.layout().addLayout(filter_cols)

    box_filter = gui.widgetBox(box_articles_filter)
    tab.chk_timeframe = gui.checkBox(
        box_filter,
        tab.main,
        "db_timeframe_enabled",
        "Timeframe Filter",
        callback=tab.on_timeframe_toggle_changed,
    )
    tab.combo_mode = gui.comboBox(
        box_filter,
        tab.main,
        "db_timeframe_mode",
        items=["All Data", "By Month", "Newer Than", "Older Than", "Custom Range", "Last X Days"],
        callback=tab.on_mode_changed,
    )

    tab.stack = QStackedWidget()
    box_filter.layout().addWidget(tab.stack)
    tab.stack.addWidget(QWidget())

    p_month = QWidget()
    l_month = QHBoxLayout(p_month)
    tab.spin_year = gui.spin(None, tab.main, "db_spin_year", 2020, 2030)
    tab.spin_year.valueChanged.connect(tab.refresh_export_ui)
    tab.combo_month = gui.comboBox(
        None,
        tab.main,
        "db_combo_month",
        items=[calendar.month_name[i] for i in range(1, 13)],
    )
    tab.combo_month.currentIndexChanged.connect(tab.refresh_export_ui)
    l_month.addWidget(QLabel("Year:"))
    l_month.addWidget(tab.spin_year)
    l_month.addWidget(QLabel("Month:"))
    l_month.addWidget(tab.combo_month)
    tab.stack.addWidget(p_month)

    p_newer = QWidget()
    l_newer = QHBoxLayout(p_newer)
    tab.date_newer = QDateEdit(calendarPopup=True)
    if tab.main.db_date_newer:
        tab.date_newer.setDate(QDate.fromString(tab.main.db_date_newer, Qt.ISODate))
    else:
        tab.date_newer.setDate(QDate.currentDate().addDays(-30))
    tab.date_newer.dateChanged.connect(tab.on_date_newer_changed)
    l_newer.addWidget(QLabel("Articles from:"))
    l_newer.addWidget(tab.date_newer)
    tab.stack.addWidget(p_newer)

    p_older = QWidget()
    l_older = QHBoxLayout(p_older)
    tab.date_older = QDateEdit(calendarPopup=True)
    if tab.main.db_date_older:
        tab.date_older.setDate(QDate.fromString(tab.main.db_date_older, Qt.ISODate))
    else:
        tab.date_older.setDate(QDate.currentDate())
    tab.date_older.dateChanged.connect(tab.on_date_older_changed)
    l_older.addWidget(QLabel("Articles until:"))
    l_older.addWidget(tab.date_older)
    tab.stack.addWidget(p_older)

    p_range = QWidget()
    l_range = QHBoxLayout(p_range)
    tab.date_from = QDateEdit(calendarPopup=True)
    tab.date_to = QDateEdit(calendarPopup=True)
    if tab.main.db_date_from:
        tab.date_from.setDate(QDate.fromString(tab.main.db_date_from, Qt.ISODate))
    else:
        tab.date_from.setDate(QDate.currentDate().addDays(-7))
    if tab.main.db_date_to:
        tab.date_to.setDate(QDate.fromString(tab.main.db_date_to, Qt.ISODate))
    else:
        tab.date_to.setDate(QDate.currentDate())
    tab.date_from.dateChanged.connect(tab.on_date_from_changed)
    tab.date_to.dateChanged.connect(tab.on_date_to_changed)
    l_range.addWidget(QLabel("From:"))
    l_range.addWidget(tab.date_from)
    l_range.addWidget(QLabel("To:"))
    l_range.addWidget(tab.date_to)
    tab.stack.addWidget(p_range)

    p_last_days = QWidget()
    l_last_days = QHBoxLayout(p_last_days)
    tab.spin_last_days = gui.spin(None, tab.main, "db_last_n_days", 1, 3650)
    tab.spin_last_days.valueChanged.connect(tab.refresh_export_ui)
    l_last_days.addWidget(QLabel("Last N Days:"))
    l_last_days.addWidget(tab.spin_last_days)
    tab.stack.addWidget(p_last_days)

    a_row2 = QHBoxLayout()
    a_row2.addWidget(QLabel("Sort Order:"))
    tab.combo_sort = gui.comboBox(
        None,
        tab.main,
        "db_sort_newest",
        items=["Newest First", "Oldest First"],
        sendSelectedValue=False,
    )
    a_row2.addWidget(tab.combo_sort)
    a_row2.addSpacing(15)
    a_row2.addWidget(QLabel("Cache Filter:"))
    tab.combo_cache = gui.comboBox(
        None,
        tab.main,
        "db_cache_filter",
        items=["Cached", "Uncached", "All"],
        callback=tab.refresh_export_ui,
    )
    a_row2.addWidget(tab.combo_cache)
    a_row2.addSpacing(15)
    tab.chk_simplified_schema = gui.checkBox(
        None,
        tab.main,
        "db_simplified_schema",
        "Use simplified schema",
    )
    a_row2.addWidget(tab.chk_simplified_schema)
    a_row2.addStretch()
    box_articles_filter.layout().addLayout(a_row2)

    l_articles.addStretch()

    btn_row = QHBoxLayout()
    btn_row.setSpacing(10)

    tab.btn_load = gui.button(None, tab, "EXPORT ARTICLES", callback=tab.export_articles)
    tab.btn_load.setFixedHeight(44)
    style_button_primary(tab.btn_load, font_size=13)

    tab.btn_save_startup = QPushButton("💾")
    tab.btn_save_startup.setFixedSize(44, 44)
    tab.btn_save_startup.setToolTip("Save these settings to run automatically when workflow opens")
    style_button_utility(tab.btn_save_startup, font_size=20)
    tab.btn_save_startup.clicked.connect(tab.save_startup_action)

    tab.btn_freeze = QPushButton("❄️")
    tab.btn_freeze.setCheckable(True)
    tab.btn_freeze.setFixedSize(44, 44)
    tab.btn_freeze.setToolTip("FREEZE CURRENT\nOUTPUTS")
    tab.btn_freeze.toggled.connect(tab.main.on_freeze_toggled)

    btn_row.addWidget(tab.btn_load, 5)
    btn_row.addWidget(tab.btn_save_startup)
    btn_row.addWidget(tab.btn_freeze)
    l_articles.addLayout(btn_row)
    return p_articles


def _build_stanza_panel(tab):
    p_stanza = QWidget()
    l_stanza = QVBoxLayout(p_stanza)
    l_stanza.setContentsMargins(0, 0, 0, 0)
    l_stanza.setSpacing(10)

    box_stanza_filter = gui.widgetBox(p_stanza, "Stanza Cache Filter & Output Options")

    s_row1 = QHBoxLayout()
    s_row1.addWidget(QLabel("Limit:"))
    tab.spin_stanza_limit = gui.spin(None, tab.main, "db_table_limit", 10, 100000)
    s_row1.addWidget(tab.spin_stanza_limit)
    tab.combo_stanza_limit_mode = gui.comboBox(
        None,
        tab.main,
        "db_stanza_limit_mode",
        items=["Total limit", "Per category limit"],
    )
    s_row1.addWidget(tab.combo_stanza_limit_mode)
    s_row1.addSpacing(15)
    s_row1.addWidget(QLabel("POS Tag:"))
    pos_options = [
        ("NOUN", "NOUN"),
        ("PROPN", "PROPN"),
        ("VERB", "VERB"),
        ("ADJ", "ADJ"),
        ("ADV", "ADV"),
        ("NUM", "NUM"),
        ("OTHER", "OTHER"),
    ]
    tab.combo_stanza_pos = ToggleDropdown(
        options=pos_options,
        selected=getattr(tab.main, "db_stanza_pos_selected", [k for k, _ in pos_options]),
        parent=tab,
    )
    tab.combo_stanza_pos.changed.connect(tab.on_stanza_pos_changed)
    s_row1.addWidget(tab.combo_stanza_pos)
    box_stanza_filter.layout().addLayout(s_row1)

    s_row2 = QHBoxLayout()
    s_row2.addWidget(QLabel("Word Form:"))
    word_options = [
        ("single", "Single Words Only"),
        ("multi", "Multi-word Phrases Only"),
    ]
    tab.combo_stanza_word_type = ToggleDropdown(
        options=word_options,
        selected=getattr(tab.main, "db_stanza_word_type_selected", [k for k, _ in word_options]),
        parent=tab,
    )
    tab.combo_stanza_word_type.changed.connect(tab.on_stanza_word_type_changed)
    s_row2.addWidget(tab.combo_stanza_word_type)
    s_row2.addSpacing(15)
    s_row2.addWidget(QLabel("Sort Order:"))
    tab.combo_stanza_sort = gui.comboBox(
        None,
        tab.main,
        "db_stanza_sort",
        items=["Recently Accessed First", "Oldest Accessed First", "Alphabetical by Raw Text", "Alphabetical by Lemma"],
    )
    s_row2.addWidget(tab.combo_stanza_sort)
    box_stanza_filter.layout().addLayout(s_row2)

    l_stanza.addStretch()

    tab.btn_export_stanza = QPushButton("EXPORT STANZA CACHE")
    tab.btn_export_stanza.setFixedHeight(44)
    style_button_info(tab.btn_export_stanza, font_size=13)
    tab.btn_export_stanza.clicked.connect(tab.export_stanza_cache)
    l_stanza.addWidget(tab.btn_export_stanza)
    return p_stanza


def _build_model_panel(tab):
    p_model = QWidget()
    l_model = QVBoxLayout(p_model)
    l_model.setContentsMargins(0, 0, 0, 0)
    l_model.setSpacing(10)

    box_model_filter = gui.widgetBox(p_model, "Model Cache Filter & Output Options")
    m_row1 = QHBoxLayout()
    m_row1.addWidget(QLabel("Limit:"))
    tab.spin_model_limit = gui.spin(None, tab.main, "db_table_limit", 10, 100000)
    m_row1.addWidget(tab.spin_model_limit)
    tab.combo_model_limit_mode = gui.comboBox(
        None,
        tab.main,
        "db_model_limit_mode",
        items=["Total limit", "Per category limit"],
    )
    m_row1.addWidget(tab.combo_model_limit_mode)
    m_row1.addSpacing(15)
    m_row1.addWidget(QLabel("Task Type:"))
    task_options = [
        ("NER", "NER"),
        ("TOPIC", "TOPIC"),
        ("EMOTION", "EMOTION"),
        ("POLARITY", "POLARITY"),
        ("ENTITY_SENTIMENT", "ENTITY_SENTIMENT"),
        ("INSIGHTS", "INSIGHTS"),
        ("THEMES", "THEMES"),
    ]
    tab.combo_model_task = ToggleDropdown(
        options=task_options,
        selected=getattr(tab.main, "db_model_tasks_selected", [k for k, _ in task_options]),
        parent=tab,
    )
    tab.combo_model_task.changed.connect(tab.on_model_task_changed)
    m_row1.addWidget(tab.combo_model_task)
    box_model_filter.layout().addLayout(m_row1)

    m_row2 = QHBoxLayout()
    m_row2.addWidget(QLabel("Sort Order:"))
    tab.combo_model_sort = gui.comboBox(
        None,
        tab.main,
        "db_model_sort",
        items=["Recently Accessed First", "Oldest Accessed First"],
    )
    m_row2.addWidget(tab.combo_model_sort)
    m_row2.addStretch()
    box_model_filter.layout().addLayout(m_row2)

    l_model.addStretch()

    tab.btn_export_model = QPushButton("EXPORT MODEL CACHE")
    tab.btn_export_model.setFixedHeight(44)
    style_button_info(tab.btn_export_model, font_size=13)
    tab.btn_export_model.clicked.connect(tab.export_model_cache)
    l_model.addWidget(tab.btn_export_model)
    return p_model
