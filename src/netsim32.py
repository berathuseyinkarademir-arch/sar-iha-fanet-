"""Yanlış alarm zamansal korelasyonu (fa_persist) ve yük-uyarlamalı teyit (adapt). Sim31'i genişletir.
fa_persist q: bir kareden sonraki karede aynı yerde (yer sabit) kısa ömürlü sahte nesnenin tekrar görünme olasılığı (hareketli nesne/gölge gibi
tek karelik olmayan yanlış alarmlar). q=0 önceki modeldir. Zincir: tekrar eden de tekrar edebilir. Tekilleştirme aynı konumun yeniden raporlanmasını önler,
ama her yeni konum teyit kuralını (2/3) q olasılığıyla geçer.
adapt: yerel tampon doluluğu ≥ adapt_hi ise teyit kuralı 3/3'e sıkılaşır (aksi halde confirm_m).
"""
from dataclasses import dataclass

import numpy as np

from netsim31 import Cfg31, Sim31


@dataclass
class Cfg32(Cfg31):
    fa_persist: float = 0.0
    adapt: bool = False
    adapt_hi: float = 0.5
    adapt_m: int = 3


class Sim32(Sim31):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self.u_pers = np.random.default_rng(seed + 50_000).random((c.t_max, c.n_uav))
        self.last_fa = [None] * c.n_uav
        self.adapt_on = 0
        self.adapt_n = 0

    def detections(self, t, i, qi):
        out = super().detections(t, i, qi)
        c = self.c
        if c.fa_persist > 0 and c.fa_world:
            lf = self.last_fa[i]
            if lf is not None and np.linalg.norm(lf - self.pos[i]) <= c.r_s and self.u_pers[t, i] < c.fa_persist * qi:
                out.append((lf, -1))
            fas = [x for x, k in out if k < 0 and x is not None]
            self.last_fa[i] = fas[-1] if fas else None
        return out

    def frame(self, t, i, dets):
        c = self.c
        if not c.adapt:
            return super().frame(t, i, dets)
        hi = len(self.queue[i]) >= c.adapt_hi * c.buf_cap
        self.adapt_n += 1; self.adapt_on += int(hi)
        m0 = c.confirm_m
        c.confirm_m = c.adapt_m if hi else m0
        try:
            return super().frame(t, i, dets)
        finally:
            c.confirm_m = m0


def run_one32(cfg, seed):
    s = Sim32(cfg, seed)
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
