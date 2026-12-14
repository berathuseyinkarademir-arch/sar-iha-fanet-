"""Pil terimsiz EİAK'ın doğrulaması, daha önce hiç kullanılmamış tohumlarda (6000-6029).
Karar ölçütü (koşudan ÖNCE yazıldı): pil terimsiz sürüm, tam EİAK'a göre hiçbir senaryoda teslimde anlamlı geride
değilse ve gecikmede anlamlı geride kaldığı senaryo sayısı ileride olduğu senaryo sayısından azsa doğrulanmış sayılır.
Test: eşleştirilmiş t, senaryo ve ölçüt başına; senaryolar arasında Holm."""
import time
from multiprocessing import Pool
import pandas as pd
from config import VV, RESULTS
from run_experiments import ME, MAIN, job

SEEDS = range(6000, 6030)
NOBAT = dict(ME, w_e=0.0, w_p=0.75, w_q=0.25)
V = {"tam": ME, "pilsiz": NOBAT, "LECAR-A": VV["LECAR-A"], "AODV": VV["AODV"]}

if __name__ == "__main__":
    J = []
    for c in MAIN + ["mesh_40_dusuk", "U20w_dusuk"]:
        J += [("orta", c, k, ov, "orta", s) for k, ov in V.items() for s in SEEDS]
    for c in ["chain_hetero", "mesh_40", "U12", "U20w"]:
        J += [("doygun", c, k, ov, "doygun", s) for k, ov in V.items() for s in SEEDS]
    for c in ["mesh_hetero", "chain_hetero", "U20w"]:      # rastgele arıza altında
        J += [("ariza", c, k, dict(ov, fail_hazard=1e-4), "orta", s) for k, ov in V.items() for s in SEEDS]
    t0 = time.time()
    with Pool(8) as p:
        rows = p.map(job, J, chunksize=1)
    pd.DataFrame(rows).to_csv(RESULTS / "battery.csv", index=False)
    print(len(rows), f"{time.time() - t0:.0f} s")
