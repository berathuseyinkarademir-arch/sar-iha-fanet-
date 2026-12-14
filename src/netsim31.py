"""Kanal/MAC soyutlaması (PROTOKOL.md "Kanal modeli"). Sim28'i genişletir; netsim.py ve önceki dosyalar değişmez.
NS-3 değildir: paylaşımlı ortam için hava süresi + CSMA gizli-terminal çarpışması + mesafeye bağlı paket hata oranı soyutlamasıdır.
Her iletim denemesi (gönderen i, alıcı r) şu olasılıkla başarılı olur:
  p_ok = (1 - PER(d)) * exp(-kappa * G_duyulan) * exp(-2 * G_gizli) * min(1, 1 / G_toplam)
  PER(d) = per_max * (d / r_c)^per_exp                (gri bölge; d=r_c'de per_max)
  G_duyulan: i'nin r_c içindeki diğer düğümlerin bu saniyedeki beklenen hava süresi (+ ağ geneli kontrol hava süresi)
  G_gizli:   r'nin r_c içinde olup i'nin r_c dışında kalan düğümlerin hava süresi (CSMA bunları duymaz)
  G_toplam:  i'nin alanındaki toplam yük (>1 ise hava süresi aşılır)
Başarısız deneme pakette kalır ve sonraki adımda yeniden denenir (enerji ve bayt yine harcanır).
Kontrol hava süresi: önceki adımdaki Δ(ctrl + komşu durum Hello) bayt ve paket sayısından (RREQ/TC taşması ağ geneli duyulur).
"""
from dataclasses import dataclass

import numpy as np

from netsim import GS
from netsim28 import Cfg28, Sim28


@dataclass
class Cfg31(Cfg28):
    chan: bool = True
    per_max: float = 0.5
    per_exp: float = 10.0
    kappa: float = 0.5
    hid_w: float = 2.0
    t_mac: float = 0.002         # paket başına MAC üst yükü (DIFS, geri çekilme, ACK) s
    retry_limit: int = 0         # 0 = sınırsız yeniden deneme; >0: art arda bu kadar başarısızlıktan sonra paket düşer (802.11 yeniden deneme sınırı)


class _Chan:
    def __init__(self, sim):
        self.s = sim

    def __getitem__(self, key):
        return 0.0 if self.s._lost(key[1]) else 1.0


class Sim31(Sim28):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self._rng = np.random.default_rng(seed + 777)
        self._nx = {}
        self._air = None
        self._c0 = 0.0
        self._h0 = 0.0
        self.chan_att = 0
        self.chan_fail = 0
        self.chan_drops = 0
        self._cp = {}
        if c.chan:
            c.link_loss = 1e-9          # kayıp yolunu etkinleştirir
            self.u_loss = _Chan(self)

    def choose_next(self, i, pkt):
        n = Sim28.choose_next(self, i, pkt)
        self._nx[i] = n
        self._cp[i] = pkt
        return n

    def comms(self, t):
        c = self.c
        if c.chan:
            self._nx = {}
            if c.retry_limit > 0:
                for i in range(c.n_uav):
                    keep = [p for p in self.queue[i] if not p.get('dead')]
                    self.queue[i] = keep
            n = c.n_uav
            act = np.array([self.alive[i] and self.mode[i] != "landed" and len(self.queue[i]) > 0 for i in range(n)])
            tx_t = (self.pkt_kb() * 1024 * 8 / c.link_bps) + c.t_mac
            self._tx_t = tx_t
            load = np.array([min(len(self.queue[i]), c.max_tx_per_step) * tx_t if act[i] else 0.0 for i in range(n)])
            dc = (self.bytes_ctrl - self._c0) + (self.state_hello_bytes - self._h0)
            self._c0, self._h0 = self.bytes_ctrl, self.state_hello_bytes
            ctrl_air = dc * 8 / c.link_bps + (dc / max(c.hello_bytes, 1)) * c.t_mac
            self._ctrl_air = min(ctrl_air, 0.9)
            self._load = load
            self._D = np.linalg.norm(self.pos[:, None, :] - self.pos[None, :, :], axis=2)
        return Sim28.comms(self, t)

    def _per(self, d):
        c = self.c
        return min(1.0, c.per_max * (d / c.r_c) ** c.per_exp)

    def _lost(self, i):
        c = self.c
        D = self._D
        r = self._nx.get(i)
        if r is None:
            d, rr = 0.6 * c.r_c, None
        elif r == "GS":
            d, rr = float(np.linalg.norm(self.pos[i] - GS)), "GS"
        else:
            d, rr = float(D[i, r]), r
        sense = D[i] <= c.r_c
        g_sense = float(self._load[sense].sum() - self._load[i]) + self._ctrl_air
        if rr is None or rr == "GS":
            g_hid = 0.0
        else:
            hid = (D[rr] <= c.r_c) & (~sense)
            g_hid = float(self._load[hid].sum())
        g_tot = float(self._load[sense].sum()) + self._ctrl_air
        p_ok = (1 - self._per(d)) * np.exp(-c.kappa * g_sense) * np.exp(-c.hid_w * g_hid) * min(1.0, 1.0 / max(g_tot, 1e-9))
        self.chan_att += 1
        lost = self._rng.random() > p_ok
        self.chan_fail += int(lost)
        pk = self._cp.get(i)
        if pk is not None and c.retry_limit > 0:
            if lost:
                pk['att'] = pk.get('att', 0) + 1
                if pk['att'] >= c.retry_limit:
                    pk['dead'] = True; self.chan_drops += 1
            else:
                pk['att'] = 0
        return lost


def run_one31(cfg, seed):
    s = Sim31(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["state_hello_kb"] = s.state_hello_bytes / 1024
    r["total_kb"] = r["data_kb"] + r["ctrl_kb"]
    r["drops_origin"] = s.drops_origin
    r["drops_relay"] = s.drops_relay
    r["chan_fail_rate"] = s.chan_fail / max(s.chan_att, 1)
    r["chan_drops"] = s.chan_drops
    return r
