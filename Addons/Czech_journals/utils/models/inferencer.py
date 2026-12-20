import numpy as np

def _rank_similarities(sims, threshold):
    finite_idx = [int(i) for i in range(len(sims)) if np.isfinite(sims[i])]
    if not finite_idx:
        return []
    finite_idx.sort(key=lambda i: (-float(sims[i]), i))
    best_sim = float(sims[finite_idx[0]])
    if best_sim <= 0.0:
        return []
    candidates = [finite_idx[0]]
    for idx in finite_idx[1:5]:
        if (best_sim - float(sims[idx])) <= 0.04:
            candidates.append(idx)
        else:
            break
    top_indices = np.array(candidates, dtype=int)
    top_sims = np.array([float(sims[i]) for i in top_indices], dtype=float)
    scaled = (top_sims - best_sim) / 0.015
    probs = np.exp(scaled)
    probs /= np.sum(probs)
    valid = []
    for tid, p in zip(top_indices, probs):
        p_val = float(p)
        if p_val >= threshold or tid == top_indices[0]:
            valid.append((int(tid), round(p_val, 4)))
    return valid


def infer_topic_distributions(model_info, data_items, threshold=0.001, level="sub", num_threads=4):
    mtype = model_info.get("type")

    if mtype == "bert":
        centroids = model_info["centroids"]
        max_len = model_info.get("max_len", 128)
        tokenizer = model_info["tokenizer"]
        backend = model_info.get("backend", "pytorch")

        centroids_norm = np.linalg.norm(centroids, axis=1, keepdims=True)
        centroids_norm[centroids_norm == 0] = 1e-10
        normed_centroids = centroids / centroids_norm

        texts_to_encode = []
        valid_indices = []
        for idx, item in enumerate(data_items):
            raw_text = item.get("text", "")
            if not raw_text and item.get("tokens"):
                raw_text = " ".join(item["tokens"])
            if raw_text and raw_text.strip():
                short_text = " ".join(raw_text.split()[:max_len])
                texts_to_encode.append(short_text)
                valid_indices.append(idx)

        results = [{"id": item["id"], "topics": []} for item in data_items]
        if not texts_to_encode:
            return results

        batch_size = 64
        embeddings_list = []

        if backend == "onnx" and "session" in model_info:
            session = model_info["session"]
            for b_i in range(0, len(texts_to_encode), batch_size):
                b_texts = texts_to_encode[b_i:b_i + batch_size]
                encoded = tokenizer(
                    b_texts,
                    padding=True,
                    truncation=True,
                    max_length=max_len,
                    return_tensors="np"
                )
                feed = {
                    "input_ids": encoded["input_ids"].astype(np.int64),
                    "attention_mask": encoded["attention_mask"].astype(np.int64)
                }
                outputs = session.run(None, feed)
                token_embeddings = outputs[0]
                attention_mask = encoded["attention_mask"]
                mask_expanded = np.expand_dims(attention_mask, -1).astype(np.float32)
                sum_embeddings = np.sum(token_embeddings * mask_expanded, axis=1)
                sum_mask = np.clip(np.sum(mask_expanded, axis=1), 1e-9, None)
                mean_pooled = sum_embeddings / sum_mask
                norms = np.linalg.norm(mean_pooled, axis=1, keepdims=True)
                norms[norms == 0] = 1e-10
                mean_pooled = mean_pooled / norms
                embeddings_list.append(mean_pooled)
        else:
            import torch
            if num_threads:
                torch.set_num_threads(max(1, num_threads))
            model = model_info["model"]
            device = next(model.parameters()).device
            with torch.no_grad():
                for b_i in range(0, len(texts_to_encode), batch_size):
                    b_texts = texts_to_encode[b_i:b_i + batch_size]
                    encoded = tokenizer(
                        b_texts,
                        padding=True,
                        truncation=True,
                        max_length=max_len,
                        return_tensors="pt"
                    )
                    input_ids = encoded["input_ids"].to(device)
                    attention_mask = encoded["attention_mask"].to(device)
                    outputs = model(input_ids=input_ids, attention_mask=attention_mask)
                    token_embeddings = outputs[0]
                    input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
                    sum_embeddings = torch.sum(token_embeddings * input_mask_expanded, 1)
                    sum_mask = torch.clamp(input_mask_expanded.sum(1), min=1e-9)
                    mean_pooled = sum_embeddings / sum_mask
                    mean_pooled = torch.nn.functional.normalize(mean_pooled, p=2, dim=1)
                    embeddings_list.append(mean_pooled.cpu().numpy())

        doc_embeddings = np.vstack(embeddings_list)
        all_sims = np.dot(doc_embeddings, normed_centroids.T)

        for enc_idx, item_idx in enumerate(valid_indices):
            results[item_idx]["topics"] = _rank_similarities(all_sims[enc_idx], threshold)

        return results

    if mtype == "vector":
        from collections import Counter
        import math

        kv = model_info["model"]
        centroids = model_info["centroids"]
        centroids_norm = np.linalg.norm(centroids, axis=1, keepdims=True)
        centroids_norm[centroids_norm == 0] = 1e-10
        normed_centroids = centroids / centroids_norm
        results = [{"id": item["id"], "topics": []} for item in data_items]

        n_docs = len(data_items)
        idf = {}
        if n_docs >= 2:
            df = Counter()
            for item in data_items:
                toks = item.get("tokens", [])
                if toks:
                    df.update(set(w for w in toks if w in kv))
            for w, cnt in df.items():
                idf[w] = math.log((n_docs + 1.0) / (cnt + 1.0)) + 1.0

        valid_indices = []
        doc_vectors = []
        mean_vec = model_info.get("mean_vec")
        for idx, item in enumerate(data_items):
            tokens = item.get("tokens", [])
            if not tokens:
                continue
            in_kv = [w for w in tokens if w in kv]
            if not in_kv:
                continue
            min_needed = min(3, max(1, len(tokens)))
            if len(in_kv) < min_needed and (len(in_kv) / len(tokens)) < 0.2:
                continue
            vecs = np.array([kv[w] for w in in_kv], dtype=np.float32)
            if idf:
                weights = np.array([idf.get(w, 1.0) for w in in_kv], dtype=np.float32)
                doc_vec = np.average(vecs, axis=0, weights=weights)
            else:
                doc_vec = np.mean(vecs, axis=0, dtype=np.float32)
            if mean_vec is not None:
                doc_vec = doc_vec - mean_vec
            doc_norm = np.linalg.norm(doc_vec)
            if doc_norm == 0:
                continue
            doc_vectors.append(doc_vec / doc_norm)
            valid_indices.append(idx)

        if not valid_indices:
            return results

        doc_matrix = np.vstack(doc_vectors)
        all_sims = np.dot(doc_matrix, normed_centroids.T)

        for enc_idx, item_idx in enumerate(valid_indices):
            results[item_idx]["topics"] = _rank_similarities(all_sims[enc_idx], threshold)

        return results

    if mtype == "tomotopy":
        model = model_info["model"]
        is_pam = model_info.get("is_pam", False)
        docs = [model.make_doc(item["tokens"]) if item.get("tokens") else model.make_doc([""]) for item in data_items]
        workers_count = max(1, num_threads) if num_threads else 0
        model.infer(docs, workers=workers_count)
        results = []
        for i, doc in enumerate(docs):
            toks = data_items[i].get("tokens", [])
            in_vocab = sum(1 for t in toks if t in model.vocabs) if toks else 0
            if not toks or in_vocab < min(2, len(toks)):
                results.append({"id": data_items[i]["id"], "topics": []})
            else:
                if is_pam:
                    raw_dist = doc.get_topic_dist() if level == "super" else doc.get_sub_topic_dist()
                else:
                    raw_dist = doc.get_topic_dist()
                dist = [(tid, float(prob)) for tid, prob in enumerate(raw_dist)]
                valid = [(t, p) for t, p in dist if p >= threshold]
                valid.sort(key=lambda x: x[1], reverse=True)
                results.append({"id": data_items[i]["id"], "topics": valid})
        return results

    if mtype == "gensim":
        model = model_info["model"]
        results = []
        for item in data_items:
            tokens = item.get("tokens", [])
            if not tokens:
                results.append({"id": item["id"], "topics": []})
            else:
                bow = model.id2word.doc2bow(tokens)
                in_vocab = sum(cnt for _, cnt in bow)
                if not bow or in_vocab < min(2, len(tokens)):
                    results.append({"id": item["id"], "topics": []})
                    continue
                dist = model[bow]
                if isinstance(dist, tuple) and len(dist) == 3:
                    dist = dist[0]
                valid = [(t, float(p)) for t, p in dist if p >= threshold]
                valid.sort(key=lambda x: x[1], reverse=True)
                results.append({"id": item["id"], "topics": valid})
        return results

    raise ValueError(f"Unknown model info type: {mtype}")
