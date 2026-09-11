from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QCheckBox, QSlider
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

        stat_str = ""
        if stats and "polarity" in stats and key in stats["polarity"]:
            p_info = stats["polarity"][key]
            pct = p_info.get("percent", 0.0)
            avg_p = p_info.get("avg_prob", 0.0)
            stat_str = f" ({pct}% | avg {avg_p:.2f})"

        lbl_name = QLabel(f"<span style='color:{color}; font-size:14px;'>●</span> <b>{name_display}</b><span style='color:#64748b; font-size:10px;'>{stat_str}</span>")
        lbl_name.setTextFormat(Qt.RichText)
        lbl_name.setFixedWidth(190)
        row_layout.addWidget(lbl_name)

        rule_data = widget.polarity_rules.get(key, {})
        current_rule = rule_data.get("rule", "none")
        min_score = rule_data.get("min_score", 0.0)
        min_prob = rule_data.get("min_prob", 0.50)

        chk_dom = QCheckBox("Dominant")
        chk_dom.setChecked(current_rule == "dominant")

        slider_score = QSlider(Qt.Horizontal)
        slider_score.setRange(0, 100)
        slider_score.setValue(int(min_score * 100))
        slider_score.setEnabled(current_rule == "dominant")
        slider_score.setFixedWidth(80)

        lbl_score_val = QLabel(f"{min_score:.2f}")
        lbl_score_val.setFixedWidth(28)
        lbl_score_val.setStyleSheet("font-size: 10px; color: #475569;")

        row_layout.addWidget(chk_dom)
        row_layout.addWidget(slider_score)
        row_layout.addWidget(lbl_score_val)

        row_layout.addSpacing(10)

        chk_prob = QCheckBox("Prob >=")
        chk_prob.setChecked(current_rule == "prob")

        slider_prob = QSlider(Qt.Horizontal)
        slider_prob.setRange(0, 100)
        slider_prob.setValue(int(min_prob * 100))
        slider_prob.setEnabled(current_rule == "prob")
        slider_prob.setFixedWidth(80)

        lbl_prob_val = QLabel(f"{min_prob:.2f}")
        lbl_prob_val.setFixedWidth(28)
        lbl_prob_val.setStyleSheet("font-size: 10px; color: #475569;")

        row_layout.addWidget(chk_prob)
        row_layout.addWidget(slider_prob)
        row_layout.addWidget(lbl_prob_val)
        row_layout.addStretch()

        def make_pol_dom_toggle(k, cd, cp, ss, sp):
            def toggler(checked):
                if checked:
                    cp.setChecked(False)
                    sp.setEnabled(False)
                    ss.setEnabled(True)
                    widget.polarity_rules[k]["rule"] = "dominant"
                else:
                    ss.setEnabled(False)
                    if not cp.isChecked():
                        widget.polarity_rules[k]["rule"] = "none"
                widget._on_rule_updated()
            return toggler

        def make_pol_prob_toggle(k, cd, cp, ss, sp):
            def toggler(checked):
                if checked:
                    cd.setChecked(False)
                    ss.setEnabled(False)
                    sp.setEnabled(True)
                    widget.polarity_rules[k]["rule"] = "prob"
                else:
                    sp.setEnabled(False)
                    if not cd.isChecked():
                        widget.polarity_rules[k]["rule"] = "none"
                widget._on_rule_updated()
            return toggler

        def make_score_changed(k, lbl):
            def handler(val):
                f_val = val / 100.0
                lbl.setText(f"{f_val:.2f}")
                widget.polarity_rules[k]["min_score"] = f_val
                widget._on_rule_updated()
            return handler

        def make_prob_changed(k, lbl):
            def handler(val):
                f_val = val / 100.0
                lbl.setText(f"{f_val:.2f}")
                widget.polarity_rules[k]["min_prob"] = f_val
                widget._on_rule_updated()
            return handler

        chk_dom.toggled.connect(make_pol_dom_toggle(key, chk_dom, chk_prob, slider_score, slider_prob))
        chk_prob.toggled.connect(make_pol_prob_toggle(key, chk_dom, chk_prob, slider_score, slider_prob))
        slider_score.valueChanged.connect(make_score_changed(key, lbl_score_val))
        slider_prob.valueChanged.connect(make_prob_changed(key, lbl_prob_val))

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

        stat_str = ""
        if stats and "emotion" in stats and key in stats["emotion"]:
            e_info = stats["emotion"][key]
            pct = e_info.get("percent", 0.0)
            avg_p = e_info.get("avg_prob", 0.0)
            stat_str = f" ({pct}% | avg {avg_p:.2f})"

        lbl_name = QLabel(f"<span style='color:{color}; font-size:14px;'>●</span> <b>{name_display}</b><span style='color:#64748b; font-size:10px;'>{stat_str}</span>")
        lbl_name.setTextFormat(Qt.RichText)
        lbl_name.setFixedWidth(190)
        row_layout.addWidget(lbl_name)

        rule_data = widget.emotion_rules.get(key, {})
        current_rule = rule_data.get("rule", "none")
        min_score = rule_data.get("min_score", 0.0)
        min_prob = rule_data.get("min_prob", 0.50)

        chk_dom = QCheckBox("Dominant")
        chk_dom.setChecked(current_rule == "dominant")

        slider_score = QSlider(Qt.Horizontal)
        slider_score.setRange(0, 100)
        slider_score.setValue(int(min_score * 100))
        slider_score.setEnabled(current_rule == "dominant")
        slider_score.setFixedWidth(80)

        lbl_score_val = QLabel(f"{min_score:.2f}")
        lbl_score_val.setFixedWidth(28)
        lbl_score_val.setStyleSheet("font-size: 10px; color: #475569;")

        row_layout.addWidget(chk_dom)
        row_layout.addWidget(slider_score)
        row_layout.addWidget(lbl_score_val)

        row_layout.addSpacing(10)

        chk_prob = QCheckBox("Prob >=")
        chk_prob.setChecked(current_rule == "prob")

        slider_prob = QSlider(Qt.Horizontal)
        slider_prob.setRange(0, 100)
        slider_prob.setValue(int(min_prob * 100))
        slider_prob.setEnabled(current_rule == "prob")
        slider_prob.setFixedWidth(80)

        lbl_prob_val = QLabel(f"{min_prob:.2f}")
        lbl_prob_val.setFixedWidth(28)
        lbl_prob_val.setStyleSheet("font-size: 10px; color: #475569;")

        row_layout.addWidget(chk_prob)
        row_layout.addWidget(slider_prob)
        row_layout.addWidget(lbl_prob_val)
        row_layout.addStretch()

        def make_emo_dom_toggle(k, cd, cp, ss, sp):
            def toggler(checked):
                if checked:
                    cp.setChecked(False)
                    sp.setEnabled(False)
                    ss.setEnabled(True)
                    widget.emotion_rules[k]["rule"] = "dominant"
                else:
                    ss.setEnabled(False)
                    if not cp.isChecked():
                        widget.emotion_rules[k]["rule"] = "none"
                widget._on_rule_updated()
            return toggler

        def make_emo_prob_toggle(k, cd, cp, ss, sp):
            def toggler(checked):
                if checked:
                    cd.setChecked(False)
                    ss.setEnabled(False)
                    sp.setEnabled(True)
                    widget.emotion_rules[k]["rule"] = "prob"
                else:
                    sp.setEnabled(False)
                    if not cd.isChecked():
                        widget.emotion_rules[k]["rule"] = "none"
                widget._on_rule_updated()
            return toggler

        def make_emo_score_changed(k, lbl):
            def handler(val):
                f_val = val / 100.0
                lbl.setText(f"{f_val:.2f}")
                widget.emotion_rules[k]["min_score"] = f_val
                widget._on_rule_updated()
            return handler

        def make_emo_prob_changed(k, lbl):
            def handler(val):
                f_val = val / 100.0
                lbl.setText(f"{f_val:.2f}")
                widget.emotion_rules[k]["min_prob"] = f_val
                widget._on_rule_updated()
            return handler

        chk_dom.toggled.connect(make_emo_dom_toggle(key, chk_dom, chk_prob, slider_score, slider_prob))
        chk_prob.toggled.connect(make_emo_prob_toggle(key, chk_dom, chk_prob, slider_score, slider_prob))
        slider_score.valueChanged.connect(make_emo_score_changed(key, lbl_score_val))
        slider_prob.valueChanged.connect(make_emo_prob_changed(key, lbl_prob_val))

        widget.emotion_layout.addWidget(row_widget)
