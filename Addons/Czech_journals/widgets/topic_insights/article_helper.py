from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QListWidgetItem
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


def prepare_article_topics_for_render(corpus, article_idx, var_title, var_source, var_author, var_date, var_body, drawer, source_topics):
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

    raw_article_topics = extract_raw_article_topics(inst, corpus.domain)
    parsed = parse_article_topics(raw_article_topics)
    if not parsed:
        return None, "No topics found for the selected article. Did you run Topic Map Labeler on this corpus first?"

    topics_to_render = match_article_topics_to_global(parsed, source_topics)
    if not topics_to_render:
        return None, "The topics labeled on this article do not match the currently connected model."

    active = [t for t in topics_to_render if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))]
    return active, None
