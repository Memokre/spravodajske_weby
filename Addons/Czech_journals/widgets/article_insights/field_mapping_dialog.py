import re
from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QComboBox, QPushButton, QScrollArea, QWidget, QFrame
)
from Orange.data import TimeVariable, ContinuousVariable, DiscreteVariable

from Addons.Czech_journals.widgets.common.style import (
    P, style_combo, style_button_primary, style_button_secondary, make_dot_icon
)


MAPPING_SLOTS = [
    ("title", "Title", "short_text", ["title", "headline", "nazev", "titulek"]),
    ("body", "Article Body", "long_text", ["full_content", "body", "content", "text", "clanek", "obsah"]),
    ("perex", "Perex / Lead", "long_text", ["perex", "lead", "abstract", "summary", "anotace"]),
    ("date", "Date Published", "date", ["date_published", "date", "datetime", "published", "datum", "scraped_at", "time"]),
    ("publisher", "Source / Publisher", "short_text", ["publisher", "source", "zdroj", "server", "journal", "media"]),
    ("author", "Author", "short_text", ["author", "autor", "byline", "creator"]),
    ("url", "URL", "url", ["url", "link", "source_url", "adresa"]),
    ("category", "Category", "short_text", ["category", "section", "rubrika", "kategorie", "topic_category"]),
    ("filtered", "Cleaned Text", "long_text", ["filtered_content", "cleaned_text", "cleaned_content"]),
    ("tagged", "Tokens / Lemmas", "json_or_long", ["tagged_content", "tokens_json", "lemmatized_content"]),
]

_DATE_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}|^\d{1,2}\.\s*\d{1,2}\.\s*\d{4}")


def _profile_corpus_vars(corpus):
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


def _score_var_for_slot(info, kind, name_hints):
    vname = info["var"].name.lower()
    hint_match = any(h == vname or h in vname for h in name_hints)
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


def _tier_color(tier):
    if tier == 0:
        return P.EMERALD_500
    if tier == 1:
        return P.ACCENT
    return P.DANGER


class FieldMappingDialog(QDialog):
    def __init__(self, corpus, current_mapping=None, parent=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle("Article Field Mapping")
        self.resize(520, 480)
        self._combos = {}
        self._result_mapping = dict(current_mapping or {})

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        desc = QLabel(
            "Map incoming corpus columns to preview fields. "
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

        all_vars, stats = _profile_corpus_vars(corpus)

        for row_idx, (slot_key, slot_label, kind, hints) in enumerate(MAPPING_SLOTS):
            lbl = QLabel(f"{slot_label}:")
            lbl.setStyleSheet(f"font-weight: bold; color: {P.SLATE_800};")
            grid.addWidget(lbl, row_idx, 0)

            cb = QComboBox()
            style_combo(cb)
            cb.addItem("(Auto)", "")

            ranked = sorted(
                all_vars,
                key=lambda v: _score_var_for_slot(stats[v.name], kind, hints),
            )
            for v in ranked:
                score = _score_var_for_slot(stats[v.name], kind, hints)
                tier = score[0]
                cb.addItem(make_dot_icon(_tier_color(tier)), v.name, v.name)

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
