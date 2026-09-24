import re

REPORTING_VERB_LEMMAS = {
    "říci", "uvést", "prohlásit", "sdělit", "tvrdit", "oznámit", "upozornit",
    "varovat", "zdůraznit", "kritizovat", "pochválit", "vyjádřit", "podpořit",
    "odmítnout", "doporučit", "konstatovat", "vzkázat", "upřesnit", "ocenit",
    "slíbit", "podotknout", "poznamenat", "mínit", "doufat", "označit", "požádat",
    "vysvětlit", "vyzvat", "apelovat", "namítnout", "doplnit"
}

EVALUATIVE_NOUN_LEMMAS = {
    "kritika", "útok", "výtka", "podpora", "pochvala", "obvinění", "vyšetřování",
    "politika", "škrt", "reforma", "krok", "opatření", "odvaha", "výrok",
    "vydírání", "spor", "výhrada", "přešlap", "aféra", "kauza"
}

KNOWN_EPITHETS = {
    "Petr Pavel": ["prezident", "hlava státu", "prezident republiky"],
    "Andrej Babiš": ["premiér", "expremiér", "předseda ano", "lídr ano", "šéf ano"],
    "Petr Fiala": ["premiér", "předseda vlády", "šéf ods", "předseda ods"],
    "Vít Rakušan": ["ministr vnitra", "šéf stan", "předseda stan"],
    "Tomio Okamura": ["šéf spd", "předseda spd", "lídr spd"],
    "Petr Macinka": ["předseda motoristů", "šéf motoristů", "ministr zahraničí"],
    "Filip Turek": ["čestný prezident motoristů", "europoslanec", "vládní zmocněnec"]
}

def match_phrase_in_words(words, phrase):
    p_tokens = phrase.lower().split()
    for i in range(len(words)):
        match = True
        for j, pt in enumerate(p_tokens):
            if i + j >= len(words):
                match = False
                break
            w = words[i + j]
            t_low = w.text.lower()
            l_low = (w.lemma or "").lower()
            if pt != t_low and pt != l_low:
                match = False
                break
        if match:
            return words[i:i + len(p_tokens)]
    return []

def get_full_subtree(root_id, children_map):
    subtree = [root_id]
    stack = [root_id]
    while stack:
        nid = stack.pop()
        for cid in children_map.get(nid, []):
            subtree.append(cid)
            stack.append(cid)
    return subtree

def extract_clause_for_role(sentence_obj, head_token, gov_word, role, children_map, word_by_id):
    if not gov_word:
        return sentence_obj.text

    if role == "SOURCE":
        subtree = get_full_subtree(gov_word.id, children_map)
        selected_words = [word_by_id[wid] for wid in subtree if wid in word_by_id]
        selected_words.sort(key=lambda w: w.id)
        res = " ".join(w.text for w in selected_words)
        return res if len(res) >= 10 else sentence_obj.text

    elif role == "TARGET":
        gov_subtree = [gov_word.id]
        stack = [gov_word.id]
        while stack:
            curr = stack.pop()
            for cid in children_map.get(curr, []):
                cw = word_by_id.get(cid)
                if not cw:
                    continue
                if cw.deprel in ("conj", "advcl", "parataxis") and cid != gov_word.id:
                    continue
                gov_subtree.append(cid)
                stack.append(cid)
        selected_words = [word_by_id[wid] for wid in gov_subtree if wid in word_by_id]
        selected_words.sort(key=lambda w: w.id)
        res = " ".join(w.text for w in selected_words)
        return res if len(res) >= 10 else sentence_obj.text

    return sentence_obj.text

def analyze_sentence_discourse(sent_obj, target_entities, active_source=None, track_anaphora=True):
    words = sent_obj.words
    word_by_id = {w.id: w for w in words}
    children_map = {}
    for w in words:
        children_map.setdefault(w.head, []).append(w.id)

    found_mentions = []
    matched_word_ids = set()

    for canon_entity in target_entities:
        m_tokens = match_phrase_in_words(words, canon_entity)
        if m_tokens:
            t_ids = {t.id for t in m_tokens}
            if not (t_ids & matched_word_ids):
                matched_word_ids.update(t_ids)
                found_mentions.append({
                    "entity": canon_entity,
                    "type": "NAME",
                    "tokens": m_tokens
                })

    if track_anaphora:
        for canon_entity, epithet_list in KNOWN_EPITHETS.items():
            if canon_entity in target_entities:
                for ep in epithet_list:
                    m_tokens = match_phrase_in_words(words, ep)
                    if m_tokens:
                        t_ids = {t.id for t in m_tokens}
                        if not (t_ids & matched_word_ids):
                            matched_word_ids.update(t_ids)
                            found_mentions.append({
                                "entity": canon_entity,
                                "type": "EPITHET",
                                "tokens": m_tokens
                            })
                        break

    main_verbs = [w for w in words if w.upos in ("VERB", "AUX")]
    reporting_verbs = [w for w in main_verbs if (w.lemma or "").lower() in REPORTING_VERB_LEMMAS]

    results = []

    for m in found_mentions:
        tokens = m["tokens"]
        head_token = tokens[0]
        for tok in tokens:
            if tok.head not in [t.id for t in tokens]:
                head_token = tok
                break

        curr_token = head_token
        visited = set()
        while curr_token.deprel in ("flat", "flat:name", "appos", "conj", "nmod") and curr_token.head != 0 and curr_token.id not in visited:
            visited.add(curr_token.id)
            parent = word_by_id.get(curr_token.head)
            if not parent:
                break
            if parent.upos in ("NOUN", "PROPN") and parent.deprel in ("nsubj", "nsubj:pass", "obj", "iobj", "obl"):
                curr_token = parent
                break
            if parent.upos in ("VERB", "AUX", "ADJ"):
                break
            curr_token = parent

        gov_id = curr_token.head
        gov_word = word_by_id.get(gov_id)
        deprel = curr_token.deprel

        gov_children = [word_by_id[cid] for cid in children_map.get(gov_id, []) if cid in word_by_id]
        is_passive_gov = any(c.deprel == "aux:pass" or (c.deprel == "aux" and c.lemma in ("být", "stát")) for c in gov_children)

        role = "MENTION"
        gov_lemma = gov_word.lemma.lower() if gov_word and gov_word.lemma else ""

        if deprel == "nsubj":
            if is_passive_gov:
                role = "TARGET"
            else:
                role = "SOURCE"
        elif deprel == "nsubj:pass":
            role = "TARGET"
        elif deprel in ("obj", "iobj"):
            role = "TARGET"
        elif deprel.startswith("obl"):
            feats = curr_token.feats or ""
            child_texts = [word_by_id[cid].text.lower() for cid in children_map.get(curr_token.id, []) if cid in word_by_id]
            if "Case=Ins" in feats or "od" in child_texts or "skrze" in child_texts:
                if is_passive_gov:
                    role = "SOURCE"
                else:
                    role = "TARGET"
            else:
                role = "TARGET"
        elif deprel == "nmod":
            if gov_lemma in EVALUATIVE_NOUN_LEMMAS:
                role = "TARGET"
            elif gov_lemma in ("výrok", "projev", "slovo", "prohlášení"):
                role = "SOURCE"
            else:
                role = "MENTION"

        clause = extract_clause_for_role(sent_obj, head_token, gov_word, role, children_map, word_by_id)

        if role == "SOURCE":
            active_source = m["entity"]

        results.append({
            "entity": m["entity"],
            "mention_type": m["type"],
            "role": role,
            "gov_lemma": gov_lemma,
            "clause": clause
        })

    has_source = any(r["role"] == "SOURCE" for r in results)
    if track_anaphora and not has_source and active_source and active_source in target_entities:
        has_pro_drop = False
        reporting_verb_cand = None
        for rv in reporting_verbs:
            r_children = [word_by_id[cid] for cid in children_map.get(rv.id, []) if cid in word_by_id]
            has_explicit_subject = any(c.deprel in ("nsubj", "nsubj:pass") for c in r_children)
            if not has_explicit_subject:
                has_pro_drop = True
                reporting_verb_cand = rv
                break

        has_pronoun_anaphora = False
        sent_lower = sent_obj.text.lower()
        if "podle něj" in sent_lower or "podle jeho" in sent_lower or "on " in sent_lower:
            has_pronoun_anaphora = True

        if has_pro_drop and reporting_verb_cand:
            clause = extract_clause_for_role(sent_obj, reporting_verb_cand, reporting_verb_cand, "SOURCE", children_map, word_by_id)
            results.append({
                "entity": active_source,
                "mention_type": "PRO_DROP_ANAPHORA",
                "role": "SOURCE",
                "gov_lemma": (reporting_verb_cand.lemma or "").lower(),
                "clause": clause
            })
        elif has_pronoun_anaphora:
            first_verb = main_verbs[0] if main_verbs else None
            clause = extract_clause_for_role(sent_obj, first_verb, first_verb, "SOURCE", children_map, word_by_id) if first_verb else sent_obj.text
            results.append({
                "entity": active_source,
                "mention_type": "PRONOUN_ANAPHORA",
                "role": "SOURCE",
                "gov_lemma": (first_verb.lemma or "").lower() if first_verb else "",
                "clause": clause
            })

    return results, active_source
