"""Literatürden uyarlanan yöntemler (PROTOKOL.md "Literatür tabanları"). Sim27'yi genişletir.
LECAR-esinli (Mahmud & Cho, Sensors 2021): FC = (2-Psi)*Pi + (Psi-1)*phi; en düşük FC'li (gönderen dahil) emanetçi; gönderen en düşükse Pinterval bekler.
 Psi: makale sayfasından çıkarılan denklem bozuk okundu -> iki yorum: 'A' süreklilik (Psi=2^(phi/0.965), phi>=0.965'te 2), 'B' sayfadaki hâli (Psi=exp(phi/10)).
 Konum tahmini gerekmez (GS sabit). Tek kopya. Hop sınırı = İHA sayısı. Pinterval = 1/(v*0.004) s.
AO-AOMDV-esinli (Sensors 2023): yol varsa, hedefe daha az sekmeli komşular arasından 4 ölçütlü uygunlukla seçim (bağ tutma ~ (r_c-d)/r_c, kalan enerji, 1-kuyruk doluluğu, 1-sekme/ n). Ağırlıklar eşit (0,25) — makaleden doğrulanmadı. Keşif maliyeti AODV gibi (RREQ yayını).
GeoSaW: GS sabit hedef olduğu için uyarlanamadı (waypoint kesişimi tanımsız) — uygulanmadı.
"""
from dataclasses import dataclass

import numpy as np

from netsim import GS
from netsim27 import Cfg27, Sim27


@dataclass
class Cfg28(Cfg27):
    lecar_psi: str = "A"
    lecar_rate: float = 0.004
    ao_w: float = 0.25


class Sim28(Sim27):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self.next_try = {}
        self.ao_last = {}

    def _phi(self, j):
        return len(self.queue[j]) / self.c.buf_cap

    def _fc(self, j):
        c = self.c
        pi = np.linalg.norm(self.pos[j] - GS) / max(c.area_x, 1.0)
        phi = self._phi(j)
        if c.lecar_psi == "A":
            psi = 2.0 if phi >= 0.965 else 2.0 ** (phi / 0.965)
        else:
            psi = 2.0 if phi >= 0.965 else float(np.exp(phi / 10.0))
        return (2 - psi) * pi + (psi - 1) * phi

    def lecar_next(self, i, pkt):
        c = self.c
        if pkt["hops"] >= c.n_uav:
            return None
        if self.t < self.next_try.get(i, -1):
            return None
        nb = self.neighbors(i)
        if not nb:
            return None
        best = min(nb, key=self._fc)
        if self._fc(best) < self._fc(i):
            return best
        self.next_try[i] = self.t + int(round(1.0 / (c.speed * c.lecar_rate)))
        return None

    def _hopdist(self):
        if getattr(self, "_hd_t", -1) == self.t:
            return self._hd
        c = self.c
        live = [j for j in range(c.n_uav) if self.alive[j] and self.mode[j] in ("patrol", "rtb")]
        d = {a: 1 for a in live if self.in_gs(a)}
        fr = list(d)
        while fr:
            nx = []
            for a in fr:
                for b in live:
                    if b not in d and np.linalg.norm(self.pos[a] - self.pos[b]) <= c.r_c:
                        d[b] = d[a] + 1; nx.append(b)
            fr = nx
        self._hd, self._hd_t = d, self.t
        return d

    def ao_next(self, i):
        c = self.c
        if self.in_gs(i):
            return "GS"
        d = self._hopdist()
        if i not in d:
            return None
        if self.t - self.ao_last.get(i, -10**9) > c.route_ttl:
            live = sum(1 for j in range(c.n_uav) if self.alive[j] and self.mode[j] in ("patrol", "rtb"))
            self.n_rreq += live
            self.bytes_ctrl += live * c.rreq_bytes
            self.ao_last[i] = self.t
        nb = [j for j in self.neighbors(i) if j in d and d[j] < d[i]]
        if not nb:
            return None
        w = c.ao_w
        return max(nb, key=lambda j: w * (c.r_c - np.linalg.norm(self.pos[i] - self.pos[j])) / c.r_c + w * self.pct(j) / 100.0
                   + w * (1 - self._phi(j)) + w * (1 - d[j] / c.n_uav))

    def choose_next(self, i, pkt):
        p = self.c.policy
        if p == "LECAR":
            return "GS" if self.in_gs(i) else self.lecar_next(i, pkt)
        if p == "AOAOMDV":
            return self.ao_next(i)
        return Sim27.choose_next(self, i, pkt)


def run_one28(cfg, seed):
    s = Sim28(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["state_hello_kb"] = s.state_hello_bytes / 1024
    r["total_kb"] = r["data_kb"] + r["ctrl_kb"]
    r["drops_origin"] = s.drops_origin
    r["drops_relay"] = s.drops_relay
    return r
