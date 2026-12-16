from AnyQt.QtCore import Qt
from AnyQt.QtGui import QBrush, QColor, QFont
from AnyQt.QtWidgets import QTreeWidgetItem

from Addons.Czech_journals.utils.corpus import get_instance_value
from .table_builder import (
    build_deduplicated_corpus,
    build_clusters_table,
    build_syndication_graph_table,
)


def handle_header_click(widget, col):
    if col == 5:
        if widget._inner_sort_col == 5:
            widget._inner_sort_order = (
                Qt.DescendingOrder if widget._inner_sort_order == Qt.AscendingOrder else Qt.AscendingOrder
            )
        else:
            widget._inner_sort_col = 5
            widget._inner_sort_order = Qt.AscendingOrder
        widget.folder_tree.header().setSortIndicator(5, widget._inner_sort_order)
        render_folders(widget)
        return

    if col == 1:
        if widget._folder_sort_col == 1:
            widget._folder_sort_order = (
                Qt.AscendingOrder if widget._folder_sort_order == Qt.DescendingOrder else Qt.DescendingOrder
            )
        else:
            widget._folder_sort_col = 1
            widget._folder_sort_order = Qt.DescendingOrder
        widget.folder_tree.header().setSortIndicator(1, widget._folder_sort_order)
        render_folders(widget)
        return

    if widget._folder_sort_col == col:
        widget._folder_sort_order = (
            Qt.AscendingOrder if widget._folder_sort_order == Qt.DescendingOrder else Qt.DescendingOrder
        )
        widget._inner_sort_col = col
        widget._inner_sort_order = widget._folder_sort_order
    else:
        widget._folder_sort_col = col
        widget._folder_sort_order = Qt.DescendingOrder if col == 4 else Qt.AscendingOrder

    widget.folder_tree.header().setSortIndicator(col, widget._folder_sort_order)
    render_folders(widget)


def _item_sort_key(item, col):
    if col == 0:
        return item.get("title", "").lower()
    if col == 2:
        return item.get("source", "").lower()
    if col == 3:
        return item.get("author", "").lower()
    if col == 4:
        ts = item.get("timestamp")
        return ts if ts is not None else -1.0
    if col == 5:
        return item.get("dist", 0)
    return 0


def _sorted_clusters(widget):
    reverse = widget._folder_sort_order == Qt.DescendingOrder
    col = widget._folder_sort_col
    if col == 1:
        key_fn = lambda cl: cl.get("count", 0)
    else:
        key_fn = lambda cl: _item_sort_key(cl["canonical"], col)
    return sorted(widget._clusters, key=key_fn, reverse=reverse)


def _sorted_members(widget, members):
    if len(members) <= 1:
        return []
    children = members[1:]
    reverse = widget._inner_sort_order == Qt.DescendingOrder
    col = widget._inner_sort_col
    return sorted(children, key=lambda m: _item_sort_key(m, col), reverse=reverse)


def render_folders(widget):
    widget.folder_tree.blockSignals(True)
    widget.folder_tree.clear()

    bold_font = QFont()
    bold_font.setBold(True)
    folder_bg = QBrush(QColor(238, 242, 255))

    for cl in _sorted_clusters(widget):
        can = cl["canonical"]
        folder_item = QTreeWidgetItem([
            can["title"],
            str(cl["count"]),
            can.get("source", ""),
            can.get("author", ""),
            can.get("date_str", ""),
            "Canonical",
        ])
        folder_item.setTextAlignment(1, Qt.AlignCenter)
        folder_item.setFont(0, bold_font)
        folder_item.setFont(1, bold_font)
        folder_item.setFont(5, bold_font)
        for col in range(6):
            folder_item.setBackground(col, folder_bg)
        folder_item.setData(0, Qt.UserRole, {
            "type": "folder",
            "idx": can["row_idx"],
            "indices": [m["row_idx"] for m in cl["members"]],
        })

        for member in _sorted_members(widget, cl["members"]):
            score_txt = member.get("score_label") or f"{member['dist']} bits"
            child = QTreeWidgetItem([
                member["title"],
                "",
                member.get("source", ""),
                member.get("author", ""),
                member.get("date_str", ""),
                score_txt,
            ])
            child.setData(0, Qt.UserRole, {
                "type": "article",
                "idx": member["row_idx"],
            })
            folder_item.addChild(child)

        widget.folder_tree.addTopLevelItem(folder_item)

    widget.folder_tree.blockSignals(False)


def emit_outputs(widget):
    if widget.corpus is None:
        widget._clear_outputs()
        return

    if widget.Outputs.deduplicated_corpus:
        dedup = build_deduplicated_corpus(
            widget.corpus,
            widget._canonical_indices,
            widget._cluster_meta,
        )
        widget.Outputs.deduplicated_corpus.send(dedup)

    widget.Outputs.clusters_table.send(build_clusters_table(widget._clusters))
    if hasattr(widget.Outputs, "syndication_graph") and widget.Outputs.syndication_graph:
        widget.Outputs.syndication_graph.send(build_syndication_graph_table(widget._clusters))
    emit_selected_corpus(widget)


def emit_selected_corpus(widget):
    if not widget.Outputs.selected_corpus:
        return
    if widget.corpus is None:
        widget.Outputs.selected_corpus.send(None)
        return

    selected_items = widget.folder_tree.selectedItems()
    selected_indices = set()
    for item in selected_items:
        payload = item.data(0, Qt.UserRole) or {}
        if payload.get("type") == "folder":
            selected_indices.update(payload.get("indices", []))
        elif payload.get("idx") is not None:
            selected_indices.add(payload["idx"])

    if not selected_indices:
        for cl in widget._clusters:
            for m in cl["members"]:
                selected_indices.add(m["row_idx"])

    if selected_indices:
        ordered = [i for i in sorted(selected_indices) if i < len(widget.corpus)]
        widget.Outputs.selected_corpus.send(widget.corpus[ordered] if ordered else None)
    else:
        widget.Outputs.selected_corpus.send(None)


def open_item_in_drawer(widget, item):
    if widget.corpus is None:
        return
    payload = item.data(0, Qt.UserRole) or {}
    row_idx = payload.get("idx")
    if row_idx is None or row_idx < 0 or row_idx >= len(widget.corpus):
        return

    inst = widget.corpus[row_idx]
    var_title = widget._attr_vars.get("title")
    title_val = get_instance_value(inst, var_title, None)
    title = str(title_val) if title_val else f"Article {row_idx + 1}"

    widget.drawer.render_from_corpus(
        inst,
        var_title,
        widget._attr_vars.get("source"),
        widget._attr_vars.get("author"),
        widget._attr_vars.get("date"),
        widget._attr_vars.get("body"),
        title,
    )
    widget.drawer.show()
    widget.drawer.update_geometry()
