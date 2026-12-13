import os
import numpy as np
import networkx as nx
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QSlider, QCheckBox, QFileDialog, QFrame, QDialog, QScrollArea
)
from AnyQt.QtCore import Qt
from AnyQt.QtGui import QPixmap

from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui
from Orange.data import Table, Domain, ContinuousVariable, StringVariable

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.widgets.common.style import style_button_secondary
from .relationship_visualizer.svg_generator import (
    parse_relationships_table,
    filter_subgraph,
    compute_positions,
    generate_svg_graph,
    NODE_COLORS
)
from .relationship_visualizer.canvas_widget import InteractiveGraphCanvas
from .relationship_visualizer.type_dropdown import HighlightTypeDropdown
from .relationship_visualizer.export_dialog import ExportDialog
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved

class OWRelationshipVisualizer(CzechJournalsWidgetBase):
    name = "Relationship Visualizer"
    help = "widgets/relationship_visualizer"
    description = "Interactive vector graph visualizer with layout controls, tree sparsifier, and SVG/PNG export."
    icon = "icons/network_graph.svg"
    priority = 77
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    max_nodes = Setting(60, schema_only=True)
    density_pct = Setting(35, schema_only=True)
    display_all_nodes = Setting(False, schema_only=True)
    show_labels = Setting(True, schema_only=True)
    show_arrows = Setting(True, schema_only=True)
    dark_mode = Setting(False, schema_only=True)
    highlighted_types = Setting(["Topic", "Person", "Organization", "Location", "Misc", "Source", "Article", "Entity"], schema_only=True)

    class Inputs:
        visualizer_table = Input("Visualizer Table", Table)

    class Outputs:
        selected_nodes = Output("Selected Nodes", Table, default=True)
        selected_edges = Output("Selected Edges", Table)

    class Warning(OWWidget.Warning):
        no_data = Msg("No relationship edges found in input table.")
        wrong_schema = Msg("Input Table lacks relationship columns. Connect from Relationship Explorer.")

    def __init__(self):
        super().__init__()
        self.rel_table = None

        self.full_graph = nx.DiGraph()
        self.active_graph = nx.DiGraph()
        self.positions = {}
        self.node_meta = {}
        self._is_dirty = False

        self.resize(1150, 720)
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)

        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(260)
        self.sidebar.setMaximumWidth(320)

        box_filters = gui.widgetBox(self.sidebar, "Topology && Complexity")
        gui.spin(
            box_filters, self, "max_nodes",
            minv=1, maxv=1000000, step=10, controlWidth=80,
            label="Max Visible Nodes:",
            callback=self._mark_dirty
        )

        self.box_density = gui.widgetBox(box_filters)
        self.lbl_density = QLabel("Connection Density (Tree ↔ Dense):")
        self.lbl_density.setStyleSheet("font-size: 11px; color: #334155; font-weight: bold;")
        self.box_density.layout().addWidget(self.lbl_density)

        density_row = QHBoxLayout()
        density_row.setContentsMargins(0, 0, 0, 0)
        density_row.setSpacing(6)

        self.slider_density = QSlider(Qt.Horizontal)
        self.slider_density.setRange(0, 100)
        self.slider_density.setValue(self.density_pct)
        self.slider_density.valueChanged.connect(self._on_density_slider_changed)
        density_row.addWidget(self.slider_density)

        btn_rebalance = QPushButton("Rebalance")
        btn_rebalance.setToolTip("Revert density slider to default balanced state (35%)")
        btn_rebalance.setStyleSheet("""
            QPushButton {
                padding: 3px 8px;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                background-color: #f1f5f9;
                color: #334155;
                font-size: 11px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #e2e8f0;
            }
        """)
        btn_rebalance.clicked.connect(self._rebalance_density)
        density_row.addWidget(btn_rebalance)

        self.box_density.layout().addLayout(density_row)

        self.lbl_mode_info = QLabel("")
        self.lbl_mode_info.setStyleSheet("font-size: 11px; color: #0284c7; font-weight: 600; margin-bottom: 4px;")
        self.lbl_mode_info.hide()
        box_filters.layout().addWidget(self.lbl_mode_info)

        gui.checkBox(
            box_filters, self, "display_all_nodes",
            "Display all nodes (include isolated)",
            callback=self._mark_dirty
        )

        box_visual = gui.widgetBox(self.sidebar, "Styling && Toggles")
        gui.checkBox(box_visual, self, "show_labels", "Show Node Labels", callback=self._update_canvas_styling)
        gui.checkBox(box_visual, self, "show_arrows", "Show Directed Arrows", callback=self._update_canvas_styling)
        gui.checkBox(box_visual, self, "dark_mode", "Dark Background", callback=self._update_canvas_styling)

        box_highlight = gui.widgetBox(self.sidebar, "Node Highlight")
        self.dropdown_highlight = HighlightTypeDropdown(
            list(NODE_COLORS.keys()),
            self.highlighted_types,
            self
        )
        self.dropdown_highlight.selectionChanged.connect(self._on_highlight_types_changed)
        box_highlight.layout().addWidget(self.dropdown_highlight)

        box_generate = gui.widgetBox(self.sidebar, "Layout && Rendering")
        self.btn_generate = self.build_action_button("Generate Graph")
        self.btn_generate.clicked.connect(self._on_generate_clicked)
        self.btn_generate.setEnabled(False)
        box_generate.layout().addWidget(self.btn_generate)

        box_actions = gui.widgetBox(self.sidebar, "Controls && Export")
        btn_reset = QPushButton("Reset Zoom / Center")
        style_button_secondary(btn_reset)
        btn_reset.clicked.connect(self._reset_canvas_view)
        box_actions.layout().addWidget(btn_reset)

        btn_export = QPushButton("Export Graph...")
        btn_export.setStyleSheet("""
            QPushButton {
                padding: 7px;
                background-color: #3b82f6;
                border: 1px solid #2563eb;
                border-radius: 4px;
                font-weight: 600;
                color: white;
            }
            QPushButton:hover { background-color: #2563eb; }
        """)
        btn_export.clicked.connect(self._open_export_dialog)
        box_actions.layout().addWidget(btn_export)

        box_nodes = gui.widgetBox(self.sidebar, "Visible Nodes")
        self.nodes_list_layout = QVBoxLayout()
        self.nodes_list_layout.setContentsMargins(0, 0, 0, 0)
        self.nodes_list_layout.setSpacing(3)
        self._node_buttons = {}
        scroll_nodes = QScrollArea()
        scroll_nodes.setWidgetResizable(True)
        scroll_nodes.setFrameShape(QFrame.NoFrame)
        scroll_nodes.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nodes_container = QWidget()
        nodes_container.setLayout(self.nodes_list_layout)
        scroll_nodes.setWidget(nodes_container)
        box_nodes.layout().addWidget(scroll_nodes)

        self.main_h_layout.addWidget(self.sidebar)

        self.canvas = InteractiveGraphCanvas()
        self.canvas.set_highlighted_types(self.highlighted_types)
        self.canvas.selectionChanged.connect(self._on_selection_changed)
        self.main_h_layout.addWidget(self.canvas, 1)

    @Inputs.visualizer_table
    def set_visualizer_table(self, table):
        self.rel_table = table
        self._rebuild_graph()

    def _on_density_slider_changed(self, val):
        self.density_pct = val
        self._mark_dirty()

    def _rebalance_density(self):
        self.density_pct = 35
        self.slider_density.setValue(35)
        self._mark_dirty()

    def _mark_dirty(self):
        self._is_dirty = True
        self.btn_generate.setEnabled(True)
        mark_workflow_unsaved(self)

    def _on_generate_clicked(self):
        self._is_dirty = False
        self.btn_generate.setEnabled(False)
        self._recalculate_graph()

    def _rebuild_graph(self):
        self.Warning.clear()
        self.Outputs.selected_nodes.send(None)
        self.Outputs.selected_edges.send(None)
        if self.rel_table is None or len(self.rel_table) == 0:
            self.full_graph = nx.DiGraph()
            self.active_graph = nx.DiGraph()
            self.positions = {}
            self.canvas.set_graph_data(None, {})
            self._rebuild_nodes_list()
            self.btn_generate.setEnabled(False)
            return

        col_names = {v.name.lower() for v in (list(self.rel_table.domain.variables) + list(self.rel_table.domain.metas))}
        if not (
            {"source", "target"}.issubset(col_names)
            or {"node", "top connected to"}.issubset(col_names)
            or "target_node" in col_names
        ):
            self.Warning.wrong_schema()
            self.full_graph = nx.DiGraph()
            self.active_graph = nx.DiGraph()
            self.positions = {}
            self.canvas.set_graph_data(None, {})
            self._rebuild_nodes_list()
            self.dropdown_highlight.set_available_types([])
            self.btn_generate.setEnabled(False)
            return

        self.full_graph, self.node_meta = parse_relationships_table(self.rel_table)
        if self.full_graph.number_of_nodes() == 0:
            self.Warning.no_data()
            self.canvas.set_graph_data(None, {})
            self.dropdown_highlight.set_available_types([])
            self.btn_generate.setEnabled(False)
            return

        present_types = sorted(list({d.get("type", "Entity") for _, d in self.full_graph.nodes(data=True)}))
        self.dropdown_highlight.set_available_types(present_types)
        self.highlighted_types = list(self.dropdown_highlight.selected)
        self.canvas.set_highlighted_types(self.highlighted_types)

        is_path = self.full_graph.graph.get("is_shortest_path", False)
        if is_path:
            self.box_density.hide()
            self.lbl_mode_info.setText("Mode: Shortest Paths (All connections displayed)")
            self.lbl_mode_info.show()
        else:
            self.box_density.show()
            self.lbl_mode_info.hide()

        self._recalculate_graph()

    def _recalculate_graph(self):
        if not self.full_graph or self.full_graph.number_of_nodes() == 0:
            return

        self.active_graph = filter_subgraph(
            self.full_graph,
            max_nodes=self.max_nodes,
            min_weight=1.0,
            density_pct=self.density_pct,
            display_all_nodes=self.display_all_nodes
        )
        self._recalculate_positions()

    def _recalculate_positions(self):
        if not self.active_graph or self.active_graph.number_of_nodes() == 0:
            self.positions = {}
            self.canvas.set_graph_data(None, {})
            self._rebuild_nodes_list()
            return

        self.positions = compute_positions(self.active_graph, width=1200, height=800)

        self.canvas.set_graph_data(
            self.active_graph,
            self.positions,
            dark_mode=self.dark_mode,
            show_labels=self.show_labels,
            show_arrows=self.show_arrows
        )
        self._rebuild_nodes_list()

    def _rebuild_nodes_list(self):
        while self.nodes_list_layout.count():
            item = self.nodes_list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        self._node_buttons = {}

        if not self.active_graph or self.active_graph.number_of_nodes() == 0:
            return

        nodes_sorted = sorted(
            self.active_graph.nodes(data=True),
            key=lambda item: (-self.active_graph.degree(item[0]), str(item[0]).lower())
        )
        selected_set = set(self.canvas.selected_nodes)

        for node, data in nodes_sorted:
            node_type = str(data.get("type", "Entity"))
            color = NODE_COLORS.get(node_type, "#64748b")
            deg = self.active_graph.degree(node)
            btn = QPushButton(f"● {node} ({deg})")
            btn.setCheckable(True)
            btn.setChecked(node in selected_set)
            btn.setToolTip(f"{node} [{node_type}] — {deg} connections")
            btn.setStyleSheet(f"""
                QPushButton {{
                    text-align: left;
                    padding: 4px 8px;
                    border: 1px solid #e2e8f0;
                    border-radius: 4px;
                    background-color: #ffffff;
                    color: {color};
                    font-size: 11px;
                    font-weight: 600;
                }}
                QPushButton:hover {{
                    background-color: #f8fafc;
                    border-color: #cbd5e1;
                }}
                QPushButton:checked {{
                    background-color: #fff7ed;
                    border-color: #ea580c;
                    color: #9a3412;
                }}
            """)
            btn.clicked.connect(lambda checked=False, n=node: self._on_node_button_toggled(n, checked))
            self.nodes_list_layout.addWidget(btn)
            self._node_buttons[node] = btn
        self.nodes_list_layout.addStretch()

    def _on_node_button_toggled(self, node, checked):
        current = list(self.canvas.selected_nodes)
        if checked and node not in current:
            current.append(node)
        elif not checked and node in current:
            current.remove(node)
        self.canvas.set_selected_nodes(current)
        self._on_selection_changed(current)

    def _update_canvas_styling(self):
        self.canvas.dark_mode = self.dark_mode
        self.canvas.show_labels = self.show_labels
        self.canvas.show_arrows = self.show_arrows
        self.canvas.update()
        mark_workflow_unsaved(self)

    def _reset_canvas_view(self):
        self.canvas.reset_view()

    def _on_selection_changed(self, selected_nodes):
        sel_set = set(selected_nodes or [])
        for node, btn in self._node_buttons.items():
            btn.blockSignals(True)
            btn.setChecked(node in sel_set)
            btn.blockSignals(False)

        if not selected_nodes or not self.active_graph:
            self.Outputs.selected_nodes.send(None)
            self.Outputs.selected_edges.send(None)
            return

        x_rows = []
        m_rows = []
        for node in selected_nodes:
            if node not in self.active_graph:
                continue
            node_type = str(self.active_graph.nodes[node].get("type", "Entity"))
            deg = float(self.active_graph.degree(node))
            total_w = sum(float(d.get("weight", 1.0)) for _, _, d in self.active_graph.out_edges(node, data=True))
            total_w += sum(float(d.get("weight", 1.0)) for _, _, d in self.active_graph.in_edges(node, data=True))
            x_rows.append([deg, total_w])
            m_rows.append([str(node), node_type])

        if x_rows:
            node_domain = Domain(
                [ContinuousVariable("Degree"), ContinuousVariable("Total_Weight")],
                metas=[StringVariable("Node"), StringVariable("Type")]
            )
            nodes_table = Table.from_numpy(
                node_domain,
                np.array(x_rows, dtype=float),
                metas=np.array(m_rows, dtype=object)
            )
            self.Outputs.selected_nodes.send(nodes_table)
        else:
            self.Outputs.selected_nodes.send(None)

        edges_table = None
        if self.rel_table is not None and len(self.rel_table) > 0:
            selected_set = {str(n) for n in selected_nodes}
            meta_indices = []
            for col_name in ("Source", "Target", "Target_Node"):
                if col_name in self.rel_table.domain:
                    idx = self.rel_table.domain.index(col_name)
                    if idx < 0:
                        meta_indices.append(-(idx + 1))
            if meta_indices:
                matching_rows = []
                metas = self.rel_table.metas
                for r_idx in range(len(self.rel_table)):
                    for m_idx in meta_indices:
                        val = metas[r_idx, m_idx]
                        if val is not None and str(val) in selected_set:
                            matching_rows.append(r_idx)
                            break
                if matching_rows:
                    edges_table = self.rel_table[matching_rows]

        self.Outputs.selected_edges.send(edges_table)

    def _on_highlight_types_changed(self, active_types):
        self.highlighted_types = active_types
        self.canvas.set_highlighted_types(active_types)
        mark_workflow_unsaved(self)


    def _open_export_dialog(self):
        if not self.active_graph or not self.positions:
            return
        dlg = ExportDialog(self)
        if dlg.exec_() == QDialog.Accepted:
            if dlg.selected_format == "SVG":
                self._export_svg()
            elif dlg.selected_format == "PNG":
                self._export_png()

    def _export_svg(self):
        if not self.active_graph or not self.positions:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Vector SVG", "graph.svg", "SVG Files (*.svg)")
        if path:
            svg_str = generate_svg_graph(
                self.active_graph,
                self.positions,
                width=1600,
                height=1100,
                show_labels=self.show_labels,
                show_arrows=self.show_arrows,
                dark_mode=self.dark_mode
            )
            with open(path, "w", encoding="utf-8") as f:
                f.write(svg_str)

    def _export_png(self):
        if not self.active_graph or not self.positions:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export Graph PNG", "graph.png", "PNG Files (*.png)")
        if path:
            pixmap = QPixmap(self.canvas.size())
            self.canvas.render(pixmap)
            pixmap.save(path, "PNG")

    def send_report(self):
        full_n = self.full_graph.number_of_nodes() if self.full_graph else 0
        active_n = self.active_graph.number_of_nodes() if self.active_graph else 0
        active_e = self.active_graph.number_of_edges() if self.active_graph else 0
        self.report_items("Graph Summary", [
            ("Visible Nodes", f"{active_n} / {full_n}"),
            ("Visible Edges", active_e),
            ("Max Nodes", self.max_nodes),
            ("Density (%)", self.density_pct),
        ])
        if self.active_graph and self.positions:
            svg_str = generate_svg_graph(
                self.active_graph,
                self.positions,
                width=900,
                height=620,
                show_labels=self.show_labels,
                show_arrows=self.show_arrows,
                dark_mode=self.dark_mode
            )
            self.report_raw(svg_str)
