"""EİAK geliştirme varyantları (Sim33'ü genişletir). Hepsi bayrakla; varsayılan kapalı = önceki davranış.
x_relax_after: paket aday yokken bu kadar sn bekledikten sonra, GS'ye en yakın uygun (tamponu dolu olmayan, pili > role_min_pct, uğranmamış) komşuya,
   kendisinden daha yakın olmasa da, verilir (yanal sıçrama; ziyaret kümesi döngüyü engeller).
x_dedup: röle tamponunda aynı afetzedenin raporu zaten varsa ikincisi atılır (gerçek sistemde ~15 m konum eşleşmesi; simülatörde afetzede kimliği ile eşdeğer). Yalnız k >= 0 paketler.
x_lb: en iyi uygunluğun x_lb içindeki adaylar arasında en kısa kuyruklu seçilir.
x_head: tampon doluyken en eski paket atılıp yenisi alınır (drop-head)."""
from dataclasses import dataclass

import numpy as np

from netsim import GS
from netsim33 import Cfg33, Sim33


@dataclass
class Cfg34(Cfg33):
    x_relax_after: int = 0
    x_dedup: bool = False
    x_lb: float = 0.0
    x_head: bool = False
    x_look: bool = False
    x_gate: bool = False
    x_gate_h: int = 0
    x_gate_w: int = 0      # kural A: kapı yalnız düğüm son W s içinde GS'ye bağlı olduysa etkin
    x_gate_to: int = 0     # kural B: paket kapıda toplam tau adım bekledikten sonra kapı o paket için kalkar


class Sim34(Sim33):
    def __init__(self, c, seed):
        super().__init__(c, seed)
        self.x_dedup_n = 0; self.x_relax_n = 0; self._last_conn = {}

    def choose_next(self, i, pkt):
        n = Sim33.choose_next(self, i, pkt)
        c = self.c
        if c.policy != "ABC" or c.hyb or self.in_gs(i):
            return n
        dself = np.linalg.norm(self.pos[i] - GS)
        nbs = [j for j in self.neighbors(i) if j not in pkt["visited"] and self.pct(j) > c.role_min_pct and len(self.queue[j]) < c.buf_cap]
        n2 = n
        if c.x_lb > 0:
            fw = [j for j in nbs if np.linalg.norm(self.pos[j] - GS) < dself]
            if fw:
                sc = {j: c.w_e * self.pct(j) / 100.0 + c.w_p * (dself - np.linalg.norm(self.pos[j] - GS)) / c.r_c
                      + c.w_q * (1.0 - len(self.queue[j]) / c.buf_cap) for j in fw}
                top = max(sc.values())
                n2 = min([j for j in fw if sc[j] >= top - c.x_lb], key=lambda j: len(self.queue[j]))
        if n2 is None and c.x_look:
            best = None; bd = 1e18
            for j in nbs:
                for k in self.neighbors(j):
                    if k == i or k in pkt["visited"] or k == j: continue
                    if self.in_gs(j):
                        continue
                    dk = np.linalg.norm(self.pos[k] - GS)
                    if dk < dself and self.pct(k) > c.role_min_pct and dk < bd:
                        bd = dk; best = j
            if best is not None:
                n2 = best; self.x_relax_n += 1
        if n2 is None and c.x_relax_after > 0:
            pkt["wt"] = pkt.get("wt", 0) + 1
            if pkt["wt"] >= c.x_relax_after and nbs:
                n2 = min(nbs, key=lambda j: np.linalg.norm(self.pos[j] - GS)); pkt["wt"] = 0; self.x_relax_n += 1
        elif n2 is not None:
            pkt["wt"] = 0
        if c.x_gate and n2 is not None and n2 != "GS":
            if c.x_gate_h > 0:
                if getattr(self, "_rt", -10**9) // c.x_gate_h != self.t // c.x_gate_h:
                    self._rt = self.t
                    nodes = [k for k in range(c.n_uav) if self.alive[k] and self.mode[k] in ("patrol", "rtb")]
                    reach = {k for k in nodes if self.in_gs(k)}; fr = list(reach)
                    while fr:
                        nx = []
                        for a in fr:
                            for b in self.neighbors(a):
                                if b not in reach: reach.add(b); nx.append(b)
                        fr = nx
                    self._reach = reach
                if i not in self._reach:
                    block = True
                    if c.x_gate_w > 0:
                        block = self.t - self._last_conn.get(i, -10**9) <= c.x_gate_w
                    if c.x_gate_to > 0 and block:
                        pkt["gw"] = pkt.get("gw", 0) + 1
                        block = pkt["gw"] <= c.x_gate_to
                    if block: n2 = None
            else:
                seen = {i}; fr = [i]; ok = False
                while fr and not ok:
                    nx = []
                    for a in fr:
                        for b in self.neighbors(a):
                            if b not in seen:
                                seen.add(b); nx.append(b)
                                if self.in_gs(b): ok = True
                    fr = nx
                if not ok: n2 = None
        if n2 is not n:
            self._nx[i] = n2
        return n2

    def comms(self, t):
        c = self.c
        if c.x_gate_w > 0 and t % c.x_gate_h == 0:      # bağlantı geçmişi (Hello bitinden öğrenilir)
            reach = {k for k in range(c.n_uav) if self.alive[k] and self.mode[k] in ("patrol", "rtb") and self.in_gs(k)}
            fr = list(reach)
            while fr:
                nx = []
                for a in fr:
                    for b in self.neighbors(a):
                        if b not in reach: reach.add(b); nx.append(b)
                fr = nx
            for k in reach: self._last_conn[k] = t
        return super().comms(t)

    def enqueue(self, j, p):
        c = self.c
        if c.x_dedup and p.get("victim", -1) >= 0 and any(q.get("victim", -2) == p["victim"] for q in self.queue[j]):
            self.x_dedup_n += 1
            return True
        if c.x_head and len(self.queue[j]) >= c.buf_cap:
            if p.get("hops", 0) == 0: self.drops_origin += 1
            else: self.drops_relay += 1
            self.dropped += 1
            self.queue[j].pop(0); self.queue[j].append(p)
            return True
        return super().enqueue(j, p)


def run_one34(cfg, seed):
    s = Sim34(cfg, seed)
    r = s.run()
    r["first_report_s"] = s.first_report()
    r["state_hello_kb"] = s.state_hello_bytes / 1024
    r["total_kb"] = r["data_kb"] + r["ctrl_kb"]
    r["drops_origin"] = s.drops_origin
    r["drops_relay"] = s.drops_relay
    r["chan_fail_rate"] = s.chan_fail / max(s.chan_att, 1)
    r["chan_drops"] = s.chan_drops
    r["adapt_frac"] = s.adapt_on / max(s.adapt_n, 1)
    r["x_dedup"] = s.x_dedup_n
    r["x_relax"] = s.x_relax_n
    return r
