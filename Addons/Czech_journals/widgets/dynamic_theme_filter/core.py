import math
from Addons.Czech_journals.utils.corpus import find_corpus_variable, get_instance_value


STATUS_ORDER = ("emerging", "ongoing", "decaying", "resurfacing", "passed", "unverified", "outlier")


def extract_theme_records(corpus):
    if corpus is None or len(corpus) == 0:
        return [], [], False

    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
    var_label = find_corpus_variable(all_vars, ["theme_label"])
    var_status = find_corpus_variable(all_vars, ["theme_status", "state_at_t"])
    var_novelty = find_corpus_variable(all_vars, ["novelty_score"])
    var_source = find_corpus_variable(all_vars, ["source", "zdroj"])

    if var_label is None and var_status is None:
        return [], [], False

    records = []
    themes_map = {}

    for idx in range(len(corpus)):
        inst = corpus[idx]
        raw_lbl = get_instance_value(inst, var_label, None) if var_label else None
        lbl = str(raw_lbl).strip() if raw_lbl is not None else ""
        raw_st = get_instance_value(inst, var_status, None) if var_status else None
        st = str(raw_st).strip().lower() if raw_st is not None else ""
        nov_raw = get_instance_value(inst, var_novelty, None) if var_novelty else None
        src_raw = get_instance_value(inst, var_source, None) if var_source else None
        src = str(src_raw).strip() if src_raw is not None else ""
        try:
            nov = float(nov_raw) if nov_raw is not None and not math.isnan(float(nov_raw)) else None
        except (TypeError, ValueError):
            nov = None

        if not lbl:
            lbl = "Outlier" if st == "outlier" else "Unlabeled"
        if not st:
            st = "outlier" if lbl == "Outlier" else "unknown"

        records.append((lbl, st, nov))

        if lbl not in themes_map:
            themes_map[lbl] = {
                "label": lbl,
                "status": st,
                "count": 0,
                "sources": 0,
                "novelty": nov,
                "_sources_set": set(),
            }
        themes_map[lbl]["count"] += 1
        if src:
            themes_map[lbl]["_sources_set"].add(src)
        if themes_map[lbl]["novelty"] is None and nov is not None:
            themes_map[lbl]["novelty"] = nov

    for info in themes_map.values():
        info["sources"] = len(info.pop("_sources_set"))

    themes_list = sorted(
        themes_map.values(),
        key=lambda t: (t["status"] == "outlier", -t["count"], t["label"].lower()),
    )
    return records, themes_list, True


def evaluate_theme_filter(records, active_statuses, selected_themes, min_novelty=0.0):
    status_set = {s.lower() for s in active_statuses}
    theme_set = set(selected_themes)
    if not theme_set or not status_set:
        return [], list(range(len(records)))

    matched = []
    opposite = []
    for idx, (lbl, st, nov) in enumerate(records):
        ok = True
        if st not in status_set:
            ok = False
        elif lbl not in theme_set:
            ok = False
        elif min_novelty > 0.0:
            if nov is None or nov < min_novelty:
                ok = False

        if ok:
            matched.append(idx)
        else:
            opposite.append(idx)

    return matched, opposite
