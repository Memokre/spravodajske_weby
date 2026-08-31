import json
import numpy as np
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QLabel, QCheckBox, QSpinBox
from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QSlider

def extract_and_update_settings(corpus, current_settings):
    """
    Parses the corpus for topics_json, calculates medians, 
    and updates the current_settings dictionary.
    Returns: (updated_settings, new_topics_found, has_topics_var)
    """
    all_vars = corpus.domain.variables + corpus.domain.metas
    topics_var = next((m for m in all_vars if m.name in ("TOPICS", "topics_json", "topics")), None)
    
    if not topics_var:
        return current_settings, False, False
        
    values_per_topic = {}
    for row in corpus:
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

    new_topics_found = False
    settings_migrated = False
    updated_settings = dict(current_settings)
    
    for t_name, vals in values_per_topic.items():
        if t_name not in updated_settings:
            med = float(np.median(vals)) if vals else 0.50
            updated_settings[t_name] = {
                "rule": "none",
                "top_x": 3,
                "ratio": round(med, 2),
                "avg": round(med, 2)
            }
            new_topics_found = True
        elif "rule" not in updated_settings[t_name]:
            old_active = updated_settings[t_name].get("active", False)
            old_thresh = updated_settings[t_name].get("threshold", 0.50)
            updated_settings[t_name] = {
                "rule": "ratio" if old_active else "none",
                "top_x": 3,
                "ratio": old_thresh,
                "avg": old_thresh
            }
            settings_migrated = True
        elif "avg" not in updated_settings[t_name]:
            med = float(np.median(vals)) if vals else 0.50
            updated_settings[t_name]["avg"] = round(med, 2)
            settings_migrated = True

    return updated_settings, (new_topics_found or settings_migrated), True

def build_topic_ui_rows(widget):
    """
    Builds the PyQt rows for the topics using the widget's layout and settings.
    Requires widget to have: topics_layout, topic_settings, sort_mode, commit.deferred, _update_val
    """
    while widget.topics_layout.count():
        item = widget.topics_layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()

    if not widget.topic_settings:
        lbl = QLabel("Waiting for data")
        lbl.setStyleSheet("color: gray; font-style: italic; margin: 10px;")
        widget.topics_layout.addWidget(lbl)
        return

    topic_items = []
    for t_name, data in widget.topic_settings.items():
        topic_items.append((t_name, data.get("avg", 0.0)))
        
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
        spin_top.setRange(1, 20)
        spin_top.setValue(top_x)
        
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
                widget.commit.deferred()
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
                widget.commit.deferred()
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
