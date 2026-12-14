"""Literatürden ek taban yöntemler (PROTOKOL.md "Güçlü taban yöntemler"): GPSR (açgözlü mod), OLSR (proaktif), Spray-and-Wait, Epidemic.
Sim26'yı genişletir; netsim.py ve önceki dosyalar değişmez.

Muhasebe: komşu konum/Hello baytı (state_hello_bytes) tüm yöntemler için aynıdır ve ctrl_kb'ye girmez. OLSR'nin TC taşması ctrl_kb'ye girer.
Spray-and-Wait/Epidemic: veri baytı (data_kb) her kopya iletimini sayar; özet-vektör (summary vector) değişimi ve teslim sonrası kopya silme (ACK)
bedelsiz varsayılır -- bu, çok kopyalı yöntemler lehine bir varsayımdır.
"""
from dataclasses import dataclass

import numpy as np

from netsim import GS
from netsim26 import Cfg26, Sim26


@dataclass
class Cfg27(Cfg26):
    sw_copies: int = 4         # Spray-and-Wait kopya sayısı L (ikili bölme)
    tc_period: int = 5         # OLSR TC/topoloji yenileme periyodu (s)
    tc_bytes: int = 60         # OLSR TC mesajı


class Sim27(Sim26):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self.olsr_t = -10**9
        self.olsr_nh = {}
        self.drops_origin = 0
        self.drops_relay = 0

    # ------------------------------------------------------------ OLSR
    def olsr_refresh(self):
        c = self.c
        live = [j for j in range(c.n_uav) if self.alive[j] and self.mode[j] in ("patrol", "rtb")]
        adj = {a: [b for b in live if b != a and np.linalg.norm(self.pos[a] - self.pos[b]) <= c.r_c] for a in live}
        goal = [a for a in live if self.in_gs(a)]
        nh = {a: "GS" for a in goal}
        frontier = list(goal)
        while frontier:
            nxt = []
            for a in frontier:
                for b in adj[a]:
                    if b not in nh:
                        nh[b] = a
                        nxt.append(b)
            frontier = nxt
        self.olsr_nh = nh
        self.olsr_t = self.t
        self.n_rreq += 0
        self.bytes_ctrl += len(live) * len(live) * c.tc_bytes     # her düğümün TC'si, her düğümce bir kez yeniden yayınlanır

    def olsr_next(self, i):
        if self.t - self.olsr_t >= self.c.tc_period:
            self.olsr_refresh()
        n = self.olsr_nh.get(i)
        if n is None or n == "GS":
            return n
        if not self.alive[n] or self.mode[n] not in ("patrol", "rtb") or np.linalg.norm(self.pos[i] - self.pos[n]) > self.c.r_c:
            return None
        return n

    # ------------------------------------------------------------ GPSR (yalnız açgözlü mod)
    def gpsr_next(self, i):
        dself = np.linalg.norm(self.pos[i] - GS)
        nb = [j for j in self.neighbors(i) if np.linalg.norm(self.pos[j] - GS) < dself
              and not (self.c.backpressure and len(self.queue[j]) >= self.c.buf_cap)]
        return min(nb, key=lambda j: np.linalg.norm(self.pos[j] - GS)) if nb else None

    def choose_next(self, i, pkt):
        p = self.c.policy
        if p in ("GPSR", "OLSR"):
            if self.in_gs(i):
                return "GS"
            return self.gpsr_next(i) if p == "GPSR" else self.olsr_next(i)
        return Sim26.choose_next(self, i, pkt)

    # ------------------------------------------------------------ Spray-and-Wait / Epidemic
    def comms(self, t):
        c = self.c
        if c.policy not in ("SW", "EPI"):
            return Sim26.comms(self, t)
        if c.central or c.central_buf:
            return Sim26.comms(self, t)
        self.update_links(t)
        self.state_hello_bytes += c.hello_bytes * sum(
            1 for i in range(c.n_uav) if self.alive[i] and self.linked[i] and self.mode[i] in ("patrol", "rtb"))
        alive = self.alive.copy()
        self.alive = alive & self.linked
        try:
            for i in range(c.n_uav):
                if not self.alive[i] or not self.queue[i] or self.mode[i] == "landed":
                    continue
                sent, rest = 0, []
                for pkt in self.queue[i]:
                    if pkt["id"] in self.delivered:
                        continue
                    if "holders" not in pkt:
                        pkt["holders"] = {i}
                        pkt["copies"] = c.sw_copies
                    if sent >= c.max_tx_per_step:
                        rest.append(pkt)
                        continue
                    air = pkt["kb"] * 1024 * 8 / c.link_bps
                    if self.in_gs(i):
                        self._tx(i, pkt, air); sent += 1
                        if not (c.link_loss > 0 and self.u_loss[t, i, min(sent - 1, c.max_tx_per_step - 1)] < c.link_loss):
                            pkt["hops"] += 1
                            self.deliver(pkt, i)
                            continue
                        rest.append(pkt)
                        continue
                    if c.policy == "EPI" or pkt["copies"] > 1:
                        for j in self.neighbors(i):
                            if sent >= c.max_tx_per_step:
                                break
                            if j in pkt["holders"] or len(self.queue[j]) >= c.buf_cap:
                                continue
                            self._tx(i, pkt, air); sent += 1
                            if c.link_loss > 0 and self.u_loss[t, i, min(sent - 1, c.max_tx_per_step - 1)] < c.link_loss:
                                continue
                            give = 1 if c.policy == "EPI" else pkt["copies"] // 2
                            if c.policy == "SW":
                                pkt["copies"] -= give
                            pkt["holders"].add(j)
                            self.enqueue(j, dict(pkt, copies=give, hops=pkt["hops"] + 1))
                            self.forwarded[j] += 1
                            if c.policy == "SW" and pkt["copies"] <= 1:
                                break
                    rest.append(pkt)
                self.queue[i] = rest
        finally:
            self.alive = alive

    def enqueue(self, j, p):
        if len(self.queue[j]) >= self.c.buf_cap:
            if p.get("hops", 0) == 0:
                self.drops_origin += 1
            else:
                self.drops_relay += 1
        return Sim26.enqueue(self, j, p)

    def _tx(self, i, pkt, air):
        c = self.c
        e = c.p_tx * air / 3600.0
        self.spend(i, e); self.rf_wh += e
        self.bytes_data += pkt["kb"] * 1024


def run_one27(cfg, seed):
    s = Sim27(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["state_hello_kb"] = s.state_hello_bytes / 1024
    r["total_kb"] = r["data_kb"] + r["ctrl_kb"]
    r["drops_origin"] = s.drops_origin
    r["drops_relay"] = s.drops_relay
    return r
