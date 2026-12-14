"""Bağlantı bilgisi protokolü, doygun kanal, parça çıkarma, filtre/kare hızı, eve dönüş, sinyal arama,
merkezi video ve ayar taraması -> results/experiments.csv      python src/run_experiments.py check | run
Nihai ölçümler tohum 4000-4029; ayar taraması tohum 1000-1029."""
import sys, time
from multiprocessing import Pool
import pandas as pd
from config import CASE, CH, FAIR, OFF, VV, SIZES, RESULTS, weights, load_profile
from netsim35 import Cfg35, run_one35

ME = VV["EIAK"]
V4, T = range(4000, 4030), range(1000, 1030)
MAIN = SIZES


def jobs():
    J = []      # (deney, senaryo, etiket, ek ayarlar, kanal, tohum)

    def add(exp, scen, label, ov, seeds=V4, ch="orta"):
        J.extend((exp, scen, label, ov, ch, s) for s in seeds)
    # 1) bağlantı bilgisi protokolle: periyot, kayıp, geçerlilik süresi
    for c in ["mesh_hetero", "chain_hetero", "mesh_40", "U12", "U20w", "U30"]:
        add("proto", c, "hazir", ME)
        for bp in (1, 5):
            for bl in (0.0, 0.3, 0.6):
                for ttl in (10, 30):
                    add("proto", c, f"p{bp}_k{bl}_t{ttl}", dict(ME, bproto=True, bp=bp, bloss=bl, bttl=ttl))
    # 2) doygun kanal
    for c in ["chain_hetero", "mesh_40", "U12", "U20w"]:
        for v in ["EIAK", "AODV", "OLSR", "Melez+GB", "LECAR-A", "AO-AOMDV", "GPSR"]:
            add("doygun", c, v, VV[v], ch="doygun")
    # 3) bileşen çıkarma
    abl = {"tam": ME, "pilsiz": dict(ME, w_e=0.0, w_p=0.75, w_q=0.25), "yalniz_ilerleme": dict(ME, w_e=0.0, w_p=1.0, w_q=0.0),
           "geribasincsiz": dict(ME, backpressure=False), "eskiyiatmasiz": dict(ME, x_head=False),
           "kapisiz": dict(ME, x_gate=False, x_gate_w=0), "kapi_hep": dict(ME, x_gate_w=0), "LECAR-A": VV["LECAR-A"]}
    for c in MAIN + ["mesh_40_dusuk", "U20w_dusuk"]:
        for k, ov in abl.items():
            add("bilesen", c, k, ov)
    # 4) filtre ve kare hızı (kanal açık, güncel EİAK)
    for c in ["mesh_hetero", "chain_hetero", "mesh_40"]:
        for n in (1, 2, 5, 10):
            fe = dict(ME, frame_every=n)
            add("filtre", c, f"var_{n}", dict(fe, confirm_n=3 * n))
            add("filtre", c, f"yok_{n}", dict(fe, **OFF))
        add("filtre", c, "teyit_1", dict(ME, dedup=False))
        add("filtre", c, "tekil_1", dict(ME, confirm_m=1, confirm_n=1))
    # 5) eve dönüş / tampon, sinyal arama, merkezi video
    for c in ["mesh_hetero", "chain_hetero"]:
        for h in (0.0, 1e-4):
            for nm, rtb, buf in [("rtb+tampon", True, True), ("rtb", True, False), ("tampon", False, True), ("hicbiri", False, False)]:
                add("rtb", c, f"{nm}|{h:g}", dict(ME, fail_hazard=h, rtb=rtb, buf_enable=buf))
        for w in ["none", "1s", "5hz", "adaptive"]:
            add("arama", c, w, dict(ME, wait_mode=w))
    C = {"kartta": {}, "merkezi_tamponlu": dict(central=True, central_buf=True, video_bps=0.25e6, link_bps=250_000.0),
         "merkezi": dict(central=True, video_bps=1.5e6), "merkezi_sikistirilmis": dict(central=True, video_bps=0.25e6),
         "merkezi_hizli_bag": dict(central=True, video_bps=1.5e6, link_bps=6e6)}
    for k, ov in C.items():
        add("merkez", "mesh_hetero", k, dict(ME, **ov), ch="kapali")
        add("merkez", "mesh_hetero", k + "|ariza", dict(ME, force_fail_uav=0, force_fail_t=800, **ov), ch="kapali")
    # 6) karşılaştırma yöntemlerine ayar taraması (ayrı tohumlar)
    for c in ["chain_hetero", "mesh_40", "U12", "U20w"]:
        for r in (0.001, 0.004, 0.0125, 0.125):
            add("ayar", c, f"LECAR-A|{r:g}", dict(VV["LECAR-A"], lecar_rate=r), T)
        for ttl in (3, 10, 30):
            for v in ["AODV", "Melez+GB", "AO-AOMDV"]:
                add("ayar", c, f"{v}|{ttl}", dict(VV[v], route_ttl=ttl), T)
        for w in (120, 300, 900):
            add("ayar", c, f"EIAK|{w}", dict(ME, x_gate_w=w), T)
    return J


def job(a):
    exp, c, label, ov, ch, s = a
    prof = load_profile()
    kw = dict(CASE[c]); kw.update(FAIR); kw.update(weights()); kw.update(ov); kw.update(CH[ch])
    r = run_one35(Cfg35(p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw), s)
    return dict(exp=exp, scenario=c, variant=label, seed=s, **{k: float(x) for k, x in r.items()})


def check():
    """Varsayılan ayarda main.csv sonuçları birebir tekrarlanıyor mu?"""
    ref = pd.read_csv(RESULTS / "main.csv")
    worst = 0.0
    for c in ["mesh_hetero", "chain_hetero", "U20w"]:
        for v in ["EIAK", "LECAR-A", "AODV"]:
            m = job(("x", c, v, VV[v], "orta", 4003))
            q = ref[(ref.scenario == c) & (ref.variant == v) & (ref.seed == 4003)].iloc[0]
            for k in ["delivery_ratio", "mean_latency_s", "total_kb", "found_victims", "buffer_drops"]:
                worst = max(worst, abs(m[k] - q[k]))
    print("en büyük fark:", worst)
    for ov in [{}, dict(bproto=True, bp=1, bttl=10), dict(bproto=True, bp=5, bloss=0.6, bttl=10)]:
        m = job(("x", "mesh_40", "p", dict(ME, **ov), "orta", 4003))
        print(ov, {k: round(m[k], 3) for k in ["delivery_ratio", "mean_latency_s", "conn_wrong_frac"]})


def run():
    J = jobs(); t0 = time.time(); rows = []
    print(len(J), "koşu", flush=True)
    with Pool(8) as p:
        for k, r in enumerate(p.imap_unordered(job, J, chunksize=1), 1):
            rows.append(r)
            if k % 500 == 0 or k == len(J):
                pd.DataFrame(rows).to_csv(RESULTS / "experiments.csv", index=False)
                print(k, len(J), f"{time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    {"check": check, "run": run}[sys.argv[1]]()
