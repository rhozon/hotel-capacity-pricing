import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from lastroom import control, data, demand, nights, price, setup, shows
from lastroom.control import Policy, Requests

ROOT = Path(__file__).resolve().parents[1]


def req(book, a, b, rate, gone=None, show=None, prob=1.0, t1=50):
    n = len(book)
    gone = np.full(n, 10**6) if gone is None else np.array(gone)
    show = (gone == 10**6).astype(int) if show is None else np.array(show)
    return Requests(np.array(book), np.array(a), np.array(b), gone, show, np.array(rate, float),
                    np.zeros(n, bool), np.full((n, t1 + 1), prob))


def run(q, pol, cap, ns=5, walk=100.0, **k):
    return control.replay(q, pol, cap, ns, 0, 20, 21, walk, **k)


# data
def test_dates_and_states(world):
    assert (world.book == world["arr"] - world.lead_time).all()
    assert (world[world.is_canceled == 1].gone <= world[world.is_canceled == 1]["arr"]).all()
    assert (world[world.show == 1].gone == 10**6).all()


def test_occupancy_counts_every_night(world):
    o = world[(world.show == 1)]
    brute = np.zeros(data.LAST + 1)
    for a, n in zip(o["arr"], o.nights):
        brute[a:a + n] += 1
    assert np.allclose(data.occupancy(world), brute)


def test_ceiling_finds_a_wall():
    occ = np.minimum(np.random.default_rng(0).normal(95, 10, 2000).astype(int), 100)
    c = data.ceiling(occ)
    assert c["max"] == 100 and c["q99"] == 100 and c["nights_within_2pct"] > 500


def test_books_peak_by_hand(world):
    k = world.iloc[:3].copy()
    k["arr"], k["nights"], k["book"], k["gone"] = 450, 2, [400, 420, 440], [430, 10**6, 10**6]
    assert data.books_peak(k, [449, 450, 451]).tolist() == [0, 2, 2]


# show model
def test_snapshots_keep_only_live_bookings(world):
    s = shows.snapshots(shows.encode(world), (0, 7, 30))
    assert (s.book <= s.day).all() and (s.gone > s.day).all()


def test_walk_forward_never_sees_the_future(world):
    e = shows.encode(world)
    r, until = [400, 500], 600
    a = shows.walk_forward(e, r, until, (0, 7, 30))
    f = e.copy()
    late = f["arr"] >= 500
    f.loc[late, "show"] = 1 - f.loc[late, "show"]        # rewrite outcomes after the last refit
    b = shows.walk_forward(f, r, until, (0, 7, 30))
    assert len(a) == len(b) and np.allclose(a.p, b.p)


def test_daily_probabilities_use_past_models_only(world):
    e = shows.encode(world)
    k = e[e["arr"] >= 450].reset_index(drop=True)
    a = setup.daily_prob(e, k, 400, 520, [400, 460])
    f = e.copy()
    late = f["arr"] >= 400
    f.loc[late, "show"] = 1 - f.loc[late, "show"]
    b = setup.daily_prob(f, k, 400, 520, [400, 460])
    assert np.allclose(a[:, :60], b[:, :60]) and not np.allclose(a[:, 60:], b[:, 60:])


def test_large_agents_are_listed_from_the_past(world):
    e = shows.encode(world, known_by=300)
    f = world.copy()
    f.loc[f.book >= 300, "agent"] = "new"
    assert "new" not in set(shows.encode(f, known_by=300).agent_top)
    assert len(e) == len(world)


def test_block_spread():
    p = np.full(40, .7)
    ind = np.sqrt(40 * .21)
    assert shows.count_sd(p, np.arange(40), .9) == pytest.approx(ind)
    assert shows.count_sd(p, np.zeros(40), 1.0) == pytest.approx(40 * np.sqrt(.21))
    assert ind < shows.count_sd(p, np.arange(40) // 10, .5) < 40 * np.sqrt(.21)


def test_block_correlation_recovered(world):
    g = np.random.default_rng(3)
    b = np.repeat(np.arange(4000), 4)
    same = g.random(4000)[b] < .5
    show = np.where(g.random(16000) < np.sqrt(.6), same, g.random(16000) < .5).astype(int)
    import pandas as pd
    s = pd.DataFrame({"show": show, "p": .5, "block": b, "h": 7})
    assert shows.block_rho(s) == pytest.approx(.6, abs=.04)


def test_inflation_is_one_when_independent():
    import pandas as pd
    g = np.random.default_rng(0)
    t = pd.DataFrame({"actual": g.binomial(100, .8, 5000), "mean": 80.0, "sd_ind": 4.0})
    assert nights.inflation(t) == pytest.approx(1, abs=.06)
    assert nights.coverage(t, "sd_ind") == pytest.approx(.91, abs=.03)


# demand to come
def test_pickup_uses_finished_arrivals_only(world):
    edges = demand.rate_edges(world)
    a = demand.Pickup(world, edges, data.LAST + 1, 366).ahead(450, np.arange(450, 500))
    f = world[(world["arr"] < 450)]
    b = demand.Pickup(f, edges, data.LAST + 1, 366).ahead(450, np.arange(450, 500))
    assert np.allclose(a, b)


def test_by_night_spreads_stays():
    ahead = np.zeros((6, len(demand.LOS), demand.NCLASS))
    ahead[1, 2, 0] = 5                                   # three nights from day 1
    assert control.by_night(ahead, 6)[:, 0].tolist() == [0, 5, 5, 5, 0, 0]


# control
def test_network_bid_price_is_the_marginal_room():
    rate = np.array([50., 60, 80, 100, 200])
    ahead = np.zeros((3, len(demand.LOS), 5))
    ahead[1, 0, 4], ahead[1, 0, 0] = 3, 10
    bid, v = control.network_lp(np.array([10., 5, 10]), ahead, rate)
    assert bid.tolist() == pytest.approx([0, 50, 0]) and v == pytest.approx(3 * 200 + 2 * 50)
    _, more = control.network_lp(np.array([10., 6, 10]), ahead, rate)
    assert more - v == pytest.approx(bid[1])


def test_emsr_b_two_bands_is_littlewood():
    from scipy.stats import norm
    rate = np.array([60., 60, 60, 60, 100])
    mean = np.array([[0, 0, 0, 0, 30.]])
    out = control.emsr_b(mean, rate, 1.0)
    assert out[0, 3] == pytest.approx(30 + norm.ppf(.4) * np.sqrt(30))
    assert out[0, 4] == 0


def test_no_overbooking_never_exceeds_the_books():
    q = req([1, 2, 3], [0, 0, 0], [2, 2, 2], [50, 60, 70])
    r = run(q, Policy("x"), 2)
    assert r.refused == 1 and r.walked == 0 and r.revenue == 220


def test_cancelled_room_is_sold_again():
    q = req([1, 2, 4], [0, 0, 0], [1, 1, 1], [50, 60, 70], gone=[3, 10**6, 10**6])
    assert run(q, Policy("x"), 1).revenue == 70          # second refused, third takes the freed room


def test_walked_guest_costs_and_pays_nothing():
    q = req([1, 2], [0, 0], [1, 1], [100, 100])
    r = run(q, Policy("x", over="fixed", fixed=1.0), 1, walk=150)
    assert r.walked == 1 and r.revenue == pytest.approx(100 - 150)


def test_model_overbooks_more_when_walking_is_cheap():
    n = 60
    q = req(list(range(1, 11)) * 6, [0] * n, [1] * n, [100] * n, prob=.7)
    q.book.sort()
    cheap = run(q, Policy("x", over="model"), 20, walk=10)
    dear = run(q, Policy("x", over="model"), 20, walk=1000)
    assert cheap.taken > dear.taken >= 20


def test_hindsight_is_an_upper_bound():
    g = np.random.default_rng(0)
    n = 300
    a = g.integers(0, 4, n)
    gone = np.where(g.random(n) < .3, 20, 10**6)
    q = req(np.sort(g.integers(0, 20, n)), a, np.minimum(a + g.integers(1, 4, n), 5), g.gamma(9, 12, n), gone=gone)
    top = control.hindsight(q, 0, 30, 5)
    for p in (Policy("a"), Policy("b", over="fixed", fixed=.1), Policy("c", over="model")):
        assert run(q, p, 30).revenue <= top + 1e-6


def test_best_limit():
    assert control.best_limit(100, 1.0, 100, 100) == 100
    a, b = control.best_limit(100, .8, 100, 100), control.best_limit(100, .8, 100, 400)
    assert 100 < b < a < 135
    assert control.best_limit(100, .8, 100, 400, 10) < b     # blocks call for caution


def test_limit_value_matches_simulation():
    g = np.random.default_rng(1)
    s = g.binomial(11, .8, 400000) * 10 + 5 * (g.random(400000) < .8)
    sim = (100 * np.minimum(s, 100) - 200 * np.maximum(s - 100, 0)).mean()
    assert control.limit_value(115, 100, .8, 100, 200, 10) == pytest.approx(sim, rel=.002)


# last room
def test_price_rises_as_rooms_run_out():
    v, p = price.solve(10, np.full(30, .5), 100, 1.5)
    assert (np.diff(p[20, 1:]) < 0).all()                 # fewer rooms, dearer
    assert (np.diff(p[:, 3]) > 0).all()                   # more time left, dearer
    assert p.min(initial=1e9, where=~np.eye(1, 11, 0, dtype=bool)) >= 100 / 1.5 - 1e-9


def test_dynamic_beats_best_fixed_and_not_by_magic():
    dem = np.full(30, 1.)
    v, _ = price.solve(20, dem, 100, 2.0)
    _, f = price.best_fixed(20, dem, 100, 2.0)
    assert f < v[-1, 20] < 1.15 * f


def test_fixed_price_value_matches_simulation():
    g = np.random.default_rng(0)
    s = np.minimum(g.poisson(25 * np.exp(-1.5 * .2), 400000), 20).mean() * 120
    assert price.fixed_price_value(20, np.full(5, 5.), 100, 1.5, 120) == pytest.approx(s, rel=.002)


# the page
@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_page_matches_python():
    js = ("const L=require('./app/core.js');const d=Array(40).fill(0.7);const s=L.solve(12,d,110,1.7);"
          "console.log(JSON.stringify([L.limitValue(115,100,.8,100,200,10),L.bestLimit(100,.85,100,250,5),"
          "s.value[39][12],s.price[25][3],s.price[0][1]]))")
    out = json.loads(subprocess.run(["node", "-e", js], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
    v, p = price.solve(12, np.full(40, .7), 110, 1.7)
    ref = [control.limit_value(115, 100, .8, 100, 200, 10), control.best_limit(100, .85, 100, 250, 5),
           v[39, 12], p[25, 3], p[0, 1]]
    assert out == pytest.approx(ref, rel=1e-9)


def test_page_data_matches_results():
    page = json.loads((ROOT / "app/data.json").read_text(encoding="utf8"))
    rep = json.loads((ROOT / "results/replay.json").read_text(encoding="utf8"))
    for a, b in zip(page["grid"], rep["grid"]):
        assert (a["h"], a["f"], a["w"]) == (b["hotel"], b["x"], b["walk"])
        for k, v in b["policies"].items():
            assert a["r"][k][0] == round(v["revenue"]) <= a["best"] + 1


def test_decisions_do_not_depend_on_later_outcomes():
    g = np.random.default_rng(5)
    n = 200
    book = np.sort(g.integers(0, 20, n))
    a = g.integers(0, 4, n)
    gone = np.where(g.random(n) < .3, 15, 10**6)
    gone = np.maximum(gone, book + 1)
    args = (book, a, np.minimum(a + 2, 5), g.gamma(9, 12, n))
    x = run(req(*args, gone=gone, prob=.8), Policy("m", over="model"), 20)
    later = np.where(gone >= 12, 10**6, gone)            # everyone cancelling from day 12 on now stays
    y = run(req(*args, gone=later, prob=.8), Policy("m", over="model"), 20)
    early = book < 12
    assert (x.accepted[early] == y.accepted[early]).all()
    assert 0 < x.accepted[early].sum() < early.sum()
