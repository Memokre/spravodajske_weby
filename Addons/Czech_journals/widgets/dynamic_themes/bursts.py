import math
from collections import Counter, defaultdict
from datetime import timedelta
import numpy as np
from scipy.sparse import issparse
from scipy.spatial.distance import jensenshannon
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

from .clustering import _CZECH_STOPS

def _kleinberg_bursts(counts, totals, s=2.0, gamma=1.0):
    n = len(counts)
    if n < 3 or sum(counts) == 0:
        return []

    total_c = float(sum(counts))
    total_n = float(sum(totals))
    if total_n <= 0:
        return []

    p0 = min(max(total_c / total_n, 1e-6), 0.99)
    p1 = min(p0 * max(float(s), 1.05), 0.999)
    tau = max(float(gamma), 0.05) * math.log(max(n, 2))

    def _neg_log_binom(c, m, p):
        if m <= 0:
            return 0.0
        c_clamped = min(max(float(c), 0.0), float(m))
        return -(
            c_clamped * math.log(max(p, 1e-12))
            + (m - c_clamped) * math.log(max(1.0 - p, 1e-12))
        )

    dp = np.zeros((n, 2), dtype=float)
    back = np.zeros((n, 2), dtype=int)
    dp[0, 0] = _neg_log_binom(counts[0], totals[0], p0)
    dp[0, 1] = _neg_log_binom(counts[0], totals[0], p1) + tau

    for t in range(1, n):
        e0 = _neg_log_binom(counts[t], totals[t], p0)
        e1 = _neg_log_binom(counts[t], totals[t], p1)
        if dp[t - 1, 0] <= dp[t - 1, 1]:
            dp[t, 0] = dp[t - 1, 0] + e0
            back[t, 0] = 0
        else:
            dp[t, 0] = dp[t - 1, 1] + e0
            back[t, 0] = 1

        stay_1 = dp[t - 1, 1] + e1
        jump_1 = dp[t - 1, 0] + tau + e1
        if jump_1 < stay_1:
            dp[t, 1] = jump_1
            back[t, 1] = 0
        else:
            dp[t, 1] = stay_1
            back[t, 1] = 1

    states = [0] * n
    states[-1] = 1 if dp[-1, 1] < dp[-1, 0] else 0
    for t in range(n - 1, 0, -1):
        states[t - 1] = back[t, states[t]]

    intervals = []
    start = None
    for idx, st in enumerate(states):
        if st == 1 and start is None:
            start = idx
        elif st == 0 and start is not None:
            weight = sum(
                _neg_log_binom(counts[k], totals[k], p0) - _neg_log_binom(counts[k], totals[k], p1)
                for k in range(start, idx)
            )
            intervals.append((start, idx - 1, float(weight)))
            start = None
    if start is not None:
        weight = sum(
            _neg_log_binom(counts[k], totals[k], p0) - _neg_log_binom(counts[k], totals[k], p1)
            for k in range(start, n)
        )
        intervals.append((start, n - 1, float(weight)))
    return intervals


def _detect_changepoints_l2(series):
    y = np.asarray(series, dtype=float)
    n = len(y)
    if n < 4:
        return []
    var = float(np.var(y))
    if var < 1e-12:
        return []
    penalty = 2.0 * math.log(n) * var

    csum = np.concatenate([[0.0], np.cumsum(y)])
    csum2 = np.concatenate([[0.0], np.cumsum(y * y)])

    def _seg_cost(a, b):
        length = b - a
        if length <= 0:
            return 0.0
        s1 = csum[b] - csum[a]
        s2 = csum2[b] - csum2[a]
        return s2 - (s1 * s1) / length

    dp = np.full(n + 1, np.inf)
    dp[0] = -penalty
    prev = np.zeros(n + 1, dtype=int)

    for b in range(1, n + 1):
        for a in range(b):
            if b - a < 2 and a > 0:
                continue
            cand = dp[a] + _seg_cost(a, b) + penalty
            if cand < dp[b]:
                dp[b] = cand
                prev[b] = a

    cps = []
    cur = n
    while cur > 0:
        a = prev[cur]
        if a > 0:
            cps.append(a)
        cur = a
    cps.reverse()
    return cps


def _compute_bin_term_shifts(texts, dates, member_indices, sorted_days):
    if not member_indices or len(sorted_days) < 2:
        return []
    cv = CountVectorizer(
        ngram_range=(1, 1),
        token_pattern=r"(?u)\b[^\W\d_]{3,}\b",
        stop_words=list(_CZECH_STOPS),
        min_df=2,
        max_features=3000,
    )
    cluster_texts = [texts[i] for i in member_indices]
    try:
        mat = cv.fit_transform(cluster_texts)
    except ValueError:
        return []
    vocab = cv.get_feature_names_out()
    if len(vocab) == 0:
        return []

    day_to_rows = defaultdict(list)
    for pos, idx in enumerate(member_indices):
        day_to_rows[dates[idx]].append(pos)

    prev_dist = None
    prev_day = None
    shifts = []
    for day in sorted_days:
        rows = day_to_rows.get(day, [])
        if len(rows) < 2:
            continue
        vec = np.asarray(mat[rows].sum(axis=0)).ravel().astype(float)
        tot = vec.sum()
        if tot <= 0:
            continue
        dist = vec / tot
        if prev_dist is not None:
            jsd = float(jensenshannon(prev_dist + 1e-9, dist + 1e-9))
            diff = dist - prev_dist
            gained_idx = np.argsort(-diff)[:3]
            lost_idx = np.argsort(diff)[:3]
            gained = [str(vocab[i]) for i in gained_idx if diff[i] > 0.01]
            lost = [str(vocab[i]) for i in lost_idx if diff[i] < -0.01]
            shifts.append((prev_day, day, jsd, gained, lost))
        prev_dist = dist
        prev_day = day
    return shifts


def _attach_burst_and_drift_overlays(themes, target_dates, target_texts, burst_s=2.0, burst_gamma=1.0):
    if not themes or not target_dates:
        return
    sorted_days = sorted({d for d in target_dates if d is not None})
    if not sorted_days:
        return
    day_totals = [sum(1 for d in target_dates if d == day) for day in sorted_days]
    day_to_pos = {d: i for i, d in enumerate(sorted_days)}

    for th in themes:
        members = th.get("member_indices", [])
        counts = [0] * len(sorted_days)
        for idx in members:
            d = target_dates[idx]
            if d in day_to_pos:
                counts[day_to_pos[d]] += 1
        rates = [c / max(tot, 1) for c, tot in zip(counts, day_totals)]
        bursts = _kleinberg_bursts(counts, day_totals, s=burst_s, gamma=burst_gamma)
        cps = _detect_changepoints_l2(rates)
        shifts = _compute_bin_term_shifts(target_texts, target_dates, members, sorted_days)

        th["burst_intervals"] = ", ".join(
            f"{sorted_days[s]}..{sorted_days[e]} (w={w:.1f})"
            for s, e, w in bursts
        )
        th["changepoint_dates"] = ", ".join(str(sorted_days[c]) for c in cps)
        if shifts:
            d1, d2, jsd, gained, lost = max(shifts, key=lambda x: x[2])
            g_str = ",".join(gained) if gained else "-"
            l_str = ",".join(lost) if lost else "-"
            th["top_word_shift"] = f"{d1}->{d2} JSD={jsd:.2f} (+{g_str} / -{l_str})"
        else:
            th["top_word_shift"] = ""


def _compute_awareness_timeline(
    member_indices,
    soft_sims,
    target_dates,
    target_sources,
    half_life_days=3.0,
    partial_thresh=0.18,
    tau_active=1.5,
    tau_dead=0.35,
    extra_items=None,
):
    extra_days = [d for d, _, _ in (extra_items or []) if d is not None]
    raw_days = sorted({d for d in target_dates if d is not None} | set(extra_days))
    if not raw_days:
        return [], "ongoing", 0.0, 0.0, 0.0, 0
    span_days = (raw_days[-1] - raw_days[0]).days
    if 0 < span_days <= 730:
        valid_days = [raw_days[0] + timedelta(days=i) for i in range(span_days + 1)]
    else:
        valid_days = raw_days

    lam = math.log(2.0) / max(0.5, float(half_life_days))
    member_set = set(member_indices)
    day_articles = {d: [] for d in valid_days}
    partial_total = 0

    for idx, day in enumerate(target_dates):
        if day is None:
            continue
        src = target_sources[idx] if idx < len(target_sources) else ""
        if idx in member_set:
            day_articles[day].append((src, 1.0, True))
        elif soft_sims is not None and float(soft_sims[idx]) >= partial_thresh:
            day_articles[day].append((src, float(soft_sims[idx]), False))
            partial_total += 1

    for b_day, b_src, b_sim in (extra_items or []):
        if b_day is not None and b_day in day_articles:
            day_articles[b_day].append((b_src, float(b_sim), True))

    awareness = 0.0
    peak = 0.0
    prev_state = None
    prev_a = 0.0
    vel = 0.0
    timeline = []

    for step_idx, day in enumerate(valid_days):
        if step_idx > 0:
            delta_days = (day - valid_days[step_idx - 1]).days
            awareness *= math.exp(-lam * delta_days)

        items = day_articles[day]
        src_counts = Counter(src for src, _, _ in items if src)
        main_cnt = 0
        partial_cnt = 0
        for src, w_m, is_main in items:
            w_src = 1.0 / math.sqrt(max(1, src_counts.get(src, 1)))
            awareness += w_m * w_src
            if is_main:
                main_cnt += 1
            else:
                partial_cnt += 1

        if awareness > peak:
            peak = awareness
        vel = awareness - prev_a

        if awareness < tau_dead:
            st = "passed"
        elif prev_state in ("passed", "decaying") and vel > 0.8:
            st = "resurfacing"
        elif awareness >= tau_active and awareness >= 0.5 * peak:
            st = "ongoing"
        elif awareness < 0.5 * peak and vel <= 0:
            st = "decaying"
        else:
            st = "ongoing"

        timeline.append((str(day), round(awareness, 3), main_cnt, partial_cnt, len(src_counts), st))
        prev_a = awareness
        prev_state = st

    return timeline, timeline[-1][5], awareness, peak, vel, partial_total
