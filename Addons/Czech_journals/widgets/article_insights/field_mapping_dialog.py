from Addons.Czech_journals.widgets.common.schema_mapper import SchemaMappingDialog


MAPPING_SLOTS = [
    ("title", "Title", "short_text", ["title", "headline", "nazev", "titulek"]),
    ("body", "Article Body", "long_text", ["full_content", "body", "content", "text", "clanek", "obsah"]),
    ("perex", "Perex / Lead", "long_text", ["perex", "lead", "abstract", "summary", "anotace"]),
    ("date", "Date Published", "date", ["date_published", "date", "datetime", "published", "datum", "scraped_at", "time"]),
    ("publisher", "Source / Publisher", "short_text", ["publisher", "source", "zdroj", "server", "journal", "media"]),
    ("author", "Author", "short_text", ["author", "autor", "byline", "creator"]),
    ("url", "URL", "url", ["url", "link", "source_url", "adresa"]),
    ("category", "Category", "short_text", ["category", "section", "rubrika", "kategorie", "topic_category"]),
    ("filtered", "Cleaned Text", "long_text", ["filtered_content", "cleaned_text", "cleaned_content"]),
    ("tagged", "Tokens / Lemmas", "json_or_long", ["tagged_content", "tokens_json", "lemmatized_content"]),
]


class FieldMappingDialog(SchemaMappingDialog):
    def __init__(self, corpus, current_mapping=None, parent=None):
        super().__init__(corpus, MAPPING_SLOTS, current_mapping=current_mapping, parent=parent)
        self.setWindowTitle("Article Field Mapping")
