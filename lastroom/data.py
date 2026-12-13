"""Bookings as integer arrays. Day 0 is 1 July 2015, the first arrival date in the file."""
from __future__ import annotations

import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

URL = ("https://raw.githubusercontent.com/rfordatascience/tidytuesday/main/data/2020/"
       "2020-02-11/hotels.csv")
DAY0 = pd.Timestamp("2015-07-01")
LAST = (pd.Timestamp("2017-08-31") - DAY0).days      # last arrival date in the file
HOTELS = ("City Hotel", "Resort Hotel")
BLOCK = ["hotel", "book", "arr", "nights", "market_segment", "deposit_type", "agent", "company"]


def day(s: str) -> int:
    return (pd.Timestamp(s) - DAY0).days


def download(folder: str | Path) -> Path:
    path = Path(folder) / "hotel_bookings.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(URL, path)
    return path


def prepare(raw: pd.DataFrame) -> pd.DataFrame:
    d = raw.copy()
    arr = pd.to_datetime(d.arrival_date_year.astype(str) + "-" + d.arrival_date_month + "-"
                         + d.arrival_date_day_of_month.astype(str), format="%Y-%B-%d")
    d["arr"] = (arr - DAY0).dt.days
    d["dow"] = arr.dt.dayofweek
    d["month"] = arr.dt.month
    d["nights"] = d.stays_in_weekend_nights + d.stays_in_week_nights
    d["book"] = d["arr"] - d.lead_time
    status = (pd.to_datetime(d.reservation_status_date) - DAY0).dt.days
    d["show"] = (d.reservation_status == "Check-Out").astype(int)
    # Day a cancelled booking leaves the books. Anything else stays until arrival.
    d["gone"] = np.where(d.reservation_status == "Canceled", status, 10**6)
    d["block"] = d.groupby(BLOCK, sort=False).ngroup()
    d["block_size"] = d.groupby("block")["arr"].transform("size")
    return d


def load(folder: str | Path) -> pd.DataFrame:
    raw = pd.read_csv(Path(folder) / "hotel_bookings.csv", keep_default_na=False, low_memory=False)
    return prepare(raw)


def occupancy(d: pd.DataFrame, ndays: int = LAST + 1) -> np.ndarray:
    """Rooms slept in on each night."""
    o = d[(d.show == 1) & (d.nights > 0)]
    diff = np.zeros(ndays + 100)
    np.add.at(diff, np.minimum(o["arr"].to_numpy(), ndays), 1)
    np.add.at(diff, np.minimum((o["arr"] + o.nights).to_numpy(), ndays), -1)
    return np.cumsum(diff)[:ndays]


def ceiling(occ: np.ndarray) -> dict:
    """The physical capacity shows up as a wall: many nights just under the maximum, none above."""
    top = int(occ.max())
    cap = int(np.quantile(occ, 0.99))
    return {"max": top, "q99": cap, "nights_within_2pct": int((occ >= 0.98 * cap).sum()),
            "nights": int(len(occ))}


def books_peak(d: pd.DataFrame, nights, back: int = 400) -> np.ndarray:
    """Most rooms on the books for each night on any day up to the night itself."""
    g = d[d.nights > 0]
    a, b = g["arr"].to_numpy(), (g["arr"] + g.nights).to_numpy()
    book, gone = g.book.to_numpy(), g.gone.to_numpy()
    out = []
    for s in nights:
        c = (a <= s) & (b > s)
        diff = np.zeros(back + 2)
        np.add.at(diff, np.maximum(book[c] - (s - back), 0), 1)
        np.add.at(diff, np.clip(gone[c] - (s - back), 0, back + 1), -1)
        out.append(np.cumsum(diff)[:back + 1].max())
    return np.array(out)
