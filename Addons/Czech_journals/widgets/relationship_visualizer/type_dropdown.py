from Addons.Czech_journals.widgets.common.toggle_dropdown import (
    BaseTogglePopup,
    BaseToggleButtonDropdown,
)
from .svg_generator import NODE_COLORS


class TypeTogglePopup(BaseTogglePopup):
    def __init__(self, options, selected, parent=None):
        super().__init__(
            options,
            selected,
            parent=parent,
            color_map=NODE_COLORS,
            default_color=NODE_COLORS["Entity"],
            scroll_threshold=None,
            show_separator=False,
        )


class HighlightTypeDropdown(BaseToggleButtonDropdown):
    def __init__(self, options, selected, parent=None):
        super().__init__(
            options,
            selected,
            parent=parent,
            color_map=NODE_COLORS,
            default_color=NODE_COLORS["Entity"],
            scroll_threshold=None,
        )

    def set_available_types(self, available_types):
        prev_options = set(self.options)
        new_types = [t for t in available_types if t not in prev_options]
        self.options = list(available_types)
        valid_selected = [t for t in self.selected if t in self.options]
        for nt in new_types:
            if nt not in valid_selected:
                valid_selected.append(nt)
        if not valid_selected and self.options:
            valid_selected = list(self.options)
        self.selected = valid_selected
        self._update_text()
        self.selectionChanged.emit(self.selected)

    def _update_text(self):
        n_sel = len(self.selected)
        n_tot = len(self.options)
        if n_tot == 0:
            self.setText("Highlight: None available ▾")
            return
        if n_sel == n_tot:
            self.setText("Highlight: All Types ▾")
        elif n_sel == 0:
            self.setText("Highlight: None ▾")
        elif n_sel <= 2:
            self.setText(f"Highlight: {', '.join(self.selected)} ▾")
        else:
            self.setText(f"Highlight: {n_sel} Types ▾")
