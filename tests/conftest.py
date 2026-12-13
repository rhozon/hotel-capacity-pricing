import numpy as np
import pandas as pd
import pytest

from lastroom import data


def raw(n=4000, seed=0, hotel="City Hotel"):
    g = np.random.default_rng(seed)
    arr = data.DAY0 + pd.to_timedelta(g.integers(0, 790, n), unit="D")
    lead = g.gamma(1, 60, n).astype(int)
    seg = g.choice(["Online TA", "Groups", "Direct"], n, p=[.5, .25, .25])
    cancel = g.random(n) < np.where(seg == "Groups", .6, .25)
    left = (g.random(n) * lead).astype(int)
    k = g.integers(1, 8, n)
    status = np.where(cancel, arr - pd.to_timedelta(left, unit="D"), arr + pd.to_timedelta(k, unit="D"))
    return pd.DataFrame({
        "hotel": hotel, "is_canceled": cancel.astype(int), "lead_time": lead,
        "arrival_date_year": arr.year, "arrival_date_month": arr.strftime("%B"),
        "arrival_date_day_of_month": arr.day, "stays_in_weekend_nights": 0, "stays_in_week_nights": k,
        "adults": 2, "country": np.where(cancel, "PRT", "GBR"), "market_segment": seg,
        "distribution_channel": "TA/TO", "is_repeated_guest": 0, "previous_cancellations": 0,
        "previous_bookings_not_canceled": 0, "reserved_room_type": "A", "assigned_room_type": "A",
        "booking_changes": 0, "deposit_type": "No Deposit", "agent": g.integers(1, 5, n).astype(str),
        "company": "NULL", "customer_type": "Transient", "adr": g.gamma(9, 12, n).round(2),
        "required_car_parking_spaces": 0, "total_of_special_requests": 0,
        "reservation_status": np.where(cancel, "Canceled", "Check-Out"),
        "reservation_status_date": pd.to_datetime(status).strftime("%Y-%m-%d")})


@pytest.fixture(scope="session")
def world():
    return data.prepare(raw())
