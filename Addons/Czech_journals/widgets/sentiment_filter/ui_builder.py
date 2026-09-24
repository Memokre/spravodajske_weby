from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QCheckBox, QSlider, QSpinBox
from AnyQt.QtCore import Qt
from Addons.Czech_journals.utils.corpus import POLARITY_PALETTE, EMOTION_PALETTE
from .core import POLARITY_KEYS, EMOTION_KEYS

def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w:
            w.deleteLater()

def build_polarity_ui_rows(widget):
    clear_layout(widget.polarity_layout)
    stats = getattr(widget, "corpus_stats", None)
    has_data = stats and stats.get("has_polarity_data", False)

    if not has_data and widget.corpus:
        lbl_info = QLabel("Polarity metadata not detected in current corpus.")
        lbl_info.setStyleSheet("color: #94a3b8; font-style: italic; padding: 6px;")
        widget.polarity_layout.addWidget(lbl_info)
        return

    for key in POLARITY_KEYS:
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(4, 3, 4, 3)
        row_layout.setSpacing(6)

        color = POLARITY_PALETTE.get(key, "#64748B")
        name_display = key.capitalize()

        med_p = 0.50
        stat_str = ""
        if stats and "polarity" in stats and key in stats["polarity"]:
            p_info = stats["polarity"][key]
            pct = p_info.get("percent", 0.0)
            med_p = p_info.get("median_prob", 0.50)
            stat_str = f" ({pct}% | med {med_p:.2f})"

        lbl_name = QLabel(f"<span style='color:{color}; font-size:14px;'>●</span> <b>{name_display}</b><span style='color:#64748b; font-size:10px;'>{stat_str}</span>")
        lbl_name.setTextFormat(Qt.RichText)
        lbl_name.setFixedWidth(180)
        row_layout.addWidget(lbl_name)

        rule_data = widget.polarity_rules.get(key, {})
        current_rule = rule_data.get("rule", "none")
        top_x = rule_data.get("top_x", 1)
        min_prob = rule_data.get("min_prob", med_p)

        chk_top = QCheckBox("In Top")
        spin_top = QSpinBox()
        spin_top.setRange(1, 3)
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
        lbl_prob_val.setStyleSheet("font-size: 10px; color: #475569;")

        chk_prob.setChecked(current_rule == "prob")
        slider_prob.setEnabled(current_rule == "prob")

        row_layout.addWidget(chk_prob)
        row_layout.addWidget(slider_prob)
        row_layout.addWidget(lbl_prob_val)
        row_layout.addStretch()

        def make_pol_top_toggle(k, ct, cp, st, sp):
            def toggler(checked):
                if checked:
                    cp.setChecked(False)
                    st.setEnabled(True)
                    sp.setEnabled(False)
                    widget.polarity_rules[k]["rule"] = "top"
                else:
                    st.setEnabled(False)
                    if not cp.isChecked():
                        widget.polarity_rules[k]["rule"] = "none"
                    st.setValue(1)
                    widget.polarity_rules[k]["top_x"] = 1
                widget._on_rule_updated()
            return toggler

        def make_pol_prob_toggle(k, ct, cp, st, sp, lbl, default_med):
            def toggler(checked):
                if checked:
                    ct.setChecked(False)
                    st.setEnabled(False)
                    sp.setEnabled(True)
                    widget.polarity_rules[k]["rule"] = "prob"
                else:
                    sp.setEnabled(False)
                    if not ct.isChecked():
                        widget.polarity_rules[k]["rule"] = "none"
                    sp.setValue(int(default_med * 100))
                    lbl.setText(f"{default_med:.2f}")
                    widget.polarity_rules[k]["min_prob"] = default_med
                widget._on_rule_updated()
            return toggler

        def make_pol_top_changed(k):
            def handler(val):
                widget.polarity_rules[k]["top_x"] = val
                widget._on_rule_updated()
            return handler

        def make_pol_prob_changed(k, lbl):
            def handler(val):
                f_val = val / 100.0
                lbl.setText(f"{f_val:.2f}")
                widget.polarity_rules[k]["min_prob"] = f_val
                widget._on_rule_updated()
            return handler

        chk_top.toggled.connect(make_pol_top_toggle(key, chk_top, chk_prob, spin_top, slider_prob))
        chk_prob.toggled.connect(make_pol_prob_toggle(key, chk_top, chk_prob, spin_top, slider_prob, lbl_prob_val, med_p))
        spin_top.valueChanged.connect(make_pol_top_changed(key))
        slider_prob.valueChanged.connect(make_pol_prob_changed(key, lbl_prob_val))

        widget.polarity_layout.addWidget(row_widget)

def build_emotion_ui_rows(widget):
    clear_layout(widget.emotion_layout)
    stats = getattr(widget, "corpus_stats", None)
    has_data = stats and stats.get("has_emotion_data", False)

    if not has_data and widget.corpus:
        lbl_info = QLabel("Emotion metadata not detected in current corpus.")
        lbl_info.setStyleSheet("color: #94a3b8; font-style: italic; padding: 6px;")
        widget.emotion_layout.addWidget(lbl_info)
        return

    for key in EMOTION_KEYS:
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(4, 3, 4, 3)
        row_layout.setSpacing(6)

        color = EMOTION_PALETTE.get(key, "#94A3B8")
        name_display = key.capitalize()

        med_p = 0.50
        stat_str = ""
        if stats and "emotion" in stats and key in stats["emotion"]:
            e_info = stats["emotion"][key]
            pct = e_info.get("percent", 0.0)
            med_p = e_info.get("median_prob", 0.50)
            stat_str = f" ({pct}% | med {med_p:.2f})"

        lbl_name = QLabel(f"<span style='color:{color}; font-size:14px;'>●</span> <b>{name_display}</b><span style='color:#64748b; font-size:10px;'>{stat_str}</span>")
        lbl_name.setTextFormat(Qt.RichText)
        lbl_name.setFixedWidth(180)
        row_layout.addWidget(lbl_name)

        rule_data = widget.emotion_rules.get(key, {})
        current_rule = rule_data.get("rule", "none")
        top_x = rule_data.get("top_x", 1)
        min_prob = rule_data.get("min_prob", med_p)

        chk_top = QCheckBox("In Top")
        spin_top = QSpinBox()
        spin_top.setRange(1, 6)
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
        lbl_prob_val.setStyleSheet("font-size: 10px; color: #475569;")

        chk_prob.setChecked(current_rule == "prob")
        slider_prob.setEnabled(current_rule == "prob")

        row_layout.addWidget(chk_prob)
        row_layout.addWidget(slider_prob)
        row_layout.addWidget(lbl_prob_val)
        row_layout.addStretch()

        def make_emo_top_toggle(k, ct, cp, st, sp):
            def toggler(checked):
                if checked:
                    cp.setChecked(False)
                    st.setEnabled(True)
                    sp.setEnabled(False)
                    widget.emotion_rules[k]["rule"] = "top"
                else:
                    st.setEnabled(False)
                    if not cp.isChecked():
                        widget.emotion_rules[k]["rule"] = "none"
                    st.setValue(1)
                    widget.emotion_rules[k]["top_x"] = 1
                widget._on_rule_updated()
            return toggler

        def make_emo_prob_toggle(k, ct, cp, st, sp, lbl, default_med):
            def toggler(checked):
                if checked:
                    ct.setChecked(False)
                    st.setEnabled(False)
                    sp.setEnabled(True)
                    widget.emotion_rules[k]["rule"] = "prob"
                else:
                    sp.setEnabled(False)
                    if not ct.isChecked():
                        widget.emotion_rules[k]["rule"] = "none"
                    sp.setValue(int(default_med * 100))
                    lbl.setText(f"{default_med:.2f}")
                    widget.emotion_rules[k]["min_prob"] = default_med
                widget._on_rule_updated()
            return toggler

        def make_emo_top_changed(k):
            def handler(val):
                widget.emotion_rules[k]["top_x"] = val
                widget._on_rule_updated()
            return handler

        def make_emo_prob_changed(k, lbl):
            def handler(val):
                f_val = val / 100.0
                lbl.setText(f"{f_val:.2f}")
                widget.emotion_rules[k]["min_prob"] = f_val
                widget._on_rule_updated()
            return handler

        chk_top.toggled.connect(make_emo_top_toggle(key, chk_top, chk_prob, spin_top, slider_prob))
        chk_prob.toggled.connect(make_emo_prob_toggle(key, chk_top, chk_prob, spin_top, slider_prob, lbl_prob_val, med_p))
        spin_top.valueChanged.connect(make_emo_top_changed(key))
        slider_prob.valueChanged.connect(make_emo_prob_changed(key, lbl_prob_val))

        widget.emotion_layout.addWidget(row_widget)
