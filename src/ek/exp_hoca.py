"""Ek tanı ve doğrulama deneyleri.
python exp_hoca.py m1 | m2 | m2b | m3 | m3b | m3k | m4 | m7   -> results/ek/hoca_<mod>.csv
m1 dedektör duyarlılığı, m2/m2b uyarlamalı teyit, m3/m3b/m3k merkezi video ayrıştırması, m4 MPR'li OLSR, m7 zamanında teslim
Ana karşılaştırma ile aynı ayarlar ve tohumlar (4000-4029); yalnız ilgili parametre değişir."""
import sys
from multiprocessing import Pool
import numpy as np, pandas as pd
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from config import CASE, CH, FAIR, OFF, VV, SIZES, weights, load_profile
from netsim34 import Cfg34, Sim34
from netsim35 import Cfg35, Sim35

V4 = range(4000, 4030)
ME = VV["EIAK"]


# ---------------------------------------------------------------- 7: zamanında / eninde sonunda teslim
class Sim7(Sim34):
    def deliver(self, p, via, direct=False):
        new = p["id"] not in self.delivered
        super().deliver(p, via, direct)
        if new and p["id"] in self.delivered:
            self.delivered[p["id"]]["direct"] = bool(direct)


def m7_job(a):
    c, v, s = a
    prof = load_profile()
    kw = dict(weights()); kw.update(VV[v]); kw.update(CH["orta"])
    cfg = Cfg34(**CASE[c], **FAIR, p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw)
    sim = Sim7(cfg, s); r = sim.run()
    nv = cfg.n_victims
    det, net, anyd = {}, {}, {}
    for pid, x in sim.created.items():
        k = x["victim"]
        if k >= 0: det[k] = min(det.get(k, 1e9), x["t0"])
    for pid, d in sim.delivered.items():
        k = d["victim"]
        if k < 0: continue
        anyd[k] = min(anyd.get(k, 1e9), d["t"])
        if not d.get("direct", False): net[k] = min(net.get(k, 1e9), d["t"])
    out = dict(scenario=c, variant=v, seed=s, UAO=r["found_victims"], TO=r["delivery_ratio"],
               UAO_net=len(net) / nv, UAO_direct_only=len(set(anyd) - set(net)) / nv,
               n_direct=sum(1 for d in sim.delivered.values() if d.get("direct")), n_deliv=len(sim.delivered))
    wait = [anyd[k] - det[k] for k in anyd if k in det]
    for D in (60, 300, 600):
        out[f"UAO_{D}"] = sum(1 for k in anyd if k in det and anyd[k] - det[k] <= D) / nv
    out["wait_med"] = float(np.median(wait)) if wait else np.nan
    out["wait_max"] = float(np.max(wait)) if wait else np.nan
    return out


# ---------------------------------------------------------------- 3: tampon ve bant genişliği ayrı ayrı
class Sim3(Sim35):
    """Merkezi tamponlu video: bağlantı saniyede link_bps/video_bps kare taşır (kesirli oran kredi ile birikir)."""
    def comms_video(self, t):
        c = self.c
        if not hasattr(self, "_cr"): self._cr = np.zeros(c.n_uav)
        rate = c.link_bps / c.video_bps
        arrivals = []
        for i in range(c.n_uav):
            if not self.alive[i] or self.mode[i] == "landed":
                continue
            self._cr[i] = min(self._cr[i] + rate, max(rate, 1.0))
            while self.queue[i] and self._cr[i] >= 1.0:
                p = self.queue[i][0]
                nxt = self.choose_next(i, p)
                if nxt is None:
                    break
                self.queue[i].pop(0); self._cr[i] -= 1.0
                air = c.video_bps / c.link_bps
                self.spend(i, c.p_tx * air / 3600.0); self.rf_wh += c.p_tx * air / 3600.0
                self.bytes_data += c.video_bps / 8.0
                if nxt == "GS":
                    self.process(p)
                else:
                    arrivals.append((nxt, dict(p, visited=p["visited"] | {nxt})))
                    self.forwarded[nxt] += 1
        for j, p in arrivals:
            self.enqueue(j, p)


def m3_job(a):
    vid, link, buf, s = a[:4]; bc = a[4] if len(a) > 4 else None
    prof = load_profile()
    kw = dict(CASE["mesh_hetero"]); kw.update(FAIR); kw.update(weights()); kw.update(ME); kw.update(CH["kapali"])
    kw.update(central=True, central_buf=buf, video_bps=vid, link_bps=link)
    if bc: kw.update(buf_cap=bc)
    sim = Sim3(Cfg35(p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw), s); r = sim.run()
    return dict(video=vid, link=link, buf=buf, buf_cap=bc or 50, seed=s, UAO=r["found_victims"], q=r["mean_video_q"],
                drops=r["buffer_drops"], frames_cap=getattr(sim, "frames_captured", 0), frames_proc=getattr(sim, "frames_processed", 0),
                first_report=sim.first_report() if hasattr(sim, "first_report") else np.nan)


def m3k_job(s):
    prof = load_profile()
    kw = dict(CASE["mesh_hetero"]); kw.update(FAIR); kw.update(weights()); kw.update(ME); kw.update(CH["kapali"])
    sim = Sim35(Cfg35(p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw), s); r = sim.run()
    return dict(seed=s, UAO=r["found_victims"], first_report=sim.first_report(), kb=r["data_kb"] + r["ctrl_kb"])


# ---------------------------------------------------------------- 2: kare hızına uyarlanan teyit / hız
def m2_job(a):
    c, lab, n, s = a
    prof = load_profile()
    r_s, v = 60.0, 8.0
    ov = dict(ME, frame_every=n)
    if lab == "var":
        ov.update(confirm_n=3 * n)
    elif lab == "uyarlanir":          # görüş alanında kalınan kare sayısına göre m
        k = 2 * r_s / (v * n)
        ov.update(confirm_m=2 if k >= 3 else 1, confirm_n=3 * n)
    elif lab == "yavas":              # en az 3 kare görecek hız
        ov.update(confirm_n=3 * n, speed=min(v, 2 * r_s / (3 * n)))
    elif lab == "yok":
        ov.update(OFF)
    elif lab == "tekil":
        ov.update(confirm_m=1, confirm_n=3 * n)
    kw = dict(CASE[c]); kw.update(FAIR); kw.update(weights()); kw.update(ov); kw.update(CH["orta"])
    sim = Sim35(Cfg35(p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw), s); r = sim.run()
    return dict(scenario=c, variant=lab, n=n, seed=s, UAO=r["found_victims"], FA=r["false_alarms_delivered"],
                TO=r["delivery_ratio"], first_report=sim.first_report(), energy=r["total_energy_wh"])


# ---------------------------------------------------------------- 4: MPR'li OLSR
def mpr_set(a, adj):
    n1 = set(adj[a]); n2 = set()
    for b in n1: n2 |= set(adj[b])
    n2 -= n1 | {a}
    cov = {b: set(adj[b]) & n2 for b in n1}
    mpr, unc = set(), set(n2)
    for x in n2:                       # tek kapsayıcı komşular zorunlu
        cs = [b for b in n1 if x in cov[b]]
        if len(cs) == 1: mpr.add(cs[0])
    for b in mpr: unc -= cov[b]
    while unc:                         # açgözlü: en çok kapsayan
        b = max(n1 - mpr, key=lambda y: (len(cov[y] & unc), len(adj[y])))
        mpr.add(b); unc -= cov[b]
    return mpr


class SimMPR(Sim34):
    def olsr_refresh(self):
        before = self.bytes_ctrl
        super().olsr_refresh()
        self.bytes_ctrl = before       # MPR'siz yük yerine MPR taşkını sayılır
        c = self.c
        live = [j for j in range(c.n_uav) if self.alive[j] and self.mode[j] in ("patrol", "rtb")]
        adj = {a: [b for b in live if b != a and np.linalg.norm(self.pos[a] - self.pos[b]) <= c.r_c] for a in live}
        M = {a: mpr_set(a, adj) for a in live}
        sel = {a: {b for b in live if a in M[b]} for a in live}       # a'yı MPR seçenler
        tx = 0
        for o in live:
            if not sel[o]: continue    # MPR seçicisi olmayan düğüm TC üretmez (RFC 3626)
            tx += 1; got = {o}; frontier = [o]
            while frontier:
                nxt = []
                for snd in frontier:
                    for b in adj[snd]:
                        if b in got: continue
                        got.add(b)
                        if b in M[snd]:          # ilk kopyayı, kendisini MPR seçen düğümden aldıysa yeniden yayınlar
                            tx += 1; nxt.append(b)
                frontier = nxt
        self.bytes_ctrl += tx * c.tc_bytes
        self.mpr_tx = getattr(self, "mpr_tx", 0) + tx
        self.full_tx = getattr(self, "full_tx", 0) + len(live) * len(live)


def m4_job(a):
    c, lab, s = a
    prof = load_profile()
    kw = dict(weights()); kw.update(VV["OLSR"]); kw.update(CH["orta"])
    cfg = Cfg34(**CASE[c], **FAIR, p_frame=prof["p_frame"], fp_frame=prof["fp_frame"], **kw)
    sim = (SimMPR if lab == "OLSR-MPR" else Sim34)(cfg, s); r = sim.run()
    return dict(scenario=c, variant=lab, seed=s, TO=r["delivery_ratio"], UAO=r["found_victims"], G=r["mean_latency_s"],
                data_kb=r["data_kb"], ctrl_kb=r["ctrl_kb"], total_kb=r["data_kb"] + r["ctrl_kb"],
                tx_ratio=getattr(sim, "mpr_tx", np.nan) / max(getattr(sim, "full_tx", 1), 1))


# ---------------------------------------------------------------- 1: algılayıcı başarımına duyarlılık
def m1_job(a):
    c, pf, s = a
    prof = load_profile()
    kw = dict(weights()); kw.update(ME); kw.update(CH["orta"])
    sim = Sim34(Cfg34(**CASE[c], **FAIR, p_frame=pf, fp_frame=prof["fp_frame"], **kw), s); r = sim.run()
    return dict(scenario=c, p_frame=pf, seed=s, UAO=r["found_victims"], TO=r["delivery_ratio"], first_report=sim.first_report())


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "m7":
        J = [(c, v, s) for c in SIZES for v in ["EIAK", "AODV", "OLSR", "GPSR", "LECAR-A", "Melez+GB", "AO-AOMDV"] for s in V4]
        f = m7_job
    elif mode == "m3":
        J = [(vd, lk, b, s) for vd in (0.25e6, 1.5e6) for lk in (0.25e6, 1e6, 6e6) for b in (False, True) for s in V4]
        f = m3_job
    elif mode == "m3b":
        J = [(vd, lk, True, s, bc) for vd, lk in ((0.25e6, 1e6), (1.5e6, 6e6)) for bc in (200, 1000) for s in V4]
        f = m3_job
    elif mode == "m2b":      # 5 s aralıkta tek kare + tekilleştirme
        J = [(c, "tekil", 5, s) for c in ["mesh_hetero", "chain_hetero", "mesh_40"] for s in V4]
        f = m2_job
    elif mode == "m3k":      # aynı kanal varsayımıyla kartta tespit
        J = list(V4); f = m3k_job
    elif mode == "m2":
        J = [(c, lab, n, s) for c in ["mesh_hetero", "chain_hetero", "mesh_40"] for n in (5, 10)
             for lab in ("var", "yok", "uyarlanir", "yavas") for s in V4]
        f = m2_job
    elif mode == "m4":
        J = [(c, lab, s) for c in SIZES for lab in ("OLSR", "OLSR-MPR") for s in V4]
        f = m4_job
    elif mode == "m1":
        p0 = load_profile()["p_frame"]
        J = [(c, round(p0 * x, 4), s) for c in ["mesh_hetero", "chain_hetero", "mesh_40"]
             for x in (0.85, 0.95, 1.0, 1.026, 1.05, 1.15) for s in V4]
        f = m1_job
    if len(sys.argv) > 2:
        J = J[:int(sys.argv[2])]
        for j in J: print(f(j))
        sys.exit()
    with Pool(2) as p:
        rows = p.map(f, J, chunksize=2)
    pd.DataFrame(rows).to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "results", "ek", f"hoca_{mode}.csv"), index=False)
    print(mode, "ok", len(rows))
