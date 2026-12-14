"""2.3b: gerçek yapay arı kolonisi (Karaboga ABC) ile yol optimizasyonu (PROTOKOL.md "Deneyler 2.3b")."""
from dataclasses import dataclass

import numpy as np

from netsim23 import Cfg23, Sim23


@dataclass
class Cfg24(Cfg23):
    rabc: str = ""          # "" kapalı | "path": yalnız yol | "hyb": yol yoksa en yakın komşuya taşı
    abc_sn: int = 20
    abc_cycles: int = 12
    abc_limit: int = 10


class Sim24(Sim23):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self.rabc_route = {}
        self.rabc_fail = {}
        self.abc_evals = 0

    def rabc_next(self, i):
        c = self.c
        r = self.rabc_route.get(i)
        if r and self.t - r[1] <= c.route_ttl and all(self.alive[j] and self.mode[j] in ("patrol", "rtb") for j in r[0]):
            if all(np.linalg.norm(self.pos[a] - self.pos[b]) <= c.r_c for a, b in zip([i] + list(r[0][:-1]), r[0])):
                return r[0][0] if r[0] else "GS"
        if self.t - self.rabc_fail.get(i, -10**9) < max(c.disc_backoff, 5):
            return None
        live = [j for j in range(c.n_uav) if j != i and self.alive[j] and self.mode[j] in ("patrol", "rtb")]
        self.n_rreq += len(live)
        self.bytes_ctrl += len(live) * c.rreq_bytes
        rng = np.random.default_rng((self.seed * 1_000_003 + self.t * 131 + i + 7) % (2**32))
        n, SN = c.n_uav, c.abc_sn

        def fit(x):
            pa = self._decode(i, x, live)
            self.abc_evals += 1
            return (self._cost(pa), pa) if pa is not None else (1e9, None)

        X = rng.random((SN, n))
        F = np.empty(SN); P = [None] * SN; trial = np.zeros(SN, int)
        for k in range(SN):
            F[k], P[k] = fit(X[k])
        bi = int(np.argmin(F)); best = (F[bi], P[bi])

        def neighbour(k):
            m = int(rng.integers(SN - 1)); m += m >= k
            j = int(rng.integers(n))
            v = X[k].copy()
            v[j] = np.clip(X[k, j] + rng.uniform(-1, 1) * (X[k, j] - X[m, j]), 0, 1)
            return v

        def try_improve(k):
            nonlocal best
            v = neighbour(k); f, pa = fit(v)
            if f < F[k]:
                X[k], F[k], P[k], trial[k] = v, f, pa, 0
                if f < best[0]:
                    best = (f, pa)
            else:
                trial[k] += 1

        for _ in range(c.abc_cycles):
            for k in range(SN):                      # işçi arılar
                try_improve(k)
            q = 1.0 / (1.0 + F); q = q / q.sum()     # gözcü arılar: uygunlukla rulet
            for k in rng.choice(SN, size=SN, p=q):
                try_improve(int(k))
            for k in np.nonzero(trial > c.abc_limit)[0]:   # kaşif arılar
                X[k] = rng.random(n); F[k], P[k] = fit(X[k]); trial[k] = 0
                if F[k] < best[0]:
                    best = (F[k], P[k])
        if best[1] is None:
            self.rabc_fail[i] = self.t
            return None
        self.rabc_route[i] = (best[1], self.t)
        return best[1][0] if best[1] else "GS"

    def choose_next(self, i, pkt):
        c = self.c
        if not c.rabc or self.in_gs(i):
            return Sim23.choose_next(self, i, pkt)
        n = self.rabc_next(i)
        if n is not None or c.rabc == "path":
            return n
        saved = c.policy
        try:
            c.policy = "GREEDY"
            return Sim23.choose_next(self, i, pkt)   # hyb değilken değil; Sim22 hyb kapalı => açgözlü taşıma
        finally:
            c.policy = saved


def run_one24(cfg, seed):
    s = Sim24(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["abc_evals"] = s.abc_evals
    return r
