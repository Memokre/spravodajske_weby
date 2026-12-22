from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QListWidget,
    QPushButton, QLabel, QComboBox, QDoubleSpinBox,
    QCheckBox, QProgressBar
)
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import (
    style_list_widget,
    style_list_widget_no_select,
    style_button_secondary,
    style_button_icon_add,
    label_style_section,
    label_style_caption,
)
from Addons.Czech_journals.widgets.common.style import P, hover_color

MANUAL_OFF_QSS = """
    QPushButton {
        background-color: palette(button);
        color: palette(button-text);
        border: 1px solid palette(mid);
        border-radius: 4px;
        font-size: 11px;
        font-weight: bold;
        padding: 2px 8px;
    }
    QPushButton:hover {
        background-color: palette(midlight);
        border-color: palette(dark);
    }
"""

MANUAL_ON_QSS = f"""
    QPushButton {{
        background-color: {P.ACCENT};
        color: white;
        border: 1px solid {P.ACCENT};
        border-radius: 4px;
        font-size: 11px;
        font-weight: bold;
        padding: 2px 8px;
    }}
"""

TYPE_BTN_QSS = """
    QPushButton {
        background-color: palette(base);
        color: palette(mid);
        border: 1px solid palette(midlight);
        border-radius: 4px;
        font-size: 10px;
        padding: 2px 8px;
        text-align: left;
    }
    QPushButton:hover {
        background-color: palette(alternate-base);
        border-color: palette(mid);
        color: palette(text);
    }
"""

APPLY_PENDING_QSS = f"""
    QPushButton {{
        background-color: {P.ACCENT};
        color: white;
        font-weight: bold;
        font-size: 14px;
        padding: 8px 24px;
        border-radius: 4px;
        border: none;
    }}
    QPushButton:hover {{
        background-color: {hover_color(P.ACCENT)};
    }}
"""

APPLY_DONE_QSS = """
    QPushButton {
        background-color: palette(midlight);
        color: palette(mid);
        font-weight: bold;
        font-size: 14px;
        padding: 8px 24px;
        border-radius: 4px;
        border: 1px solid palette(mid);
    }
"""


def build_mapping_editor_ui(editor):
    layout = QVBoxLayout(editor)
    layout.setContentsMargins(0, 0, 0, 0)

    box_editor = gui.widgetBox(editor, False)
    box_editor.layout().setContentsMargins(0, 0, 0, 0)

    editor_h_layout = QHBoxLayout()
    editor_h_layout.setSpacing(8)

    panel_main = QWidget()
    panel_main_layout = QVBoxLayout(panel_main)
    panel_main_layout.setContentsMargins(0, 0, 4, 0)
    panel_main_layout.setSpacing(4)

    header_main = QHBoxLayout()
    lbl_main = QLabel("<b>Main Entities</b>")
    label_style_section(lbl_main)
    header_main.addWidget(lbl_main, 1)

    editor.combo_main_sort = QComboBox()
    editor.combo_main_sort.addItems(["Most ↓", "A-Z", "Z-A"])
    editor.combo_main_sort.setFixedWidth(68)
    editor.combo_main_sort.setToolTip("Sort Main Entities")
    editor.combo_main_sort.currentIndexChanged.connect(lambda _idx: editor.refresh_main_list())
    header_main.addWidget(editor.combo_main_sort)

    lbl_thresh = QLabel("Thresh:")
    label_style_caption(lbl_thresh)
    header_main.addWidget(lbl_thresh)

    editor.spin_thresh = QDoubleSpinBox()
    editor.spin_thresh.setRange(0.10, 0.95)
    editor.spin_thresh.setSingleStep(0.05)
    editor.spin_thresh.setValue(0.45)
    editor.spin_thresh.setFixedWidth(55)
    editor.spin_thresh.setToolTip("AUTO Suggestion similarity threshold")
    header_main.addWidget(editor.spin_thresh)

    editor.btn_auto_rules = QPushButton("Auto Rules")
    editor.btn_auto_rules.setCheckable(True)
    editor.btn_auto_rules.setFixedHeight(24)
    editor.btn_auto_rules.setToolTip("Show/hide inline batch Auto Rules panel")
    editor.btn_auto_rules.setStyleSheet(MANUAL_OFF_QSS)
    editor.btn_auto_rules.toggled.connect(editor._on_auto_rules_toggled)
    header_main.addWidget(editor.btn_auto_rules)
    panel_main_layout.addLayout(header_main)

    editor.auto_rules_panel = QWidget()
    editor.auto_rules_panel.setVisible(False)
    ar_lay = QVBoxLayout(editor.auto_rules_panel)
    ar_lay.setContentsMargins(6, 4, 6, 4)
    ar_lay.setSpacing(4)
    editor.auto_rules_panel.setStyleSheet(f"QWidget {{ background-color: {P.SLATE_100}; border-radius: 4px; }}")

    ar_row1 = QHBoxLayout()
    ar_row1.setSpacing(4)
    lbl_scope = QLabel("Scope:")
    label_style_caption(lbl_scope)
    ar_row1.addWidget(lbl_scope)

    editor.combo_auto_scope = QComboBox()
    editor.combo_auto_scope.addItem("Top 100 / cat", 100)
    editor.combo_auto_scope.addItem("Top 50 / cat", 50)
    editor.combo_auto_scope.addItem("Top 25 / cat", 25)
    editor.combo_auto_scope.addItem("All entities", 0)
    ar_row1.addWidget(editor.combo_auto_scope, 1)

    editor.auto_cat_checks = {}
    for cat in ("PER", "ORG", "LOC", "MISC"):
        chk = QCheckBox(cat)
        chk.setChecked(True)
        chk.setStyleSheet("font-size: 10px;")
        ar_row1.addWidget(chk)
        editor.auto_cat_checks[cat] = chk
    ar_lay.addLayout(ar_row1)

    ar_row2 = QHBoxLayout()
    ar_row2.setSpacing(6)
    lbl_existing = QLabel("Existing:")
    label_style_caption(lbl_existing)
    ar_row2.addWidget(lbl_existing)
    editor.combo_auto_existing = QComboBox()
    editor.combo_auto_existing.addItem("Merge (add new)", "merge")
    editor.combo_auto_existing.addItem("Skip existing", "skip")
    editor.combo_auto_existing.addItem("Replace existing", "replace")
    editor.combo_auto_existing.setMinimumHeight(24)
    editor.combo_auto_existing.setStyleSheet("font-size: 10px; padding: 1px 4px;")
    ar_row2.addWidget(editor.combo_auto_existing, 1)

    editor.chk_auto_on_input = QCheckBox("")
    editor.chk_auto_on_input.setChecked(False)
    editor.chk_auto_on_input.setToolTip("Automatically run Auto Rules and apply when corpus loads")
    ar_row2.addWidget(editor.chk_auto_on_input)

    editor.btn_auto_stop = QPushButton("Stop")
    editor.btn_auto_stop.setFixedHeight(24)
    style_button_secondary(editor.btn_auto_stop, font_size=10)
    editor.btn_auto_stop.setVisible(False)
    editor.btn_auto_stop.clicked.connect(editor._stop_batch_auto_rules)
    ar_row2.addWidget(editor.btn_auto_stop)

    editor.btn_auto_run = QPushButton("Run")
    editor.btn_auto_run.setFixedHeight(24)
    style_button_secondary(editor.btn_auto_run, font_size=10)
    editor.btn_auto_run.clicked.connect(editor.run_batch_auto_rules)
    ar_row2.addWidget(editor.btn_auto_run)
    ar_lay.addLayout(ar_row2)

    editor.bar_auto_progress = QProgressBar()
    editor.bar_auto_progress.setFixedHeight(10)
    editor.bar_auto_progress.setTextVisible(False)
    editor.bar_auto_progress.setVisible(False)
    ar_lay.addWidget(editor.bar_auto_progress)

    editor.lbl_auto_status = QLabel("")
    editor.lbl_auto_status.setStyleSheet(f"color: {P.SLATE_500}; font-size: 10px;")
    editor.lbl_auto_status.setVisible(False)
    ar_lay.addWidget(editor.lbl_auto_status)

    panel_main_layout.addWidget(editor.auto_rules_panel)

    editor.main_list = QListWidget()
    editor.main_list.setSpacing(2)
    style_list_widget(editor.main_list)
    editor.main_list.itemClicked.connect(editor._on_main_item_clicked)
    panel_main_layout.addWidget(editor.main_list, 1)
    editor_h_layout.addWidget(panel_main, 1)

    panel_sub = QWidget()
    panel_sub_layout = QVBoxLayout(panel_sub)
    panel_sub_layout.setContentsMargins(4, 0, 0, 0)
    panel_sub_layout.setSpacing(4)

    header_sub = QHBoxLayout()
    lbl_variants = QLabel("<b>Included Subentities</b>")
    label_style_section(lbl_variants)
    header_sub.addWidget(lbl_variants, 1)

    editor.btn_manual = QPushButton("Pick from list")
    editor.btn_manual.setCheckable(True)
    editor.btn_manual.setFixedHeight(24)
    editor.btn_manual.setToolTip("When ON, clicking an entity in the left list adds it as a subentity of the selected Main Entity")
    editor.btn_manual.setStyleSheet(MANUAL_OFF_QSS)
    editor.btn_manual.toggled.connect(editor._on_manual_toggled)
    header_sub.addWidget(editor.btn_manual)
    panel_sub_layout.addLayout(header_sub)

    type_row = QHBoxLayout()
    editor.btn_type = QPushButton("Type a custom subentity...")
    editor.btn_type.setFixedHeight(22)
    editor.btn_type.setToolTip("Type a custom subentity name")
    editor.btn_type.setStyleSheet(TYPE_BTN_QSS)
    editor.btn_type.clicked.connect(editor.add_manual_by_text)
    type_row.addWidget(editor.btn_type)
    panel_sub_layout.addLayout(type_row)

    editor.rules_panel = QWidget()
    editor.rules_panel_layout = QVBoxLayout(editor.rules_panel)
    editor.rules_panel_layout.setContentsMargins(0, 2, 0, 2)
    editor.rules_panel.setVisible(False)
    cat_layout = QHBoxLayout()
    lbl_cat = QLabel("Override Target Category:")
    label_style_caption(lbl_cat)
    cat_layout.addWidget(lbl_cat)

    editor.combo_override = QComboBox()
    editor.combo_override.addItems(["Original", "PER", "ORG", "LOC", "MISC"])
    editor.combo_override.currentTextChanged.connect(editor._on_override_changed)
    cat_layout.addWidget(editor.combo_override)
    editor.rules_panel.layout().addLayout(cat_layout)
    panel_sub_layout.addWidget(editor.rules_panel)

    editor.variant_list = QListWidget()
    editor.variant_list.setSpacing(2)
    style_list_widget_no_select(editor.variant_list)
    panel_sub_layout.addWidget(editor.variant_list, 1)

    rules_grid = QGridLayout()
    rules_grid.setContentsMargins(0, 4, 0, 0)
    rules_grid.setSpacing(4)

    editor.btn_save = QPushButton("Export JSON")
    editor.btn_save.clicked.connect(editor.save_rules)
    editor.btn_load = QPushButton("Import JSON")
    editor.btn_load.clicked.connect(editor.load_rules)
    editor.btn_save_db = QPushButton("Save DB")
    editor.btn_save_db.clicked.connect(editor.save_rules_to_db)
    editor.btn_load_db = QPushButton("Load DB")
    editor.btn_load_db.clicked.connect(editor.load_rules_from_db)

    for b in (editor.btn_save, editor.btn_load, editor.btn_save_db, editor.btn_load_db):
        style_button_secondary(b, font_size=11)

    rules_grid.addWidget(editor.btn_save, 0, 0)
    rules_grid.addWidget(editor.btn_load, 0, 1)
    rules_grid.addWidget(editor.btn_save_db, 1, 0)
    rules_grid.addWidget(editor.btn_load_db, 1, 1)
    panel_sub_layout.addLayout(rules_grid)

    editor_h_layout.addWidget(panel_sub, 1)

    box_editor.layout().addLayout(editor_h_layout)

    editor.btn_apply = QPushButton("APPLY")
    editor.btn_apply.clicked.connect(editor.apply_requested.emit)
