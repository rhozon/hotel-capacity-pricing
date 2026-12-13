"""Build the replay inputs for one hotel: requests, show probabilities by day, demand to come."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import shows
from .control import Requests
from .data import LAST, day
from .demand import Pickup, rate_edges

T0 = day("2016-07-01")                        # first decision: one year of history behind it
W0 = day("2017-01-01")                        # nights scored
NS = LAST - W0 + 1
REFITS = [day(x) for x in ("2016-07-01", "2016-10-01", "2017-01-01", "2017-04-01", "2017-07-01")]


def daily_prob(e: pd.DataFrame, keep: pd.DataFrame, t0=T0, t1=LAST, refits=REFITS) -> np.ndarray:
    """P(show) of each kept booking on each day, from the last model fitted before that day."""
    s = shows.snapshots(e)
    out = np.zeros((len(keep), t1 - t0 + 1), dtype=np.float32)
    book, arr, gone = (keep[c].to_numpy() for c in ("book", "arr", "gone"))
    for i, r in enumerate(refits):
        end = refits[i + 1] if i + 1 < len(refits) else t1 + 1
        m = shows.fit(s[s["arr"] < r])
        for t in range(r, end):
            k = np.flatnonzero((book <= t) & (arr >= t) & (gone >= t))
            if not len(k):
                continue
            x = keep.iloc[k].copy()
            x["h"] = x["arr"] - t
            x["age"] = t - x.book
            out[k, t - t0] = m.predict_proba(x[shows.SAFE])[:, 1]
    return out


def requests(e: pd.DataFrame, hotel: str, w0=W0, ns=NS) -> tuple[Requests, pd.DataFrame]:
    k = e[(e.hotel == hotel) & (e.nights > 0) & (e["arr"] + e.nights > w0)].copy()
    k = k.sort_values(["book"], kind="stable").reset_index(drop=True)
    a = np.maximum(k["arr"].to_numpy() - w0, 0)
    b = np.minimum((k["arr"] + k.nights).to_numpy() - w0, ns)
    q = Requests(k.book.to_numpy(), a, b, k.gone.to_numpy(), k.show.to_numpy(),
                 k.adr.to_numpy().clip(0), k.adr.to_numpy() <= 0, None)
    return q, k


def pickup(d: pd.DataFrame, hotel: str, t0=T0) -> tuple[Pickup, np.ndarray]:
    g = d[d.hotel == hotel]
    edges = rate_edges(g[g.book < t0])
    return Pickup(g, edges, LAST + 1, t0), edges
