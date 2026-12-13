"""Every number of the case. Usage: python -m scripts.run_sections <data folder>"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from lastroom import control, data, nights, price, setup, shows
from lastroom.control import Policy
from lastroom.demand import NCLASS

OUT = Path(__file__).resolve().parents[1] / "results"
NIGHT_H = (1, 3, 7, 14, 30, 60, 90)
CAP_H = (3, 7, 14, 30)                     # horizons that set the spread used by the policies
FACTORS = (1.0, 0.9, 0.8, 0.7)
WALKS = (0.5, 1.0, 2.0, 4.0)
POLICIES = [Policy("no_overbooking"), Policy("fixed_10", over="fixed", fixed=0.10),
            Policy("overbook_model", over="model"),
            Policy("emsr_b", "emsr", "model"), Policy("network", "network", "model"),
            Policy("network_no_overbooking", "network", "none")]
VAL = (data.day("2016-08-01"), data.day("2016-12-31"))


def save(name, obj):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, indent=1, default=float), encoding="utf8", newline="\n")


def audit(d):
    """What is in the file: capacity, repeated rows, columns filled in at check-in."""
    out = {}
    cols = [c for c in d.columns if c not in ("block", "block_size")]
    for h in data.HOTELS:
        g = d[d.hotel == h]
        dup = g.duplicated(cols)
        bulk = g[g.gone < 10**6].gone.value_counts()
        nr = g[g.deposit_type == "Non Refund"]
        out[h] = {
            "bookings": len(g), "cancelled": float((g.reservation_status == "Canceled").mean()),
            "no_show": float((g.reservation_status == "No-Show").mean()),
            "repeated_rows": int(dup.sum()),
            "repeated_rows_groups_or_agents": float(
                g[dup].market_segment.isin(["Groups", "Offline TA/TO"]).mean()),
            "ceiling": data.ceiling(data.occupancy(g)),
            "ceiling_without_repeated": data.ceiling(data.occupancy(g[~dup])),
            "largest_cancel_day": int(bulk.iloc[0]),
            "non_refund": {"n": len(nr), "cancelled": float((nr.is_canceled).mean()),
                           "portugal": float((nr.country == "PRT").mean())},
            "cancel_by_segment": g.groupby("market_segment").is_canceled.mean().round(4).to_dict(),
            "cancel_lead_median": float((g["arr"] - g.gone)[g.gone < 10**6].median()),
            "cancel_last_week": float(((g["arr"] - g.gone)[g.gone < 10**6] <= 7).mean()),
        }
        # Nights whose books reached capacity: how far past it, and how many rooms then stayed empty.
        cap = out[h]["ceiling"]["q99"]
        peak = data.books_peak(g, range(setup.W0, data.LAST + 1))
        occ = data.occupancy(g)[setup.W0:]
        full = peak >= 0.98 * cap
        empty = float(np.maximum(cap - occ[full], 0).sum())
        stay = g[(g.show == 1) & (g["arr"] >= setup.W0)]
        revenue = float((stay.adr * stay.nights).sum())
        rate = revenue / float(stay.nights[stay.adr > 0].sum())
        out[h]["full_books"] = {"nights": len(peak), "full": int(full.sum()), "highest": int(peak.max()),
                                "empty_rooms": empty, "share_of_revenue": empty * rate / revenue}
    out["portugal"] = {"among_cancelled": float((d[d.is_canceled == 1].country == "PRT").mean()),
                       "among_stayed": float((d[d.is_canceled == 0].country == "PRT").mean())}
    out["parking_cancelled"] = int(d[d.required_car_parking_spaces > 0].is_canceled.sum())
    out["parking_n"] = int((d.required_car_parking_spaces > 0).sum())
    return out


def classifiers(e):
    s = shows.walk_forward(e, setup.REFITS, data.LAST, first_arrival=setup.W0)
    s["p_leaky"] = shows.walk_forward(e, setup.REFITS, data.LAST, features=shows.SAFE + shows.LEAKY,
                                      first_arrival=setup.W0).p
    cols = {"table": "p_table", "model": "p", "model_leaky": "p_leaky"}
    out = {"all": {k: shows.score(s, c) for k, c in cols.items()}}
    out["by_horizon"] = {int(h): {"observed": float(g.show.mean()), "predicted": float(g.p.mean()),
                                  **{k: shows.score(g, c)["auc"] for k, c in cols.items()}}
                         for h, g in s.groupby("h")}
    # Same comparison on a single time split with no horizon: the usual published exercise.
    tr = e[e["arr"] < setup.W0].assign(h=0, age=0)
    te = e[e["arr"] >= setup.W0].assign(h=0, age=0)
    f = [c for c in shows.SAFE if c not in ("h", "age")]
    out["at_booking"] = {}
    for k, cols2 in (("model", f), ("model_leaky", f + shows.LEAKY)):
        p = shows.fit(tr, cols2).predict_proba(te[cols2])[:, 1]
        out["at_booking"][k] = shows.score(te.assign(q=p), "q")
    return out


def recent_ratio(t: pd.DataFrame) -> np.ndarray:
    """Spreadsheet rule: rooms on hand times the show rate of the last eight weeks at that horizon."""
    out = np.full(len(t), np.nan)
    for i, r in enumerate(t.itertuples()):
        w = t[(t.h == r.h) & (t.night < r.night - r.h) & (t.night >= r.night - r.h - 56)]
        if len(w) >= 14:
            out[i] = r.gross * w.actual.sum() / w.gross.sum()
    return out


def night_tables(e, rho):
    out, keep, spread = {}, {}, {}
    for h in data.HOTELS:
        k = e[(e.hotel == h) & (e.nights > 0) & (e["arr"] + e.nights > VAL[0])]
        k = k.sort_values("book", kind="stable").reset_index(drop=True)
        p = setup.daily_prob(e, k)
        t = nights.table(k, p, setup.T0, range(VAL[0], data.LAST + 1), NIGHT_H, rho)
        t["ratio"] = recent_ratio(t)
        val, test = t[t.night <= VAL[1]], t[t.night >= setup.W0]
        spread[h] = nights.inflation(val[val.h.isin(CAP_H)])
        sc = np.sqrt(spread[h])
        out[h] = {"spread_validation": spread[h], "spread_test": nights.inflation(test[test.h.isin(CAP_H)]),
                  "test": {}}
        for H, g in test.groupby("h"):
            r = g.dropna(subset=["ratio"])
            out[h]["test"][int(H)] = {
                "nights": len(g), "gross": g.gross.mean(), "actual": g.actual.mean(),
                "predicted": g["mean"].mean(), "mae": (g.actual - g["mean"]).abs().mean(),
                "mae_on_ratio_nights": (r.actual - r["mean"]).abs().mean(),
                "mae_ratio": (r.actual - r.ratio).abs().mean(),
                "mae_gross": (g.actual - g.gross).abs().mean(),
                "cover_independent": nights.coverage(g, "sd_ind"),
                "cover_blocks": nights.coverage(g, "sd_block"),
                "cover_calibrated": nights.coverage(g, "sd_ind", sc)}
        keep[h] = test
    return out, keep, spread


def pickup_check(d):
    """Error of the demand-to-come forecast, and its dispersion on the validation nights."""
    out, disp = {}, {}
    for h in data.HOTELS:
        pk, _ = setup.pickup(d, h)
        tot = pk.cum.sum((2, 3))
        out[h] = {}
        for name, (lo, hi) in (("validation", VAL), ("test", (setup.W0, data.LAST))):
            arr = np.arange(lo, hi + 1)
            out[h][name] = {}
            for H in (7, 30, 90):
                act = tot[arr, H]
                f = {w: np.array([pk.ahead(a - H, np.array([a]), w).sum() for a in arr]) for w in (0, .5, 1)}
                out[h][name][H] = {"actual": act.mean(), "mae": {str(w): np.abs(v - act).mean() for w, v in f.items()}}
                if name == "validation" and H == 30:
                    disp[h] = float(((f[.5] - act) ** 2).sum() / f[.5].sum())
    return out, disp


def interval(new, old, seed=1, n=4000):
    """Percentage gain with a 95% interval that resamples whole weeks."""
    g = np.random.default_rng(seed)
    w = np.arange(len(new)) // 7
    a, b = np.bincount(w, new), np.bincount(w, old)
    i = g.integers(0, len(a), (n, len(a)))
    r = a[i].sum(1) / b[i].sum(1) - 1
    return [100 * (new.sum() / old.sum() - 1), *np.quantile(100 * r, [.025, .975])]


def one(job):
    """All policies for one hotel, capacity and walking cost."""
    q, pk, edges, cap, factor, mult, phi, disp, pols, seed = job
    avg = q.rate[(q.show == 1) & ~q.house].mean()
    walk = mult * avg
    order = None if seed is None else np.random.default_rng(seed).random(len(q.book))
    memo = {}

    def fc(t):
        if t not in memo:
            memo[t] = pk.ahead(t, np.arange(max(t, setup.W0), data.LAST + 1))
        return memo[t]

    res = {}
    for p in pols:
        r = control.replay(q, p, cap, setup.NS, setup.T0, data.LAST, setup.W0, walk, phi=phi,
                           forecast=fc, rate_bands=pk.rate, edges=edges, dispersion=disp, order=order)
        res[p.name] = r
    base = res.get("no_overbooking")
    out = {}
    for k, r in res.items():
        out[k] = {"revenue": r.revenue, "walked": r.walked, "occupancy": r.sold / cap / setup.NS,
                  "refused": r.refused, "revenue_per_night_sold": r.revenue / r.sold,
                  "nights_with_walks": int((r.occ > cap).sum())}
        if base is not None and k != "no_overbooking":
            out[k]["gain"] = interval(r.money, base.money)
    if {"network", "emsr_b"} <= set(res):
        out["network"]["gain_over_emsr_b"] = interval(res["network"].money, res["emsr_b"].money)
    return out


def replays(d, e, spread, disp):
    jobs, keys, ub, base = [], [], {}, {}
    for h in data.HOTELS:
        q, k = setup.requests(e, h)
        q.prob = setup.daily_prob(e, k)
        pk, edges = setup.pickup(d, h)
        room = data.ceiling(data.occupancy(d[d.hotel == h]))["q99"]
        ub[h] = {}
        base[h] = {"capacity": room, "actual_revenue": float((q.rate * (q.b - q.a) * q.show).sum()),
                   "rate": float(q.rate[(q.show == 1) & ~q.house].mean()),
                   "requests": int((q.book >= setup.T0).sum()), "held_at_start": int((q.book < setup.T0).sum()),
                   "band_rates": pk.rate.tolist()}
        for f in FACTORS:
            cap = round(room * f)
            ub[h][f] = {"capacity": cap, "best_possible": control.hindsight(q, setup.T0, cap, setup.NS)}
            for m in WALKS:
                jobs.append((q, pk, edges, cap, f, m, spread[h], disp[h], POLICIES, None))
                keys.append(("grid", h, f, m))
        cap = round(room * 0.8)
        for seed in range(5):
            jobs.append((q, pk, edges, cap, .8, 1.0, spread[h], disp[h],
                         [POLICIES[0], POLICIES[2], POLICIES[4]], seed))
            keys.append(("order", h, seed, 1.0))
        for f in (0.9, 0.8, 0.7):
            jobs.append((q, pk, edges, round(room * f), f, 1.0, 1.0, disp[h], [POLICIES[0], POLICIES[2], POLICIES[4]], None))
            keys.append(("independent", h, f, 1.0))
    with ProcessPoolExecutor(8) as ex:
        done = list(ex.map(one, jobs))
    out = {"hotels": base, "best_possible": ub, "grid": [], "order": [], "independent": []}
    for (kind, h, x, m), r in zip(keys, done):
        out[kind].append({"hotel": h, "x": x, "walk": m, "policies": r})
    return out


def last_room(d):
    """Scenario: what moving the price as rooms run out is worth, by elasticity and scarcity."""
    out = {}
    for h in data.HOTELS:
        pk, _ = setup.pickup(d, h)
        g = d[(d.hotel == h) & (d.show == 1) & (d.nights > 0) & (d.adr > 0)]
        usual = float(g.adr[(g["arr"] >= setup.W0)].mean())
        prof = np.diff(np.concatenate([[0], pk.cum.sum((2, 3))[setup.W0:data.LAST + 1].mean(0)]))[:181]
        prof = prof / prof.sum()
        room, rows = 40, []
        for el in (1.2, 1.5, 2.0, 3.0):
            for load in (0.6, 1.0, 1.4):
                dem = prof * room * load
                v, _ = price.solve(room, dem, usual, el)
                p, f = price.best_fixed(room, dem, usual, el)
                rows.append({"elasticity": el, "load": load, "best_fixed_price": p, "fixed": f,
                             "dynamic": float(v[-1, room]), "gain_pct": 100 * (v[-1, room] / f - 1)})
        out[h] = {"usual": usual, "profile": prof.round(6).tolist(), "rooms": room, "rows": rows}
    return out


def main(folder):
    d = data.load(folder)
    e = shows.encode(d)
    save("audit.json", audit(d))
    save("shows.json", classifiers(e))
    v = shows.walk_forward(e, [data.day(x) for x in ("2016-04-01", "2016-07-01", "2016-10-01")], VAL[1])
    rho = shows.block_rho(v[v["arr"] <= VAL[1]])
    nt, tables, spread = night_tables(e, rho)
    nt["block_correlation"] = rho
    save("nights.json", nt)
    pd.concat([t.assign(hotel=h) for h, t in tables.items()]).round(3).to_csv(
        OUT / "night_table.csv", index=False, lineterminator="\n")
    pc, disp = pickup_check(d)
    save("pickup.json", {**pc, "dispersion": disp})
    save("last_room.json", last_room(d))
    save("replay.json", replays(d, e, spread, disp))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data")
