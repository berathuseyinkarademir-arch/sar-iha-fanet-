"""Ana karşılaştırma: bütün yöntemler, 7 senaryo, orta kanal, tohum 4000-4029 -> results/main.csv
MOPSO ve ABC hesap maliyeti nedeniyle yalnız 6 İHA'lı senaryolarda koşulur.  python src/run_main.py"""
import time
from multiprocessing import Pool
import pandas as pd
from config import CASE, CH, FAIR, VV, SIZES, RESULTS, weights, load_profile
from netsim34 import Cfg34, run_one34


def job(a):
    c, v, ch, s = a
    prof = load_profile()
    kw = dict(weights()); kw.update(VV[v]); kw.update(CH[ch])
    r = run_one34(Cfg34(**CASE[c], **FAIR, p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw), s)
    return dict(scenario=c, variant=v, chan=ch, seed=s, **{k: float(x) for k, x in r.items()})


if __name__ == "__main__":
    J = [(c, v, "orta", s) for c in SIZES for v in VV for s in range(4000, 4030)
         if not (v in ("MOPSO", "ABC") and c.startswith("U"))]
    t0 = time.time(); rows = []
    with Pool(8) as p:
        for k, r in enumerate(p.imap_unordered(job, J, chunksize=1), 1):
            rows.append(r)
            if k % 200 == 0 or k == len(J):
                pd.DataFrame(rows).to_csv(RESULTS / "main.csv", index=False)
                print(k, len(J), f"{time.time() - t0:.0f} s", flush=True)
