"""Will a booking on the books turn into a guest? P(show | still booked h days before arrival)."""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import log_loss, roc_auc_score

HORIZONS = (0, 1, 3, 7, 14, 30, 60, 90, 150)
CAT = ["hotel", "market_segment", "distribution_channel", "deposit_type", "customer_type",
       "reserved_room_type", "agent_top"]
NUM = ["h", "lead_time", "age", "nights", "adults", "adr", "is_repeated_guest",
       "previous_cancellations", "previous_bookings_not_canceled", "month", "dow", "block_size"]
SAFE = CAT + NUM
# Filled in or updated at check-in, so they describe the outcome and not the booking.
LEAKY = ["country_top", "required_car_parking_spaces", "total_of_special_requests",
         "booking_changes", "room_changed"]


def encode(d: pd.DataFrame, known_by: int = 366) -> pd.DataFrame:
    """Categories for the model. The list of large agents comes from bookings made before known_by."""
    d = d.copy()
    past = d[d.book < known_by]
    for col, src, k in (("agent_top", "agent", 30), ("country_top", "country", 20)):
        top = past[src].value_counts().index[:k]
        d[col] = d[src].where(d[src].isin(top), "other")
    d["room_changed"] = (d.reserved_room_type != d.assigned_room_type).astype(int)
    for c in CAT + ["country_top"]:
        d[c] = d[c].astype(str).astype("category")
    return d


def snapshots(d: pd.DataFrame, horizons=HORIZONS) -> pd.DataFrame:
    """One row per booking and horizon at which it was still alive."""
    out = []
    for h in horizons:
        s = d[(d.lead_time >= h) & (d.gone > d["arr"] - h)].copy()
        s["h"] = h
        s["age"] = s.lead_time - h
        s["day"] = s["arr"] - h
        out.append(s)
    return pd.concat(out, ignore_index=True)


def fit(train: pd.DataFrame, features=SAFE, seed: int = 0) -> lgb.LGBMClassifier:
    m = lgb.LGBMClassifier(n_estimators=300, learning_rate=0.05, num_leaves=31,
                           min_child_samples=200, subsample=0.8, subsample_freq=1,
                           colsample_bytree=0.8, random_state=seed, n_jobs=-1, verbose=-1,
                           deterministic=True, force_row_wise=True)
    return m.fit(train[list(features)], train.show)


def table_rate(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    """What a revenue manager keeps in a spreadsheet: past show rate by horizon, segment, deposit."""
    keys = ["hotel", "h", "market_segment", "deposit_type"]
    g = train.groupby(keys, observed=True).show.agg(["sum", "size"])
    base = train.groupby(["hotel", "h"], observed=True).show.mean().rename("base")
    t = test[keys].merge(g.reset_index(), on=keys, how="left").merge(
        base.reset_index(), on=["hotel", "h"], how="left")
    n = t["size"].fillna(0).to_numpy()
    b = t["base"].to_numpy(dtype=float)
    return (t["sum"].fillna(0).to_numpy() + 20 * b) / (n + 20)


def walk_forward(d: pd.DataFrame, refits, until: int, horizons=HORIZONS,
                 features=SAFE, first_arrival: int = 0) -> pd.DataFrame:
    """Predict each snapshot with the last model fitted before it, on arrivals already over."""
    s = snapshots(d, horizons)
    parts = []
    for i, r in enumerate(refits):
        end = refits[i + 1] if i + 1 < len(refits) else until + 1
        test = s[(s.day >= r) & (s.day < end) & (s["arr"] >= first_arrival)].copy()
        train = s[s["arr"] < r]
        if test.empty:
            continue
        test["p"] = fit(train, features).predict_proba(test[list(features)])[:, 1]
        test["p_table"] = table_rate(train, test)
        parts.append(test)
    return pd.concat(parts, ignore_index=True)


def score(s: pd.DataFrame, col: str) -> dict:
    p = s[col].clip(1e-4, 1 - 1e-4)
    return {"auc": float(roc_auc_score(s.show, p)), "logloss": float(log_loss(s.show, p)),
            "n": int(len(s))}


def block_rho(s: pd.DataFrame, col: str = "p") -> float:
    """Correlation of surprises between two bookings of the same block."""
    z = ((s.show - s[col]) / np.sqrt((s[col] * (1 - s[col])).clip(1e-3))).clip(-10, 10)
    g = pd.DataFrame({"b": s.block.to_numpy(), "h": s.h.to_numpy(), "z": z.to_numpy()})
    a = g.groupby(["b", "h"]).z.agg(["sum", "size", lambda x: (x**2).sum()])
    a.columns = ["s", "n", "ss"]
    a = a[a.n > 1]
    w = 1 / (a.n - 1)                                   # large blocks must not dominate
    num = ((a.s**2 - a.ss) * w).sum()
    return float(np.clip(num / (a.n * (a.n - 1) * w).sum(), 0, 1))


def count_sd(p: np.ndarray, block: np.ndarray, rho: float) -> float:
    """Standard deviation of the number of guests when blocks cancel together."""
    v = p * (1 - p)
    sd = np.sqrt(v)
    _, inv = np.unique(block, return_inverse=True)
    both = np.bincount(inv, sd) ** 2
    own = np.bincount(inv, v)
    return float(np.sqrt(v.sum() + rho * (both - own).sum()))
