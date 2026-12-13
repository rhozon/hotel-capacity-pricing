"""Booking control: who gets a room when the request arrives, and how far to sell past capacity."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from scipy.special import ndtr, ndtri

from .demand import LOS, NCLASS


def network_lp(left: np.ndarray, ahead: np.ndarray, rate: np.ndarray) -> tuple[np.ndarray, float]:
    """Deterministic linear program on the network of nights.

    left[s]: rooms not yet spoken for on night s. ahead[a, l, c]: expected guests to come.
    Returns the bid price of each night: what one more room that night would earn.
    """
    ns = len(left)
    a, l, c = np.nonzero(ahead > 1e-3)
    if not len(a):
        return np.zeros(ns), 0.0
    days = np.minimum(a + LOS[l], ns) - a
    var = np.repeat(np.arange(len(a)), days)
    night = np.concatenate([np.arange(x, x + n) for x, n in zip(a, days)])
    m = coo_matrix((np.ones(len(var)), (night, var)), shape=(ns, len(a))).tocsr()
    r = linprog(-rate[c] * days, A_ub=m, b_ub=np.maximum(left, 0),
                bounds=np.column_stack([np.zeros(len(a)), ahead[a, l, c]]), method="highs")
    return np.maximum(-r.ineqlin.marginals, 0), float(-r.fun)


def by_night(ahead: np.ndarray, ns: int) -> np.ndarray:
    """Guests to come per night and price band."""
    out = np.zeros((ns + LOS.max(), NCLASS))
    for j, n in enumerate(LOS):
        for k in range(n):
            out[k:k + len(ahead)] += ahead[:, j]
    return out[:ns]


def emsr_b(mean: np.ndarray, rate: np.ndarray, dispersion: float) -> np.ndarray:
    """EMSR-b protection levels (Belobaba). mean[s, c] with c ascending in rate.

    Returns protect[s, c]: rooms to hold back from band c for the dearer bands.
    """
    out = np.zeros_like(mean)
    for c in range(NCLASS - 1):
        up = mean[:, c + 1:]
        mu = up.sum(1)
        avg = np.where(mu > 0, (up * rate[c + 1:]).sum(1) / np.maximum(mu, 1e-9), rate[c + 1])
        z = ndtri(np.clip(1 - rate[c] / np.maximum(avg, rate[c] * 1.0001), 1e-6, 1 - 1e-6))
        out[:, c] = np.maximum(mu + z * np.sqrt(dispersion * mu), 0)
    return out


def overbook_ok(mu, sd, cap, rate, walk) -> np.ndarray:
    """Take one more room while its expected rate beats the expected cost of turning someone away."""
    full = 1 - ndtr((cap - 0.5 - mu) / np.maximum(sd, 1e-6))
    return full * (rate + walk) <= rate


def best_limit(cap: int, p: float, rate: float, walk: float, block: int = 1) -> int:
    """Static overbooking limit when guests come in blocks that show up or cancel together."""
    best, limit, n = -np.inf, cap, cap
    while n < 4 * cap:
        v = limit_value(n, cap, p, rate, walk, block)
        if v > best + 1e-9:
            best, limit = v, n
        elif n > limit + 40 * block:
            break
        n += 1
    return limit


def limit_value(n, cap, p, rate, walk, block=1) -> float:
    """Expected money when n rooms are booked: rate per guest housed minus the cost of each walk."""
    k = n // block
    q = np.zeros(k + 1)
    q[0] = 1.0
    for _ in range(k):
        q[1:] = q[1:] * (1 - p) + q[:-1] * p
        q[0] *= 1 - p
    s = np.arange(k + 1) * block
    rest = n - k * block
    walks = lambda x: rate * np.minimum(x, cap) - walk * np.maximum(x - cap, 0)
    return float((q * ((1 - p) * walks(s) + p * walks(s + rest))).sum())


@dataclass
class Requests:
    """Arrays for one hotel, sorted by booking day. Nights are indexed from the window's start."""
    book: np.ndarray
    a: np.ndarray
    b: np.ndarray                 # first and last+1 night inside the window
    gone: np.ndarray
    show: np.ndarray
    rate: np.ndarray
    house: np.ndarray             # zero-rate rooms, always accepted
    prob: np.ndarray              # prob[i, t - t0]: P(show) on day t


@dataclass
class Policy:
    name: str
    sell: str = "all"             # all | emsr | network
    over: str = "none"            # none | fixed | model
    fixed: float = 0.0


@dataclass
class Result:
    revenue: float = 0.0
    walked: float = 0.0
    sold: float = 0.0
    refused: int = 0
    taken: int = 0
    occ: np.ndarray = field(default=None, repr=False)
    money: np.ndarray = field(default=None, repr=False)
    accepted: np.ndarray = field(default=None, repr=False)


def replay(q: Requests, pol: Policy, cap: float, ns: int, t0: int, t1: int, w0: int,
           walk: float, bids: dict | None = None, phi: float = 1.0, forecast=None,
           rate_bands: np.ndarray | None = None, edges: np.ndarray | None = None,
           dispersion: float = 1.0, order: np.ndarray | None = None) -> Result:
    """Run the request stream day by day. Rooms already on the books at t0 stay in every policy.

    forecast(t) returns guests to come, shape (nights, LOS, band), from night max(t, w0) - w0.
    """
    n = len(q.book)
    acc = q.book < t0
    start = np.searchsorted(q.book, t0)
    gross = np.zeros(ns + 1)
    out = Result()
    for i in np.flatnonzero(acc & (q.gone >= t0)):
        gross[q.a[i]:q.b[i]] += 1
    leave: dict[int, list] = {}
    for i in np.flatnonzero(acc & (q.gone >= t0) & (q.gone < 10**6)):
        leave.setdefault(int(q.gone[i]), []).append(i)
    pos = start
    need = pol.sell != "all" or pol.over == "model"
    for t in range(t0, t1 + 1):
        for i in leave.pop(t, ()):                      # cancelled today: rooms come back
            gross[q.a[i]:q.b[i]] -= 1
        end = pos
        while end < n and q.book[end] == t:
            end += 1
        if end == pos:
            continue
        j = np.arange(pos, end) if order is None else pos + np.argsort(order[pos:end])
        pos = end
        first = max(t - w0, 0)
        if need:
            live = np.flatnonzero(acc & (q.gone > t) & (q.b > first) & (q.book < t))
            pr = np.where(q.a[live] + w0 < t, q.show[live], q.prob[live, t - t0])
            mu, var = np.zeros(ns + 1), np.zeros(ns + 1)
            for arr, v in ((mu, pr), (var, pr * (1 - pr))):
                np.add.at(arr, q.a[live], v)
                np.add.at(arr, q.b[live], -v)
            mu, var = np.cumsum(mu)[:ns], np.cumsum(var)[:ns]
        if pol.sell == "network":
            fc = forecast(t)
            bid = np.zeros(ns)
            bid[first:], _ = network_lp(cap - mu[first:], fc, rate_bands)
        elif pol.sell == "emsr":
            fc = forecast(t)
            hold = np.zeros((ns, NCLASS))
            hold[first:] = emsr_b(by_night(fc, ns - first), rate_bands, dispersion)
        for i in j:
            s = slice(q.a[i], q.b[i])
            r = q.rate[i]
            ok = True
            if not q.house[i]:
                if pol.over == "none":
                    ok = bool((gross[s] + 1 <= cap).all())
                elif pol.over == "fixed":
                    ok = bool((gross[s] + 1 <= cap * (1 + pol.fixed)).all())
                else:
                    ok = bool(overbook_ok(mu[s], np.sqrt(phi * np.maximum(var[s], 0)), cap, r, walk).all())
                if ok and pol.sell == "network":
                    ok = r * (q.b[i] - q.a[i]) >= bid[s].sum() - 1e-9
                elif ok and pol.sell == "emsr":
                    c = int(np.searchsorted(edges, r))
                    ok = bool((cap - mu[s] - hold[s, c] >= 1).all())
            if ok:
                acc[i] = True
                out.taken += 1
                if q.gone[i] > t:                       # a booking cancelled the same day holds nothing
                    gross[s] += 1
                    if need:
                        p = q.prob[i, t - t0]
                        mu[s] += p
                        var[s] += p * (1 - p)
                    if q.gone[i] < 10**6:
                        leave.setdefault(int(q.gone[i]), []).append(i)
            else:
                out.refused += 1
    return settle(q, acc, cap, ns, walk, out)


def settle(q: Requests, acc, cap, ns, walk, out: Result) -> Result:
    occ, money = np.zeros(ns), np.zeros(ns)
    for i in np.flatnonzero(acc & (q.show == 1)):
        occ[q.a[i]:q.b[i]] += 1
        money[q.a[i]:q.b[i]] += q.rate[i]
    over = np.maximum(occ - cap, 0)
    mean = np.divide(money, occ, out=np.zeros(ns), where=occ > 0)
    out.walked = float(over.sum())
    out.sold = float((occ - over).sum())
    out.money = money - over * (mean + walk)             # a walked guest pays nothing
    out.revenue = float(out.money.sum())
    out.occ, out.accepted = occ, acc
    return out


def hindsight(q: Requests, t0: int, cap: float, ns: int) -> float:
    """Best revenue with every request, cancellation and no-show known in advance (an upper bound)."""
    held = (q.book < t0) | q.house
    fixed, base = np.zeros(ns), 0.0
    for i in np.flatnonzero(held & (q.show == 1)):
        fixed[q.a[i]:q.b[i]] += 1
        base += q.rate[i] * (q.b[i] - q.a[i])
    c = np.flatnonzero(~held & (q.show == 1))
    days = q.b[c] - q.a[c]
    var = np.repeat(np.arange(len(c)), days)
    night = np.concatenate([np.arange(x, y) for x, y in zip(q.a[c], q.b[c])])
    m = coo_matrix((np.ones(len(var)), (night, var)), shape=(ns, len(c))).tocsr()
    r = linprog(-q.rate[c] * days, A_ub=m, b_ub=np.maximum(cap - fixed, 0), bounds=(0, 1), method="highs")
    return base - r.fun
