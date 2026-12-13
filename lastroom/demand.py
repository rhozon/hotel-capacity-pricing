"""How many more rooms will be asked for between today and each arrival date."""
from __future__ import annotations

import numpy as np
import pandas as pd

LOS = np.array([1, 2, 3, 4, 5, 6, 7, 10, 14])      # longer stays go to the nearest bucket
NCLASS = 5
MAXLEAD = 427


def los_bucket(nights: np.ndarray) -> np.ndarray:
    return np.abs(np.asarray(nights)[:, None] - LOS[None, :]).argmin(1)


def rate_edges(past: pd.DataFrame) -> np.ndarray:
    """Five price bands of equal size, from past bookings only."""
    return np.quantile(past.adr[past.adr > 0], np.arange(1, NCLASS) / NCLASS)


class Pickup:
    """Guests per arrival date, lead time, length of stay and price band.

    Counts only bookings that ended in a stay, so the forecast is net of cancellations. A date enters
    a forecast made on day t only if its arrival is before t.
    """

    def __init__(self, d: pd.DataFrame, edges: np.ndarray, ndays: int, t0: int):
        k = d[(d.show == 1) & (d.nights > 0) & (d.adr > 0)]
        c = np.searchsorted(edges, k.adr.to_numpy())
        n = np.zeros((ndays, MAXLEAD, len(LOS), NCLASS), dtype=np.float32)
        np.add.at(n, (k["arr"].to_numpy(), np.minimum(k.lead_time.to_numpy(), MAXLEAD - 1),
                      los_bucket(k.nights.to_numpy()), c), 1)
        self.cum = np.cumsum(n, axis=1)
        past = (k.book < t0).to_numpy()                  # band prices from before the first decision
        self.rate = np.array([k.adr[(c == j) & past].mean() for j in range(NCLASS)])

    def refs(self, t: int, a: int, kind: str) -> np.ndarray:
        if kind == "recent":
            back = a - 7 * np.arange(1, 80)
            return back[(back < t) & (back >= 0)][:8]
        r = a - 364 + 7 * np.arange(-2, 3)
        return r[(r < t) & (r >= 0)]

    def ahead(self, t: int, arrivals: np.ndarray, weight: float = 0.5) -> np.ndarray:
        """Expected guests still to book, from the start of day t. Shape (arrivals, LOS, band)."""
        out = np.zeros((len(arrivals), len(LOS), NCLASS))
        for i, a in enumerate(arrivals):
            h = min(a - t, MAXLEAD - 1)
            part = {k: self.cum[r, h].mean(0) for k in ("recent", "year")
                    if len(r := self.refs(t, a, k))}
            if len(part) == 2:
                out[i] = weight * part["year"] + (1 - weight) * part["recent"]
            elif part:
                out[i] = next(iter(part.values()))
        return out
