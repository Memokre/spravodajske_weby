import os
from Addons.Czech_journals.widgets.topic_insights.worker import InsightWorker, CorpusMatchWorker
from Addons.Czech_journals.widgets.topic_insights.article_helper import (
    find_corpus_variable,
    populate_article_list,
    prepare_articles_topics_for_render,
)
from Addons.Czech_journals.widgets.topic_insights.data_processor import (
    load_model_cache,
    save_model_cache,
    apply_topic_map,
    create_topic_keywords_table,
    create_term_topic_matrix,
    create_topic_summary_table,
    filter_unique_topics,
)
from Addons.Czech_journals.widgets.topic_insights.html_generator import (
    sort_topics_for_render,
    generate_topics_table_html,
)

WIDGETS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, ".."))


def stop_workers(widget):
    if widget.worker and widget.worker.isRunning():
        widget.worker.stop()
        if not widget.worker.wait(500):
            widget.worker.terminate()
            widget.worker.wait()
        widget.worker = None
    if widget.match_worker and widget.match_worker.isRunning():
        widget.match_worker.stop()
        if not widget.match_worker.wait(500):
            widget.match_worker.terminate()
            widget.match_worker.wait()
        widget.match_worker = None


def handle_set_data(widget, data):
    widget.corpus = data
    widget.article_list.clear()
    widget.drawer.hide()
    widget.Warning.no_topics.clear()

    if widget.corpus and len(widget.corpus) > 0:
        all_vars = list(widget.corpus.domain.metas) + list(widget.corpus.domain.variables)
        has_topics = any(
            v.name.lower() in ("topics", "topics_json", "raw_topics_json", "topics_mapped")
            for v in all_vars
        )
        if not has_topics:
            widget.Warning.no_topics()

        if widget.current_article_idx is None or widget.current_article_idx >= len(widget.corpus):
            widget.current_article_idx = 0

        widget.var_title = find_corpus_variable(widget.corpus, ["title", "nadpis"])
        widget.var_source = find_corpus_variable(widget.corpus, ["source", "zdroj", "domain"])
        widget.var_author = find_corpus_variable(widget.corpus, ["author", "autor", "by"])
        widget.var_date = find_corpus_variable(widget.corpus, ["date_published", "date", "datum", "published", "time"])
        widget.var_body = find_corpus_variable(
            widget.corpus,
            ["full_content", "filtered_content", "text", "content", "body", "obsah", "clanek"],
        )

        populate_article_list(widget.article_list, widget.corpus, widget.var_title)

        if widget.article_list.count() > 0:
            widget.selected_article_indices = [widget.current_article_idx]
            widget.article_list.setCurrentRow(widget.current_article_idx)
    else:
        widget.current_article_idx = None
        widget.selected_article_indices = []

    widget.update_status()


def handle_set_model_config(widget, config):
    if config is None:
        widget.model_config = None
        widget._raw_topics = []
        widget._stored_n = 0
        widget._current_model_file = None
        widget._current_model_sig = None
        widget._current_map_sig = None
        widget.global_topics = []
        widget.matched_topics = []
        widget.update_status()
        return

    new_model_file = config.get("model_file")
    new_model_sig = (config.get("model_name"), new_model_file, config.get("level", "sub"))
    new_map_sig = (config.get("map_file"), config.get("map_mode"))

    model_changed = new_model_sig != getattr(widget, "_current_model_sig", None)
    map_changed = new_map_sig != getattr(widget, "_current_map_sig", None)

    widget.model_config = config
    widget._current_model_file = new_model_file
    widget._current_model_sig = new_model_sig
    widget._current_map_sig = new_map_sig

    if model_changed:
        widget._raw_topics = []
        widget._stored_n = 0
        widget.global_topics = []
        widget.matched_topics = []
        widget.update_status()
    elif map_changed:
        if widget._raw_topics:
            widget.global_topics = apply_topic_map(widget._raw_topics, widget.model_config, widget.top_words_limit)
            widget.matched_topics = []
            update_corpus_matching(widget)
        else:
            widget.update_status()
    else:
        if not widget.global_topics:
            widget.update_status()


def fetch_global_topics(widget):
    if not widget.model_config or not widget.model_config.get("model_file"):
        return

    widget.progressBarInit()

    model_name = widget.model_config.get("model_name", "unknown")
    level = widget.model_config.get("level", "sub")

    entry = load_model_cache(ADDON_ROOT, model_name, level)
    if entry is not None:
        stored_n = entry.get("stored_n", 0)
        if stored_n >= widget.top_words_limit:
            widget._raw_topics = entry.get("raw_topics", [])
            widget._stored_n = stored_n
            widget.global_topics = apply_topic_map(widget._raw_topics, widget.model_config, widget.top_words_limit)
            widget.matched_topics = []
            update_corpus_matching(widget)
            return

    if widget.worker and widget.worker.isRunning():
        widget.worker.stop()
        if not widget.worker.wait(500):
            widget.worker.terminate()
            widget.worker.wait()
        widget.worker = None

    widget.browser.setHtml(
        f"<h1>Processing Topics...</h1><p>Extracting data from "
        f"{model_name} in the background. Please wait...</p>"
    )

    widget.worker = InsightWorker(
        model_config=widget.model_config,
        top_words_limit=widget.top_words_limit,
        widgets_dir=WIDGETS_DIR,
        addon_root=ADDON_ROOT,
    )
    widget.worker.finished.connect(widget.on_worker_finished)
    widget.worker.error.connect(widget.on_worker_error)
    widget.worker.start()


def handle_worker_finished(widget, data):
    widget._raw_topics = data
    widget._stored_n = widget.top_words_limit

    model_file = widget.model_config.get("model_file")
    model_name = widget.model_config.get("model_name", "unknown")
    level = widget.model_config.get("level", "sub")
    if model_file:
        save_model_cache(ADDON_ROOT, model_name, model_file, data, widget.top_words_limit, level)

    widget.global_topics = apply_topic_map(widget._raw_topics, widget.model_config, widget.top_words_limit)
    widget.matched_topics = []
    update_corpus_matching(widget)


def update_corpus_matching(widget):
    if widget.match_worker and widget.match_worker.isRunning():
        widget.match_worker.stop()
        if not widget.match_worker.wait(500):
            widget.match_worker.terminate()
            widget.match_worker.wait()
        widget.match_worker = None

    if not widget.corpus or not widget.global_topics:
        widget.matched_topics = widget.global_topics
        render_anatomy(widget)
        send_output_data(widget)
        widget.progressBarFinished()
        return

    widget.progressBarInit()
    widget.match_worker = CorpusMatchWorker(widget.corpus, widget.global_topics, widget.use_weighted)
    widget.match_worker.finished.connect(widget._on_match_worker_finished)
    widget.match_worker.error.connect(widget._on_match_worker_error)
    widget.match_worker.start()


def send_output_data(widget, active_topics=None):
    if active_topics is None:
        if getattr(widget, "_rendered_topics", None) is not None and widget.view_mode == "ARTICLE":
            active_topics = widget._rendered_topics
        else:
            base_topics = widget.matched_topics if widget.matched_topics else widget.global_topics
            active_topics = [
                t for t in base_topics
                if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))
            ] if base_topics else []
            if widget.unique_words_only and active_topics:
                active_topics = filter_unique_topics(active_topics, base_topics)
    widget.Outputs.topic_keywords.send(create_topic_keywords_table(active_topics))
    widget.Outputs.term_topic_matrix.send(create_term_topic_matrix(active_topics))
    widget.Outputs.topic_summary.send(create_topic_summary_table(active_topics))


def render_anatomy(widget):
    if not widget.global_topics:
        widget._rendered_topics = []
        send_output_data(widget, [])
        return

    topics_to_render = []

    if widget.view_mode == "CORPUS":
        base_topics = widget.matched_topics if widget.matched_topics else widget.global_topics
        topics_to_render = [
            t for t in base_topics
            if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))
        ]
    else:
        indices = list(getattr(widget, "selected_article_indices", []) or [])
        if not indices and widget.current_article_idx is not None:
            indices = [widget.current_article_idx]

        if not widget.corpus or not indices:
            widget._rendered_topics = []
            widget.render_empty("Please connect a Corpus and select one or more articles to view Article-level anatomy.")
            send_output_data(widget, [])
            return

        source_topics = widget.matched_topics if widget.matched_topics else widget.global_topics
        topics_to_render, err_msg = prepare_articles_topics_for_render(
            widget.corpus,
            indices,
            widget.var_title,
            widget.var_source,
            widget.var_author,
            widget.var_date,
            widget.var_body,
            widget.drawer,
            source_topics,
            use_weighted=widget.use_weighted,
        )
        if err_msg:
            widget._rendered_topics = []
            widget.render_empty(err_msg)
            send_output_data(widget, [])
            return

    if not topics_to_render:
        widget._rendered_topics = []
        widget.render_empty("No active topics found in the selection.")
        send_output_data(widget, [])
        return

    if widget.unique_words_only:
        base_topics = widget.matched_topics if widget.matched_topics else widget.global_topics
        topics_to_render = filter_unique_topics(topics_to_render, base_topics)

    topics_to_render = sort_topics_for_render(topics_to_render, widget.sort_column, widget.sort_reverse)
    widget._rendered_topics = topics_to_render
    html = generate_topics_table_html(
        topics_to_render,
        widget.sort_column,
        widget.sort_reverse,
        widget.use_weighted,
        widget.view_mode,
        widget.unique_words_only,
    )

    widget._last_report_html = html
    scroll_bar = widget.browser.verticalScrollBar()
    scroll_val = scroll_bar.value()
    widget.browser.setHtml(html)
    scroll_bar.setValue(scroll_val)
    send_output_data(widget, topics_to_render)
