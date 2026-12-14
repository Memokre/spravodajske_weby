import json
import math
from collections import Counter, defaultdict
from Addons.Czech_journals.utils.corpus import (
    detect_corpus_attributes as detect_matrix_variables,
    discover_usable_domain_targets,
    find_corpus_variable,
    get_instance_value,
    parse_date_value,
    split_ner_tokens,
)

def get_available_matrix_axes(v_info, corpus=None):
    axes = []
    if v_info.get("theme_label"):
        axes.append(("THEMES", "Dynamic Themes"))
    if v_info.get("topics"):
        axes.append(("TOPICS", "Topics"))
    if v_info.get("ner_per"):
        axes.append(("NER_PER", "Persons (PER)"))
    if v_info.get("ner_org"):
        axes.append(("NER_ORG", "Organizations (ORG)"))
    if v_info.get("ner_loc"):
        axes.append(("NER_LOC", "Locations (LOC)"))
    has_any_ner = v_info.get("ner_per") or v_info.get("ner_org") or v_info.get("ner_loc") or v_info.get("ner_misc")
    if has_any_ner:
        axes.append(("NER_ALL", "All Named Entities"))
    if v_info.get("pol_var") or v_info.get("sentiment_json"):
        axes.append(("POLARITY", "Sentiment: Polarity"))
    if v_info.get("emo_var") or v_info.get("sentiment_json"):
        axes.append(("EMOTION", "Sentiment: Emotion"))
    if v_info.get("source"):
        axes.append(("SOURCE", "News Sources"))
    if v_info.get("date"):
        axes.append(("MONTH", "Time (Year-Month)"))
    if corpus is not None:
        axes.extend(discover_usable_domain_targets(corpus, v_info=v_info, allow_continuous=False))
    return axes

def count_axis_distinct_values(corpus, axis_id, v_info):
    if corpus is None or len(corpus) == 0 or not axis_id:
        return 10000
    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
    seen = set()
    for row in corpus:
        items = extract_axis_items_from_row(row, axis_id, v_info, all_vars)
        if items:
            seen.update(items.keys())
    return max(3, len(seen)) if seen else 10000


def extract_axis_items_from_row(row, axis_id, v_info, all_vars=None):
    if axis_id == "TOPICS":
        var_ref = v_info.get("topics")
        if not var_ref:
            return {}
        raw = row[var_ref]
        if not raw or str(raw) == "nan":
            return {}
        try:
            t_list = json.loads(str(raw))
            res = {}
            for t in t_list:
                name = t.get("name")
                val = float(t.get("value", 0.0))
                if name and val > 0.05:
                    res[name] = val
            return res
        except Exception:
            return {}

    elif axis_id in ("NER_PER", "NER_ORG", "NER_LOC", "NER_ALL"):
        cat_vars = []
        if axis_id == "NER_PER" and v_info.get("ner_per"):
            cat_vars.append(v_info.get("ner_per"))
        elif axis_id == "NER_ORG" and v_info.get("ner_org"):
            cat_vars.append(v_info.get("ner_org"))
        elif axis_id == "NER_LOC" and v_info.get("ner_loc"):
            cat_vars.append(v_info.get("ner_loc"))
        elif axis_id == "NER_ALL":
            for k in ("ner_per", "ner_org", "ner_loc", "ner_misc"):
                if v_info.get(k):
                    cat_vars.append(v_info.get(k))
        ents = {}
        for cv in cat_vars:
            raw = row[cv]
            for p in split_ner_tokens(raw):
                ents[p] = ents.get(p, 0.0) + 1.0
        return ents

    elif axis_id == "POLARITY":
        lbl = None
        s_ref = v_info.get("sentiment_json")
        if s_ref:
            raw = row[s_ref]
            if raw and str(raw) != "nan":
                try:
                    s_data = json.loads(str(raw))
                    if "polarity" in s_data:
                        lbl = s_data["polarity"].get("label")
                except Exception:
                    pass
        if not lbl and v_info.get("pol_var"):
            raw = row[v_info.get("pol_var")]
            if raw and str(raw) != "nan":
                lbl = str(raw)
        if lbl:
            return {lbl.capitalize(): 1.0}
        return {}

    elif axis_id == "EMOTION":
        lbl = None
        s_ref = v_info.get("sentiment_json")
        if s_ref:
            raw = row[s_ref]
            if raw and str(raw) != "nan":
                try:
                    s_data = json.loads(str(raw))
                    if "emotion" in s_data:
                        lbl = s_data["emotion"].get("label")
                except Exception:
                    pass
        if not lbl and v_info.get("emo_var"):
            raw = row[v_info.get("emo_var")]
            if raw and str(raw) != "nan":
                lbl = str(raw)
        if lbl:
            return {lbl.capitalize(): 1.0}
        return {}

    elif axis_id == "SOURCE":
        src_ref = v_info.get("source")
        if not src_ref:
            return {}
        raw = row[src_ref]
        if raw and str(raw) != "nan":
            src = str(raw).strip()
            if src:
                return {src: 1.0}
        return {}

    elif axis_id == "THEMES":
        t_ref = v_info.get("theme_label")
        if t_ref:
            raw = get_instance_value(row, t_ref)
            if raw is not None:
                lbl = str(raw).strip()
                if lbl:
                    return {lbl: 1.0}
        return {}

    elif axis_id == "MONTH":
        d_ref = v_info.get("date")
        if not d_ref:
            return {}
        raw = row[d_ref]
        dt = parse_date_value(raw)
        if dt is not None:
            return {dt.strftime("%Y-%m"): 1.0}
        return {}

    elif axis_id.startswith("COL::"):
        col_var = find_corpus_variable(all_vars or [], [axis_id[5:]])
        if col_var is not None:
            raw = get_instance_value(row, col_var)
            if raw is not None:
                val = str(raw).strip()
                if val:
                    return {val: 1.0}
        return {}

    return {}

def compute_matrix_crosstab(corpus, v_info, row_axis, col_axis, metric_mode="COUNT", top_n_row=15, top_n_col=15, min_cell_count=1, filter_empty=True, is_stopped_cb=None):
    if not corpus or len(corpus) == 0:
        return [], [], [], [], {}

    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
    row_doc_counts = Counter()
    col_doc_counts = Counter()
    pair_counts = Counter()
    pair_weights = Counter()
    pair_articles = defaultdict(set)
    row_totals = Counter()
    col_totals = Counter()

    for idx, inst in enumerate(corpus):
        if is_stopped_cb and is_stopped_cb():
            return None, None, None, None, None
        r_items = extract_axis_items_from_row(inst, row_axis, v_info, all_vars=all_vars)
        c_items = extract_axis_items_from_row(inst, col_axis, v_info, all_vars=all_vars)

        for r_k in r_items:
            row_doc_counts[r_k] += 1
            row_totals[r_k] += 1
        for c_k in c_items:
            col_doc_counts[c_k] += 1
            col_totals[c_k] += 1

        for r_k, r_w in r_items.items():
            for c_k, c_w in c_items.items():
                if row_axis == col_axis and r_k == c_k:
                    continue
                pair_counts[(r_k, c_k)] += 1
                pair_weights[(r_k, c_k)] += min(r_w, c_w)
                pair_articles[(r_k, c_k)].add(idx)

    is_symmetric = (row_axis == col_axis)

    if is_symmetric:
        degrees = {}
        for k in row_doc_counts:
            if is_stopped_cb and is_stopped_cb():
                return None, None, None, None, None
            d = 0
            for (k1, k2), cnt in pair_counts.items():
                if cnt >= min_cell_count and (k1 == k or k2 == k) and k1 != k2:
                    d += cnt
            degrees[k] = d

        if filter_empty:
            cands = [k for k in row_doc_counts if degrees.get(k, 0) > 0]
            cands.sort(key=lambda k: (degrees.get(k, 0), row_doc_counts[k]), reverse=True)
            target_n = min(top_n_row, len(cands))
            selected = cands[:target_n]
            pool = cands[target_n:]

            changed = True
            while changed and pool:
                changed = False
                for item in list(selected):
                    has_conn = any(pair_counts.get((item, other), 0) >= min_cell_count or pair_counts.get((other, item), 0) >= min_cell_count for other in selected if other != item)
                    if not has_conn:
                        selected.remove(item)
                        replacement = None
                        for p_item in list(pool):
                            if any(pair_counts.get((p_item, other), 0) >= min_cell_count or pair_counts.get((other, p_item), 0) >= min_cell_count for other in selected if other != p_item):
                                replacement = p_item
                                break
                        if replacement:
                            pool.remove(replacement)
                            selected.append(replacement)
                            changed = True
                        break

            selected = [k for k in selected if any(pair_counts.get((k, other), 0) >= min_cell_count or pair_counts.get((other, k), 0) >= min_cell_count for other in selected if other != k)]
            row_keys = selected
            col_keys = list(selected)
        else:
            row_keys = [k for k, _ in row_doc_counts.most_common(top_n_row)]
            col_keys = list(row_keys)

    else:
        if row_axis == "MONTH":
            r_cands = sorted(row_doc_counts.keys())
        else:
            r_degrees = {r: sum(cnt for (r1, c1), cnt in pair_counts.items() if r1 == r and cnt >= min_cell_count) for r in row_doc_counts}
            if filter_empty:
                r_cands = [r for r in row_doc_counts if r_degrees.get(r, 0) > 0]
                r_cands.sort(key=lambda r: (r_degrees.get(r, 0), row_doc_counts[r]), reverse=True)
            else:
                r_cands = [k for k, _ in row_doc_counts.most_common()]

        if col_axis == "MONTH":
            c_cands = sorted(col_doc_counts.keys())
        else:
            c_degrees = {c: sum(cnt for (r1, c1), cnt in pair_counts.items() if c1 == c and cnt >= min_cell_count) for c in col_doc_counts}
            if filter_empty:
                c_cands = [c for c in col_doc_counts if c_degrees.get(c, 0) > 0]
                c_cands.sort(key=lambda c: (c_degrees.get(c, 0), col_doc_counts[c]), reverse=True)
            else:
                c_cands = [k for k, _ in col_doc_counts.most_common()]

        target_r = min(top_n_row, len(r_cands))
        target_c = min(top_n_col, len(c_cands))

        row_keys = r_cands[:target_r]
        col_keys = c_cands[:target_c]
        pool_r = r_cands[target_r:]
        pool_c = c_cands[target_c:]

        if filter_empty:
            changed = True
            while changed and (pool_r or pool_c):
                changed = False
                for r in list(row_keys):
                    if not any(pair_counts.get((r, c), 0) >= min_cell_count for c in col_keys):
                        row_keys.remove(r)
                        for r_cand in list(pool_r):
                            if any(pair_counts.get((r_cand, c), 0) >= min_cell_count for c in col_keys):
                                pool_r.remove(r_cand)
                                row_keys.append(r_cand)
                                changed = True
                                break
                        break

                for c in list(col_keys):
                    if not any(pair_counts.get((r, c), 0) >= min_cell_count for r in row_keys):
                        col_keys.remove(c)
                        for c_cand in list(pool_c):
                            if any(pair_counts.get((r, c_cand), 0) >= min_cell_count for r in row_keys):
                                pool_c.remove(c_cand)
                                col_keys.append(c_cand)
                                changed = True
                                break
                        break

            row_keys = [r for r in row_keys if any(pair_counts.get((r, c), 0) >= min_cell_count for c in col_keys)]
            col_keys = [c for c in col_keys if any(pair_counts.get((r, c), 0) >= min_cell_count for r in row_keys)]

    if not row_keys or not col_keys:
        return [], [], [], [], {}

    rows_meta = [{"id": k, "name": k, "count": row_doc_counts[k]} for k in row_keys]
    cols_meta = [{"id": k, "name": k, "count": col_doc_counts[k]} for k in col_keys]

    matrix = []
    raw_counts = []
    cell_articles = {}

    displayed_row_sums = {}
    for r_k in row_keys:
        displayed_row_sums[r_k] = sum(
            pair_counts.get((r_k, c_k), 0)
            for c_k in col_keys
            if pair_counts.get((r_k, c_k), 0) >= min_cell_count
        )
    displayed_col_sums = {}
    for c_k in col_keys:
        displayed_col_sums[c_k] = sum(
            pair_counts.get((r_k, c_k), 0)
            for r_k in row_keys
            if pair_counts.get((r_k, c_k), 0) >= min_cell_count
        )

    for r_idx, r_k in enumerate(row_keys):
        r_vals = []
        r_raw = []
        r_tot = displayed_row_sums[r_k] if displayed_row_sums[r_k] > 0 else 1.0
        for c_idx, c_k in enumerate(col_keys):
            cnt = pair_counts.get((r_k, c_k), 0)
            c_tot = displayed_col_sums[c_k] if displayed_col_sums[c_k] > 0 else 1.0

            r_raw.append(cnt)

            if cnt < min_cell_count:
                r_vals.append(0.0)
                continue

            if metric_mode == "ROW_NORM":
                val = (cnt / r_tot) * 100.0
            elif metric_mode == "COL_NORM":
                val = (cnt / c_tot) * 100.0
            else:
                val = float(cnt)
            r_vals.append(val)
            cell_articles[(r_idx, c_idx)] = sorted(pair_articles.get((r_k, c_k), ()))

        matrix.append(r_vals)
        raw_counts.append(r_raw)

    return rows_meta, cols_meta, matrix, raw_counts, cell_articles
