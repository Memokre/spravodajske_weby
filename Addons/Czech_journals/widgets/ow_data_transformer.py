from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)
from Orange.data import Table
from Orange.widgets import gui
from Orange.widgets.settings import Setting
from Orange.widgets.widget import Input, Msg, Output

from Addons.Czech_journals.utils.signals import Corpus
from Addons.Czech_journals.widgets.common.style import style_button_secondary, style_combo
from Addons.Czech_journals.widgets.core_ui import CzechJournalsTwoColumnWidget
from Addons.Czech_journals.widgets.data_transformer.converter import (
    ROLE_OPTIONS,
    TYPE_OPTIONS,
    detect_column_defaults,
    transform_dataset,
)


class OWDataTransformer(CzechJournalsTwoColumnWidget):
    name = "Data Transformer"
    help = "widgets/data_transformer"
    description = "Transform Table, Data, or Corpus into a clean Corpus and Table while preserving column names."
    icon = "icons/data_transformer.svg"
    priority = 12
    category = "Czech Journals"

    default_width = 1120
    default_height = 660

    target_col = Setting("", schema_only=True)
    dedup_col = Setting("", schema_only=True)
    normalize_placeholders = Setting(True, schema_only=True)
    drop_empty_text = Setting(False, schema_only=True)
    saved_schema = Setting({}, schema_only=True)

    class Inputs:
        data = Input("Data", Table, default=True)

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True) if Corpus else None
        table = Output("Table", Table)

    class Error(CzechJournalsTwoColumnWidget.Error):
        processing_error = Msg("Transform failed: {}")

    def __init__(self):
        super().__init__()
        self.data = None
        self._col_order = []
        self._schema = {}
        self._row_combos = {}

        _, lay_opts = self.add_sidebar_card(
            "Target & Options",
            help_text=(
                "Assign a Target column directly without using Orange's Select Columns widget.\n"
                "Column names are preserved; only types, roles, and cleanup options are applied."
            ),
        )

        row_target = QHBoxLayout()
        lbl_t = QLabel("Target:")
        lbl_t.setMinimumWidth(95)
        row_target.addWidget(lbl_t)
        self.combo_target = QComboBox()
        style_combo(self.combo_target)
        self.combo_target.currentIndexChanged.connect(self._on_target_combo_changed)
        row_target.addWidget(self.combo_target, 1)
        lay_opts.addLayout(row_target)

        row_dedup = QHBoxLayout()
        lbl_d = QLabel("Deduplicate by:")
        lbl_d.setMinimumWidth(95)
        row_dedup.addWidget(lbl_d)
        self.combo_dedup = QComboBox()
        style_combo(self.combo_dedup)
        self.combo_dedup.currentIndexChanged.connect(self._on_options_changed)
        row_dedup.addWidget(self.combo_dedup, 1)
        lay_opts.addLayout(row_dedup)

        box_chk = gui.widgetBox(None)
        box_chk.layout().setContentsMargins(0, 4, 0, 0)
        gui.checkBox(
            box_chk,
            self,
            "normalize_placeholders",
            "Clean placeholders (trim, nan/None/?)",
            callback=self._on_options_changed,
        )
        gui.checkBox(
            box_chk,
            self,
            "drop_empty_text",
            "Drop rows with empty Text columns",
            callback=self._on_options_changed,
        )
        lay_opts.addWidget(box_chk)

        self.btn_reset = QPushButton("Reset Schema to Auto")
        style_button_secondary(self.btn_reset)
        self.btn_reset.clicked.connect(self._reset_to_auto)
        lay_opts.addWidget(self.btn_reset)

        _, lay_schema = self.add_sidebar_card(
            "Column Schema",
            help_text=(
                "Text columns become Corpus text_features.\n"
                "Numeric, Categorical, and Date/Time columns can be Feature or Target."
            ),
        )
        self.schema_table = QTableWidget(0, 3)
        self.schema_table.setHorizontalHeaderLabels(["Column", "Type", "Role"])
        self.schema_table.verticalHeader().setVisible(False)
        self.schema_table.setSelectionMode(QTableWidget.NoSelection)
        self.schema_table.setMinimumHeight(240)
        hdr = self.schema_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        lay_schema.addWidget(self.schema_table)

        self.apply_btn = self.build_action_button("APPLY TRANSFORM")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.commit)
        self.set_sidebar_action_button(self.apply_btn)

        self.preview_panel = self.add_preview_tab("Outputs Preview")
        self.ensure_log_tab()

    @Inputs.data
    def set_data(self, data):
        self.data = data
        self._row_combos.clear()
        self.Error.clear()
        self.Warning.clear()

        if data is None or len(data) == 0:
            self._col_order = []
            self._schema = {}
            self.schema_table.setRowCount(0)
            self._refresh_top_combos()
            self.preview_panel.clear("Connect a Table, Data, or Corpus input.")
            self.apply_btn.setEnabled(False)
            self._clear_outputs()
            return

        ordered, defaults = detect_column_defaults(data)
        self._col_order = ordered
        self._schema = {}
        for col in ordered:
            saved = self.saved_schema.get(col)
            if isinstance(saved, dict) and saved.get("type") in TYPE_OPTIONS and saved.get("role") in ROLE_OPTIONS:
                self._schema[col] = {"type": saved["type"], "role": saved["role"]}
            else:
                self._schema[col] = dict(defaults[col])

        if self.target_col not in ordered:
            auto_targets = [c for c in ordered if self._schema[c]["role"] == "Target"]
            self.target_col = auto_targets[0] if auto_targets else ""
        if self.dedup_col not in ordered:
            self.dedup_col = ""

        self._sync_target_roles()
        self._refresh_top_combos()
        self._populate_schema_table()
        self.log_activity(f"Received {len(data)} rows × {len(ordered)} columns.")
        self.commit()

    def _sync_target_roles(self):
        for col, cfg in self._schema.items():
            if col == self.target_col:
                cfg["role"] = "Target"
            elif cfg["role"] == "Target":
                cfg["role"] = "Meta" if cfg["type"] in ("Text", "String") else "Feature"

    def _refresh_top_combos(self):
        self.combo_target.blockSignals(True)
        self.combo_dedup.blockSignals(True)
        self.combo_target.clear()
        self.combo_dedup.clear()
        self.combo_target.addItem("(None)", "")
        self.combo_dedup.addItem("(None)", "")
        for col in self._col_order:
            self.combo_target.addItem(col, col)
            self.combo_dedup.addItem(col, col)
        idx_t = self.combo_target.findData(self.target_col)
        self.combo_target.setCurrentIndex(idx_t if idx_t >= 0 else 0)
        idx_d = self.combo_dedup.findData(self.dedup_col)
        self.combo_dedup.setCurrentIndex(idx_d if idx_d >= 0 else 0)
        self.combo_target.blockSignals(False)
        self.combo_dedup.blockSignals(False)

    def _populate_schema_table(self):
        self._row_combos.clear()
        self.schema_table.setUpdatesEnabled(False)
        self.schema_table.blockSignals(True)
        try:
            self.schema_table.setRowCount(len(self._col_order))
            for r_idx, col in enumerate(self._col_order):
                name_item = QTableWidgetItem(col)
                name_item.setFlags(Qt.ItemIsEnabled)
                self.schema_table.setItem(r_idx, 0, name_item)

                cb_type = QComboBox()
                cb_type.addItems(list(TYPE_OPTIONS))
                style_combo(cb_type)
                cb_type.setCurrentText(self._schema[col]["type"])
                cb_type.currentTextChanged.connect(lambda val, c=col: self._on_row_type_changed(c, val))
                self.schema_table.setCellWidget(r_idx, 1, cb_type)

                cb_role = QComboBox()
                cb_role.addItems(list(ROLE_OPTIONS))
                style_combo(cb_role)
                cb_role.setCurrentText(self._schema[col]["role"])
                cb_role.currentTextChanged.connect(lambda val, c=col: self._on_row_role_changed(c, val))
                self.schema_table.setCellWidget(r_idx, 2, cb_role)

                self._row_combos[col] = (cb_type, cb_role)
        finally:
            self.schema_table.blockSignals(False)
            self.schema_table.setUpdatesEnabled(True)

    def _on_target_combo_changed(self):
        self.target_col = self.combo_target.currentData() or ""
        self._sync_target_roles()
        for col, (_, cb_role) in self._row_combos.items():
            cb_role.blockSignals(True)
            cb_role.setCurrentText(self._schema[col]["role"])
            cb_role.blockSignals(False)
        self._mark_pending()

    def _on_row_type_changed(self, col, new_type):
        self._schema[col]["type"] = new_type
        if new_type in ("Text", "String") and self._schema[col]["role"] == "Feature":
            self._schema[col]["role"] = "Meta"
            _, cb_role = self._row_combos[col]
            cb_role.blockSignals(True)
            cb_role.setCurrentText("Meta")
            cb_role.blockSignals(False)
        self._mark_pending()

    def _on_row_role_changed(self, col, new_role):
        self._schema[col]["role"] = new_role
        if new_role == "Target":
            self.target_col = col
            self._sync_target_roles()
            self.combo_target.blockSignals(True)
            idx = self.combo_target.findData(col)
            if idx >= 0:
                self.combo_target.setCurrentIndex(idx)
            self.combo_target.blockSignals(False)
            for other, (_, cb_r) in self._row_combos.items():
                if other != col:
                    cb_r.blockSignals(True)
                    cb_r.setCurrentText(self._schema[other]["role"])
                    cb_r.blockSignals(False)
        elif col == self.target_col:
            self.target_col = ""
            self.combo_target.blockSignals(True)
            self.combo_target.setCurrentIndex(0)
            self.combo_target.blockSignals(False)
        self._mark_pending()

    def _on_options_changed(self):
        self.dedup_col = self.combo_dedup.currentData() or ""
        self._mark_pending()

    def _reset_to_auto(self):
        if self.data is None:
            return
        ordered, defaults = detect_column_defaults(self.data)
        self._col_order = ordered
        self._schema = defaults
        auto_targets = [c for c in ordered if self._schema[c]["role"] == "Target"]
        self.target_col = auto_targets[0] if auto_targets else ""
        self.dedup_col = ""
        self.saved_schema = {}
        self._refresh_top_combos()
        self._populate_schema_table()
        self._mark_pending()

    def _mark_pending(self):
        if self.data is not None:
            self.apply_btn.setEnabled(True)
            self.apply_btn.setText("APPLY TRANSFORM")

    def commit(self):
        if self.data is None or len(self.data) == 0:
            self._clear_outputs()
            return

        self.Error.processing_error.clear()
        self.saved_schema = {k: dict(v) for k, v in self._schema.items()}
        try:
            out_corpus, out_table, stats = transform_dataset(
                self.data,
                self._schema,
                target_col=self.target_col,
                normalize_placeholders=self.normalize_placeholders,
                drop_empty_text=self.drop_empty_text,
                dedup_col=self.dedup_col,
            )
        except Exception as e:
            self.Error.processing_error(str(e))
            self.log_activity(f"ERROR: Transform failed: {e}")
            self.preview_panel.clear(f"Transform failed: {e}")
            self._clear_outputs()
            self.apply_btn.setEnabled(True)
            self.apply_btn.setText("APPLY TRANSFORM")
            return

        for wmsg in stats.get("warnings", []):
            self.log_activity(f"NOTE: {wmsg}")

        if out_corpus is None:
            self.preview_panel.clear("No rows left after transformation.")
            self._clear_outputs()
            self.apply_btn.setEnabled(False)
            return

        self.log_activity(
            f"Transformed {stats['rows_in']} -> {stats['rows_out']} rows "
            f"({stats['features']} features, {stats['targets']} target, "
            f"{stats['metas']} metas, {stats['text_features']} text_features)."
        )
        self.preview_panel.set_table(out_corpus)
        if self.Outputs.corpus:
            self.Outputs.corpus.send(out_corpus)
        self.Outputs.table.send(out_table)
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("APPLIED")


if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWDataTransformer).run()
