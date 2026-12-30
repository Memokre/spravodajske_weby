from Orange.data import Table
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting

from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from .article_insights.ui_builder import build_ui
from .article_insights.field_mapping_dialog import FieldMappingDialog
from .article_insights.controller import (
    handle_set_corpus,
    handle_article_selected,
    handle_selection_changed,
    handle_select_random,
    handle_link_clicked,
    handle_sort_changed,
    handle_similar_toggled,
    handle_similar_selected,
)


class OWArticleInsights(CzechJournalsWidgetBase):
    name = "Article Insights"
    description = "Browse and inspect articles from a corpus."
    icon = "icons/article_insights.svg"
    priority = 45
    category = "Czech Journals"
    keywords = ["article", "insights", "reader", "inspect"]
    help = "widgets/article_insights"

    want_main_area = False
    resizing_enabled = True

    selected_index = Setting(0, schema_only=True)
    use_custom_body_field = Setting(False, schema_only=True)
    body_field = Setting("", schema_only=True)
    field_mapping = Setting({}, schema_only=True)
    sort_mode = Setting("default", schema_only=True)
    show_similar_articles = Setting(False, schema_only=True)

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True) if Corpus else None
        flattened_table = Output("Flattened Table", Table)

    class Warning(CzechJournalsWidgetBase.Warning):
        missing_features = Msg('Add "{}" to get missing data.')

    corpus_requirements = {
        "cleaned": "optional",
        "ner": "optional",
        "sentiment": "optional",
        "topics": "optional",
    }

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.schema_helper = None
        self.articles_cache = []

        self.resize(1100, 680)
        build_ui(self)

    @Inputs.corpus
    def set_corpus(self, corpus):
        handle_set_corpus(self, corpus)

    def _select_random(self):
        handle_select_random(self)

    def _on_article_selected(self, row):
        handle_article_selected(self, row)

    def _on_selection_changed(self):
        handle_selection_changed(self)

    def _on_link_clicked(self, url):
        handle_link_clicked(self, url)

    def _on_sort_changed(self):
        handle_sort_changed(self)

    def _on_similar_toggled(self):
        handle_similar_toggled(self)

    def _on_similar_selected(self, row):
        handle_similar_selected(self, row)

    def _open_field_mapping_dialog(self):
        if not self.corpus:
            return
        dlg = FieldMappingDialog(self.corpus, current_mapping=self.field_mapping, parent=self)
        if dlg.exec():
            self.field_mapping = dlg.get_mapping()
            self.use_custom_body_field = False
            handle_set_corpus(self, self.corpus)

    def send_report(self):
        items = [
            ("Articles", len(self.corpus) if self.corpus else 0),
            ("Selected Index", self.selected_index),
        ]
        if hasattr(self, "article_list") and self.article_list.currentItem():
            items.append(("Selected Title", self.article_list.currentItem().text()))
        self.report_items("Article Insights", items)
