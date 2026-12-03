from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QListWidgetItem
from .data_processor import compute_corpus_matching
from .html_generator import (
    extract_raw_article_topics,
    parse_article_topics,
    match_article_topics_to_global
)


def find_corpus_variable(corpus, candidate_names):
    all_vars = corpus.domain.variables + corpus.domain.metas
    var_names = [v.name for v in all_vars]
    for c in candidate_names:
        if c in var_names:
            return all_vars[var_names.index(c)]
    lowers = [n.lower() for n in var_names]
    for c in candidate_names:
        if c.lower() in lowers:
            return all_vars[lowers.index(c.lower())]
    return None


def populate_article_list(article_list, corpus, var_title):
    article_list.clear()
    article_list.setUniformItemSizes(True)
    article_list.blockSignals(True)
    for i in range(len(corpus)):
        inst = corpus[i]
        val = inst[var_title] if var_title else None
        if val and not (isinstance(val, float) and __import__('math').isnan(val)) and str(val) != 'nan':
            title = str(val)
        else:
            title = f"Article {i+1}"
        item = QListWidgetItem(title)
        item.setData(Qt.UserRole, i)
        article_list.addItem(item)
    article_list.blockSignals(False)


def prepare_article_topics_for_render(corpus, article_idx, var_title, var_source, var_author, var_date, var_body, drawer, source_topics, use_weighted=True):
    return prepare_articles_topics_for_render(
        corpus, [article_idx], var_title, var_source, var_author, var_date, var_body, drawer, source_topics, use_weighted=use_weighted
    )


def prepare_articles_topics_for_render(corpus, article_indices, var_title, var_source, var_author, var_date, var_body, drawer, source_topics, use_weighted=True):
    valid_indices = [idx for idx in article_indices if 0 <= idx < len(corpus)]
    if not valid_indices:
        return None, "Selected article index is out of range."

    if len(valid_indices) == 1:
        article_idx = valid_indices[0]
        inst = corpus[article_idx]
        val = inst[var_title] if var_title else None
        if val and not (isinstance(val, float) and __import__('math').isnan(val)) and str(val) != 'nan':
            title = str(val)
        else:
            title = f"Article {article_idx + 1}"
        drawer.render_from_corpus(
            inst, var_title, var_source, var_author, var_date, var_body, title
        )
        drawer.show()
        drawer.update_geometry()
    else:
        drawer.hide()

    stacked_probs = {}
    matched_order = []
    for idx in valid_indices:
        inst = corpus[idx]
        raw_article_topics = extract_raw_article_topics(inst, corpus.domain)
        parsed = parse_article_topics(raw_article_topics)
        if not parsed:
            continue
        for at in parsed:
            name = str(at.get("name", "")).strip()
            if not name:
                continue
            key = name.lower()
            val = float(at.get("value", 0.0))
            if key not in stacked_probs:
                stacked_probs[key] = {"name": name, "sum": 0.0}
                matched_order.append(key)
            stacked_probs[key]["sum"] += val

    if not stacked_probs:
        return None, "No topics found for the selected article(s). Did you run Topic Map Labeler on this corpus first?"

    n_articles = len(valid_indices)
    aggregated_parsed = [
        {"name": stacked_probs[k]["name"], "value": stacked_probs[k]["sum"] / n_articles}
        for k in matched_order
    ]

    matched_from_source = match_article_topics_to_global(aggregated_parsed, source_topics)
    if not matched_from_source:
        return None, "The topics labeled on the selected article(s) do not match the currently connected model."

    sub_corpus = corpus[valid_indices]
    subset_matched = compute_corpus_matching(sub_corpus, matched_from_source, use_weighted=use_weighted)
    if subset_matched:
        prob_by_name = {str(t.get("name", "")): t.get("prob") for t in matched_from_source}
        for t in subset_matched:
            t_name = str(t.get("name", ""))
            if t_name in prob_by_name:
                t["prob"] = prob_by_name[t_name]
        active = [t for t in subset_matched if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))]
        if active:
            return active, None

    active = [t for t in matched_from_source if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))]
    return active, None
