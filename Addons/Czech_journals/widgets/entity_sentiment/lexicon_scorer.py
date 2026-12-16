import math
import re

POS_STEMS = {
    "úspěch": 1.0,
    "úspěšn": 1.0,
    "dobr": 0.8,
    "výborn": 1.0,
    "skvěl": 1.0,
    "zlepš": 0.9,
    "podpoř": 0.8,
    "podpor": 0.7,
    "dohod": 0.7,
    "mír": 0.8,
    "spoluprác": 0.8,
    "růst": 0.7,
    "posíl": 0.8,
    "vítěz": 0.9,
    "vyhrá": 0.9,
    "schvál": 0.6,
    "pomoc": 0.7,
    "stabil": 0.6,
    "bezpeč": 0.7,
    "naděj": 0.7,
    "pozitiv": 0.9,
    "chvál": 0.9,
    "ocen": 0.8,
    "zisk": 0.7,
    "výhod": 0.7,
    "rekord": 0.6,
}

NEG_STEMS = {
    "útok": -0.9,
    "kyberútok": -1.0,
    "krize": -0.9,
    "kriz": -0.8,
    "problém": -0.8,
    "selh": -1.0,
    "spor": -0.7,
    "kritik": -0.8,
    "kritiz": -0.9,
    "odmít": -0.7,
    "hroz": -0.9,
    "ohroz": -0.9,
    "válk": -1.0,
    "zabíj": -1.0,
    "zločin": -1.0,
    "obvin": -0.9,
    "trest": -0.8,
    "pokut": -0.8,
    "zákaz": -0.7,
    "kolaps": -1.0,
    "pokles": -0.8,
    "ztrát": -0.8,
    "špatn": -0.9,
    "horš": -0.9,
    "selhán": -1.0,
    "konflikt": -0.8,
    "ostud": -1.0,
    "skandál": -1.0,
    "korupc": -1.0,
    "podvod": -1.0,
    "nebezpeč": -0.9,
    "vážn": -0.5,
    "poškod": -0.9,
    "znič": -1.0,
    "střet": -0.6,
    "chyba": -0.8,
    "chyb": -0.7,
    "kles": -0.7,
    "prohr": -0.9,
    "výbuch": -0.9,
    "explo": -0.9,
    "tragéd": -1.0,
    "oběť": -0.9,
}

NEGATIONS = {
    "ne",
    "není",
    "nejsou",
    "nebyl",
    "nebyla",
    "nebylo",
    "nemá",
    "nemají",
    "bez",
    "nikoli",
    "nikoliv",
    "ani",
}

INTENSIFIERS = {
    "velmi": 1.4,
    "značně": 1.3,
    "výrazně": 1.3,
    "extrémně": 1.5,
    "silně": 1.3,
    "zcela": 1.3,
    "málo": 0.6,
    "trochu": 0.6,
}

TOKEN_RE = re.compile(r"[^\W\d_]{2,}", re.UNICODE)


def score_mention_lexicon(text, entity_name):
    tokens = [m.group(0).lower() for m in TOKEN_RE.finditer(text or "")]
    if not tokens:
        return 0.0, "neutral", []

    ent_low = (entity_name or "").lower()
    ent_positions = [i for i, tok in enumerate(tokens) if ent_low and ent_low in tok]
    if not ent_positions:
        ent_positions = [len(tokens) // 2]

    total_score = 0.0
    evidence = []

    for idx, tok in enumerate(tokens):
        negated = False
        stem_tok = tok
        if tok.startswith("ne") and len(tok) >= 5 and tok not in NEGATIONS:
            candidate = tok[2:]
            if any(candidate.startswith(s) for s in POS_STEMS) or any(candidate.startswith(s) for s in NEG_STEMS):
                stem_tok = candidate
                negated = True

        pol = 0.0
        matched_stem = None
        for stem, val in POS_STEMS.items():
            if stem_tok.startswith(stem):
                pol = val
                matched_stem = stem
                break
        if matched_stem is None:
            for stem, val in NEG_STEMS.items():
                if stem_tok.startswith(stem):
                    pol = val
                    matched_stem = stem
                    break
        if matched_stem is None:
            continue

        if idx > 0 and tokens[idx - 1] in NEGATIONS:
            negated = not negated
        elif idx > 1 and tokens[idx - 2] in NEGATIONS:
            negated = not negated

        if negated:
            pol = -0.8 * pol

        if idx > 0 and tokens[idx - 1] in INTENSIFIERS:
            pol *= INTENSIFIERS[tokens[idx - 1]]

        dist = min(abs(idx - ep) for ep in ent_positions)
        decay = 1.0 / (1.0 + 0.15 * dist)
        contrib = pol * decay
        total_score += contrib
        tag = f"{tok}(neg)" if negated else tok
        evidence.append((abs(contrib), f"{tag}:{contrib:+.2f}"))

    if not evidence:
        return 0.0, "neutral", []

    norm_score = math.tanh(total_score / 1.5)
    if norm_score >= 0.15:
        label = "positive"
    elif norm_score <= -0.15:
        label = "negative"
    else:
        label = "neutral"

    evidence.sort(key=lambda x: -x[0])
    return round(norm_score, 4), label, [e[1] for e in evidence[:4]]
