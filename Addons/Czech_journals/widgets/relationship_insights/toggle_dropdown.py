from Addons.Czech_journals.widgets.common.toggle_dropdown import (
    BaseTogglePopup as TogglePopup,
    BaseToggleDropdown,
)


class ToggleDropdown(BaseToggleDropdown):
    DEFAULT_OPTIONS = [
        ("Topic", "Topics"),
        ("Theme", "Dynamic Themes"),
        ("Person", "Persons"),
        ("Organization", "Organizations"),
        ("Location", "Locations"),
        ("Misc", "Misc Entities"),
        ("Author", "Authors"),
        ("Polarity", "Sentiment Polarity"),
        ("Emotion", "Sentiment Emotion"),
        ("Source", "News Sources"),
        ("Article", "Articles"),
    ]

    def __init__(self, options=None, selected=None, parent=None):
        super().__init__(
            options=options or self.DEFAULT_OPTIONS,
            selected=selected,
            parent=parent,
            min_popup_width=0,
        )

    def _format_button_text(self):
        if len(self.selected) == len(self.options):
            return f"All Types ({len(self.options)})"
        if not self.selected:
            return "None Selected (0)"
        if len(self.selected) <= 2:
            names = [label for k, label in self.options if k in self.selected]
            return ", ".join(names)
        return f"{len(self.selected)} Types Selected"

    def set_available_options(self, allowed_keys):
        allowed_set = set(allowed_keys)
        self.options = [opt for opt in self.DEFAULT_OPTIONS if opt[0] in allowed_set]
        self.selected = [k for k in self.selected if k in allowed_set]
        self._update_button_text()
