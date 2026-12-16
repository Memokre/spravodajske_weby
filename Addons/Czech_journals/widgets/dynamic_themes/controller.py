import math
from AnyQt.QtCore import Qt
from AnyQt.QtGui import QBrush, QColor, QFont
from AnyQt.QtWidgets import QTreeWidgetItem

from Addons.Czech_journals.utils.corpus import (
    detect_corpus_attributes,
    find_corpus_variable,
    get_instance_value,
    parse_date_value,
)
from .table_builder import (
    build_classified_target,
    build_themes_summary,
    build_theme_timeline_table,
)


_STATUS_COLORS = {
    "emerging": QColor(220, 252, 231),
    "ongoing": QColor(219, 234, 254),
    "decaying": QColor(254, 243, 199),
    "resurfacing": QColor(243, 232, 255),
    "passed": QColor(241, 245, 249),
    "unverified": QColor(241, 245, 249),
}


def handle_header_click(widget, col):
    if widget._sort_col == col:
        widget._sort_order = (
            Qt.AscendingOrder if widget._sort_order == Qt.DescendingOrder else Qt.DescendingOrder
        )
    else:
        widget._sort_col = col
        widget._sort_order = Qt.DescendingOrder if col in (2, 3, 4, 5) else Qt.AscendingOrder
    widget.theme_tree.header().setSortIndicator(widget._sort_col, widget._sort_order)
    render_themes(widget)


def _sorted_themes(widget):
    reverse = widget._sort_order == Qt.DescendingOrder
    col = widget._sort_col
    if col == 0:
        key_fn = lambda th: th.get("theme_label", "").lower()
    elif col == 1:
        key_fn = lambda th: th.get("theme_status", "").lower()
    elif col == 2:
        key_fn = lambda th: th.get("article_count", 0)
    elif col == 3:
        key_fn = lambda th: th.get("unique_sources", 0)
    elif col == 4:
        key_fn = lambda th: (
            th["novelty_score"] if not math.isnan(th.get("novelty_score", float("nan"))) else -1.0
        )
    elif col == 5:
        key_fn = lambda th: th.get("current_awareness", 0.0)
    elif col == 6:
        key_fn = lambda th: th.get("top_ners", "").lower()
    else:
        key_fn = lambda th: th.get("theme_id", "")
    return sorted(widget._themes, key=key_fn, reverse=reverse)


def _build_baseline_child_items(widget, baseline_members, italic_font):
    if not baseline_members or widget.baseline_corpus is None:
        return []
    b_corpus = widget.baseline_corpus
    b_vars = widget._baseline_attr_vars or detect_corpus_attributes(b_corpus)
    var_title = b_vars.get("title")
    var_source = b_vars.get("source")
    var_author = b_vars.get("author")
    var_date = b_vars.get("date")
    var_scraped = find_corpus_variable(
        list(b_corpus.domain.variables) + list(b_corpus.domain.metas),
        ["scraped_at"],
    )
    entries = []
    n_b = len(b_corpus)
    for orig_b_idx, b_sim in baseline_members:
        if orig_b_idx < 0 or orig_b_idx >= n_b:
            continue
        inst = b_corpus[orig_b_idx]
        title_val = get_instance_value(inst, var_title, None)
        title = str(title_val).strip() if title_val else f"Baseline {orig_b_idx + 1}"
        src = str(get_instance_value(inst, var_source, "") or "").strip()
        auth = str(get_instance_value(inst, var_author, "") or "").strip()
        raw_date = get_instance_value(inst, var_date, None)
        dt = parse_date_value(raw_date)
        if dt is None and var_scraped is not None:
            raw_scraped = get_instance_value(inst, var_scraped, None)
            dt = parse_date_value(raw_scraped)
            if dt is not None:
                raw_date = raw_scraped
        date_str = dt.strftime("%Y-%m-%d %H:%M") if dt is not None else (
            str(raw_date).strip() if raw_date is not None else ""
        )
        ts = dt.timestamp() if dt is not None else float("inf")
        entries.append((ts, -float(b_sim), orig_b_idx, title, src, date_str, float(b_sim), auth))
    entries.sort(key=lambda x: (x[0], x[1]))
    bg_brush = QBrush(QColor(248, 250, 252))
    fg_brush = QBrush(QColor(71, 85, 105))
    items = []
    for _, _, orig_b_idx, title, src, date_str, b_sim, auth in entries:
        child = QTreeWidgetItem([
            title,
            src,
            "BASELINE",
            date_str,
            f"{b_sim:.2f}",
            "",
            auth,
            "",
            "",
            "",
        ])
        child.setTextAlignment(2, Qt.AlignCenter)
        child.setFont(0, italic_font)
        child.setFont(2, italic_font)
        for col in range(10):
            child.setBackground(col, bg_brush)
            child.setForeground(col, fg_brush)
        child.setToolTip(0, title)
        child.setData(0, Qt.UserRole, {
            "type": "baseline_article",
            "idx": orig_b_idx,
        })
        items.append(child)
    return items


def render_themes(widget):
    widget.theme_tree.blockSignals(True)
    widget.theme_tree.clear()

    bold_font = QFont()
    bold_font.setBold(True)
    italic_font = QFont()
    italic_font.setItalic(True)

    meta_by_idx = {m["row_idx"]: m for m in widget._target_meta}
    assignments = widget._assignments

    for th in _sorted_themes(widget):
        nov = th.get("novelty_score", float("nan"))
        nov_str = "-" if math.isnan(nov) else f"{nov:.2f}"
        cur_a = th.get("current_awareness", 0.0)
        pk_a = th.get("peak_awareness", 0.0)
        aware_str = f"{cur_a:.1f} / {pk_a:.1f}" if pk_a > 0 else "-"
        status = th.get("theme_status", "unverified")
        base_members = th.get("baseline_members", []) if widget.append_baseline_related else []
        base_items = _build_baseline_child_items(widget, base_members, italic_font)
        art_str = str(th.get("article_count", 0))

        theme_item = QTreeWidgetItem([
            th.get("theme_label", ""),
            status.upper(),
            art_str,
            str(th.get("unique_sources", 0)),
            nov_str,
            aware_str,
            th.get("top_ners", ""),
            th.get("top_terms", ""),
            th.get("burst_intervals", ""),
            th.get("top_word_shift", "") or th.get("changepoint_dates", ""),
        ])
        theme_item.setTextAlignment(1, Qt.AlignCenter)
        theme_item.setTextAlignment(2, Qt.AlignCenter)
        theme_item.setTextAlignment(3, Qt.AlignCenter)
        theme_item.setTextAlignment(4, Qt.AlignCenter)
        theme_item.setTextAlignment(5, Qt.AlignCenter)
        theme_item.setFont(0, bold_font)
        theme_item.setFont(1, bold_font)
        theme_item.setFont(2, bold_font)

        row_bg = QBrush(_STATUS_COLORS.get(status, _STATUS_COLORS["unverified"]))
        for col in range(10):
            theme_item.setBackground(col, row_bg)

        theme_item.setData(0, Qt.UserRole, {
            "type": "theme",
            "indices": list(th.get("member_indices", [])),
        })
        theme_item.setToolTip(0, th.get("theme_label", ""))

        for base_child in base_items:
            theme_item.addChild(base_child)

        members_sorted = sorted(
            th.get("member_indices", []),
            key=lambda idx: assignments.get(idx, {}).get("centroid_similarity", 0.0),
            reverse=True,
        )
        for row_idx in members_sorted:
            m = meta_by_idx.get(row_idx, {})
            sim = assignments.get(row_idx, {}).get("centroid_similarity", 0.0)
            art_title = m.get("title", f"Article {row_idx + 1}")
            child = QTreeWidgetItem([
                art_title,
                m.get("source", ""),
                "",
                m.get("date_str", ""),
                f"{sim:.2f}",
                "",
                m.get("author", ""),
                "",
                "",
                "",
            ])
            child.setToolTip(0, art_title)
            child.setData(0, Qt.UserRole, {
                "type": "article",
                "idx": row_idx,
            })
            theme_item.addChild(child)

        widget.theme_tree.addTopLevelItem(theme_item)

    widget.theme_tree.blockSignals(False)


def emit_outputs(widget):
    if widget.target_corpus is None:
        widget._clear_outputs()
        return

    if widget.Outputs.classified_target:
        classified = build_classified_target(
            widget.target_corpus,
            widget._assignments,
            baseline_corpus=widget.baseline_corpus if widget.append_baseline_related else None,
            baseline_assignments=widget._baseline_assignments if widget.append_baseline_related else None,
        )
        widget.Outputs.classified_target.send(classified)

    widget.Outputs.themes_summary.send(build_themes_summary(widget._themes))
    widget.Outputs.theme_timeline.send(build_theme_timeline_table(widget._timeline_rows))
    emit_selected_corpus(widget)


def emit_selected_corpus(widget):
    if not widget.Outputs.selected_corpus:
        return
    if widget.target_corpus is None:
        widget.Outputs.selected_corpus.send(None)
        return

    selected_items = widget.theme_tree.selectedItems()
    selected_indices = set()
    for item in selected_items:
        payload = item.data(0, Qt.UserRole) or {}
        if payload.get("type") == "theme":
            selected_indices.update(payload.get("indices", []))
        elif payload.get("type") == "article" and payload.get("idx") is not None:
            selected_indices.add(payload["idx"])

    if not selected_indices:
        for th in widget._themes:
            selected_indices.update(th.get("member_indices", []))

    if selected_indices:
        ordered = [i for i in sorted(selected_indices) if i < len(widget.target_corpus)]
        widget.Outputs.selected_corpus.send(widget.target_corpus[ordered] if ordered else None)
    else:
        widget.Outputs.selected_corpus.send(None)


def open_item_in_drawer(widget, item):
    payload = item.data(0, Qt.UserRole) or {}
    item_type = payload.get("type")
    if item_type == "baseline_article":
        corpus = widget.baseline_corpus
        if corpus is None:
            return
        row_idx = payload.get("idx")
        if row_idx is None or row_idx < 0 or row_idx >= len(corpus):
            return
        attr_vars = widget._baseline_attr_vars or detect_corpus_attributes(corpus)
    else:
        corpus = widget.target_corpus
        if corpus is None:
            return
        row_idx = payload.get("idx")
        if row_idx is None:
            indices = payload.get("indices") or []
            row_idx = indices[0] if indices else None
        if row_idx is None or row_idx < 0 or row_idx >= len(corpus):
            return
        attr_vars = widget._attr_vars

    inst = corpus[row_idx]
    var_title = attr_vars.get("title")
    title_val = get_instance_value(inst, var_title, None)
    title = str(title_val) if title_val else f"Article {row_idx + 1}"

    widget.drawer.render_from_corpus(
        inst,
        var_title,
        attr_vars.get("source"),
        attr_vars.get("author"),
        attr_vars.get("date"),
        attr_vars.get("body"),
        title,
    )
    widget.drawer.show()
    widget.drawer.update_geometry()
