"""Price of a room when few are left: the dynamic program of Gallego and van Ryzin (1994).

The bookings hold only prices that were accepted, so they do not identify how demand reacts to
price. The elasticity here is an input chosen by the reader, not an estimate.
"""
from __future__ import annotations

import numpy as np


def solve(rooms: int, demand: np.ndarray, usual: float, elasticity: float, steps: int = 20):
    """Value and best price by days to go and rooms left.

    demand[d]: rooms asked for at the usual price, d days before arrival. Willingness to pay is
    exponential with the given elasticity at the usual price, so the best price is a constant
    markup plus the value of keeping the room.
    Returns value[d, n] and price[d, n] at the start of day d, d = 0 the arrival day.
    """
    theta = usual / elasticity
    value = np.zeros(rooms + 1)
    v_out = np.zeros((len(demand), rooms + 1))
    p_out = np.zeros((len(demand), rooms + 1))
    for d, lam in enumerate(demand):
        k = max(steps, int(np.ceil(lam * np.exp(elasticity) * 2)))
        for _ in range(k):
            keep = value[1:] - value[:-1]                 # what the room earns if kept
            p = theta + keep
            buy = lam / k * np.exp(-(p - usual) / theta)
            value = value.copy()
            value[1:] += buy * (p - keep)
        keep = np.diff(value)
        p_out[d, 1:] = theta + keep
        v_out[d] = value
    return v_out, p_out


def fixed_price_value(rooms: int, demand: np.ndarray, usual: float, elasticity: float,
                      price: float) -> float:
    """Expected revenue of one price held to the end (Poisson demand, sales capped at rooms)."""
    from scipy.stats import poisson
    m = demand.sum() * np.exp(-elasticity * (price / usual - 1))
    n = np.arange(rooms)
    return float(price * (rooms - ((rooms - n) * poisson.pmf(n, m)).sum()))


def best_fixed(rooms: int, demand: np.ndarray, usual: float, elasticity: float) -> tuple[float, float]:
    grid = usual * np.linspace(0.3, 4, 371)
    v = [fixed_price_value(rooms, demand, usual, elasticity, p) for p in grid]
    i = int(np.argmax(v))
    return float(grid[i]), float(v[i])
