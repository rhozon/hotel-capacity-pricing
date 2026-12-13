"""From booking probabilities to a night: how many rooms on the books will be slept in."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .shows import count_sd

Z90 = 1.6448536


def on_hand(d: pd.DataFrame, night: int, t: int) -> pd.DataFrame:
    """Bookings alive at the end of day t that cover the night and had not yet arrived."""
    return d[(d.book <= t) & (d.gone > t) & (d["arr"] > t) & (d["arr"] <= night) & (d["arr"] + d.nights > night)]


def table(k: pd.DataFrame, prob: np.ndarray, t0: int, nights, horizons, rho: float,
          table_p=None) -> pd.DataFrame:
    """Predicted and actual guests among the rooms on hand, per night and horizon."""
    book, gone, arr = k.book.to_numpy(), k.gone.to_numpy(), k["arr"].to_numpy()
    end, show, block = arr + k.nights.to_numpy(), k.show.to_numpy(), k.block.to_numpy()
    rows = []
    for s in nights:
        cover = (arr <= s) & (end > s)
        for h in horizons:
            t = s - h
            i = np.flatnonzero(cover & (book <= t) & (gone > t) & (arr > t))
            if t < t0 or not len(i):
                continue
            p = prob[i, t - t0]
            rows.append((s, h, len(i), show[i].sum(), p.sum(), np.sqrt((p * (1 - p)).sum()),
                         count_sd(p, block[i], rho)))
    return pd.DataFrame(rows, columns=["night", "h", "gross", "actual", "mean", "sd_ind", "sd_block"])


def coverage(t: pd.DataFrame, sd: str, scale: float = 1.0) -> float:
    return float((np.abs(t.actual - t["mean"]) <= Z90 * scale * t[sd] + 0.5).mean())


def inflation(t: pd.DataFrame) -> float:
    """Variance of the count over what independent bookings would give."""
    return float((((t.actual - t["mean"]) ** 2).sum()) / (t.sd_ind**2).sum())
