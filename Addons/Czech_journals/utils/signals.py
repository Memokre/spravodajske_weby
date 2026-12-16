from Orange.data import Table

try:
    from orangecontrib.text.corpus import Corpus
    HAS_CORPUS = True
except ImportError:
    Corpus = Table
    HAS_CORPUS = False


def to_corpus_and_table(source_data, indices=None, empty_as_table=False):
    if source_data is None:
        return None, None
    if indices is not None:
        if len(indices) == 0:
            if not empty_as_table:
                return None, None
            sub = source_data[[]]
        else:
            sub = source_data[indices]
    else:
        sub = source_data
    out_corpus = sub if isinstance(sub, Corpus) else Corpus.from_table(sub.domain, sub)
    out_table = sub if type(sub) is Table else Table.from_table(sub.domain, sub)
    return out_corpus, out_table


def table_to_corpus(data, indices=None, empty_as_table=False):
    out_corpus, _ = to_corpus_and_table(data, indices=indices, empty_as_table=empty_as_table)
    return out_corpus


def corpus_to_table(data, indices=None, empty_as_table=False):
    _, out_table = to_corpus_and_table(data, indices=indices, empty_as_table=empty_as_table)
    return out_table


class TopicModelConfig(dict):
    pass


class RelationshipTable(Table):
    pass


def to_relationship_table(data):
    if data is None:
        return None
    if isinstance(data, RelationshipTable):
        return data
    return RelationshipTable.from_table(data.domain, data)
