"""2.3a: kontrol trafiği muhasebesi düzeltmeleri (PROTOKOL.md "Deneyler 2.3a")."""
from dataclasses import dataclass

from netsim22 import Cfg22, Sim22


@dataclass
class Cfg23(Cfg22):
    mopso_charge: bool = False   # MOPSO her yeni keşifte tüm canlı düğümlere RREQ maliyeti öder
    disc_backoff: int = 0        # başarısız keşiften sonra bu kadar saniye yeni keşif yok (AODV/melez)


class Sim23(Sim22):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self.aodv_fail = {}

    def mopso_next(self, i):
        e0 = self.pso_evals
        r = Sim22.mopso_next(self, i)
        if self.c.mopso_charge and self.pso_evals > e0:
            live = sum(1 for j in range(self.c.n_uav) if j != i and self.alive[j] and self.mode[j] in ("patrol", "rtb"))
            self.n_rreq += live
            self.bytes_ctrl += live * self.c.rreq_bytes
        return r

    def aodv_next(self, i):
        b = self.c.disc_backoff
        if b and self.t - self.aodv_fail.get(i, -10**9) < b:
            return None
        n0 = self.n_rreq
        r = Sim22.aodv_next(self, i)
        if r is None and self.n_rreq > n0:
            self.aodv_fail[i] = self.t
        return r


def run_one23(cfg, seed):
    s = Sim23(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    return r
