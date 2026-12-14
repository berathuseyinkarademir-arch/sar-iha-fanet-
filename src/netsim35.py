"""Hakem düzeltmeleri için Sim34 eklentileri (varsayılan kapalı = Sim34 ile birebir aynı).
bproto: 'GS'ye yol var mı' bilgisi grafikten hazır verilmez; protokolle yayılır:
  Her düğüm duyduğu en yeni GS işaretinin zaman damgasını saklar. bp saniyede bir GS işaretini yayar ve düğümler
  sakladıkları damgayı durum mesajıyla komşulara iletir; her alım bloss olasılıkla kaybolur. Bilgi periyot başına bir sekme ilerler.
  Düğüm, damgasının yaşı bttl s'yi geçmediyse kendini 'bağlantılı' sayar.
frame_every: kamera karesi her saniye değil N saniyede bir işlenir (teyit penceresi için confirm_n = 3N verilir)."""
from dataclasses import dataclass

import numpy as np

from netsim33 import Sim33
from netsim34 import Cfg34, Sim34


@dataclass
class Cfg35(Cfg34):
    bproto: bool = False
    bp: int = 1
    bloss: float = 0.0
    bttl: int = 10
    frame_every: int = 1


class Sim35(Sim34):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self._stamp = np.full(c.n_uav, -1e9)
        self._brng = np.random.default_rng(seed + 55_000)
        self.conn_n = 0; self.conn_wrong = 0

    def frame(self, t, i, dets):
        if self.c.frame_every > 1 and (t + i) % self.c.frame_every:
            return
        return super().frame(t, i, dets)

    def _oracle(self):
        reach = {k for k in range(self.c.n_uav) if self.alive[k] and self.mode[k] in ("patrol", "rtb") and self.in_gs(k)}
        fr = list(reach)
        while fr:
            nx = []
            for a in fr:
                for b in self.neighbors(a):
                    if b not in reach: reach.add(b); nx.append(b)
            fr = nx
        return reach

    def comms(self, t):
        c = self.c
        if not (c.bproto and c.x_gate):
            return super().comms(t)
        up = [k for k in range(c.n_uav) if self.alive[k] and self.mode[k] in ("patrol", "rtb")]
        if t % c.bp == 0:
            old = self._stamp.copy()                      # bir periyotta bir sekme
            for k in up:
                best = old[k]
                if self.in_gs(k) and self._brng.random() >= c.bloss:
                    best = t
                for j in self.neighbors(k):
                    if old[j] > best and self._brng.random() >= c.bloss:
                        best = old[j]
                self._stamp[k] = best
        self._reach = {k for k in up if t - self._stamp[k] <= c.bttl}
        self._rt = t                                      # Sim34 kendi (hazır) hesabını yapmasın
        for k in self._reach:
            self._last_conn[k] = t
        truth = self._oracle()
        self.conn_n += len(up); self.conn_wrong += sum((k in truth) != (k in self._reach) for k in up)
        return Sim33.comms(self, t)


def run_one35(cfg, seed):
    s = Sim35(cfg, seed)
    r = s.run()
    r["total_kb"] = r["data_kb"] + r["ctrl_kb"]
    r["conn_wrong_frac"] = s.conn_wrong / max(s.conn_n, 1)
    return r
