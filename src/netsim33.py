"""Taban sadakati: GPSR çevre modu (GG düzlemleme + sağ el kuralı) ve GeoSaW-esinli waypoint bilgili taşı-ilet. Sim32'yi genişletir.
GPSR+çevre: açgözlü ilerleme yoksa paket çevre moduna girer (Karp & Kung 2000); mod başladığı düğümden daha yakın bir düğüme gelince açgözlüye döner.
GeoSaW-esinli (Bujari ve ark. 2018): GeoSaW, komşunun planlı waypoint yolu hedef menziline girecekse paketi ona verir. Burada hedef sabit (GS): her İHA'nın planlı yolundan
GS menziline (r_c) girişine kadarki tahmini süre hesaplanır; paket, tahmini teması kendininkinden en az geo_margin s daha erken olan komşuya TEK KOPYA olarak verilir.
Orijinaldeki çok kopyalı Spray-and-Wait kısmı ve hareketli hedef uygulanmadı -> "esinli".
"""
from dataclasses import dataclass

import numpy as np

from netsim import GS
from netsim32 import Cfg32, Sim32


@dataclass
class Cfg33(Cfg32):
    gpsr_perim: bool = False
    geo_margin: float = 30.0
    geo_horizon: float = 1500.0


class Sim33(Sim32):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self._ct = {}

    # ------------------------------------------------------------ GPSR çevre modu
    def _gg_neighbors(self, i):
        nb = self.neighbors(i)
        out = []
        for j in nb:
            m = (self.pos[i] + self.pos[j]) / 2
            r = np.linalg.norm(self.pos[i] - self.pos[j]) / 2
            if all(np.linalg.norm(self.pos[k] - m) >= r for k in nb if k != j):
                out.append(j)
        return out

    def _perim_next(self, i, ref_vec, exclude=None):
        """i düğümünden ref_vec yönünden saat yönünün tersine ilk GG kenarı."""
        cand = [j for j in self._gg_neighbors(i)]
        if not cand:
            return None
        a0 = np.arctan2(ref_vec[1], ref_vec[0])
        def ang(j):
            v = self.pos[j] - self.pos[i]
            d = (np.arctan2(v[1], v[0]) - a0) % (2 * np.pi)
            return d if d > 1e-9 else 2 * np.pi
        if exclude is not None and len(cand) > 1:
            cand = [j for j in cand if j != exclude] or cand
        return min(cand, key=ang)

    def gpsr_perim_next(self, i, pkt):
        c = self.c
        dself = np.linalg.norm(self.pos[i] - GS)
        if pkt.get("perim_d") is not None and dself < pkt["perim_d"]:
            pkt["perim_d"] = None
        if pkt.get("perim_d") is None:
            nb = [j for j in self.neighbors(i) if np.linalg.norm(self.pos[j] - GS) < dself
                  and not (c.backpressure and len(self.queue[j]) >= c.buf_cap)]
            if nb:
                pkt["prev_hop"] = i
                return min(nb, key=lambda j: np.linalg.norm(self.pos[j] - GS))
            pkt["perim_d"] = dself
            ref = GS - self.pos[i]; ex = None
        else:
            p = pkt.get("prev_hop")
            ref = (self.pos[p] - self.pos[i]) if p is not None and self.alive[p] else (GS - self.pos[i]); ex = None
        if pkt["hops"] >= 2 * c.n_uav:
            return None
        n = self._perim_next(i, ref, ex)
        pkt["prev_hop"] = i
        return n

    # ------------------------------------------------------------ GeoSaW-esinli
    def contact_time(self, j):
        c = self.c
        key = (self.wp[j], self.mode[j], int(self.t // 20))
        if key in self._ct.get(j, {}):
            return self._ct[j][key]
        if self.mode[j] == "rtb":
            v = float(np.linalg.norm(self.pos[j] - GS)) / c.speed
        elif self.mode[j] != "patrol":
            v = 1e9
        else:
            pos = self.pos[j].copy(); tt = 0.0; v = 1e9
            path = self.paths[j]; k = self.wp[j]
            while tt < c.geo_horizon:
                tgt = path[k % len(path)]; seg = tgt - pos; L = float(np.linalg.norm(seg))
                steps = max(int(L // 40), 1)
                hit = False
                for s in range(1, steps + 1):
                    q = pos + seg * (s / steps)
                    if np.linalg.norm(q) <= c.r_c:
                        v = tt + (L * s / steps) / c.speed; hit = True; break
                if hit:
                    break
                tt += L / c.speed; pos = tgt; k += 1
        self._ct[j] = {key: v}
        return v

    def geosaw_next(self, i, pkt):
        c = self.c
        if self.in_gs(i):
            return "GS"
        mine = self.contact_time(i)
        nb = [j for j in self.neighbors(i) if j not in pkt["visited"]]
        if not nb:
            return None
        best = min(nb, key=self.contact_time)
        if self.contact_time(best) + c.geo_margin < mine:
            return best
        return None

    def choose_next(self, i, pkt):
        p = self.c.policy
        if p == "GPSRP":
            if self.in_gs(i):
                self._nx[i] = "GS"; return "GS"
            n = self.gpsr_perim_next(i, pkt); self._nx[i] = n; return n
        if p == "GEOSAW":
            n = self.geosaw_next(i, pkt); self._nx[i] = n; return n
        return Sim32.choose_next(self, i, pkt)


def run_one33(cfg, seed):
    s = Sim33(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["state_hello_kb"] = s.state_hello_bytes / 1024
    r["total_kb"] = r["data_kb"] + r["ctrl_kb"]
    r["drops_origin"] = s.drops_origin
    r["drops_relay"] = s.drops_relay
    r["chan_fail_rate"] = s.chan_fail / max(s.chan_att, 1)
    r["chan_drops"] = s.chan_drops
    r["adapt_frac"] = s.adapt_on / max(s.adapt_n, 1)
    return r
