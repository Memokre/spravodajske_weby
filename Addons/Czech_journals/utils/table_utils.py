import numpy as np
from Orange.data import Domain, Table, ContinuousVariable, DiscreteVariable, StringVariable


def prune_empty_table_columns(table, keep_metas=("url", "title")):
    if table is None or len(table) == 0:
        return table

    n_rows = len(table)
    keep_attrs = []
    keep_attr_indices = []

    if table.X is not None and table.X.shape[1] > 0:
        for idx, attr in enumerate(table.domain.attributes):
            col = table.X[:, idx]
            is_zero_or_nan = np.all(np.isnan(col) | (col == 0))
            if not is_zero_or_nan:
                keep_attrs.append(attr)
                keep_attr_indices.append(idx)

    keep_metas_list = []
    keep_meta_indices = []

    if table.metas is not None and table.metas.shape[1] > 0:
        for idx, meta in enumerate(table.domain.metas):
            if meta.name in keep_metas:
                keep_metas_list.append(meta)
                keep_meta_indices.append(idx)
                continue

            col = table.metas[:, idx]
            is_empty = True
            for val in col:
                if val is not None and str(val).strip() not in ("", "nan", "None", "?"):
                    is_empty = False
                    break

            if not is_empty:
                keep_metas_list.append(meta)
                keep_meta_indices.append(idx)

    new_domain = Domain(keep_attrs, class_vars=table.domain.class_vars, metas=keep_metas_list)

    if keep_attr_indices:
        new_X = table.X[:, keep_attr_indices]
    else:
        new_X = np.empty((n_rows, 0), dtype=float)

    new_Y = table.Y

    if keep_meta_indices:
        new_metas = table.metas[:, keep_meta_indices]
    else:
        new_metas = np.empty((n_rows, 0), dtype=object)

    return Table.from_numpy(new_domain, X=new_X, Y=new_Y, metas=new_metas, W=table.W)
