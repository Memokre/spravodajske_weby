import numpy as np
from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QTableWidgetItem

from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from Orange.widgets.settings import Setting
from Orange.widgets.widget import OWWidget, Input, Output, Msg

from Addons.Czech_journals.utils.signals import Corpus, to_corpus_and_table

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from .dynamic_theme_filter.core import (
    STATUS_ORDER,
    extract_theme_records,
    evaluate_theme_filter,
)
from .dynamic_theme_filter.ui_builder import build_dynamic_theme_filter_ui


class NumericTableWidgetItem(QTableWidgetItem):
    def __init__(self, text, sort_value):
        super().__init__(text)
        self.setData(Qt.UserRole + 1, sort_value)

    def __lt__(self, other):
        v1 = self.data(Qt.UserRole + 1)
        v2 = other.data(Qt.UserRole + 1)
        if v1 is not None and v2 is not None:
            return v1 < v2
        return super().__lt__(other)


def build_selected_themes_table(themes_info, selected_themes, active_statuses):
    status_set = {s.lower() for s in active_statuses}
    theme_set = set(selected_themes)
    rows = [
        t for t in themes_info
        if t["status"] in status_set and (not theme_set or t["label"] in theme_set)
    ]
    if not rows:
        return None

    domain = Domain(
        [
            ContinuousVariable("Article_Count"),
            ContinuousVariable("Novelty_Score"),
        ],
        metas=[
            StringVariable("Theme_Label"),
            StringVariable("Theme_Status"),
        ],
    )
    x_data = np.array(
        [
            [
                float(t["count"]),
                float(t["novelty"]) if t["novelty"] is not None else np.nan,
            ]
            for t in rows
        ],
        dtype=np.float64,
    )
    m_data = np.array(
        [[str(t["label"]), str(t["status"])] for t in rows],
        dtype=object,
    )
    return Table.from_numpy(domain, x_data, metas=m_data)


class OWDynamicThemeFilter(CzechJournalsWidgetBase):
    name = "Dynamic Theme Filter"
    help = "widgets/dynamic_theme_filter"
    description = "Filter articles by dynamic theme status (emerging, ongoing, unverified, outlier) and specific themes."
    icon = "icons/dynamic_theme_filter.svg"
    priority = 73
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    selected_statuses = Setting(["emerging", "ongoing", "resurfacing", "unverified"], schema_only=True)
    selected_themes = Setting([], schema_only=True)
    known_themes = Setting([], schema_only=True)
    min_novelty = Setting(0.0, schema_only=True)

    class Inputs:
        data = Input("Data (Corpus / Table)", Table, replaces=["Corpus", "Table"])

    class Outputs:
        matches_corpus = Output("Matches Filter (Corpus)", Corpus, default=True)
        matches_table = Output("Matches Filter (Table)", Table)
        selected_rules = Output("Selected Rules (Table)", Table)
        opposite_corpus = Output("Unmatched Filter (Corpus)", Corpus, replaces=["Opposite Filter (Corpus)", "Opposite Filter"])
        opposite_table = Output("Unmatched Filter (Table)", Table, replaces=["Opposite Filter (Table)", "Opposite Filter"])

    class Warning(CzechJournalsWidgetBase.Warning):
        no_themes = Msg("Input lacks 'theme_label' or 'theme_status'. Add a Dynamic Themes widget before this step.")

    corpus_requirements = {"themes": "required", "check_configdata": False}

    def __init__(self):
        super().__init__()
        self.corpus = None
        self._records = []
        self._themes_info = []
        self._pending = False

        build_dynamic_theme_filter_ui(self)
        self._set_applied_state()

    def _set_pending_state(self):
        self._pending = True
        self.set_action_pending(self.btn_apply, "Apply Filter", font_size=12)

    def _set_applied_state(self):
        self._pending = False
        self.set_action_applied(self.btn_apply, "Applied", font_size=12)

    def _clear_outputs(self):
        self.Outputs.matches_corpus.send(None)
        self.Outputs.matches_table.send(None)
        self.Outputs.selected_rules.send(None)
        self.Outputs.opposite_corpus.send(None)
        self.Outputs.opposite_table.send(None)

    @Inputs.data
    def set_data(self, data):
        self.Warning.no_themes.clear()
        self.Error.worker_failed.clear()
        self.corpus = data
        self._records = []
        self._themes_info = []

        if not self.validate_corpus(corpus=self.corpus):
            self.themes_table.setRowCount(0)
            self._update_status_counts({})
            self.lbl_summary.setText(
                "Connect a Corpus from Dynamic Themes."
                if self.corpus is None
                else "Missing required theme columns."
            )
            self._set_applied_state()
            return

        records, themes_info, has_cols = extract_theme_records(self.corpus)
        if not has_cols:
            self.Error.missing_upstream("Input lacks 'theme_label' or 'theme_status'. Add a Dynamic Themes widget before this step.")
            self.themes_table.setRowCount(0)
            self._update_status_counts({})
            self.lbl_summary.setText("Missing theme columns.")
            self._clear_outputs()
            self._set_applied_state()
            return

        self._records = records
        self._themes_info = themes_info

        status_counts = {st: 0 for st in STATUS_ORDER}
        for _, st, _ in self._records:
            status_counts[st] = status_counts.get(st, 0) + 1
        self._update_status_counts(status_counts)

        available_labels = [t["label"] for t in self._themes_info]
        available_set = set(available_labels)
        known_set = set(self.known_themes or [])
        selected_set = set(self.selected_themes or [])

        new_selected = []
        for lbl in available_labels:
            if lbl not in known_set:
                new_selected.append(lbl)
            elif lbl in selected_set:
                new_selected.append(lbl)

        self.selected_themes = new_selected
        self.known_themes = sorted(available_set)

        self._populate_themes_table()
        self.apply_filter()

    def _update_status_counts(self, counts):
        for st, chk in self.status_checks.items():
            cnt = counts.get(st, 0)
            chk.setText(f"{st.capitalize()} ({cnt:,})")
            chk.setEnabled(cnt > 0 or chk.isChecked() or not counts)

    def _populate_themes_table(self):
        self.themes_table.blockSignals(True)
        was_sorting = self.themes_table.isSortingEnabled()
        self.themes_table.setSortingEnabled(False)
        self.themes_table.setRowCount(len(self._themes_info))
        selected_set = set(self.selected_themes)

        for row, t in enumerate(self._themes_info):
            lbl = t["label"]
            st = t["status"]
            nov = t["novelty"]
            srcs = t.get("sources", 0)

            chk_item = QTableWidgetItem()
            chk_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsUserCheckable)
            chk_item.setCheckState(Qt.Checked if lbl in selected_set else Qt.Unchecked)
            chk_item.setData(Qt.UserRole, (lbl, st))

            lbl_item = QTableWidgetItem(lbl)
            st_item = QTableWidgetItem(st.upper())
            st_item.setTextAlignment(Qt.AlignCenter)

            cnt_item = NumericTableWidgetItem(str(t["count"]), t["count"])
            cnt_item.setTextAlignment(Qt.AlignCenter)

            src_item = NumericTableWidgetItem(str(srcs), srcs)
            src_item.setTextAlignment(Qt.AlignCenter)

            nov_txt = f"{nov:.2f}" if nov is not None else "-"
            nov_val = nov if nov is not None else -1.0
            nov_item = NumericTableWidgetItem(nov_txt, nov_val)
            nov_item.setTextAlignment(Qt.AlignCenter)

            self.themes_table.setItem(row, 0, chk_item)
            self.themes_table.setItem(row, 1, lbl_item)
            self.themes_table.setItem(row, 2, st_item)
            self.themes_table.setItem(row, 3, cnt_item)
            self.themes_table.setItem(row, 4, src_item)
            self.themes_table.setItem(row, 5, nov_item)

        self.themes_table.setSortingEnabled(was_sorting)
        self.themes_table.blockSignals(False)
        self.filter_visible_themes()

    def filter_visible_themes(self):
        status_set = {s.lower() for s in self.selected_statuses}
        query = self.search_input.text().strip().lower()
        for row in range(self.themes_table.rowCount()):
            item = self.themes_table.item(row, 0)
            if item is None:
                continue
            lbl, st = item.data(Qt.UserRole)
            visible = (st in status_set) and (not query or query in lbl.lower() or query in st)
            self.themes_table.setRowHidden(row, not visible)

    def on_status_check_changed(self):
        self.selected_statuses = [
            st for st in STATUS_ORDER if self.status_checks[st].isChecked()
        ]
        self.filter_visible_themes()
        mark_workflow_unsaved(self)
        self._set_pending_state()

    def on_min_novelty_changed(self, value):
        self.min_novelty = round(float(value), 2)
        mark_workflow_unsaved(self)
        self._set_pending_state()

    def on_theme_item_changed(self, item):
        if item.column() != 0:
            return
        checked = []
        for row in range(self.themes_table.rowCount()):
            it = self.themes_table.item(row, 0)
            if it is not None and it.checkState() == Qt.Checked:
                lbl, _ = it.data(Qt.UserRole)
                checked.append(lbl)
        self.selected_themes = checked
        mark_workflow_unsaved(self)
        self._set_pending_state()

    def select_all_themes(self):
        self.themes_table.blockSignals(True)
        checked = []
        for row in range(self.themes_table.rowCount()):
            it = self.themes_table.item(row, 0)
            if it is None:
                continue
            lbl, _ = it.data(Qt.UserRole)
            if not self.themes_table.isRowHidden(row):
                it.setCheckState(Qt.Checked)
            if it.checkState() == Qt.Checked:
                checked.append(lbl)
        self.themes_table.blockSignals(False)
        self.selected_themes = checked
        mark_workflow_unsaved(self)
        self._set_pending_state()

    def deselect_all_themes(self):
        self.themes_table.blockSignals(True)
        checked = []
        for row in range(self.themes_table.rowCount()):
            it = self.themes_table.item(row, 0)
            if it is None:
                continue
            lbl, _ = it.data(Qt.UserRole)
            if not self.themes_table.isRowHidden(row):
                it.setCheckState(Qt.Unchecked)
            if it.checkState() == Qt.Checked:
                checked.append(lbl)
        self.themes_table.blockSignals(False)
        self.selected_themes = checked
        mark_workflow_unsaved(self)
        self._set_pending_state()

    def apply_filter(self):
        if self.corpus is None or not self._records:
            self._clear_outputs()
            return

        try:
            matched_idx, opposite_idx = evaluate_theme_filter(
                self._records,
                self.selected_statuses,
                self.selected_themes,
                min_novelty=self.min_novelty,
            )

            m_corpus, m_table = to_corpus_and_table(self.corpus, matched_idx, empty_as_table=True)
            o_corpus, o_table = to_corpus_and_table(self.corpus, opposite_idx, empty_as_table=True)
            self.Outputs.matches_corpus.send(m_corpus)
            self.Outputs.matches_table.send(m_table)
            self.Outputs.opposite_corpus.send(o_corpus)
            self.Outputs.opposite_table.send(o_table)
            self.Outputs.selected_rules.send(
                build_selected_themes_table(self._themes_info, self.selected_themes, self.selected_statuses)
            )

            self.lbl_summary.setText(
                f"Matched: {len(matched_idx):,} / {len(self._records):,} articles"
            )
            self._set_applied_state()
        except Exception as exc:
            self._clear_outputs()
            self.Error.worker_failed(f"Dynamic theme filtering failed: {exc}")

    def send_report(self):
        self.report_items("Dynamic Theme Filter", [
            ("Statuses", ", ".join(self.selected_statuses) or "None"),
            ("Min Novelty", f"{self.min_novelty:.2f}"),
            ("Selected Themes", len(self.selected_themes)),
            ("Input Articles", len(self._records)),
        ])
