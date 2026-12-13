from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QCheckBox, QSlider, QSpinBox
from AnyQt.QtCore import Qt
from Addons.Czech_journals.utils.corpus import POLARITY_PALETTE, EMOTION_PALETTE
from .core import POLARITY_KEYS, EMOTION_KEYS
from Addons.Czech_journals.widgets.common.style import P


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w:
            w.deleteLater()


def _build_metric_ui_rows(
    widget,
    target_layout,
    rules_dict,
    keys,
    palette,
    default_color,
    stats_has_key,
    stats_section,
    missing_label,
    max_top,
):
    clear_layout(target_layout)
    stats = getattr(widget, "corpus_stats", None)
    has_data = stats and stats.get(stats_has_key, False)

    if not has_data and widget.corpus:
        lbl_info = QLabel(missing_label)
        lbl_info.setStyleSheet("color: palette(mid); font-style: italic; padding: 6px;")
        target_layout.addWidget(lbl_info)
        return

    for key in keys:
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(4, 3, 4, 3)
        row_layout.setSpacing(6)

        color = palette.get(key, default_color)
        name_display = key.capitalize()

        med_p = 0.50
        stat_str = ""
        if stats and stats_section in stats and key in stats[stats_section]:
            info = stats[stats_section][key]
            pct = info.get("percent", 0.0)
            med_p = info.get("median_prob", 0.50)
            stat_str = f" ({pct}% | med {med_p:.2f})"

        lbl_name = QLabel(
            f"<span style='color:{color}; font-size:14px;'>●</span> "
            f"<b>{name_display}</b>"
            f"<span style='color:{P.SLATE_500}; font-size:10px;'>{stat_str}</span>"
        )
        lbl_name.setTextFormat(Qt.RichText)
        lbl_name.setFixedWidth(180)
        row_layout.addWidget(lbl_name)

        rule_data = rules_dict.get(key, {})
        current_rule = rule_data.get("rule", "none")
        top_x = rule_data.get("top_x", 1)
        min_prob = rule_data.get("min_prob", med_p)

        chk_top = QCheckBox("In Top")
        spin_top = QSpinBox()
        spin_top.setRange(1, max_top)
        spin_top.setValue(top_x)

        is_top = current_rule in ("top", "dominant")
        chk_top.setChecked(is_top)
        spin_top.setEnabled(is_top)

        row_layout.addWidget(chk_top)
        row_layout.addWidget(spin_top)
        row_layout.addSpacing(10)

        chk_prob = QCheckBox("Prob >=")
        slider_prob = QSlider(Qt.Horizontal)
        slider_prob.setRange(0, 100)
        slider_prob.setValue(int(min_prob * 100))
        slider_prob.setFixedWidth(75)

        lbl_prob_val = QLabel(f"{min_prob:.2f}")
        lbl_prob_val.setFixedWidth(28)
        lbl_prob_val.setStyleSheet("font-size: 10px; color: palette(mid);")

        chk_prob.setChecked(current_rule == "prob")
        slider_prob.setEnabled(current_rule == "prob")

        row_layout.addWidget(chk_prob)
        row_layout.addWidget(slider_prob)
        row_layout.addWidget(lbl_prob_val)
        row_layout.addStretch()

        def make_top_toggle(k, cp, st, sp):
            def toggler(checked):
                if checked:
                    cp.setChecked(False)
                    st.setEnabled(True)
                    sp.setEnabled(False)
                    rules_dict[k]["rule"] = "top"
                else:
                    st.setEnabled(False)
                    if not cp.isChecked():
                        rules_dict[k]["rule"] = "none"
                    st.setValue(1)
                    rules_dict[k]["top_x"] = 1
                widget._on_rule_updated()
            return toggler

        def make_prob_toggle(k, ct, st, sp, lbl, default_med):
            def toggler(checked):
                if checked:
                    ct.setChecked(False)
                    st.setEnabled(False)
                    sp.setEnabled(True)
                    rules_dict[k]["rule"] = "prob"
                else:
                    sp.setEnabled(False)
                    if not ct.isChecked():
                        rules_dict[k]["rule"] = "none"
                    sp.setValue(int(default_med * 100))
                    lbl.setText(f"{default_med:.2f}")
                    rules_dict[k]["min_prob"] = default_med
                widget._on_rule_updated()
            return toggler

        def make_top_changed(k):
            def handler(val):
                rules_dict[k]["top_x"] = val
                widget._on_rule_updated()
            return handler

        def make_prob_changed(k, lbl):
            def handler(val):
                f_val = val / 100.0
                lbl.setText(f"{f_val:.2f}")
                rules_dict[k]["min_prob"] = f_val
                widget._on_rule_updated()
            return handler

        chk_top.toggled.connect(make_top_toggle(key, chk_prob, spin_top, slider_prob))
        chk_prob.toggled.connect(make_prob_toggle(key, chk_top, spin_top, slider_prob, lbl_prob_val, med_p))
        spin_top.valueChanged.connect(make_top_changed(key))
        slider_prob.valueChanged.connect(make_prob_changed(key, lbl_prob_val))

        target_layout.addWidget(row_widget)


def build_polarity_ui_rows(widget):
    _build_metric_ui_rows(
        widget=widget,
        target_layout=widget.polarity_layout,
        rules_dict=widget.polarity_rules,
        keys=POLARITY_KEYS,
        palette=POLARITY_PALETTE,
        default_color=P.SLATE_500,
        stats_has_key="has_polarity_data",
        stats_section="polarity",
        missing_label="Polarity metadata not detected in current corpus.",
        max_top=3,
    )


def build_emotion_ui_rows(widget):
    _build_metric_ui_rows(
        widget=widget,
        target_layout=widget.emotion_layout,
        rules_dict=widget.emotion_rules,
        keys=EMOTION_KEYS,
        palette=EMOTION_PALETTE,
        default_color=P.SLATE_300,
        stats_has_key="has_emotion_data",
        stats_section="emotion",
        missing_label="Emotion metadata not detected in current corpus.",
        max_top=6,
    )
