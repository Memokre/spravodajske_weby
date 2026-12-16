import re
import numpy as np
from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QPushButton, QScrollArea, QWidget, QFrame
)
from Orange.data import Domain, Table, StringVariable, TimeVariable, ContinuousVariable, DiscreteVariable

from Addons.Czech_journals.utils.corpus_checks import CORPUS_FEATURES
from Addons.Czech_journals.widgets.common.style import (
    P, style_combo, style_button_primary, style_button_secondary, make_dot_icon
)


FEATURE_SCHEMA_SPECS = {
    "text": ("long_text", "full_content"),
    "cleaned": ("long_text", "filtered_content"),
    "lemmas": ("json_or_long", "tagged_content"),
    "ner": ("json_or_long", "NER_PER"),
    "sentiment": ("short_text", "Polarity"),
    "entity_sentiment": ("json_or_long", "ENTITY_SENTIMENT_JSON"),
    "topics": ("json_or_long", "TOPICS"),
    "themes": ("short_text", "theme_label"),
    "date": ("date", "date_published"),
    "source": ("short_text", "source"),
    "author": ("short_text", "author"),
    "url": ("url", "url"),
    "title": ("short_text", "title"),
}

_DATE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}|^\d{1,2}\.\s*\d{1,2}\.\s*\d{4}")


def profile_corpus_vars(corpus):
    domain = corpus.domain
    all_vars = list(domain.metas) + list(domain.attributes) + list(domain.class_vars or [])
    n_sample = min(len(corpus), 25)
    stats = {}
    for var in all_vars:
        lengths = []
        date_hits = 0
        url_hits = 0
        json_hits = 0
        non_empty = 0
        for i in range(n_sample):
            try:
                val = corpus[i, var]
                if val is None:
                    continue
                s = str(val).strip()
            except Exception:
                continue
            if not s or s in ("?", "nan", "None"):
                continue
            non_empty += 1
            lengths.append(len(s))
            if _DATE_RE.match(s):
                date_hits += 1
            if s.startswith("http://") or s.startswith("https://"):
                url_hits += 1
            if s.startswith("[") or s.startswith("{"):
                json_hits += 1
        avg_len = (sum(lengths) / len(lengths)) if lengths else 0.0
        stats[var.name] = {
            "var": var,
            "avg_len": avg_len,
            "non_empty": non_empty,
            "is_time": isinstance(var, TimeVariable),
            "is_num": isinstance(var, ContinuousVariable) and not isinstance(var, TimeVariable),
            "is_disc": isinstance(var, DiscreteVariable),
            "is_str": bool(getattr(var, "is_string", False)),
            "date_ratio": (date_hits / non_empty) if non_empty else 0.0,
            "url_ratio": (url_hits / non_empty) if non_empty else 0.0,
            "json_ratio": (json_hits / non_empty) if non_empty else 0.0,
        }
    return all_vars, stats


def score_var_for_slot(info, kind, name_hints):
    vname = info["var"].name.lower()
    hint_match = any(h.lower() == vname or h.lower() in vname for h in name_hints)
    avg_len = info["avg_len"]

    if kind == "date":
        if info["is_time"] or info["date_ratio"] >= 0.5 or (hint_match and not info["is_num"] and avg_len <= 40):
            tier = 0
        elif (info["is_str"] or info["is_disc"]) and avg_len <= 40:
            tier = 1
        else:
            tier = 2
        return (tier, 0 if hint_match else 1, avg_len, vname)

    if kind == "url":
        if info["url_ratio"] >= 0.5 or (hint_match and info["is_str"]):
            tier = 0
        elif info["is_str"] and avg_len <= 260:
            tier = 1
        else:
            tier = 2
        return (tier, 0 if hint_match else 1, avg_len, vname)

    if kind == "long_text":
        if info["is_num"] or info["is_time"]:
            tier = 2
        elif info["is_str"] and (avg_len >= 60 or hint_match):
            tier = 0
        elif info["is_str"]:
            tier = 1
        else:
            tier = 2
        return (tier, -avg_len, 0 if hint_match else 1, vname)

    if kind == "json_or_long":
        if info["is_num"] or info["is_time"]:
            tier = 2
        elif info["is_str"] and (info["json_ratio"] >= 0.3 or hint_match or avg_len >= 40):
            tier = 0
        elif info["is_str"]:
            tier = 1
        else:
            tier = 2
        return (tier, 0 if hint_match else 1, -avg_len, vname)

    if info["is_num"] or info["is_time"]:
        tier = 2
    elif (info["is_str"] or info["is_disc"]) and (hint_match or 0 < avg_len <= 180):
        tier = 0
    elif info["is_str"] or info["is_disc"]:
        tier = 1
    else:
        tier = 2
    return (tier, 0 if hint_match else 1, abs(avg_len - 40.0), vname)


def tier_color(tier):
    if tier == 0:
        return P.EMERALD_500
    if tier == 1:
        return P.ACCENT
    return P.DANGER


def get_mappable_slots(corpus_requirements):
    if not corpus_requirements:
        return []
    keys = []
    for k, val in corpus_requirements.items():
        if k == "any_of" and isinstance(val, (tuple, list)):
            for sub in val:
                if sub not in keys:
                    keys.append(sub)
        elif k in FEATURE_SCHEMA_SPECS and k not in keys:
            keys.append(k)
    slots = []
    for k in keys:
        if k not in FEATURE_SCHEMA_SPECS:
            continue
        kind, canonical = FEATURE_SCHEMA_SPECS[k]
        spec = CORPUS_FEATURES.get(k, {})
        label = spec.get("label", k).title()
        hints = list(spec.get("columns", ()))
        slots.append((k, label, kind, canonical, hints))
    return slots


def apply_field_mapping(corpus, field_mapping):
    if corpus is None or not field_mapping:
        return corpus
    domain = corpus.domain
    all_vars = list(domain.attributes) + list(domain.class_vars or []) + list(domain.metas)
    var_by_name = {v.name: v for v in all_vars}
    extra_vars = []
    extra_cols = []
    for slot_key, src_name in field_mapping.items():
        if not src_name or slot_key not in FEATURE_SCHEMA_SPECS:
            continue
        src_var = var_by_name.get(src_name)
        if src_var is None:
            continue
        canonical = FEATURE_SCHEMA_SPECS[slot_key][1]
        if src_name == canonical:
            continue
        if canonical in var_by_name:
            continue
        new_var = StringVariable(canonical)
        col_vals = []
        for i in range(len(corpus)):
            try:
                v = corpus[i, src_var]
                col_vals.append("" if v is None else str(v))
            except Exception:
                col_vals.append("")
        extra_vars.append(new_var)
        extra_cols.append(col_vals)

    if not extra_vars:
        return corpus

    new_metas = list(domain.metas) + extra_vars
    new_domain = Domain(domain.attributes, domain.class_vars, new_metas)
    old_metas = corpus.metas
    extra_arr = np.column_stack([np.array(c, dtype=object) for c in extra_cols])
    new_meta_arr = np.hstack([old_metas, extra_arr]) if old_metas.size > 0 else extra_arr
    cls = type(corpus)
    try:
        out = cls.from_numpy(new_domain, corpus.X, corpus.Y, metas=new_meta_arr)
    except Exception:
        out = Table.from_numpy(new_domain, corpus.X, corpus.Y, metas=new_meta_arr)
    out._cj_mapped = True
    return out


class SchemaMappingDialog(QDialog):
    def __init__(self, corpus, slots, current_mapping=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle("Input Column Mapping")
        self.resize(500, min(520, 140 + len(slots) * 40))
        self._combos = {}
        self._result_mapping = dict(current_mapping or {})

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        desc = QLabel(
            "Map incoming columns to expected widget inputs. "
            "Green = strong fit, Orange = fallback, Red = type mismatch."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px;")
        root.addWidget(desc)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body_w = QWidget()
        grid = QGridLayout(body_w)
        grid.setContentsMargins(2, 2, 6, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        all_vars, stats = profile_corpus_vars(corpus)

        for row_idx, (slot_key, slot_label, kind, _canonical, hints) in enumerate(slots):
            lbl = QLabel(f"{slot_label}:")
            lbl.setStyleSheet(f"font-weight: bold; color: {P.SLATE_800};")
            grid.addWidget(lbl, row_idx, 0)

            cb = QComboBox()
            style_combo(cb)
            cb.addItem("(Auto)", "")

            ranked = sorted(
                all_vars,
                key=lambda v: score_var_for_slot(stats[v.name], kind, hints),
            )
            for v in ranked:
                tier = score_var_for_slot(stats[v.name], kind, hints)[0]
                cb.addItem(make_dot_icon(tier_color(tier)), v.name, v.name)

            saved_name = self._result_mapping.get(slot_key, "")
            if saved_name:
                idx = cb.findData(saved_name)
                if idx >= 0:
                    cb.setCurrentIndex(idx)

            grid.addWidget(cb, row_idx, 1)
            self._combos[slot_key] = cb

        grid.setColumnStretch(1, 1)
        scroll.setWidget(body_w)
        root.addWidget(scroll, 1)

        footer = QHBoxLayout()
        btn_reset = QPushButton("Reset to Auto")
        style_button_secondary(btn_reset)
        btn_reset.clicked.connect(self._reset_auto)
        footer.addWidget(btn_reset)
        footer.addStretch(1)

        btn_cancel = QPushButton("Cancel")
        style_button_secondary(btn_cancel)
        btn_cancel.clicked.connect(self.reject)
        footer.addWidget(btn_cancel)

        btn_apply = QPushButton("Apply")
        style_button_primary(btn_apply, font_size=11)
        btn_apply.clicked.connect(self._on_apply)
        footer.addWidget(btn_apply)
        root.addLayout(footer)

    def _reset_auto(self):
        for cb in self._combos.values():
            cb.setCurrentIndex(0)

    def _on_apply(self):
        mapping = {}
        for slot_key, cb in self._combos.items():
            val = cb.currentData()
            if val:
                mapping[slot_key] = val
        self._result_mapping = mapping
        self.accept()

    def get_mapping(self):
        return dict(self._result_mapping)
