import json
import numpy as np
from Orange.data import StringVariable, Domain, Table

from Addons.Czech_journals.utils.corpus import (
    CONFIGDATA_META,
    find_corpus_variable,
    merge_configdata,
)

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None


def build_ner_output_corpus(corpus, cached_results, results_map, enabled_cats, in_row_target_config):
    total = len(corpus)
    var_person = StringVariable("NER_PER")
    var_org = StringVariable("NER_ORG")
    var_loc = StringVariable("NER_LOC")
    var_misc = StringVariable("NER_MISC")
    existing_cd_var = find_corpus_variable(list(corpus.domain.metas), [CONFIGDATA_META])
    var_configdata = existing_cd_var if existing_cd_var is not None else StringVariable(CONFIGDATA_META)

    existing_metas = list(corpus.domain.metas)
    existing_metas = [
        m for m in existing_metas
        if m.name not in (
            "entities_person", "entities_org", "entities_loc", "entities_misc",
            "entities_json", "ner_per", "ner_org", "ner_loc", "ner_misc",
            "ner_config", "ner_json", "NER_JSON", "NER_CONFIG",
        )
    ]

    for v in [var_person, var_org, var_loc, var_misc, var_configdata]:
        if v not in existing_metas:
            existing_metas.append(v)

    new_domain = Domain(
        corpus.domain.attributes,
        corpus.domain.class_vars,
        tuple(existing_metas)
    )

    new_metas = np.zeros((total, len(new_domain.metas)), dtype=object)
    for old_idx, meta in enumerate(corpus.domain.metas):
        if meta in new_domain.metas:
            target_idx = new_domain.metas.index(meta)
            new_metas[:, target_idx] = corpus.metas[:, old_idx]

    idx_person = new_domain.metas.index(var_person)
    idx_org = new_domain.metas.index(var_org)
    idx_loc = new_domain.metas.index(var_loc)
    idx_misc = new_domain.metas.index(var_misc)
    idx_configdata = new_domain.metas.index(var_configdata)

    for i in range(total):
        if i in cached_results:
            res = cached_results[i]
        else:
            res = results_map.get(i, {})

        p_list = [x.strip() for x in res.get("NER_PER", "").split(",") if x.strip()] if "PERSON" in enabled_cats else []
        o_list = [x.strip() for x in res.get("NER_ORG", "").split(",") if x.strip()] if "ORGANIZATION" in enabled_cats else []
        l_list = [x.strip() for x in res.get("NER_LOC", "").split(",") if x.strip()] if "LOCATION" in enabled_cats else []
        m_list = [x.strip() for x in res.get("NER_MISC", "").split(",") if x.strip()] if "MISC" in enabled_cats else []

        ner_dict = {
            "PERSON": p_list,
            "ORGANIZATION": o_list,
            "LOCATION": l_list,
            "MISC": m_list
        }

        new_metas[i, idx_person] = ", ".join(p_list)
        new_metas[i, idx_org] = ", ".join(o_list)
        new_metas[i, idx_loc] = ", ".join(l_list)
        new_metas[i, idx_misc] = ", ".join(m_list)
        old_cd = corpus.metas[i, corpus.domain.metas.index(existing_cd_var)] if existing_cd_var is not None else None
        new_metas[i, idx_configdata] = merge_configdata(
            old_cd,
            step="ner",
            ner=ner_dict,
            ner_config=in_row_target_config,
        )

    new_corpus = Table.from_numpy(
        new_domain,
        corpus.X,
        corpus.Y,
        new_metas,
        corpus.W
    )

    if Corpus:
        try:
            new_corpus = Corpus.from_table(new_domain, new_corpus)
            if hasattr(corpus, 'tokens'):
                new_corpus.tokens = corpus.tokens
        except Exception:
            pass

    return new_corpus
