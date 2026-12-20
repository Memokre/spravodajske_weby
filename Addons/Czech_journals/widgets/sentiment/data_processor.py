import os
import json
import hashlib
import numpy as np

from Orange.data import StringVariable, DiscreteVariable, ContinuousVariable, Domain, Table

from Addons.Czech_journals.utils.signals import Corpus
from Addons.Czech_journals.utils.corpus import (
    CONFIGDATA_META,
    extract_row_text,
    find_corpus_variable,
    merge_configdata,
    resolve_text_variable,
)

from Addons.Czech_journals.utils import database


def _model_mtime_tag(model_key):
    if not model_key:
        return "none"
    try:
        from Addons.Czech_journals.utils.models import get_sentiment_model_path
        mdir = get_sentiment_model_path(model_key)
        for fname in ("model_quantized.onnx", "model.onnx", "pytorch_model.bin", "model.safetensors"):
            fpath = os.path.join(mdir, fname)
            if os.path.isfile(fpath):
                return f"{int(os.path.getmtime(fpath))}"
    except Exception:
        pass
    return "nomtime"


def compute_task_hashes(polarity_model_key, emotion_model_key):
    pol_m = _model_mtime_tag(polarity_model_key)
    emo_m = _model_mtime_tag(emotion_model_key)
    pol_hash = hashlib.md5(f"polarity_{polarity_model_key}_{pol_m}".encode("utf-8")).hexdigest()
    emo_hash = hashlib.md5(f"emotion_{emotion_model_key}_{emo_m}".encode("utf-8")).hexdigest()
    return pol_hash, emo_hash


def clear_sentiment_cache():
    database.clear_model_cache_task(("POLARITY", "EMOTION"))


def find_meta_index(meta_names, candidates):
    for cand in candidates:
        if cand in meta_names:
            return meta_names.index(cand)
    return -1


def extract_texts_to_infer(corpus, analyze_polarity, polarity_hash, analyze_emotion, emotion_hash, clear_cache=False):
    total = len(corpus)
    meta_names = [m.name for m in corpus.domain.metas]

    text_var = resolve_text_variable(corpus, prefer_raw=True)
    title_idx = find_meta_index(meta_names, ["title", "headline", "nazev", "titulek"])
    url_idx = find_meta_index(meta_names, ["url", "link", "source_url"])

    urls = [str(corpus.metas[i, url_idx]).strip() if url_idx >= 0 else "" for i in range(total)]
    doc_texts = []
    cache_keys = []
    for i in range(total):
        text_parts = []
        if title_idx >= 0 and (text_var is None or text_var.name != "title"):
            t_val = corpus.metas[i, title_idx]
            if t_val is not None and not (isinstance(t_val, float) and np.isnan(t_val)):
                text_parts.append(str(t_val))
        body_part = extract_row_text(corpus, i, text_var=text_var)
        if body_part:
            text_parts.append(body_part)
        doc_text = "\n".join(text_parts).strip()
        doc_texts.append(doc_text)
        cache_keys.append(database.make_cache_key(urls[i], doc_text))

    valid_keys = [ck for ck in cache_keys if ck]

    pol_cache = {}
    emo_cache = {}

    if not clear_cache and valid_keys:
        try:
            if analyze_polarity:
                pol_cache = database.get_model_cache(valid_keys, "POLARITY", polarity_hash)
            if analyze_emotion:
                emo_cache = database.get_model_cache(valid_keys, "EMOTION", emotion_hash)
        except Exception:
            pass

    cached_results = {}
    to_infer = []

    for i in range(total):
        ck = cache_keys[i]
        has_pol = (not analyze_polarity) or (ck and ck in pol_cache)
        has_emo = (not analyze_emotion) or (ck and ck in emo_cache)

        if has_pol and has_emo:
            item_cached = {}
            if analyze_polarity:
                try:
                    item_cached["polarity"] = json.loads(pol_cache[ck])
                except Exception:
                    has_pol = False
            if analyze_emotion:
                try:
                    item_cached["emotion"] = json.loads(emo_cache[ck])
                except Exception:
                    has_emo = False
            if has_pol and has_emo:
                cached_results[i] = item_cached
                continue

        to_infer.append({"id": i, "text": doc_texts[i], "url": ck or ""})

    return {
        "total": total,
        "urls": urls,
        "title_idx": title_idx,
        "cached_results": cached_results,
        "to_infer": to_infer
    }


def save_stage_records(task_type, stage_hash, db_records):
    if not db_records:
        return
    try:
        database.save_model_cache(task_type, stage_hash, db_records)
    except Exception:
        pass


def build_sentiment_meta_variables(
    analyze_polarity,
    analyze_emotion,
    include_sentence_evidence=False,
    include_coverage=False,
):
    vars_dict = {
        "polarity": {},
        "emotion": {},
        "corpus_vars": [],
        "detail_vars": [],
        "all_vars": []
    }

    var_configdata = StringVariable(CONFIGDATA_META)
    vars_dict["var_configdata"] = var_configdata

    if analyze_polarity:
        var_pol = DiscreteVariable("Polarity", values=["positive", "neutral", "negative", "uncertain/mixed"])
        var_pol_score = ContinuousVariable("Polarity_Score")
        var_p_pos = ContinuousVariable("P_positive")
        var_p_neu = ContinuousVariable("P_neutral")
        var_p_neg = ContinuousVariable("P_negative")
        vars_dict["polarity"] = {
            "var_pol": var_pol,
            "var_pol_score": var_pol_score,
            "var_p_pos": var_p_pos,
            "var_p_neu": var_p_neu,
            "var_p_neg": var_p_neg
        }
        vars_dict["corpus_vars"].extend([var_pol, var_pol_score])
        vars_dict["detail_vars"].extend([var_pol, var_pol_score, var_p_pos, var_p_neu, var_p_neg])
        if include_coverage:
            vars_dict["detail_vars"].append(ContinuousVariable("Lexicon_Coverage"))

    if analyze_emotion:
        var_emo = DiscreteVariable("Emotion", values=["joy", "sadness", "anger", "fear", "disgust", "neutral"])
        var_emo_score = ContinuousVariable("Emotion_Score")
        var_p_joy = ContinuousVariable("P_joy")
        var_p_sad = ContinuousVariable("P_sadness")
        var_p_ang = ContinuousVariable("P_anger")
        var_p_fear = ContinuousVariable("P_fear")
        var_p_disg = ContinuousVariable("P_disgust")
        var_p_neu_emo = ContinuousVariable("P_neutral_emotion")
        vars_dict["emotion"] = {
            "var_emo": var_emo,
            "var_emo_score": var_emo_score,
            "var_p_joy": var_p_joy,
            "var_p_sad": var_p_sad,
            "var_p_ang": var_p_ang,
            "var_p_fear": var_p_fear,
            "var_p_disg": var_p_disg,
            "var_p_neu_emo": var_p_neu_emo
        }
        vars_dict["corpus_vars"].extend([var_emo, var_emo_score])
        vars_dict["detail_vars"].extend([var_emo, var_emo_score, var_p_joy, var_p_sad, var_p_ang, var_p_fear, var_p_disg, var_p_neu_emo])

    if include_sentence_evidence:
        for ev_name in (
            "Sentence_Mean",
            "Sentence_Trimmed_Mean",
            "Sentence_Max_Abs",
            "Sentence_Dispersion",
            "Author_Score",
            "Quoted_Score",
            "Quoted_Ratio",
        ):
            vars_dict["detail_vars"].append(ContinuousVariable(ev_name))

    vars_dict["corpus_vars"].append(var_configdata)
    vars_dict["all_vars"] = vars_dict["corpus_vars"]
    return vars_dict


def build_output_tables(
    corpus,
    urls,
    title_idx,
    cached_results,
    results_map,
    analyze_polarity,
    analyze_emotion,
    temperature=1.0,
    neutral_prior_boost=1.0,
    uncertain_threshold=0.0,
    use_subjectivity_filter=False,
    subjectivity_threshold=0.15,
    include_sentence_evidence=False,
    include_coverage=False,
    evidence_map=None,
    subjectivity_map=None,
):
    from Addons.Czech_journals.widgets.sentiment.calibration import postprocess_polarity_record

    total = len(corpus)
    vars_dict = build_sentiment_meta_variables(
        analyze_polarity,
        analyze_emotion,
        include_sentence_evidence=include_sentence_evidence,
        include_coverage=include_coverage,
    )
    new_meta_vars = vars_dict["corpus_vars"]
    new_meta_names = [v.name for v in new_meta_vars]

    excluded_names = set(new_meta_names) | {
        "P_positive", "P_neutral", "P_negative",
        "P_joy", "P_sadness", "P_anger", "P_fear", "P_disgust", "P_neutral_emotion",
        "SENTIMENT_JSON", "sentiment_json", CONFIGDATA_META,
    }

    existing_cd_var = find_corpus_variable(list(corpus.domain.metas), [CONFIGDATA_META])
    existing_metas = [m for m in list(corpus.domain.metas) if m.name not in excluded_names]
    final_metas = existing_metas + new_meta_vars

    new_domain = Domain(
        corpus.domain.attributes,
        corpus.domain.class_vars,
        tuple(final_metas)
    )

    new_meta_matrix = np.zeros((total, len(new_domain.metas)), dtype=object)
    for old_idx, meta in enumerate(corpus.domain.metas):
        if meta in new_domain.metas:
            target_idx = new_domain.metas.index(meta)
            new_meta_matrix[:, target_idx] = corpus.metas[:, old_idx]

    details_rows = []

    pol_vars = vars_dict.get("polarity", {})
    emo_vars = vars_dict.get("emotion", {})
    var_configdata = vars_dict["var_configdata"]
    idx_configdata = new_domain.metas.index(var_configdata)
    old_cd_idx = list(corpus.domain.metas).index(existing_cd_var) if existing_cd_var is not None else -1

    for i in range(total):
        if i in cached_results:
            res = cached_results[i]
        else:
            res = results_map.get(str(i), results_map.get(i, {}))

        row_detail = {}
        row_detail["url"] = urls[i]
        if title_idx >= 0:
            row_detail["title"] = str(corpus.metas[i, title_idx])
        else:
            row_detail["title"] = f"Article {i}"

        json_record = {}

        if analyze_polarity and pol_vars:
            var_pol = pol_vars["var_pol"]
            var_pol_score = pol_vars["var_pol_score"]

            pol_data = res.get("polarity", {})
            subj_score = subjectivity_map.get(i) if subjectivity_map else None
            pol_post = postprocess_polarity_record(
                pol_data,
                temperature=temperature,
                neutral_prior_boost=neutral_prior_boost,
                uncertain_threshold=uncertain_threshold,
                use_subjectivity_filter=use_subjectivity_filter,
                subjectivity_threshold=subjectivity_threshold,
                subjectivity_score=subj_score,
            )
            pol_label = pol_post.get("label", "neutral")
            pol_score = pol_post.get("score", 0.0)
            pol_probs = pol_post.get("probs", {})

            if pol_label not in var_pol.values:
                pol_label = "neutral"

            idx_pol = new_domain.metas.index(var_pol)
            idx_score = new_domain.metas.index(var_pol_score)

            new_meta_matrix[i, idx_pol] = var_pol.values.index(pol_label)
            new_meta_matrix[i, idx_score] = pol_score

            json_record["polarity"] = {
                "label": pol_label,
                "score": pol_score,
                "probs": pol_probs
            }

            row_detail["Polarity"] = pol_label
            row_detail["Polarity_Score"] = pol_score
            row_detail["P_positive"] = pol_probs.get("positive", 0.0)
            row_detail["P_neutral"] = pol_probs.get("neutral", 0.0)
            row_detail["P_negative"] = pol_probs.get("negative", 0.0)
            if include_coverage:
                row_detail["Lexicon_Coverage"] = float(pol_data.get("coverage", 0.0) or 0.0)

        if analyze_emotion and emo_vars:
            var_emo = emo_vars["var_emo"]
            var_emo_score = emo_vars["var_emo_score"]

            emo_data = res.get("emotion", {})
            emo_label = emo_data.get("label", "neutral")
            emo_score = emo_data.get("score", 0.0)
            emo_probs = emo_data.get("probs", {})

            if emo_label not in var_emo.values:
                emo_label = "neutral"

            idx_emo = new_domain.metas.index(var_emo)
            idx_emo_score = new_domain.metas.index(var_emo_score)

            new_meta_matrix[i, idx_emo] = var_emo.values.index(emo_label)
            new_meta_matrix[i, idx_emo_score] = emo_score

            json_record["emotion"] = {
                "label": emo_label,
                "score": emo_score,
                "probs": emo_probs
            }

            row_detail["Emotion"] = emo_label
            row_detail["Emotion_Score"] = emo_score
            row_detail["P_joy"] = emo_probs.get("joy", 0.0)
            row_detail["P_sadness"] = emo_probs.get("sadness", 0.0)
            row_detail["P_anger"] = emo_probs.get("anger", 0.0)
            row_detail["P_fear"] = emo_probs.get("fear", 0.0)
            row_detail["P_disgust"] = emo_probs.get("disgust", 0.0)
            row_detail["P_neutral_emotion"] = emo_probs.get("neutral", 0.0)

        if include_sentence_evidence and evidence_map and i in evidence_map:
            ev = evidence_map[i]
            json_record["evidence"] = ev
            row_detail["Sentence_Mean"] = ev.get("mean", 0.0)
            row_detail["Sentence_Trimmed_Mean"] = ev.get("trimmed_mean", 0.0)
            row_detail["Sentence_Max_Abs"] = ev.get("max_abs", 0.0)
            row_detail["Sentence_Dispersion"] = ev.get("std", 0.0)
            row_detail["Author_Score"] = ev.get("author_mean", 0.0)
            row_detail["Quoted_Score"] = ev.get("quoted_mean", 0.0)
            row_detail["Quoted_Ratio"] = ev.get("quoted_ratio", 0.0)

        old_cd = corpus.metas[i, old_cd_idx] if old_cd_idx >= 0 else None
        new_meta_matrix[i, idx_configdata] = merge_configdata(old_cd, step="sentiment", sentiment=json_record)
        details_rows.append(row_detail)

    result_corpus = Table.from_numpy(
        new_domain,
        corpus.X,
        corpus.Y,
        new_meta_matrix,
        corpus.W
    )

    if Corpus:
        try:
            result_corpus = Corpus.from_table(new_domain, result_corpus)
            if hasattr(corpus, "tokens"):
                result_corpus.tokens = corpus.tokens
        except Exception:
            pass

    detail_vars = [StringVariable("title"), StringVariable("url")] + vars_dict["detail_vars"]
    detail_domain = Domain([], metas=detail_vars)

    detail_matrix = np.zeros((total, len(detail_vars)), dtype=object)
    for i in range(total):
        detail_matrix[i, 0] = details_rows[i]["title"]
        detail_matrix[i, 1] = details_rows[i]["url"]
        for v_idx, v in enumerate(vars_dict["detail_vars"]):
            val = details_rows[i].get(v.name)
            if isinstance(v, DiscreteVariable):
                detail_matrix[i, 2 + v_idx] = v.values.index(val) if val in v.values else 0
            else:
                detail_matrix[i, 2 + v_idx] = float(val) if val is not None else 0.0

    details_table = Table.from_numpy(detail_domain, np.empty((total, 0)), metas=detail_matrix)
    return result_corpus, details_table
