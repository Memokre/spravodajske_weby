import math
import re
import numpy as np


POS_WORDS = {
    "úspěch", "úspěšný", "úspěšně", "výhra", "vítězství", "zlepšení", "zlepšit",
    "růst", "rostoucí", "podpora", "podpořit", "pomoc", "pomoci", "dohoda",
    "stabilní", "stabilita", "bezpečný", "bezpečí", "rekordní", "kvalitní",
    "pozitivní", "výhoda", "zisk", "ocenění", "radost", "spokojený", "výborný",
    "skvělý", "dobrý", "dobře", "lepší", "nejlepší", "pokrok", "naděje",
    "prosperita", "odměna", "přínos", "efektivní", "spravedlivý", "svoboda",
}

NEG_WORDS = {
    "problém", "krize", "pokles", "ztráta", "hrozba", "útok", "havárie", "smrt",
    "zemřel", "oběť", "podvod", "krádež", "škoda", "chyba", "selhání", "spor",
    "konflikt", "válka", "nebezpečí", "nebezpečný", "kritika", "pokuta", "trest",
    "obvinění", "špatný", "špatně", "horší", "nejhorší", "negativní", "zdražení",
    "inflace", "požár", "korupce", "skandál", "protest", "stávka", "bankrot",
    "násilí", "zranění", "nehoda", "katastrofa", "omyl", "dluh", "rozpad",
}

INTENSIFIERS = {"velmi", "extrémně", "zásadně", "výrazně", "naprosto", "silně", "prudce", "hluboce"}
NEGATIONS = {"ne", "není", "nejsou", "nebyl", "nebyla", "nebylo", "nemá", "bez", "nikdy", "ani"}
QUOTE_VERBS = {"řekl", "řekla", "uvedl", "uvedla", "prohlásil", "prohlásila", "tvrdí", "dodal", "dodala", "sdělil", "sdělila", "poznamenal", "poznamenala"}


def score_lexicon_text(text):
    tokens = re.findall(r"[a-záčďéěíňóřšťúůýž]+", (text or "").lower())
    if not tokens:
        return 0.0, 0.0, 0
    score = 0.0
    hits = 0
    for i, tok in enumerate(tokens):
        base = 0.0
        if tok in POS_WORDS:
            base = 1.0
        elif tok in NEG_WORDS:
            base = -1.0
        elif tok.startswith("ne") and len(tok) > 4:
            stem = tok[2:]
            if stem in POS_WORDS:
                base = -0.8
            elif stem in NEG_WORDS:
                base = 0.6
        if base != 0.0:
            hits += 1
            prev = tokens[max(0, i - 2):i]
            if any(p in NEGATIONS for p in prev):
                base = -base * 0.8
            if any(p in INTENSIFIERS for p in prev):
                base *= 1.4
            score += base
    coverage = hits / len(tokens)
    norm_score = math.tanh(score / max(1.0, math.sqrt(len(tokens)) * 0.35))
    return float(norm_score), float(coverage), int(hits)


def lexicon_score_to_record(norm_score, coverage, hits):
    pos_raw = max(0.0, norm_score)
    neg_raw = max(0.0, -norm_score)
    neu_raw = max(0.1, 1.0 - abs(norm_score))
    if hits == 0:
        probs = {"positive": 0.05, "neutral": 0.90, "negative": 0.05}
        label = "neutral"
    else:
        total = pos_raw + neu_raw + neg_raw
        probs = {
            "positive": round(pos_raw / total, 4),
            "neutral": round(neu_raw / total, 4),
            "negative": round(neg_raw / total, 4),
        }
        label = max(("positive", "neutral", "negative"), key=lambda k: probs[k])
    return {
        "label": label,
        "score": round(float(norm_score), 4),
        "probs": probs,
        "coverage": round(float(coverage), 4),
        "hits": int(hits),
    }


def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if len(p.strip()) >= 15]


def is_quoted_sentence(sentence):
    if "„" in sentence or "“" in sentence or '"' in sentence:
        return True
    words = set(re.findall(r"[a-záčďéěíňóřšťúůýž]+", sentence.lower()))
    return bool(words.intersection(QUOTE_VERBS))


def compute_sentence_evidence(text):
    sents = split_sentences(text)
    if not sents:
        return {
            "n_sents": 0,
            "mean": 0.0,
            "trimmed_mean": 0.0,
            "max_abs": 0.0,
            "std": 0.0,
            "author_mean": 0.0,
            "quoted_mean": 0.0,
            "quoted_ratio": 0.0,
            "coverage": 0.0,
        }
    scores = []
    author_scores = []
    quoted_scores = []
    covs = []
    for s in sents:
        sc, cov, _ = score_lexicon_text(s)
        scores.append(sc)
        covs.append(cov)
        if is_quoted_sentence(s):
            quoted_scores.append(sc)
        else:
            author_scores.append(sc)
    arr = np.array(scores, dtype=float)
    trimmed = np.sort(arr)[1:-1] if len(arr) >= 5 else arr
    return {
        "n_sents": int(len(sents)),
        "mean": round(float(np.mean(arr)), 4),
        "trimmed_mean": round(float(np.mean(trimmed)), 4),
        "max_abs": round(float(arr[np.argmax(np.abs(arr))]), 4),
        "std": round(float(np.std(arr)), 4),
        "author_mean": round(float(np.mean(author_scores)) if author_scores else 0.0, 4),
        "quoted_mean": round(float(np.mean(quoted_scores)) if quoted_scores else 0.0, 4),
        "quoted_ratio": round(float(len(quoted_scores) / len(sents)), 4),
        "coverage": round(float(np.mean(covs)) if covs else 0.0, 4),
    }


def run_classical_ml_polarity(texts, classifier_type="logreg", gold_labels=None):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import LinearSVC

    if not texts:
        return [], {"used_silver": True}

    label_to_idx = {"negative": 0, "neutral": 1, "positive": 2}
    idx_to_label = {0: "negative", 1: "neutral", 2: "positive"}

    used_silver = True
    y_train = None
    if gold_labels is not None and len(gold_labels) == len(texts):
        mapped = []
        valid_mask = []
        for g in gold_labels:
            g_str = str(g or "").strip().lower()
            if g_str in label_to_idx:
                mapped.append(label_to_idx[g_str])
                valid_mask.append(True)
            else:
                mapped.append(-1)
                valid_mask.append(False)
        if sum(valid_mask) >= 15 and len({m for m, ok in zip(mapped, valid_mask) if ok}) >= 2:
            used_silver = False
            y_train = (np.array(mapped, dtype=int), np.array(valid_mask, dtype=bool))

    if used_silver:
        silver = []
        for t in texts:
            sc, _, _ = score_lexicon_text(t)
            if sc >= 0.20:
                silver.append(2)
            elif sc <= -0.20:
                silver.append(0)
            else:
                silver.append(1)
        y_arr = np.array(silver, dtype=int)
        train_mask = np.ones(len(texts), dtype=bool)
    else:
        y_arr, train_mask = y_train

    unique_classes = np.unique(y_arr[train_mask])
    if len(unique_classes) < 2:
        records = []
        for t in texts:
            sc, cov, hits = score_lexicon_text(t)
            records.append(lexicon_score_to_record(sc, cov, hits))
        return records, {"used_silver": used_silver, "fallback_lexicon": True}

    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=15000, sublinear_tf=True)
    X_all = vec.fit_transform(texts)
    X_tr = X_all[train_mask]
    y_tr = y_arr[train_mask]

    min_count = int(np.min(np.bincount(y_tr)))
    if classifier_type == "svm" and min_count >= 2:
        n_folds = min(3, min_count)
        clf = CalibratedClassifierCV(LinearSVC(class_weight="balanced"), cv=n_folds, method="sigmoid")
    else:
        clf = LogisticRegression(max_iter=500, class_weight="balanced")

    clf.fit(X_tr, y_tr)
    probs_matrix = clf.predict_proba(X_all)
    classes = list(clf.classes_)

    records = []
    for i in range(len(texts)):
        p_dict = {"negative": 0.0, "neutral": 0.0, "positive": 0.0}
        for c_idx, cls_id in enumerate(classes):
            lbl_name = idx_to_label.get(int(cls_id))
            if lbl_name:
                p_dict[lbl_name] = round(float(probs_matrix[i, c_idx]), 4)
        best_lbl = max(("positive", "neutral", "negative"), key=lambda k: p_dict[k])
        score = round(float(p_dict["positive"] - p_dict["negative"]), 4)
        records.append({"label": best_lbl, "score": score, "probs": p_dict})

    return records, {"used_silver": used_silver, "fallback_lexicon": False}
