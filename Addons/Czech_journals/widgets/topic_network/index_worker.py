import json
from collections import defaultdict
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
            import networkx as nx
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

                src_node_id = None
                if source_name:
                    src_node_id = f"Source::{source_name}"
                    node_mentions[src_node_id] += 1
                    if src_node_id not in node_catalog:
                        node_catalog[src_node_id] = {
                            "id": src_node_id,
                            "name": source_name,
                            "type": "Source",
                            "mentions": 0,
                            "degree": 0
                        }
                    node_catalog[src_node_id]["mentions"] = node_mentions[src_node_id]
                    if not graph.has_node(src_node_id):
                        graph.add_node(src_node_id, name=source_name, type="Source")

                    graph.add_edge(
                        src_node_id,
                        article_node_id,
                        weight=1,
                        relation_type="Source-Article",
                        article_indices=[idx],
                        sample_title=article_title,
                        sample_url=article_url
                    )

                current_items = []
                seen_pairs = set()

                def _add_item(item_name, item_type):
                    pair = (item_name, item_type)
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        current_items.append(pair)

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
                                            _add_item(t_name, "Topic")
                            elif isinstance(parsed, dict):
                                for t_name, t_prob in parsed.items():
                                    if float(t_prob) >= self.topic_prob_threshold:
                                        _add_item(str(t_name).strip(), "Topic")
                        except Exception:
                            pass

                if v_info.get("author"):
                    raw_auth = get_instance_value(item, v_info["author"])
                    if raw_auth is not None:
                        auth_str = str(raw_auth).strip()
                        if auth_str and auth_str.lower() not in ("?", "nan", "none", "null", "unknown", "-"):
                            for part in auth_str.replace(";", ",").split(","):
                                a_name = part.strip()
                                if a_name and a_name.lower() not in ("?", "nan", "none", "null", "unknown", "-"):
                                    _add_item(a_name, "Author")

                if v_info.get("theme_label"):
                    raw_theme = get_instance_value(item, v_info["theme_label"])
                    if raw_theme is not None:
                        th_str = str(raw_theme).strip()
                        if th_str and th_str.lower() not in ("?", "nan", "none", "null", "unknown"):
                            _add_item(th_str, "Theme")

                if v_info.get("pol_var"):
                    raw_pol = get_instance_value(item, v_info["pol_var"])
                    if raw_pol is not None:
                        pol_str = str(raw_pol).strip()
                        if pol_str and pol_str.lower() not in ("?", "nan", "none", "null", "unknown"):
                            _add_item(pol_str.capitalize(), "Polarity")

                if v_info.get("emo_var"):
                    raw_emo = get_instance_value(item, v_info["emo_var"])
                    if raw_emo is not None:
                        emo_str = str(raw_emo).strip()
                        if emo_str and emo_str.lower() not in ("?", "nan", "none", "null", "unknown"):
                            _add_item(emo_str.capitalize(), "Emotion")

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
                                if tok:
                                    _add_item(tok, n_type)

                ner_parsed = None
                if v_info.get("configdata"):
                    from Addons.Czech_journals.utils.corpus import read_configdata_section
                    cd_ner = read_configdata_section(item, "ner", var=v_info["configdata"])
                    if isinstance(cd_ner, (dict, list)):
                        ner_parsed = cd_ner
                if ner_parsed is None and v_info.get("ner_json"):
                    val = get_instance_value(item, v_info["ner_json"])
                    if val and str(val) not in ("[]", "{}", "nan", ""):
                        try:
                            ner_parsed = json.loads(str(val))
                        except Exception:
                            ner_parsed = None
                if ner_parsed is not None:
                    parsed = ner_parsed
                    if isinstance(parsed, list):
                        for ent in parsed:
                            if isinstance(ent, dict):
                                e_name = str(ent.get("name", "")).strip()
                                e_type = str(ent.get("type", "Entity")).strip().capitalize()
                                if e_name:
                                    _add_item(e_name, e_type)
                    elif isinstance(parsed, dict):
                        cat_map = {
                            "PERSON": "Person",
                            "PER": "Person",
                            "ORGANIZATION": "Organization",
                            "ORG": "Organization",
                            "LOCATION": "Location",
                            "LOC": "Location",
                            "MISC": "Misc",
                        }
                        for raw_cat, ent_list in parsed.items():
                            if not isinstance(ent_list, list):
                                continue
                            e_type = cat_map.get(str(raw_cat).strip().upper(), "Misc")
                            for ent_name in ent_list:
                                e_name = str(ent_name).strip()
                                if e_name:
                                    _add_item(e_name, e_type)

                unique_items = current_items
                if len(unique_items) > self.max_items_per_article:
                    by_cat = {}
                    for nm, tp in unique_items:
                        by_cat.setdefault(tp, []).append((nm, tp))
                    balanced = []
                    idx_round = 0
                    while len(balanced) < self.max_items_per_article:
                        added = False
                        for tp in list(by_cat.keys()):
                            lst = by_cat[tp]
                            if idx_round < len(lst):
                                balanced.append(lst[idx_round])
                                added = True
                                if len(balanced) >= self.max_items_per_article:
                                    break
                        if not added:
                            break
                        idx_round += 1
                    unique_items = balanced

                for name, n_type in unique_items:
                    node_id = f"{n_type}::{name}"
                    node_mentions[node_id] += 1
                    if node_id not in node_catalog:
                        node_catalog[node_id] = {
                            "id": node_id,
                            "name": name,
                            "type": n_type,
                            "mentions": 0,
                            "degree": 0
                        }
                    node_catalog[node_id]["mentions"] = node_mentions[node_id]
                    if not graph.has_node(node_id):
                        graph.add_node(node_id, name=name, type=n_type)

                    graph.add_edge(
                        article_node_id,
                        node_id,
                        weight=1,
                        relation_type=f"Article-{n_type}",
                        article_indices=[idx],
                        sample_title=article_title,
                        sample_url=article_url
                    )

                    if src_node_id:
                        if graph.has_edge(src_node_id, node_id):
                            s_data = graph[src_node_id][node_id]
                            s_data["weight"] += 1
                            s_data["article_indices"].append(idx)
                        else:
                            graph.add_edge(
                                src_node_id,
                                node_id,
                                weight=1,
                                relation_type=f"Source-{n_type}",
                                article_indices=[idx],
                                sample_title=article_title,
                                sample_url=article_url
                            )

                num_items = len(unique_items)
                for i in range(num_items):
                    name_a, type_a = unique_items[i]
                    node_a = f"{type_a}::{name_a}"
                    for j in range(i + 1, num_items):
                        name_b, type_b = unique_items[j]
                        node_b = f"{type_b}::{name_b}"
                        if graph.has_edge(node_a, node_b):
                            edge_data = graph[node_a][node_b]
                            edge_data["weight"] += 1
                            edge_data["article_indices"].append(idx)
                            if not edge_data.get("sample_title") and article_title:
                                edge_data["sample_title"] = article_title
                            if not edge_data.get("sample_url") and article_url:
                                edge_data["sample_url"] = article_url
                        else:
                            graph.add_edge(
                                node_a,
                                node_b,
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
