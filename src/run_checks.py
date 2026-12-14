"""Doygun zincirde kayıp nedeni; AODV yol ömrü 3 s ile nihai tohumlar -> results/checks.csv"""
from multiprocessing import Pool
import pandas as pd
from config import CASE, CH, FAIR, VV, RESULTS, weights, load_profile
from run_experiments import ME, MAIN, V4
from netsim35 import Cfg35, Sim35


def job(a):
    exp, c, label, ov, ch, s = a
    prof = load_profile()
    kw = dict(CASE[c]); kw.update(FAIR); kw.update(weights()); kw.update(ov); kw.update(CH[ch])
    sim = Sim35(Cfg35(p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw), s)
    r = sim.run()
    r["total_kb"] = r["data_kb"] + r["ctrl_kb"]
    r["chan_drops"] = sim.chan_drops
    return dict(exp=exp, scenario=c, variant=label, seed=s, **{k: float(x) for k, x in r.items()})


if __name__ == "__main__":
    J = []
    V = {"EIAK": ME, "kapi_hep": dict(ME, x_gate_w=0), "kapisiz": dict(ME, x_gate=False, x_gate_w=0),
         "LECAR-A": VV["LECAR-A"], "AODV": VV["AODV"]}
    for c in ["chain_hetero", "mesh_40", "U12", "U20w"]:
        J += [("doygun_tani", c, k, ov, "doygun", s) for k, ov in V.items() for s in V4]
    for c in MAIN:
        J += [("aodv3", c, "AODV|3", dict(VV["AODV"], route_ttl=3), "orta", s) for s in V4]
    with Pool(8) as p:
        rows = p.map(job, J, chunksize=1)
    d = pd.DataFrame(rows)
    d.to_csv(RESULTS / "checks.csv", index=False)
    print(d.groupby(["exp", "scenario", "variant"], sort=False)[["delivery_ratio", "mean_latency_s", "total_kb", "chan_drops"]].mean().round(3).to_string())
