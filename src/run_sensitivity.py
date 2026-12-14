"""Duyarlılık taramaları güncel EİAK ve kanal açıkken (tohum 4000-4029): zor yanlış alarm varsayımları,
konum hatası, kanal şiddeti -> results/sensitivity.csv"""
from multiprocessing import Pool
import pandas as pd
from config import OFF, VV, RESULTS
from run_experiments import ME, V4, job

FA = {"yok": dict(OFF), "var": {}, "konum10": dict(gps_sigma=10.0), "sabit": dict(fa_rho=1.0), "tekrar": dict(fa_persist=0.5),
      "ucu": dict(gps_sigma=10.0, fa_rho=1.0, fa_persist=0.5), "ucu2": dict(gps_sigma=10.0, fa_rho=1.0, fa_persist=0.5, fpx=2.0),
      "yok_az": dict(OFF, fpx=0.1)}


def job2(a):
    exp, c, label, ov, ch, s = a
    ov = dict(ov); x = ov.pop("fpx", 1.0)
    if x == 1.0:
        return job((exp, c, label, ov, ch, s))
    import run_experiments as R
    base = R.load_profile
    R.load_profile = lambda: dict(base(), fp_frame=base()["fp_frame"] * x)
    try:
        return job((exp, c, label, ov, ch, s))
    finally:
        R.load_profile = base


if __name__ == "__main__":
    J = []
    for k, ov in FA.items():
        J += [("fa", "mesh_hetero", k, dict(ME, **ov), "orta", s) for s in V4]
    for c in ["mesh_hetero", "chain_hetero"]:
        for sg in [0, 5, 10, 15, 25]:
            for fl, ov in [("filtre", {}), ("ham", OFF)]:
                J += [("gps", c, f"{sg}|{fl}", dict(ME, gps_sigma=float(sg), **ov), "orta", s) for s in V4]
    for c in ["chain_hetero", "mesh_40", "U12"]:
        for v in ["EIAK", "AODV", "Melez+GB", "LECAR-A"]:
            for ch in ["hafif", "orta", "agir"]:
                J += [("kanal", c, f"{v}|{ch}", VV[v], ch, s) for s in V4]
    with Pool(6) as p:
        rows = p.map(job2, J, chunksize=1)
    d = pd.DataFrame(rows)
    d.to_csv(RESULTS / "sensitivity.csv", index=False)
    pd.set_option("display.width", 220)
    print(d.groupby(["exp", "scenario", "variant"], sort=False)[["found_victims", "delivery_ratio", "mean_latency_s", "packets_created", "buffer_drops"]].mean().round(3).to_string())
