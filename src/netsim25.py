"""2.4: konum hatası duyarlılığı (PROTOKOL.md "Deneyler 2.4"). Sim24'ü genişletir."""
from dataclasses import dataclass

import numpy as np

from netsim24 import Cfg24, Sim24


@dataclass
class Cfg25(Cfg24):
    gps_sigma: float = 0.0      # her ham algılama konumuna N(0, sigma^2) gürültü (m, iki eksen)


class Sim25(Sim24):
    def detections(self, t, i, qi):
        out = Sim24.detections(self, t, i, qi)
        s = self.c.gps_sigma
        if s <= 0 or not out:
            return out
        rng = np.random.default_rng([self.seed, t, i, 60000])
        z = rng.normal(0.0, s, (len(out), 2))
        return [((x + z[j]) if x is not None else x, k) for j, (x, k) in enumerate(out)]


def run_one25(cfg, seed):
    s = Sim25(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["packets_per_victim"] = r["packets_created"] / max(cfg.n_victims, 1)
    return r
