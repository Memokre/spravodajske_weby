from Addons.Czech_journals.widgets.common.toggle_dropdown import (
    BaseTogglePopup,
    BaseToggleButtonDropdown,
)
from Addons.Czech_journals.widgets.common.style import P, GROUP_BRANCHES

POS_COLORS = {
    "NOUN": P.INFO,
    "VERB": GROUP_BRANCHES["emerald"]["base"],
    "ADJ": GROUP_BRANCHES["amber"]["base"],
    "ADV": GROUP_BRANCHES["violet"]["base"],
    "PROPN": P.INDIGO_500,
    "NUM": GROUP_BRANCHES["cyan"]["base"],
    "PRON": GROUP_BRANCHES["pink"]["base"],
    "DET": GROUP_BRANCHES["teal"]["base"],
    "ADP": P.SLATE_500,
    "AUX": GROUP_BRANCHES["emerald"]["base"],
    "CCONJ": P.ACCENT,
    "SCONJ": GROUP_BRANCHES["fuchsia"]["dark"],
    "PART": GROUP_BRANCHES["rose"]["base"],
    "INTJ": GROUP_BRANCHES["amber"]["base"],
    "PUNCT": P.SLATE_300,
    "SYM": GROUP_BRANCHES["purple"]["base"],
    "X": P.SLATE_500,
}

POS_LABELS = {
    "NOUN": "Noun",
    "VERB": "Verb",
    "ADJ": "Adjective",
    "ADV": "Adverb",
    "PROPN": "Proper Noun",
    "NUM": "Numeral",
    "PRON": "Pronoun",
    "DET": "Determiner",
    "ADP": "Preposition",
    "AUX": "Auxiliary",
    "CCONJ": "Coord. Conj.",
    "SCONJ": "Subord. Conj.",
    "PART": "Particle",
    "INTJ": "Interjection",
    "PUNCT": "Punctuation",
    "SYM": "Symbol",
    "X": "Other",
}


class PosTagTogglePopup(BaseTogglePopup):
    def __init__(self, options, selected, parent=None):
        super().__init__(
            options,
            selected,
            parent=parent,
            color_map=POS_COLORS,
            default_color=P.SLATE_500,
            label_map=POS_LABELS,
            scroll_threshold=8,
            scroll_height=260,
            show_separator=False,
        )


class PosTagDropdown(BaseToggleButtonDropdown):
    def __init__(self, options, selected, parent=None):
        clean_opts = [t for t in options if " " not in t and t.isalpha() and t.isupper()]
        clean_sel = [t for t in selected if t in clean_opts]
        super().__init__(
            clean_opts,
            clean_sel,
            parent=parent,
            color_map=POS_COLORS,
            default_color=P.SLATE_500,
            label_map=POS_LABELS,
            scroll_threshold=8,
        )

    def set_available_tags(self, available_tags):
        clean_tags = []
        for tag in available_tags:
            for part in str(tag).split():
                cleaned = part.strip()
                if cleaned.isalpha() and cleaned.isupper() and cleaned not in clean_tags:
                    clean_tags.append(cleaned)
        self.options = clean_tags
        valid_selected = [t for t in self.selected if t in self.options]
        if not valid_selected and self.options:
            default_preferred = ["NOUN", "VERB", "ADJ", "PROPN"]
            valid_selected = [t for t in default_preferred if t in self.options]
            if not valid_selected:
                valid_selected = list(self.options)
        self.selected = valid_selected
        self._update_text()
        self.selectionChanged.emit(self.selected)

    def _update_text(self):
        n_sel = len(self.selected)
        n_tot = len(self.options)
        if n_tot == 0:
            self.setText("POS Tags: None available ▾")
            return
        if n_sel == n_tot:
            self.setText("POS Tags: All Tags ▾")
        elif n_sel == 0:
            self.setText("POS Tags: None ▾")
        elif n_sel <= 3:
            self.setText(f"POS: {', '.join(self.selected)} ▾")
        else:
            self.setText(f"POS Tags: {n_sel} of {n_tot} Selected ▾")
