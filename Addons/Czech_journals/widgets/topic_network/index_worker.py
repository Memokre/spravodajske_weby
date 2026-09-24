import json
from collections import defaultdict
import networkx as nx
from AnyQt.QtCore import QThread, pyqtSignal

from Addons.Czech_journals.utils.corpus import (
    detect_corpus_attributes,
    split_ner_tokens,
    find_corpus_variable,
    get_instance_value
)

class RelationshipIndexWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(object, object, object)
    error = pyqtSignal(str)

    def __init__(self, corpus, topic_prob_threshold=0.1, max_items_per_article=35):
        super().__init__()
        self.corpus = corpus
        self.topic_prob_threshold = topic_prob_threshold
        self.max_items_per_article = max_items_per_article
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            if self.corpus is None or len(self.corpus) == 0:
                self.finished.emit(nx.Graph(), {}, self.corpus)
                return

            v_info = detect_corpus_attributes(self.corpus)
            all_vars = self.corpus.domain.variables + self.corpus.domain.metas
            url_var = find_corpus_variable(all_vars, ['url', 'link', 'article_url', 'href'])
            title_var = v_info.get("title")
            source_var = v_info.get("source")

            graph = nx.Graph()
            node_catalog = {}
            node_mentions = defaultdict(int)
            article_info = {}

            total_rows = len(self.corpus)
            report_interval = max(1, total_rows // 20)

            for idx, item in enumerate(self.corpus):
                if self._is_cancelled:
                    return

                if idx % report_interval == 0:
                    self.progress.emit(int((idx / total_rows) * 100))

                article_title = ""
                if title_var:
                    t_val = get_instance_value(item, title_var)
                    if t_val is not None:
                        article_title = str(t_val).strip()
                if not article_title:
                    article_title = f"Article #{idx + 1}"

                article_url = ""
                if url_var:
                    u_val = get_instance_value(item, url_var)
                    if u_val is not None:
                        article_url = str(u_val).strip()

                source_name = ""
                if source_var:
                    s_val = get_instance_value(item, source_var)
                    if s_val is not None:
                        source_name = str(s_val).strip()

                article_info[idx] = {
                    "title": article_title,
                    "url": article_url,
                    "source": source_name
                }

                article_node_id = f"{article_title} [#{idx + 1}]"
                node_mentions[article_node_id] += 1
                node_catalog[article_node_id] = {
                    "id": article_node_id,
                    "name": article_title,
                    "type": "Article",
                    "mentions": 1,
                    "degree": 0,
                    "url": article_url
                }
                graph.add_node(article_node_id, name=article_title, type="Article", url=article_url)

                if source_name:
                    node_mentions[source_name] += 1
                    if source_name not in node_catalog:
                        node_catalog[source_name] = {
                            "id": source_name,
                            "name": source_name,
                            "type": "Source",
                            "mentions": 0,
                            "degree": 0
                        }
                    node_catalog[source_name]["mentions"] = node_mentions[source_name]
                    if not graph.has_node(source_name):
                        graph.add_node(source_name, name=source_name, type="Source")

                    graph.add_edge(
                        source_name,
                        article_node_id,
                        weight=1,
                        relation_type="Source-Article",
                        article_indices=[idx],
                        sample_title=article_title,
                        sample_url=article_url
                    )

                current_items = {}

                if v_info.get("topics"):
                    raw_top = get_instance_value(item, v_info["topics"])
                    if raw_top and str(raw_top) not in ("[]", "nan", ""):
                        try:
                            parsed = json.loads(str(raw_top))
                            if isinstance(parsed, list):
                                for t in parsed:
                                    if isinstance(t, dict):
                                        t_name = str(t.get("name", "")).strip()
                                        t_prob = float(t.get("value", 0.0))
                                        if t_name and t_prob >= self.topic_prob_threshold:
                                            current_items[t_name] = "Topic"
                            elif isinstance(parsed, dict):
                                for t_name, t_prob in parsed.items():
                                    if float(t_prob) >= self.topic_prob_threshold:
                                        current_items[str(t_name).strip()] = "Topic"
                        except Exception:
                            pass

                ner_specs = [
                    (v_info.get("ner_per"), "Person"),
                    (v_info.get("ner_org"), "Organization"),
                    (v_info.get("ner_loc"), "Location"),
                    (v_info.get("ner_misc"), "Misc")
                ]

                for var_ref, n_type in ner_specs:
                    if var_ref:
                        val = get_instance_value(item, var_ref)
                        if val:
                            tokens = split_ner_tokens(val)
                            for tok in tokens:
                                if tok and tok not in current_items:
                                    current_items[tok] = n_type

                if v_info.get("ner_json"):
                    val = get_instance_value(item, v_info["ner_json"])
                    if val and str(val) not in ("[]", "nan", ""):
                        try:
                            parsed = json.loads(str(val))
                            if isinstance(parsed, list):
                                for ent in parsed:
                                    if isinstance(ent, dict):
                                        e_name = str(ent.get("name", "")).strip()
                                        e_type = str(ent.get("type", "Entity")).strip().capitalize()
                                        if e_name and e_name not in current_items:
                                            current_items[e_name] = e_type
                        except Exception:
                            pass

                unique_items = list(current_items.items())
                if len(unique_items) > self.max_items_per_article:
                    unique_items = unique_items[:self.max_items_per_article]

                for name, n_type in unique_items:
                    node_mentions[name] += 1
                    if name not in node_catalog:
                        node_catalog[name] = {
                            "id": name,
                            "name": name,
                            "type": n_type,
                            "mentions": 0,
                            "degree": 0
                        }
                    node_catalog[name]["mentions"] = node_mentions[name]
                    if not graph.has_node(name):
                        graph.add_node(name, name=name, type=n_type)

                    graph.add_edge(
                        article_node_id,
                        name,
                        weight=1,
                        relation_type=f"Article-{n_type}",
                        article_indices=[idx],
                        sample_title=article_title,
                        sample_url=article_url
                    )

                    if source_name:
                        if graph.has_edge(source_name, name):
                            s_data = graph[source_name][name]
                            s_data["weight"] += 1
                            s_data["article_indices"].append(idx)
                        else:
                            graph.add_edge(
                                source_name,
                                name,
                                weight=1,
                                relation_type=f"Source-{n_type}",
                                article_indices=[idx],
                                sample_title=article_title,
                                sample_url=article_url
                            )

                num_items = len(unique_items)
                for i in range(num_items):
                    name_a, type_a = unique_items[i]
                    for j in range(i + 1, num_items):
                        name_b, type_b = unique_items[j]
                        if graph.has_edge(name_a, name_b):
                            edge_data = graph[name_a][name_b]
                            edge_data["weight"] += 1
                            edge_data["article_indices"].append(idx)
                            if not edge_data.get("sample_title") and article_title:
                                edge_data["sample_title"] = article_title
                            if not edge_data.get("sample_url") and article_url:
                                edge_data["sample_url"] = article_url
                        else:
                            graph.add_edge(
                                name_a,
                                name_b,
                                weight=1,
                                relation_type=f"{type_a}-{type_b}",
                                article_indices=[idx],
                                sample_title=article_title,
                                sample_url=article_url
                            )

            for name in graph.nodes():
                if name in node_catalog:
                    node_catalog[name]["degree"] = graph.degree(name)

            graph.graph["article_info"] = article_info

            self.progress.emit(100)
            self.finished.emit(graph, node_catalog, self.corpus)

        except Exception as e:
            self.error.emit(str(e))
