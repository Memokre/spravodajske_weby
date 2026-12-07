import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, StringVariable, TimeVariable
from Addons.Czech_journals.utils.funcs import to_unix_timestamp
from .parser import safe_float

def clean_var_name(name):
    clean = str(name).strip().replace(" ", "_").replace("\n", "").replace("\r", "")
    return clean if clean else "unnamed"

def build_flattened_table(corpus, articles):
    if not corpus or not articles:
        return None

    seen_names = set()
    seen_names_lower = {
        "title", "headline", "nazev", "titulek",
        "date", "date_published", "datepublished", "datetime", "published", "published_date", "datum", "time", "scraped_at", "created",
        "author", "autor", "byline", "creator",
        "publisher", "source", "zdroj", "domain", "server", "journal", "media",
        "category", "section", "rubrika", "kategorie", "topic_category",
        "url", "link", "source_url", "adresa",
        "perex", "lead", "abstract", "summary", "anotace",
        "body", "full_content", "content", "text", "clanek", "obsah",
        "filtered_content", "cleaned_text", "cleaned_content",
        "tagged_content", "tokens_json", "lemmatized_content",
        "topics", "topics_json", "primary_topic", "primary_score", "primary_topic_score",
        "ner_json", "ner_per", "ner_loc", "ner_org", "ner_misc", "entities_json",
        "sentiment_json", "polarity", "polarity_score", "emotion", "emotion_score",
        "entity_sentiment_json"
    }
    attrs = []
    metas = []

    def add_attr(var):
        if var.name not in seen_names:
            seen_names.add(var.name)
            seen_names_lower.add(var.name.lower())
            attrs.append(var)

    def add_meta(var):
        if var.name not in seen_names:
            seen_names.add(var.name)
            seen_names_lower.add(var.name.lower())
            metas.append(var)

    var_title = StringVariable("Title")
    var_date = TimeVariable("Date", have_date=1, have_time=1)
    var_author = StringVariable("Author")
    var_publisher = StringVariable("Publisher")
    var_category = StringVariable("Category")
    var_url = StringVariable("URL")

    add_meta(var_title)
    add_meta(var_date)
    add_meta(var_author)
    add_meta(var_publisher)
    add_meta(var_category)
    add_meta(var_url)

    topic_names_set = set()
    for art in articles:
        for t in art.get("topics", []):
            t_name = str(t.get("name", "")).strip()
            if t_name:
                topic_names_set.add(t_name)
    sorted_topic_names = sorted(list(topic_names_set))

    topic_vars = {}
    for t_name in sorted_topic_names:
        v_name = f"topic_{clean_var_name(t_name)}"
        var = ContinuousVariable(v_name)
        topic_vars[t_name] = var
        add_attr(var)

    var_primary_topic = StringVariable("Primary_Topic")
    var_primary_score = ContinuousVariable("Primary_Topic_Score")
    add_meta(var_primary_topic)
    add_attr(var_primary_score)

    ent_cats = ["PER", "LOC", "ORG", "MISC"]
    ent_list_vars = {}
    ent_count_vars = {}
    for cat in ent_cats:
        v_list = StringVariable(f"ner_{cat}")
        v_cnt = ContinuousVariable(f"ner_{cat}_count")
        ent_list_vars[cat] = v_list
        ent_count_vars[cat] = v_cnt
        add_meta(v_list)
        add_attr(v_cnt)

    var_total_ner = ContinuousVariable("ner_total_count")
    add_attr(var_total_ner)

    var_pol = StringVariable("sentiment_polarity")
    var_pol_score = ContinuousVariable("sentiment_polarity_score")
    var_emo = StringVariable("sentiment_emotion")
    var_emo_score = ContinuousVariable("sentiment_emotion_score")

    add_meta(var_pol)
    add_attr(var_pol_score)
    add_meta(var_emo)
    add_attr(var_emo_score)

    extra_corpus_attrs = []
    extra_corpus_metas = []
    if corpus is not None and corpus.domain is not None:
        all_src_vars = list(corpus.domain.attributes) + list(corpus.domain.metas)
        for src_var in all_src_vars:
            if src_var.name not in seen_names and src_var.name.lower() not in seen_names_lower:
                if isinstance(src_var, ContinuousVariable):
                    c_var = ContinuousVariable(src_var.name)
                    add_attr(c_var)
                    extra_corpus_attrs.append((src_var, c_var))
                else:
                    s_var = StringVariable(src_var.name)
                    add_meta(s_var)
                    extra_corpus_metas.append((src_var, s_var))

    domain = Domain(attrs, metas=metas)

    rows_x = []
    rows_metas = []

    for i, art in enumerate(articles):
        row_x = []
        row_m = []

        row_m.append(str(art.get("title", "") or ""))
        row_m.append(to_unix_timestamp(art.get("date")))
        row_m.append(str(art.get("author", "") or ""))
        row_m.append(str(art.get("publisher", "") or ""))
        row_m.append(str(art.get("category", "") or ""))
        row_m.append(str(art.get("url", "") or ""))

        art_topics = {t.get("name", ""): safe_float(t.get("score", 0.0)) for t in art.get("topics", [])}
        for t_name in sorted_topic_names:
            score = art_topics.get(t_name, 0.0)
            row_x.append(score)

        prim_name = str(art.get("primary_topic", "") or "")
        prim_score = safe_float(art.get("primary_score", 0.0))
        row_m.append(prim_name)
        row_x.append(prim_score)

        art_ents = art.get("entities", {})
        total_ents = 0
        for cat in ent_cats:
            items = art_ents.get(cat, [])
            joined = ", ".join(items) if items else ""
            cnt = float(len(items))
            total_ents = total_ents + len(items)
            row_m.append(joined)
            row_x.append(cnt)
        row_x.append(float(total_ents))

        sent = art.get("sentiment", {})
        row_m.append(str(sent.get("polarity", "") or ""))
        row_x.append(safe_float(sent.get("polarity_score", 0.0)))
        row_m.append(str(sent.get("emotion", "") or ""))
        row_x.append(safe_float(sent.get("emotion_score", 0.0)))

        c_row = corpus[i]
        for src_var, _ in extra_corpus_attrs:
            val = c_row[src_var]
            row_x.append(safe_float(val, 0.0))

        for src_var, _ in extra_corpus_metas:
            val = c_row[src_var]
            row_m.append(str(val) if val is not None else "")

        rows_x.append(row_x)
        rows_metas.append(row_m)

    arr_x = np.array(rows_x, dtype=float)
    arr_metas = np.array(rows_metas, dtype=object)

    return Table.from_numpy(domain, X=arr_x, metas=arr_metas)
