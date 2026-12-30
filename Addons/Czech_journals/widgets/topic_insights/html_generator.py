import re
import json
import html as _html_mod
from Addons.Czech_journals.widgets.common.style import P

def get_topic_sort_id(topic):
    if "tids" in topic and topic["tids"]:
        try:
            return min(int(x) for x in topic["tids"])
        except (ValueError, TypeError):
            pass
    if "tid" in topic and topic["tid"] is not None:
        try:
            return int(topic["tid"])
        except (ValueError, TypeError):
            pass
    name = topic.get("name", "")
    m = re.search(r'\d+', name)
    if m:
        try:
            return int(m.group(0))
        except (ValueError, TypeError):
            pass
    return 999999

def get_topic_id_display(topic):
    if "tids" in topic and topic["tids"]:
        return ", ".join(str(t) for t in sorted(topic["tids"]))
    if "tid" in topic and topic["tid"] is not None:
        return str(topic["tid"])
    name = topic.get("name", "")
    m = re.search(r'\d+', name)
    if m:
        return m.group(0)
    return "-"

def parse_article_topics(raw_article_topics):
    parsed = []
    if isinstance(raw_article_topics, list):
        for item in raw_article_topics:
            if isinstance(item, dict):
                t_name = item.get("name") or item.get("topic") or item.get("label")
                t_val = item.get("value") if "value" in item else item.get("score", item.get("weight", 0.0))
                if t_name is not None:
                    try:
                        parsed.append({"name": str(t_name), "value": float(t_val)})
                    except Exception:
                        pass
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                try:
                    parsed.append({"name": str(item[0]), "value": float(item[1])})
                except Exception:
                    pass
    elif isinstance(raw_article_topics, dict):
        for k, v in raw_article_topics.items():
            try:
                parsed.append({"name": str(k), "value": float(v)})
            except Exception:
                pass
    return parsed

def extract_raw_article_topics(inst, corpus_domain):
    all_vars = list(corpus_domain.metas) + list(corpus_domain.variables)
    topics_var = None
    for v in all_vars:
        if v.name.lower() in ("topics", "topics_json", "raw_topics_json", "topics_mapped"):
            topics_var = v
            break
    if topics_var:
        t_val = inst[topics_var]
        if t_val is not None and not (isinstance(t_val, float) and __import__('math').isnan(t_val)):
            raw_str = topics_var.str_val(t_val) if hasattr(topics_var, "str_val") else str(t_val)
            if raw_str and raw_str not in ("nan", "Unknown", "?"):
                try:
                    return json.loads(raw_str)
                except Exception:
                    try:
                        return json.loads(str(t_val))
                    except Exception:
                        pass
    p_var = next((v for v in all_vars if v.name.lower() in ("primary_topic", "maintopic")), None)
    if not p_var:
        return None
    p_val = inst[p_var]
    p_str = p_var.str_val(p_val) if hasattr(p_var, "str_val") else str(p_val)
    if not p_str or p_str in ("nan", "Unknown", "?", "None"):
        return None
    s_var = next((v for v in all_vars if v.name.lower() in ("primary_topic_score",)), None)
    s_val = 1.0
    if s_var:
        try:
            fv = float(inst[s_var])
            if not __import__('math').isnan(fv):
                s_val = fv
        except Exception:
            pass
    return [{"name": p_str.strip(), "value": s_val}]

def match_article_topics_to_global(parsed_article_topics, source_topics):
    matched = []
    for at in parsed_article_topics:
        name = at.get("name", "")
        val = at.get("value", 0.0)
        norm_name = name.strip().lower()
        matched_gt = None
        for gt in source_topics:
            gt_name = str(gt.get("name", "")).strip().lower()
            gt_id = str(gt.get("id", "")).strip().lower()
            gt_tid = str(gt.get("tid", "")).strip().lower()
            if gt_name == norm_name or gt_id == norm_name or gt_tid == norm_name or f"topic {gt_tid}" == norm_name:
                matched_gt = gt
                break
        if matched_gt:
            t_copy = matched_gt.copy()
            t_copy["prob"] = val
            matched.append(t_copy)
    return matched

def sort_topics_for_render(topics_to_render, sort_column, sort_reverse):
    if sort_column == "id":
        topics_to_render.sort(key=get_topic_sort_id, reverse=sort_reverse)
    elif sort_column == "name":
        topics_to_render.sort(key=lambda x: str(x.get("name", "")).strip().lower(), reverse=sort_reverse)
    elif sort_column == "count":
        topics_to_render.sort(
            key=lambda x: (
                sum(kw.get("weight", 0.0) for kw in x.get("keywords", [])),
                len([kw for kw in x.get("keywords", []) if kw.get("weight", 0.0) > 0])
            ),
            reverse=sort_reverse
        )
    return topics_to_render

def generate_topics_table_html(topics_to_render, sort_column, sort_reverse, use_weighted, view_mode, unique_words_only=False):
    up_arr = " &#9650;"
    down_arr = " &#9660;"
    id_arr = (down_arr if sort_reverse else up_arr) if sort_column == "id" else ""
    name_arr = (down_arr if sort_reverse else up_arr) if sort_column == "name" else ""
    count_arr = (down_arr if sort_reverse else up_arr) if sort_column == "count" else ""

    html = f"<table style='border-collapse: collapse; width: 100%; border: 1px solid {P.SLATE_200};'>"
    html += f"<tr style='background-color: {P.SLATE_500}; color: white;'>"
    html += f"<th width='10%' style='padding: 10px; text-align: left;'><a href='sort:id' style='color: white; text-decoration: none;'>Topic ID{id_arr}</a></th>"
    html += f"<th width='25%' style='padding: 10px; text-align: left;'><a href='sort:name' style='color: white; text-decoration: none;'>Topic{name_arr}</a></th>"
    html += f"<th width='15%' style='padding: 10px; text-align: left;'><a href='sort:count' style='color: white; text-decoration: none;'>Word Count{count_arr}</a></th>"
    html += "<th width='50%' style='padding: 10px; text-align: left;'>Keywords</th>"
    html += "</tr>"

    grand_total = sum(
        sum(kw.get("weight", 0.0) for kw in t.get("keywords", []))
        for t in topics_to_render
    )

    for idx, topic in enumerate(topics_to_render):
        name = _html_mod.escape(str(topic.get("name", "Unknown")))
        prob = topic.get("prob")
        id_str = _html_mod.escape(str(get_topic_id_display(topic)))
        row_bg = P.SLATE_100 if idx % 2 == 0 else P.WHITE

        total_count = sum(kw.get("weight", 0.0) for kw in topic.get("keywords", []))
        active_words = [kw for kw in topic.get("keywords", []) if kw.get("weight", 0.0) > 0]
        num_words = len(active_words)

        pct_str = f" ({(total_count / grand_total * 100.0):.1f}%)" if grand_total > 0 else ""
        count_str = f"{int(round(total_count))}{pct_str}"

        id_col = f"<div style='font-family: monospace; font-weight: bold; color: {P.SLATE_500};'>{id_str}</div>"

        topic_col = f"<div class='topic-name' style='background: transparent; font-weight: bold;'>{name}</div>"
        if view_mode == "ARTICLE" and prob is not None:
            topic_col += f"<div class='topic-prob'>Weight: {(prob * 100):.1f}%</div>"

        count_col = f"<div style='font-weight: bold; color: {P.SLATE_800};'>{count_str}</div><div style='font-size: 11px; color: {P.SLATE_500};'>{num_words} terms</div>"

        if active_words:
            keywords_html = ""
            for kw in active_words:
                word = _html_mod.escape(str(kw.get("word", "")))
                weight = kw.get("weight", 0.0)
                keywords_html += f"<span class='keyword-box'>{word} <span class='keyword-weight'>({int(round(weight))})</span></span>"
        else:
            empty_msg = "No unique words" if unique_words_only else "No terms"
            keywords_html = f"<span style='color: {P.SLATE_300}; font-style: italic; font-size: 11px;'>{empty_msg}</span>"

        html += (
            f"<tr style='background-color: {row_bg}; border-bottom: 1px solid {P.SLATE_200};'>"
            f"<td style='padding: 10px; vertical-align: top;'>{id_col}</td>"
            f"<td style='padding: 10px; vertical-align: top;'>{topic_col}</td>"
            f"<td style='padding: 10px; vertical-align: top;'>{count_col}</td>"
            f"<td style='padding: 10px; vertical-align: top;'>{keywords_html}</td>"
            f"</tr>"
        )

    html += "</table>"
    return html
