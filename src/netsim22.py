"""Deneyler 2.2: melez yönlendirme (PROTOKOL.md "Deneyler 2.2"). Sim21'i genişletir; netsim.py/netsim21.py değişmez."""
from dataclasses import dataclass

from netsim import GS
from netsim21 import Cfg21, Sim21


@dataclass
class Cfg22(Cfg21):
    hyb: str = ""           # "" kapalı | "G": yol yoksa en yakın komşuya taşı | "ABC": yol yoksa ABC ile taşı


class Sim22(Sim21):
    def choose_next(self, i, pkt):
        c = self.c
        if not c.hyb or self.in_gs(i):
            return Sim21.choose_next(self, i, pkt)
        n = self.aodv_next(i)               # tam yol varsa onu kullan
        if n is not None:
            return n
        saved = c.policy
        try:
            c.policy = "ABC" if c.hyb == "ABC" else "GREEDY"
            return Sim21.choose_next(self, i, pkt)
        finally:
            c.policy = saved

    def first_report(self):
        import numpy as np
        t = np.full(self.c.n_victims, self.c.t_max, float)
        for d in self.delivered.values():
            if d["victim"] >= 0:
                t[d["victim"]] = min(t[d["victim"]], d["t"])
        return float(t.mean())


def run_one22(cfg, seed):
    s = Sim22(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    return r
