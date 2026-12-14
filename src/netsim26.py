"""Tampon geri basıncı (backpressure): alıcı tamponu doluysa gönderici paketi tutar (komşu tampon doluluğu Hello ile bilinir)."""
from dataclasses import dataclass

import numpy as np

from netsim import GS
from netsim25 import Cfg25, Sim25


@dataclass
class Cfg26(Cfg25):
    backpressure: bool = False     # True: dolu tamponlu komşuya iletim yok; taşıma adımında boş tamponlu en yakın ileri komşu seçilir


class Sim26(Sim25):
    def choose_next(self, i, pkt):
        n = Sim25.choose_next(self, i, pkt)
        c = self.c
        if not c.backpressure or n is None or n == "GS" or len(self.queue[n]) < c.buf_cap:
            return n
        dself = np.linalg.norm(self.pos[i] - GS)
        alt = [j for j in self.neighbors(i) if j not in pkt["visited"] and len(self.queue[j]) < c.buf_cap
               and np.linalg.norm(self.pos[j] - GS) < dself and self.pct(j) > c.role_min_pct]
        if not alt:
            return None
        return min(alt, key=lambda j: np.linalg.norm(self.pos[j] - GS))


def run_one26(cfg, seed):
    s = Sim26(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["state_hello_kb"] = s.state_hello_bytes / 1024
    return r
