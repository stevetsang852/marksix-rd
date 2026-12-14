"""Honest chance numbers, history match, and hypergeometric verification for a 6-from-49 ticket."""

from __future__ import annotations

from collections import Counter
from math import comb
from typing import Any, Iterable

POOL = 49
PICK = 6
DEN = comb(POOL, PICK)


def mains_hit_pmf() -> dict[int, float]:
    return {k: comb(PICK, k) * comb(POOL - PICK, PICK - k) / DEN for k in range(PICK + 1)}


def ticket_chance() -> dict[str, Any]:
    pmf = mains_hit_pmf()
    return {
        "model": "hypergeometric_6_of_49",
        "same_for_every_ticket": True,
        "expected_mains_hit": PICK * PICK / POOL,
        "p_special": 1 / POOL,
        "p_mains_exact": {str(k): pmf[k] for k in range(PICK + 1)},
        "p_mains_at_least": {str(k): sum(pmf[i] for i in range(k, PICK + 1)) for k in range(PICK + 1)},
        "p_jackpot": pmf[6],
        "note": "If draws are uniform, every 6-number ticket has these probabilities.",
    }


def match_history(mains: list[int], special: int, draws: list) -> dict[str, Any]:
    target = frozenset(int(n) for n in mains)
    spec = int(special)
    exact_mains: list[dict] = []
    exact_seven: list[dict] = []
    scored: list[dict] = []
    for d in draws:
        hit = len(target & set(d.mains))
        rec = {
            "issue": d.issue,
            "date": d.date,
            "mains": list(d.mains),
            "special": d.special,
            "mains_hit": hit,
            "special_hit": int(d.special == spec),
        }
        scored.append(rec)
        if hit == 6:
            exact_mains.append(rec)
            if d.special == spec:
                exact_seven.append(rec)
    scored.sort(key=lambda r: (-r["mains_hit"], -r["special_hit"], r["date"]))
    best = scored[0] if scored else None
    return {
        "appeared_before": bool(exact_mains),
        "appeared_before_with_special": bool(exact_seven),
        "exact_mains_draws": exact_mains,
        "exact_seven_draws": exact_seven,
        "best_mains_hit": best["mains_hit"] if best else 0,
        "nearest": scored[:3],
    }


def verify_combination(
    mains: Iterable[int],
    draws: list,
    special: int | None = None,
) -> dict[str, Any]:
    """Data-hygiene check: empirical hit counts vs hypergeometric expectation.

    Use this to verify CSV/JSON parsing (e.g. special mixed into mains) and to
    satisfy the curiosity check "has this 6-set appeared before?" — not to rank tickets.
    """
    target_set = {int(n) for n in mains}
    if len(target_set) != 6 or not all(1 <= n <= 49 for n in target_set):
        raise ValueError("target must be 6 distinct integers in 1..49")

    match_counts: Counter[int] = Counter()
    exact_matches: list[dict] = []
    high_matches: list[dict] = []
    total = 0
    for d in draws:
        total += 1
        hits = len(target_set & set(d.mains))
        match_counts[hits] += 1
        if hits == 6:
            exact_matches.append({"issue": d.issue, "date": d.date, "special": d.special})
        elif hits >= 4:
            high_matches.append({"issue": d.issue, "date": d.date, "hits": hits})

    pmf = mains_hit_pmf()
    distribution = []
    for k in range(7):
        count = match_counts[k]
        expected = total * pmf[k]
        pct = (count / total * 100.0) if total else 0.0
        distribution.append(
            {
                "hits": k,
                "count": count,
                "pct": round(pct, 4),
                "expected": round(expected, 4),
                "theory_pct": round(pmf[k] * 100.0, 6),
            }
        )

    chi2 = 0.0
    for k in range(4):
        exp = total * pmf[k]
        if exp > 0:
            chi2 += (match_counts[k] - exp) ** 2 / exp
    exp_hi = total * sum(pmf[k] for k in range(4, 7))
    obs_hi = sum(match_counts[k] for k in range(4, 7))
    if exp_hi > 0:
        chi2 += (obs_hi - exp_hi) ** 2 / exp_hi

    return {
        "target": sorted(target_set),
        "special": special,
        "total_draws": total,
        "distribution": distribution,
        "exact_matches": exact_matches,
        "appeared_before": bool(exact_matches),
        "high_matches_4_or_5": high_matches[-10:],
        "chi2_vs_hypergeo_pooled": round(chi2, 4),
        "note": (
            "If k=3 counts are far from ~1.765% of draws, suspect data parsing "
            "(special mixed into mains, wrong pool size). Do not interpret as edge."
        ),
    }


def attach_chance(
    ticket: dict[str, Any],
    walk: dict[str, Any] | None = None,
    draws: list | None = None,
) -> dict[str, Any]:
    out = dict(ticket)
    out["chance"] = ticket_chance()
    if walk:
        out["walk_forward"] = {
            "n": walk.get("n", 0),
            "mean_mains_hit": walk.get("mean_mains_hit"),
            "ci95_mains_hit": walk.get("ci95_mains_hit"),
            "special_hit_rate": walk.get("special_hit_rate"),
            "vs_random": walk.get("vs_random"),
            "random_expected_mains_hit": walk.get("random_expected_mains_hit"),
        }
    if draws is not None:
        out["history"] = match_history(ticket["mains"], ticket["special"], draws)
        out["verify"] = verify_combination(ticket["mains"], draws, special=ticket.get("special"))
    return out
