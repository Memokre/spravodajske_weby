import datetime
import numpy as np
from Orange.data import TimeVariable
from Addons.Czech_journals.utils.corpus import safe_float, normalize_entity_type


def format_date_value(raw, var=None):
    if raw is None:
        return ""
    if hasattr(raw, "is_special") and raw.is_special():
        return ""
    if hasattr(raw, "value"):
        inner = raw.value
    else:
        inner = raw
    if isinstance(inner, float) and np.isnan(inner):
        return ""

    from Addons.Czech_journals.utils.funcs import to_unix_timestamp
    ts = to_unix_timestamp(inner)
    if not np.isnan(ts):
        if ts > 1000000000000:
            ts /= 1000.0
        if 100000000 < ts < 4000000000:
            dt = datetime.datetime.fromtimestamp(ts)
            return dt.strftime("%Y-%m-%d %H:%M")

    if var is not None and hasattr(var, "str_val"):
        try:
            sv = var.str_val(raw)
            if sv and sv not in ("?", "nan", "None", "Unknown"):
                return sv
        except Exception:
            pass

    s_raw = str(raw).strip()
    if s_raw in ("?", "nan", "None", ""):
        return ""
    return s_raw


from Addons.Czech_journals.utils.corpus import find_corpus_variable as find_variable


def find_variables_matching(all_vars, candidate_names):
    found = []
    seen = set()
    for name in candidate_names:
        for v in all_vars:
            if v.name.lower() == name.lower() and v.name not in seen:
                seen.add(v.name)
                found.append(v)
    return found


def find_variables_containing(all_vars, substring):
    matches = []
    sub = substring.lower()
    for v in all_vars:
        if sub in v.name.lower():
            matches.append(v)
    return matches


def infer_category_from_url(url):
    if not url:
        return ""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(str(url))
        host = parsed.netloc.lower()
        path = parsed.path.strip("/")

        parts = host.split(".")
        if len(parts) >= 3:
            sub = parts[0]
            if sub not in ("www", "m", "mobil", "amp"):
                cat_map = {
                    "zpravy": "Zprávy",
                    "nazory": "Názory",
                    "ekonomika": "Ekonomika",
                    "byznys": "Byznys",
                    "sport": "Sport",
                    "kultura": "Kultura",
                    "magazin": "Magazín",
                    "domaci": "Domácí",
                    "zahranici": "Zahraničí",
                    "auto": "Auto",
                    "finance": "Finance",
                    "technet": "Technet",
                    "veda": "Věda",
                }
                if sub in cat_map:
                    return cat_map[sub]
                return sub.capitalize()

        if path:
            path_segments = path.split("/")
            for seg in path_segments:
                seg_clean = seg.lower().replace("-", " ")
                for key, label in [
                    ("zahranic", "Zahraničí"),
                    ("domac", "Domácí"),
                    ("ekonom", "Ekonomika"),
                    ("kultur", "Kultura"),
                    ("sport", "Sport"),
                    ("polit", "Politika"),
                    ("byznys", "Byznys"),
                    ("komentar", "Názory"),
                    ("nazor", "Názory"),
                ]:
                    if key in seg_clean:
                        return label
    except Exception:
        pass
    return ""


class CorpusSchemaHelper:
    def __init__(self, domain, field_mapping=None):
        self.all_vars = list(domain.metas) + list(domain.attributes)
        if hasattr(domain, "class_vars") and domain.class_vars:
            self.all_vars.extend(list(domain.class_vars))

        self._var_by_name = {v.name: v for v in self.all_vars}
        mapping = field_mapping or {}

        def _pick(slot_key, fallback_names):
            custom = mapping.get(slot_key)
            if custom and custom in self._var_by_name:
                return self._var_by_name[custom]
            return find_variable(self.all_vars, fallback_names)

        self.title_var = _pick("title", ["title", "headline", "nazev", "titulek"])
        self.body_var = _pick("body", ["full_content", "body", "content", "text", "clanek", "obsah"])
        self.perex_var = _pick("perex", ["perex", "lead", "abstract", "summary", "anotace"])
        self.filtered_var = _pick("filtered", ["filtered_content", "cleaned_text", "cleaned_content"])
        self.tagged_var = _pick("tagged", ["tagged_content", "tokens_json", "lemmatized_content"])

        self.date_vars = find_variables_matching(
            self.all_vars,
            ["date_published", "date", "datetime", "published", "published_date", "datum", "scraped_at", "created", "time"],
        )
        custom_date = mapping.get("date")
        if custom_date and custom_date in self._var_by_name:
            dv = self._var_by_name[custom_date]
            self.date_vars = [dv] + [v for v in self.date_vars if v != dv]
        self.date_var = self.date_vars[0] if self.date_vars else None
        self.author_var = _pick("author", ["author", "autor", "byline", "creator"])
        self.publisher_var = _pick("publisher", ["publisher", "source", "zdroj", "server", "journal", "media"])
        self.url_var = _pick("url", ["url", "link", "source_url", "adresa"])
        self.category_vars = find_variables_matching(
            self.all_vars,
            ["category", "section", "rubrika", "kategorie", "topic_category"],
        )
        custom_cat = mapping.get("category")
        if custom_cat and custom_cat in self._var_by_name:
            cv = self._var_by_name[custom_cat]
            self.category_vars = [cv] + [v for v in self.category_vars if v != cv]
        self.category_var = self.category_vars[0] if self.category_vars else None

        self.ner_json_var = find_variable(self.all_vars, ["NER_JSON", "ner_json", "entities_json"])
        self.ner_per_var = find_variable(self.all_vars, ["NER_PER", "ner_per", "entities_person"])
        self.ner_org_var = find_variable(self.all_vars, ["NER_ORG", "ner_org", "entities_org"])
        self.ner_loc_var = find_variable(self.all_vars, ["NER_LOC", "ner_loc", "entities_loc"])
        self.ner_misc_var = find_variable(self.all_vars, ["NER_MISC", "ner_misc", "entities_misc"])

        self.sentiment_json_var = find_variable(self.all_vars, ["SENTIMENT_JSON", "sentiment_json"])
        self.polarity_var = find_variable(self.all_vars, ["Polarity", "polarity"])
        self.polarity_score_var = find_variable(self.all_vars, ["Polarity_Score", "polarity_score"])
        self.emotion_var = find_variable(self.all_vars, ["Emotion", "emotion"])
        self.emotion_score_var = find_variable(self.all_vars, ["Emotion_Score", "emotion_score"])

        self.entity_sentiment_json_var = find_variable(self.all_vars, ["ENTITY_SENTIMENT_JSON", "entity_sentiment_json"])
        self.configdata_var = find_variable(self.all_vars, ["configdata"])

        self.topics_var = find_variable(self.all_vars, ["TOPICS", "topics", "topics_json"])
        self.primary_topic_var = find_variable(self.all_vars, ["Primary_Topic", "primary_topic", "maintopic"])
        self.primary_score_var = find_variable(self.all_vars, ["Primary_Topic_Score", "primary_topic_score"])

    def check_capabilities(self):
        return {
            "ner": bool(self.configdata_var or self.ner_json_var or self.ner_per_var or self.ner_org_var or self.ner_loc_var),
            "sentiment": bool(self.configdata_var or self.sentiment_json_var or self.polarity_var or self.emotion_var),
            "entity_sentiment": bool(self.configdata_var or self.entity_sentiment_json_var),
            "topics": bool(self.topics_var or self.primary_topic_var),
            "cleaner": bool(self.filtered_var),
            "lemmas": bool(self.tagged_var or self.filtered_var),
        }

    def get_raw_value(self, row, var):
        if not var:
            return None
        val = row[var]
        if val is None:
            return None
        if hasattr(val, "is_special") and val.is_special():
            return None
        if isinstance(val, float) and np.isnan(val):
            return None
        if isinstance(var, TimeVariable) or "date" in var.name.lower() or "time" in var.name.lower() or "scraped" in var.name.lower():
            return format_date_value(val, var)
        return val

    def extract_article(self, corpus, idx):
        from .article_extractor import extract_article_record
        return extract_article_record(self, corpus, idx)
