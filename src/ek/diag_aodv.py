"""U12'de AODV'nin teslimi kanal ağırlaştıkça neden artıyor? Kayıpların yeri ve kanal başarısızlığı."""
import sys; import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from multiprocessing import Pool
import numpy as np, pandas as pd
from config import CASE, CH, FAIR, VV, weights, load_profile
from netsim35 import Cfg35, Sim35
from netsim import GS

class D(Sim35):
    def __init__(s, c, seed):
        super().__init__(c, seed); s.dr_d = []; s.qmax = np.zeros(c.n_uav)
    def enqueue(s, j, p):
        if len(s.queue[j]) >= s.c.buf_cap:
            s.dr_d.append(float(np.linalg.norm(s.pos[j] - GS)))
        ok = super().enqueue(j, p)
        s.qmax[j] = max(s.qmax[j], len(s.queue[j]))
        return ok

def job(a):
    v, ch, seed, extra = a
    prof = load_profile(); kw = dict(weights()); kw.update(VV[v]); kw.update(CH[ch]); kw.update(extra)
    c = Cfg35(**CASE["U12"], **FAIR, p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw)
    s = D(c, seed); r = s.run()
    d = np.array(s.dr_d) if s.dr_d else np.array([np.nan])
    return dict(v=v, ch=ch, seed=seed, buf=extra.get("buf_cap", "std"), TO=r["delivery_ratio"], drops=len(s.dr_d),
                drops_relay=s.drops_relay, drops_origin=s.drops_origin, drop_dist_gs=float(np.nanmedian(d)),
                chan_fail=s.chan_fail / max(s.chan_att, 1), qmax_top=float(np.sort(s.qmax)[-1]), lat=r["mean_latency_s"])

if __name__ == "__main__":
    J = [(v, ch, s, {}) for v in ("AODV", "EIAK") for ch in ("hafif", "orta", "agir") for s in range(4000, 4030)]
    J += [("AODV", ch, s, {"buf_cap": 200}) for ch in ("hafif", "orta", "agir") for s in range(4000, 4030)]
    with Pool(2) as p: rows = p.map(job, J, chunksize=4)
    df = pd.DataFrame(rows); df.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "results", "ek", "diag_aodv.csv"), index=False)
    pd.set_option("display.width", 220)
    print(df.groupby(["v", "buf", "ch"]).mean(numeric_only=True).drop(columns="seed").round(3).to_string())
