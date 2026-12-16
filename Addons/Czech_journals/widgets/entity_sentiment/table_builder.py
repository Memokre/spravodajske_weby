import json
from collections import defaultdict
import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, DiscreteVariable, StringVariable

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from .aggregation import aggregate_mentions_per_article
from Addons.Czech_journals.utils.corpus import (
    CONFIGDATA_META,
    find_corpus_variable,
    merge_configdata,
)

POLARITY_VALUES = ["positive", "neutral", "negative"]
ROLE_VALUES = ["SOURCE", "TARGET", "BALANCED", "MENTION"]
MENTION_TYPE_VALUES = ["NAME", "EPITHET", "PRO_DROP_ANAPHORA", "PRONOUN_ANAPHORA"]

def build_output_tables(aggregated_entities, mentions_records, corpus=None, mentions_format="per_sentence"):
    unique_agg_ents = [ent["entity"] for ent in aggregated_entities if ent.get("entity")]
    if not unique_agg_ents:
        unique_agg_ents = ["Unknown"]

    var_entity = DiscreteVariable("Entity", values=unique_agg_ents)
    var_label = DiscreteVariable("Polarity", values=POLARITY_VALUES)
    var_role = DiscreteVariable("Primary_Role", values=ROLE_VALUES)

    var_mentions = ContinuousVariable("Mentions")
    var_articles = ContinuousVariable("Articles")
    var_avg = ContinuousVariable("Avg_Polarity")
    var_conf_net = ContinuousVariable("Conf_Net")
    var_shrunk_net = ContinuousVariable("Shrunk_Net")
    var_pos_share = ContinuousVariable("Pos_Share")
    var_neu_share = ContinuousVariable("Neu_Share")
    var_neg_share = ContinuousVariable("Neg_Share")
    var_subj_rate = ContinuousVariable("Subjective_Rate")
    var_dispersion = ContinuousVariable("Dispersion")
    var_max = ContinuousVariable("Max_Polarity")
    var_median = ContinuousVariable("Median_Polarity")
    var_min = ContinuousVariable("Min_Polarity")
    var_ment_src = ContinuousVariable("Mentions_Source")
    var_ment_tgt = ContinuousVariable("Mentions_Target")
    var_avg_src = ContinuousVariable("Avg_Polarity_Source")
    var_avg_tgt = ContinuousVariable("Avg_Polarity_Target")

    ent_attrs = [
        var_entity, var_label, var_role,
        var_mentions, var_articles, var_avg, var_conf_net, var_shrunk_net,
        var_pos_share, var_neu_share, var_neg_share, var_subj_rate, var_dispersion,
        var_max, var_median, var_min,
        var_ment_src, var_ment_tgt, var_avg_src, var_avg_tgt
    ]

    has_any_types = any(bool(ent.get("type")) for ent in aggregated_entities)
    ent_metas = []
    if has_any_types:
        ent_metas.append(StringVariable("Type"))

    ent_domain = Domain(ent_attrs, metas=ent_metas)

    if not aggregated_entities:
        ent_table = Table.from_numpy(ent_domain, np.empty((0, len(ent_attrs))), metas=np.empty((0, len(ent_metas)), dtype=object))
    else:
        n_ents = len(aggregated_entities)
        x_data = np.zeros((n_ents, len(ent_attrs)), dtype=np.float64)
        metas = np.empty((n_ents, len(ent_metas)), dtype=object)

        ent_idx_map = {name: idx for idx, name in enumerate(unique_agg_ents)}
        pol_idx_map = {val: idx for idx, val in enumerate(POLARITY_VALUES)}
        role_idx_map = {val: idx for idx, val in enumerate(ROLE_VALUES)}

        for i, ent in enumerate(aggregated_entities):
            e_name = ent.get("entity", "")
            x_data[i, 0] = ent_idx_map.get(e_name, 0)
            x_data[i, 1] = pol_idx_map.get(ent.get("polarity_label", "neutral"), 1)
            x_data[i, 2] = role_idx_map.get(ent.get("primary_role", "MENTION"), 3)
            x_data[i, 3] = ent.get("mentions", 0)
            x_data[i, 4] = ent.get("articles", 0)
            x_data[i, 5] = ent.get("avg_polarity", 0.0)
            x_data[i, 6] = ent.get("conf_net", 0.0)
            x_data[i, 7] = ent.get("shrunk_net", 0.0)
            x_data[i, 8] = ent.get("pos_share", 0.0)
            x_data[i, 9] = ent.get("neu_share", 0.0)
            x_data[i, 10] = ent.get("neg_share", 0.0)
            x_data[i, 11] = ent.get("subjective_rate", 0.0)
            x_data[i, 12] = ent.get("dispersion", 0.0)
            x_data[i, 13] = ent.get("max_polarity", 0.0)
            x_data[i, 14] = ent.get("median_polarity", 0.0)
            x_data[i, 15] = ent.get("min_polarity", 0.0)
            x_data[i, 16] = ent.get("mentions_source", 0)
            x_data[i, 17] = ent.get("mentions_target", 0)
            x_data[i, 18] = ent.get("avg_polarity_source", np.nan)
            x_data[i, 19] = ent.get("avg_polarity_target", np.nan)

            if has_any_types:
                metas[i, 0] = ent.get("type", "")

        ent_table = Table.from_numpy(ent_domain, x_data, metas=metas)

    if mentions_format == "per_article":
        article_mentions = aggregate_mentions_per_article(mentions_records)
        unique_art_ents = sorted(list({r.get("entity", "") for r in article_mentions if r.get("entity")}))
        if not unique_art_ents:
            unique_art_ents = ["Unknown"]

        var_art_entity = DiscreteVariable("Entity", values=unique_art_ents)
        var_art_lbl = DiscreteVariable("Polarity_Label", values=POLARITY_VALUES)
        var_art_role = DiscreteVariable("Primary_Role", values=ROLE_VALUES)

        var_art_mentions = ContinuousVariable("Mentions")
        var_art_avg = ContinuousVariable("Avg_Polarity")
        var_art_max = ContinuousVariable("Max_Polarity")
        var_art_median = ContinuousVariable("Median_Polarity")
        var_art_min = ContinuousVariable("Min_Polarity")
        var_art_src = ContinuousVariable("Mentions_Source")
        var_art_tgt = ContinuousVariable("Mentions_Target")
        var_art_avg_src = ContinuousVariable("Avg_Polarity_Source")
        var_art_avg_tgt = ContinuousVariable("Avg_Polarity_Target")

        var_art_url = StringVariable("Article_URL")
        var_art_title = StringVariable("Article_Title")

        art_attrs = [
            var_art_entity, var_art_lbl, var_art_role,
            var_art_mentions, var_art_avg, var_art_max, var_art_median, var_art_min,
            var_art_src, var_art_tgt, var_art_avg_src, var_art_avg_tgt
        ]
        has_any_art_types = any(bool(r.get("type")) for r in article_mentions)
        art_metas = [var_art_url, var_art_title]
        if has_any_art_types:
            art_metas.append(StringVariable("Type"))

        ment_domain = Domain(art_attrs, metas=art_metas)

        if not article_mentions:
            ment_table = Table.from_numpy(ment_domain, np.empty((0, len(art_attrs))), metas=np.empty((0, len(art_metas)), dtype=object))
        else:
            n_rows = len(article_mentions)
            x_data = np.zeros((n_rows, len(art_attrs)), dtype=np.float64)
            metas = np.empty((n_rows, len(art_metas)), dtype=object)

            art_ent_idx_map = {name: idx for idx, name in enumerate(unique_art_ents)}
            pol_idx_map = {val: idx for idx, val in enumerate(POLARITY_VALUES)}
            role_idx_map = {val: idx for idx, val in enumerate(ROLE_VALUES)}

            for i, r in enumerate(article_mentions):
                e_name = r.get("entity", "")
                x_data[i, 0] = art_ent_idx_map.get(e_name, 0)
                x_data[i, 1] = pol_idx_map.get(r.get("polarity_label", "neutral"), 1)
                x_data[i, 2] = role_idx_map.get(r.get("primary_role", "BALANCED"), 2)
                x_data[i, 3] = r.get("mentions", 0)
                x_data[i, 4] = r.get("avg_polarity", 0.0)
                x_data[i, 5] = r.get("max_polarity", 0.0)
                x_data[i, 6] = r.get("median_polarity", 0.0)
                x_data[i, 7] = r.get("min_polarity", 0.0)
                x_data[i, 8] = r.get("mentions_source", 0)
                x_data[i, 9] = r.get("mentions_target", 0)
                x_data[i, 10] = r.get("avg_polarity_source", np.nan)
                x_data[i, 11] = r.get("avg_polarity_target", np.nan)

                metas[i, 0] = r.get("url", "")
                metas[i, 1] = r.get("title", "")
                if has_any_art_types:
                    metas[i, 2] = r.get("type", "")

            ment_table = Table.from_numpy(ment_domain, x_data, metas=metas)

    else:
        unique_ment_ents = sorted(list({m.get("entity", "") for m in mentions_records if m.get("entity")}))
        if not unique_ment_ents:
            unique_ment_ents = ["Unknown"]

        var_entity = DiscreteVariable("Entity", values=unique_ment_ents)
        var_role = DiscreteVariable("Entity_Role", values=["SOURCE", "TARGET", "MENTION"])
        var_lbl = DiscreteVariable("Polarity_Label", values=POLARITY_VALUES)
        var_mtype = DiscreteVariable("Mention_Type", values=MENTION_TYPE_VALUES)
        var_score = ContinuousVariable("Polarity_Score")
        var_p_pos = ContinuousVariable("P_positive")
        var_p_neu = ContinuousVariable("P_neutral")
        var_p_neg = ContinuousVariable("P_negative")
        var_lex_score = ContinuousVariable("Lex_Score")

        var_url = StringVariable("Article_URL")
        var_title = StringVariable("Article_Title")
        var_gov = StringVariable("Governing_Predicate")
        var_lex_lbl = StringVariable("Lex_Label")
        var_lex_ev = StringVariable("Lex_Evidence")
        var_disagree = StringVariable("Disagreement")
        var_clause = StringVariable("Context_Clause")
        var_sent = StringVariable("Sentence")

        ment_attrs = [
            var_entity, var_role, var_lbl, var_mtype,
            var_score, var_p_pos, var_p_neu, var_p_neg, var_lex_score
        ]
        ment_metas = [var_url, var_title, var_gov, var_lex_lbl, var_lex_ev, var_disagree, var_clause, var_sent]

        ment_domain = Domain(ment_attrs, metas=ment_metas)

        if not mentions_records:
            ment_table = Table.from_numpy(ment_domain, np.empty((0, len(ment_attrs))), metas=np.empty((0, len(ment_metas)), dtype=object))
        else:
            n_mentions = len(mentions_records)
            x_data = np.zeros((n_mentions, len(ment_attrs)), dtype=np.float64)
            metas = np.empty((n_mentions, len(ment_metas)), dtype=object)

            ment_ent_map = {name: idx for idx, name in enumerate(unique_ment_ents)}
            role_map = {"SOURCE": 0, "TARGET": 1, "MENTION": 2}
            pol_map = {val: idx for idx, val in enumerate(POLARITY_VALUES)}
            mtype_map = {val: idx for idx, val in enumerate(MENTION_TYPE_VALUES)}

            for i, m in enumerate(mentions_records):
                e_name = m.get("entity", "")
                r_val = m.get("role", "MENTION")
                p_val = m.get("polarity_label", "neutral")
                mt_val = m.get("mention_type", "NAME")

                x_data[i, 0] = ment_ent_map.get(e_name, 0)
                x_data[i, 1] = role_map.get(r_val, 2)
                x_data[i, 2] = pol_map.get(p_val, 1)
                x_data[i, 3] = mtype_map.get(mt_val, 0)
                x_data[i, 4] = m.get("polarity_score", 0.0)
                x_data[i, 5] = m.get("p_pos", 0.0)
                x_data[i, 6] = m.get("p_neu", 0.0)
                x_data[i, 7] = m.get("p_neg", 0.0)
                x_data[i, 8] = m.get("lex_score", 0.0)

                metas[i, 0] = m.get("url", "")
                metas[i, 1] = m.get("title", "")
                metas[i, 2] = m.get("gov_lemma", "")
                metas[i, 3] = m.get("lex_label", "")
                metas[i, 4] = m.get("lex_evidence", "")
                metas[i, 5] = "YES" if m.get("disagreement") else ""
                metas[i, 6] = m.get("clause", "")
                metas[i, 7] = m.get("sentence", "")

            ment_table = Table.from_numpy(ment_domain, x_data, metas=metas)

    enriched_corpus = None
    if corpus is not None and Corpus is not None:
        try:
            entity_sentiment_map = defaultdict(lambda: defaultdict(list))
            for m in mentions_records:
                did = m.get("doc_id", 0)
                ename = m.get("entity", "")
                entity_sentiment_map[did][ename].append(m)

            doc_sentiment_json = []
            for did in range(len(corpus)):
                doc_ents = entity_sentiment_map.get(did, {})
                doc_summary = {}
                for ename, mlist in doc_ents.items():
                    scores = [m["polarity_score"] for m in mlist]
                    source_scores = [m["polarity_score"] for m in mlist if m.get("role") == "SOURCE"]
                    target_scores = [m["polarity_score"] for m in mlist if m.get("role") == "TARGET"]

                    doc_summary[ename] = {
                        "avg": round(float(np.mean(scores)), 4),
                        "max": round(float(np.max(scores)), 4),
                        "median": round(float(np.median(scores)), 4),
                        "min": round(float(np.min(scores)), 4),
                        "count": len(scores),
                        "source_count": len(source_scores),
                        "target_count": len(target_scores),
                        "source_avg": round(float(np.mean(source_scores)), 4) if source_scores else None,
                        "target_avg": round(float(np.mean(target_scores)), 4) if target_scores else None
                    }
                doc_sentiment_json.append(doc_summary)

            curr_metas = list(corpus.domain.metas)
            cd_var = find_corpus_variable(curr_metas, [CONFIGDATA_META])
            if cd_var is not None:
                j_idx = curr_metas.index(cd_var)
                new_metas = np.array(corpus.metas, copy=True)
                for did in range(len(corpus)):
                    new_metas[did, j_idx] = merge_configdata(corpus.metas[did, j_idx], step="entity_sentiment", entity_sentiment=doc_sentiment_json[did])
                enriched_corpus = Corpus.from_numpy(corpus.domain, corpus.X, corpus.Y, new_metas, text_features=corpus.text_features)
            else:
                var_cd = StringVariable(CONFIGDATA_META)
                new_domain = Domain(corpus.domain.attributes, corpus.domain.class_vars, metas=curr_metas + [var_cd])
                new_metas = np.empty((len(corpus), len(curr_metas) + 1), dtype=object)
                for did in range(len(corpus)):
                    for mid in range(len(curr_metas)):
                        new_metas[did, mid] = corpus.metas[did, mid]
                    new_metas[did, len(curr_metas)] = merge_configdata(None, step="entity_sentiment", entity_sentiment=doc_sentiment_json[did])
                enriched_corpus = Corpus.from_numpy(new_domain, corpus.X, corpus.Y, new_metas, text_features=corpus.text_features)
        except Exception as exc:
            print(f"[EntitySentiment] Failed to pack configdata: {exc}")
            enriched_corpus = corpus

    return ent_table, ment_table, enriched_corpus
