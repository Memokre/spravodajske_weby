import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, StringVariable, TimeVariable
from Addons.Czech_journals.utils.funcs import to_unix_timestamp


def build_deduplicated_corpus(corpus, canonical_indices, cluster_meta_by_row):
    if corpus is None or not canonical_indices:
        return None

    sub = corpus[canonical_indices]
    existing_names = {v.name for v in (sub.domain.variables + sub.domain.metas)}

    extra_attrs = []
    if "Duplicate_Count" not in existing_names:
        extra_attrs.append(ContinuousVariable("Duplicate_Count"))
    extra_metas = []
    if "Cluster_ID" not in existing_names:
        extra_metas.append(StringVariable("Cluster_ID"))

    if not extra_attrs and not extra_metas:
        return sub

    new_domain = Domain(
        list(sub.domain.attributes) + extra_attrs,
        sub.domain.class_vars,
        list(sub.domain.metas) + extra_metas,
    )
    out = sub.transform(new_domain)

    n = len(canonical_indices)
    if extra_attrs:
        counts = np.array(
            [float(cluster_meta_by_row.get(r_idx, ("UNIQUE", 1))[1]) for r_idx in canonical_indices],
            dtype=float,
        ).reshape(-1, 1)
        with out.unlocked(out.X):
            out.X[:, -1:] = counts

    if extra_metas:
        cids = np.array(
            [str(cluster_meta_by_row.get(r_idx, ("UNIQUE", 1))[0]) for r_idx in canonical_indices],
            dtype=object,
        ).reshape(-1, 1)
        with out.unlocked(out.metas):
            out.metas[:, -1:] = cids

    return out


def build_clusters_table(clusters):
    if not clusters:
        return None

    domain = Domain(
        [
            ContinuousVariable("Articles_Count"),
            ContinuousVariable("Max_Bit_Distance"),
        ],
        metas=[
            StringVariable("Cluster_ID"),
            TimeVariable("Oldest_Date", have_date=1, have_time=1),
            StringVariable("Canonical_Source"),
            StringVariable("Canonical_Title"),
            StringVariable("Sources"),
        ],
    )

    x_rows = []
    m_rows = []
    for cl in clusters:
        can = cl["canonical"]
        sources = sorted({m["source"] for m in cl["members"] if m.get("source")})
        x_rows.append([
            float(cl["count"]),
            float(cl["max_dist"]),
        ])
        m_rows.append([
            str(cl["cluster_id"]),
            to_unix_timestamp(can.get("date_str")),
            str(can.get("source", "")),
            str(can.get("title", "")),
            ", ".join(sources),
        ])

    return Table.from_numpy(
        domain,
        np.array(x_rows, dtype=float),
        metas=np.array(m_rows, dtype=object),
    )
