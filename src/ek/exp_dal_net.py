"""dallanma ve ayrı zincir yapılarında haberleşme başarımı.
Röleler net_deploy.py'nin kuralıyla (relays(d) = ceil(max(d-60,0)/360)) hatlar üzerine eşit aralıkla yerleştirilir.
Her hedefin en yakınındaki son röle kaynaktır; ısınmadan (t_warm) sonra saniyede lam paket koordinat raporu üretir.
Aynı kanal modeli (orta / doygun) ve aynı yönlendirme yöntemleri kullanılır."""
import sys, math, itertools; import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from multiprocessing import Pool
import numpy as np, pandas as pd
import net_deploy as ND
from config import FAIR, VV, CH, weights
from netsim35 import Cfg35, Sim35

T_WARM, T_MAX = 300, 1200

def line(p0, p1, n, stop_short):
    """p0'dan p1 yönüne n röle; sonuncusu p1'e stop_short kala."""
    p0, p1 = np.array(p0, float), np.array(p1, float); d = np.linalg.norm(p1 - p0)
    if n == 0: return []
    L = max(d - stop_short, 0.0)
    return [p0 + (p1 - p0) / d * (L * k / n) for k in range(1, n + 1)]

def layout(K, d, spread, jitter, strategy):
    ts = ND.targets(K, d, spread, jitter)
    pos, src = [], {}
    if strategy == "ayri_zincir":
        for k, t in enumerate(ts):
            r = line((0, 0), t, ND.relays(math.hypot(*t)), ND.RS); pos += r; src[k] = len(pos) - 1
        assert len(pos) == ND.separate(ts)["uav"]
    else:
        order = sorted(range(K), key=lambda k: math.atan2(ts[k][1], ts[k][0]))
        clusters, cur = [], [order[0]]
        for k in order[1:]:
            if math.dist(ts[k], ts[cur[-1]]) < 2 * ND.RC: cur.append(k)
            else: clusters.append(cur); cur = [k]
        clusters.append(cur)
        for cl in clusters:
            cx = sum(ts[k][0] for k in cl) / len(cl); cy = sum(ts[k][1] for k in cl) / len(cl)
            dj = math.hypot(cx, cy)
            trunk = line((0, 0), (cx, cy), ND.relays(dj), ND.RS); pos += trunk
            if len(cl) > 1: pos.append(np.array([cx, cy])); hub = len(pos) - 1
            else: hub = len(pos) - 1
            for k in cl:
                leg = line((cx, cy), ts[k], ND.relays(math.dist((cx, cy), ts[k])), ND.RS)
                pos += leg; src[k] = len(pos) - 1 if leg else hub
        assert len(pos) == ND.branch(ts, 2 * ND.RC)["uav"], (len(pos), ND.branch(ts, 2 * ND.RC))
    return np.array(pos), np.array(ts), src

class DalSim(Sim35):
    def __init__(s, c, seed, pos, ts, src, lam):
        super().__init__(c, seed)
        s.paths = [np.array([p]) for p in pos]; s.vic = np.array(ts); s.src = src; s.lam = lam
        s.trng = np.random.default_rng(seed + 77_000)
    def frame(s, t, i, dets):
        return
    def step(s, t):
        if t >= T_WARM:
            for k, i in s.src.items():
                if s.alive[i]:
                    for _ in range(s.trng.poisson(s.lam)):
                        s.t = t; s.new_packet(i, k)
        return super().step(t)

def job(a):
    K, d, spread, jit, strat, v, ch, lam, seed = a
    pos, ts, src = layout(K, d, spread, jit, strat)
    kw = dict(weights()); kw.update(VV[v]); kw.update(CH[ch])
    c = Cfg35(**FAIR, n_uav=len(pos), n_victims=K, wp_file="", split="y", area_x=2000.0, area_y=2000.0,
              batt_lo=100.0, batt_hi=100.0, t_max=T_MAX, p_frame=0.0, fp_frame=0.0, **kw)
    s = DalSim(c, seed, pos, ts, src, lam); r = s.run()
    return dict(K=K, d=d, spread=spread, jitter=jit, strategy=strat, method=v, chan=ch, lam=lam, seed=seed, n_uav=len(pos),
                TO=r["delivery_ratio"], lat=r["mean_latency_s"], drops=r["buffer_drops"], created=r["packets_created"],
                max_load_share=r["max_load_share"], total_kb=r["data_kb"] + r["ctrl_kb"], crashes=r["crashes"])

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "test"
    if mode == "test":
        for lam in (1, 5, 20):
            for strat in ("ayri_zincir", "dallanma"):
                rs = [job((5, 1500, 120, 0.0, strat, "EIAK", "orta", lam, s)) for s in range(4000, 4003)]
                print(lam, strat, rs[0]["n_uav"], np.mean([r["TO"] for r in rs]).round(3), np.mean([r["lat"] for r in rs]).round(1), np.mean([r["drops"] for r in rs]))
    else:
        T = 1200
        geo = [(3, 1000, 30, 0.0), (5, 1000, 30, 0.0), (5, 1000, 60, 0.0), (5, 1500, 60, 0.0)]
        J = [g + (st, v, "orta", lam, s) for g in geo for st in ("ayri_zincir", "dallanma") for v in ("EIAK", "AODV")
             for lam in (0.25, 0.5, 1.0, 2.0) for s in range(4000, 4015)]
        J.sort(key=lambda a: -a[7])
        with Pool(2) as p: rows = p.map(job, J, chunksize=4)
        pd.DataFrame(rows).to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "results", "ek", "dal_net.csv"), index=False); print("ok", len(rows))
