"""Compact file for the page. Usage: python -m scripts.export_app <data folder>"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lastroom import data, setup
from scripts.run_sections import OUT

APP = OUT.parent / "app"


def main(folder):
    d = data.load(folder)
    t = pd.read_csv(OUT / "night_table.csv")
    spread = json.loads((OUT / "nights.json").read_text())
    rep = json.loads((OUT / "replay.json").read_text())
    last = json.loads((OUT / "last_room.json").read_text())
    out = {"day0": str((data.DAY0 + pd.Timedelta(days=setup.W0)).date()), "hotels": {}}
    for h in data.HOTELS:
        g = d[(d.hotel == h) & (d.show == 1) & (d.nights > 0)]
        occ = data.occupancy(d[d.hotel == h])
        a, b = g["arr"].to_numpy(), (g["arr"] + g.nights).to_numpy()
        sc = np.sqrt(spread[h]["spread_validation"])
        nights = []
        for s, x in t[t.hotel == h].groupby("night"):
            pts = []
            for r in x.sort_values("h", ascending=False).itertuples():
                house = int(((a <= s - r.h) & (b > s)).sum())
                pts.append([r.h, r.gross + house, round(r.mean + house, 1), round(1.645 * sc * r.sd_ind, 1),
                            r.actual + house])
            nights.append({"n": int(s - setup.W0), "occ": int(occ[s]), "p": pts})
        prof = last[h]["profile"]
        out["hotels"][h] = {"capacity": rep["hotels"][h]["capacity"], "rate": round(rep["hotels"][h]["rate"], 1),
                            "usual": round(last[h]["usual"], 1), "profile": prof, "nights": nights}
    grid = []
    for g in rep["grid"]:
        best = rep["best_possible"][g["hotel"]][str(g["x"])]
        grid.append({"h": g["hotel"], "f": g["x"], "w": g["walk"], "cap": best["capacity"],
                     "best": round(best["best_possible"]),
                     "r": {k: [round(v["revenue"]), round(v["occupancy"], 4), round(v["walked"]), v["refused"],
                               *([round(x, 4) for x in v["gain"]] if "gain" in v else [0, 0, 0])]
                           for k, v in g["policies"].items()}})
    out["grid"] = grid
    APP.mkdir(exist_ok=True)
    (APP / "data.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data")
