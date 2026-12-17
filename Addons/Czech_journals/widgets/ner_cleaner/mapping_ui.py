from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget,
    QPushButton, QLabel, QComboBox, QDoubleSpinBox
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

    box_editor = gui.widgetBox(editor, "Mapping Editor")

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

    editor.btn_add_main = QPushButton("+")
    editor.btn_add_main.setFixedSize(24, 24)
    editor.btn_add_main.setToolTip("Add new main entity")
    editor.btn_add_main.setAccessibleName("Add new main entity")
    style_button_icon_add(editor.btn_add_main)
    header_main.addWidget(editor.btn_add_main)
    panel_main_layout.addLayout(header_main)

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

    editor.btn_manual = QPushButton("+ MANUAL")
    editor.btn_manual.setCheckable(True)
    editor.btn_manual.setFixedHeight(24)
    editor.btn_manual.setToolTip("Toggle on to add clicked sidebar entities as subentities")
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
    editor_h_layout.addWidget(panel_sub, 1)

    box_editor.layout().addLayout(editor_h_layout)

    box_actions = gui.widgetBox(editor, "Actions")
    actions_layout = QHBoxLayout()

    editor.btn_save = QPushButton("Export Rules (JSON)")
    editor.btn_save.clicked.connect(editor.save_rules)
    editor.btn_load = QPushButton("Import Rules (JSON)")
    editor.btn_load.clicked.connect(editor.load_rules)
    editor.btn_save_db = QPushButton("Save Rules (DB)")
    editor.btn_save_db.clicked.connect(editor.save_rules_to_db)
    editor.btn_load_db = QPushButton("Load Rules (DB)")
    editor.btn_load_db.clicked.connect(editor.load_rules_from_db)

    for b in [editor.btn_save, editor.btn_load, editor.btn_save_db, editor.btn_load_db]:
        style_button_secondary(b)
        actions_layout.addWidget(b)

    editor.btn_apply = QPushButton("APPLY")
    editor.btn_apply.clicked.connect(editor.apply_requested.emit)
    actions_layout.addWidget(editor.btn_apply)
    box_actions.layout().addLayout(actions_layout)
