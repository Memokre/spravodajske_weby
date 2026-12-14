import json
import numpy as np
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QCheckBox, QSpinBox, QSlider, QPushButton
from AnyQt.QtCore import Qt
from Addons.Czech_journals.widgets.common.style import P


def extract_and_update_settings(corpus, current_settings, topic_memory=None, is_stopped_cb=None):
    if topic_memory is None:
        topic_memory = {}

    all_vars = corpus.domain.variables + corpus.domain.metas
    topics_var = next((m for m in all_vars if m.name in ("TOPICS", "topics_json", "topics")), None)

    if not topics_var:
        return current_settings, topic_memory, False, False

    values_per_topic = {}
    for row in corpus:
        if is_stopped_cb and is_stopped_cb():
            return current_settings, topic_memory, False, False
        val = row[topics_var]
        if not (isinstance(val, float) and np.isnan(val)):
            str_val = topics_var.str_val(val)
            if str_val and str_val.strip() != "nan" and str_val.strip() != "Unknown":
                try:
                    parsed = json.loads(str_val)
                    for item in parsed:
                        t_name = item.get("name")
                        t_val = item.get("value", 0.0)
                        if t_name:
                            if t_name not in values_per_topic:
                                values_per_topic[t_name] = []
                            values_per_topic[t_name].append(t_val)
                except Exception:
                    pass

    updated_memory = dict(topic_memory)
    for t_name, data in current_settings.items():
        if data.get("rule", "none") != "none":
            updated_memory[t_name] = {
                "rule": data["rule"],
                "top_x": data.get("top_x", 3),
                "ratio": data.get("ratio", 0.50),
            }

    new_topics_found = False
    settings_migrated = False
    updated_settings = {
        k: v for k, v in current_settings.items() if k in values_per_topic
    }
    stale_removed = len(updated_settings) < len(current_settings)

    for t_name, vals in values_per_topic.items():
        med = float(np.median(vals)) if vals else 0.0

        if t_name not in updated_settings:
            if t_name in updated_memory:
                saved = updated_memory[t_name]
                updated_settings[t_name] = {
                    "rule": saved.get("rule", "none"),
                    "top_x": saved.get("top_x", 3),
                    "ratio": saved.get("ratio", round(med, 2)),
                    "avg": round(med, 2),
                }
            else:
                updated_settings[t_name] = {
                    "rule": "none",
                    "top_x": 3,
                    "ratio": round(med, 2),
                    "avg": round(med, 2),
                }
                new_topics_found = True
        elif "rule" not in updated_settings[t_name]:
            old_active = updated_settings[t_name].get("active", False)
            old_thresh = updated_settings[t_name].get("threshold", 0.50)
            updated_settings[t_name] = {
                "rule": "ratio" if old_active else "none",
                "top_x": 3,
                "ratio": old_thresh,
                "avg": old_thresh,
            }
            settings_migrated = True
        elif "avg" not in updated_settings[t_name]:
            updated_settings[t_name]["avg"] = round(med, 2)
            settings_migrated = True
        else:
            updated_settings[t_name]["avg"] = round(med, 2)

    for t_name, data in updated_settings.items():
        if data.get("rule", "none") != "none":
            updated_memory[t_name] = {
                "rule": data["rule"],
                "top_x": data.get("top_x", 3),
                "ratio": data.get("ratio", 0.50),
            }
        elif t_name in updated_memory:
            del updated_memory[t_name]

    is_changed = new_topics_found or settings_migrated or stale_removed
    return updated_settings, updated_memory, is_changed, len(values_per_topic) > 0


def build_topic_ui_rows(widget):
    """
    Builds the PyQt rows for the topics using the widget's layout and settings.
    Requires widget to have: topics_layout, topic_settings, sort_mode, set_apply_pending, _update_val
    """
    while widget.topics_layout.count():
        item = widget.topics_layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()

    if not widget.topic_settings:
        memory = getattr(widget, "topic_memory", {})
        ghost_active = any(d.get("rule", "none") != "none" for d in memory.values())
        if not ghost_active:
            return

    topic_items = []
    for t_name, data in widget.topic_settings.items():
        topic_items.append((t_name, data.get("avg", 0.0)))

    if getattr(widget, "show_all_rules", False):
        topic_items = [
            (t, avg) for t, avg in topic_items
            if widget.topic_settings[t].get("rule", "none") != "none"
        ]

    if widget.sort_mode == 0:
        topic_items.sort(key=lambda x: x[0].lower())
    elif widget.sort_mode == 1:
        topic_items.sort(key=lambda x: x[0].lower(), reverse=True)
    elif widget.sort_mode == 2:
        topic_items.sort(key=lambda x: x[1], reverse=True)
    elif widget.sort_mode == 3:
        topic_items.sort(key=lambda x: x[1])


    for topic, avg in topic_items:
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 4, 0, 4)

        rule = widget.topic_settings[topic].get("rule", "none")
        top_x = widget.topic_settings[topic].get("top_x", 3)
        ratio = widget.topic_settings[topic].get("ratio", 0.50)

        lbl_topic = QLabel(f"{topic} ({avg:.2f})")
        lbl_topic.setFixedWidth(200)
        row_layout.addWidget(lbl_topic)

        chk_top = QCheckBox("In Top")
        spin_top = QSpinBox()
        max_top = max(1, len(widget.topic_settings)) if widget.topic_settings else 10000
        spin_top.setRange(1, max_top)
        spin_top.setValue(min(top_x, max_top))
        
        chk_top.setChecked(rule == "top")
        spin_top.setEnabled(rule == "top")

        row_layout.addWidget(chk_top)
        row_layout.addWidget(spin_top)
        row_layout.addSpacing(20)

        chk_ratio = QCheckBox("Ratio >=")
        slider_ratio = QSlider(Qt.Horizontal)
        slider_ratio.setRange(1, 100)
        slider_ratio.setValue(int(ratio * 100))
        
        lbl_ratio_val = QLabel(f"{ratio:.2f}")
        lbl_ratio_val.setFixedWidth(30)
        
        chk_ratio.setChecked(rule == "ratio")
        slider_ratio.setEnabled(rule == "ratio")

        row_layout.addWidget(chk_ratio)
        row_layout.addWidget(slider_ratio)
        row_layout.addWidget(lbl_ratio_val)
        row_layout.addStretch()

        def make_top_toggler(t, ct, cr, st, sr):
            def toggler(checked):
                if checked:
                    cr.setChecked(False)
                    st.setEnabled(True)
                    sr.setEnabled(False)
                    widget.topic_settings[t]["rule"] = "top"
                else:
                    st.setEnabled(False)
                    if not cr.isChecked():
                        widget.topic_settings[t]["rule"] = "none"
                    st.setValue(3)
                    widget.topic_settings[t]["top_x"] = 3
                widget.topic_settings = dict(widget.topic_settings)
                widget._sync_memory()
                if hasattr(widget, "set_apply_pending"):
                    widget.set_apply_pending()
            return toggler

        def make_ratio_toggler(t, ct, cr, st, sr, lbl, avg_val):
            def toggler(checked):
                if checked:
                    ct.setChecked(False)
                    sr.setEnabled(True)
                    st.setEnabled(False)
                    widget.topic_settings[t]["rule"] = "ratio"
                else:
                    sr.setEnabled(False)
                    if not ct.isChecked():
                        widget.topic_settings[t]["rule"] = "none"
                    sr.setValue(int(avg_val * 100))

                    lbl.setText(f"{avg_val:.2f}")
                    widget.topic_settings[t]["ratio"] = avg_val
                widget.topic_settings = dict(widget.topic_settings)
                widget._sync_memory()
                if hasattr(widget, "set_apply_pending"):
                    widget.set_apply_pending()
            return toggler


        chk_top.toggled.connect(make_top_toggler(topic, chk_top, chk_ratio, spin_top, slider_ratio))
        chk_ratio.toggled.connect(make_ratio_toggler(topic, chk_top, chk_ratio, spin_top, slider_ratio, lbl_ratio_val, avg))

        spin_top.valueChanged.connect(lambda val, t=topic: widget._update_val(t, "top_x", val))
        
        def on_slider_changed(val, t=topic, lbl=lbl_ratio_val):
            f_val = val / 100.0
            lbl.setText(f"{f_val:.2f}")
            widget._update_val(t, "ratio", f_val)
            
        slider_ratio.valueChanged.connect(on_slider_changed)
        widget.topics_layout.addWidget(row_widget)

    memory = getattr(widget, "topic_memory", {})
    ghost_topics = [
        t for t, data in memory.items()
        if t not in widget.topic_settings and data.get("rule", "none") != "none"
    ]

    if ghost_topics:
        sep = QWidget()
        sep_layout = QHBoxLayout(sep)
        sep_layout.setContentsMargins(0, 8, 0, 2)
        sep_lbl = QLabel("Saved rules, not in current data")

        sep_lbl.setStyleSheet(f"color: {P.SLATE_300}; font-size: 10px; font-style: italic;")
        sep_layout.addWidget(sep_lbl)
        sep_layout.addStretch()
        widget.topics_layout.addWidget(sep)

        ghost_sorted = sorted(ghost_topics, key=lambda x: x.lower())

        for topic in ghost_sorted:
            saved = memory[topic]
            rule = saved.get("rule", "none")
            top_x = saved.get("top_x", 3)
            ratio = saved.get("ratio", 0.50)

            if rule == "top":
                rule_desc = f"In Top {top_x}"
            elif rule == "ratio":
                rule_desc = f"Ratio >= {ratio:.2f}"
            else:
                rule_desc = "no rule"

            ghost_row = QWidget()
            ghost_row.setStyleSheet(
                f"QWidget {{ background: {P.SLATE_100}; border-left: 3px solid {P.ACCENT}; border-radius: 2px; }}"
            )
            ghost_layout = QHBoxLayout(ghost_row)
            ghost_layout.setContentsMargins(8, 3, 4, 3)

            lbl_name = QLabel(topic)
            lbl_name.setFixedWidth(200)
            lbl_name.setStyleSheet(f"color: {P.SLATE_300}; font-style: italic;")
            ghost_layout.addWidget(lbl_name)

            lbl_rule = QLabel(rule_desc)
            lbl_rule.setStyleSheet(f"color: {P.SLATE_500}; font-size: 10px;")
            ghost_layout.addWidget(lbl_rule)

            ghost_layout.addStretch()

            btn_forget = QPushButton("×")
            btn_forget.setToolTip(f"Remove saved rule for {topic}")
            btn_forget.setAccessibleName(f"Remove saved rule for {topic}")

            btn_forget.setStyleSheet(
                f"font-size: 9px; padding: 2px 6px; border: 1px solid {P.SLATE_200}; "
                f"border-radius: 3px; background: {P.RED_50}; color: {P.DANGER}; border-left: 1px solid {P.SLATE_200};"
            )
            btn_forget.clicked.connect(lambda checked=False, t=topic: widget._forget_topic(t))
            ghost_layout.addWidget(btn_forget)

            widget.topics_layout.addWidget(ghost_row)

def evaluate_topic_filter(corpus, active_rules, filter_mode, exclude_topicless, is_stopped_cb=None):
    all_vars = corpus.domain.variables + corpus.domain.metas
    topics_var = next((m for m in all_vars if m.name in ("TOPICS", "topics_json", "topics")), None)

    if not topics_var:
        return [], []

    matching_indices = []
    opposite_indices = []

    for i, row in enumerate(corpus):
        if is_stopped_cb and is_stopped_cb():
            return [], []
        val = row[topics_var]
        is_topicless = False
        parsed_sorted = []
        topic_ratios = {}
        top_topics = []

        if val is None or (isinstance(val, float) and np.isnan(val)):
            is_topicless = True
        else:
            str_val = topics_var.str_val(val)
            if not str_val or str_val.strip() in ["nan", "Unknown"]:
                is_topicless = True
            else:
                try:
                    parsed = json.loads(str_val)
                    if not isinstance(parsed, list):
                        is_topicless = True
                    else:
                        valid_items = [
                            item for item in parsed
                            if isinstance(item, dict) and item.get("name") and item.get("value", 0.0) > 0
                        ]
                        if not valid_items:
                            is_topicless = True
                        else:
                            parsed_sorted = sorted(valid_items, key=lambda x: x.get("value", 0.0), reverse=True)
                            topic_ratios = {item.get("name"): item.get("value", 0.0) for item in parsed_sorted}
                            top_topics = [item.get("name") for item in parsed_sorted]
                except Exception:
                    is_topicless = True

        if is_topicless:
            if exclude_topicless:
                opposite_indices.append(i)
                continue
            if not active_rules:
                matching_indices.append(i)
                continue
            opposite_indices.append(i)
            continue

        matches_any = False
        matches_all = True

        if not active_rules:
            matches_any = True
        else:
            evaluated_count = 0
            for t_name, settings in active_rules.items():
                rule = settings.get("rule", "none")
                
                if rule == "none":  # HIGHLIGHT: prevents unselected topics from forcing matches_all to False
                    continue
                    
                evaluated_count += 1
                is_match = False

                if rule == "top":
                    top_x = settings.get("top_x", 3)
                    is_match = t_name in top_topics[:top_x] and topic_ratios.get(t_name, 0.0) > 0
                elif rule == "ratio":
                    thresh = settings.get("ratio", 0.50)
                    is_match = topic_ratios.get(t_name, 0.0) >= thresh

                if is_match:
                    matches_any = True
                else:
                    matches_all = False
            
            if evaluated_count == 0:  # HIGHLIGHT: fallback to match all if every topic in the dictionary was set to "none"
                matches_any = True
                matches_all = True

        if (filter_mode == 0 and matches_any) or (filter_mode == 1 and matches_all):
            matching_indices.append(i)
        else:
            opposite_indices.append(i)

    return matching_indices, opposite_indices