"""Doğrudan HERIDAL modelinin (ön eğitimsiz) ölçülen tam görüntü profiliyle ağ benzetimi -> results/direct.csv
Ön eğitimli modelin profiliyle (data/detector_profile.json) aynı senaryolar ve tohumlar, EİAK, orta kanal.
Doğrudan modelin profili results/detector/D6_direct_s{0,1,2}_tiled.json dosyalarından (üç eğitim tohumunun ortalaması) alınır."""
import json
from multiprocessing import Pool
import numpy as np
import pandas as pd
from config import RESULTS
import run_experiments as R
from run_experiments import ME, V4, job

SC = ["mesh_hetero", "chain_hetero", "mesh_40"]


def direct_profile():
    t = [json.load(open(RESULTS / "detector" / f"D6_direct_s{s}_tiled.json", encoding="utf-8"))["test"] for s in range(3)]
    return float(np.mean([x["R"] for x in t])), float(np.mean([x["fp_per_image"] for x in t]))


PD, FD = direct_profile()
_base = R.load_profile


def job_d(a):
    if a[2].split("|")[0] == "dogrudan":
        R.load_profile = lambda: dict(_base(), p_frame=PD, fp_frame=FD)
    try:
        return job(a)
    finally:
        R.load_profile = _base


if __name__ == "__main__":
    print("dogrudan profil: p_d=%.3f f=%.3f" % (PD, FD))
    J = [("det", c, f"{m}|x", ME, "orta", s) for c in SC for s in V4 for m in ("onegitim", "dogrudan")]
    with Pool(6) as p:
        rows = p.map(job_d, J, chunksize=1)
    d = pd.DataFrame(rows)
    d.to_csv(RESULTS / "direct.csv", index=False)
    d["model"] = d.variant.str.split("|").str[0]
    print(d.groupby(["scenario", "model"])[["found_victims", "delivery_ratio", "mean_latency_s", "packets_created", "buffer_drops"]].mean().round(3).to_string())
