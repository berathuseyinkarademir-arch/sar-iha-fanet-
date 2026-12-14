#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
netsim.py - Akış şeması v2 (AKIS_SEMASI_v2.md) için saf Python ağ/enerji simülatörü.
AirSim veya başka bir oyun motoru KULLANMAZ.

Dedektör bir PROFİL ile temsil edilir: kare başına tespit olasılığı (p_frame) ve kare başına yanlış alarm
olasılığı (fp_frame). Bu değerler uygulamada gerçek YOLOv5s ölçümlerinden (T1/T2) gelir;
buradaki varsayılanlar YER TUTUCUDUR ve sonuç olarak raporlanamaz.
"""
from __future__ import annotations
import math
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

import csv
import numpy as np

GS = np.array([0.0, 0.0])


@dataclass
class Cfg:
    # --- senaryo
    n_uav: int = 6
    n_victims: int = 8
    area_x: float = 1400.0          # kuzey (m)
    area_y: float = 1200.0          # doğu (m), -600..+600
    split: str = "y"                # sektör ekseni: y = yan yana şeritler (örgü), x = GS'den uzağa dizili (zincir)
    buf_cap: int = 50               # düğüm tampon kapasitesi (paket); taşan paket düşer
    t_max: int = 2400               # s (dt = 1 s)
    speed: float = 8.0
    r_c: float = 360.0
    r_s: float = 60.0
    # --- enerji (Wh) / güç (W); Zeng ve ark. döner kanat modelinden türetilmiş değerler (parametre tablosu)
    e_max_wh: float = 100.0
    p_move: float = 129.0 + 15.0    # itki(8 m/s) + aviyonik
    p_radio_idle: float = 2.0
    p_tx: float = 3.0
    e_margin_pct: float = 5.0
    batt_lo: float = 40.0           # başlangıç bataryası U(lo, hi) %
    batt_hi: float = 100.0
    # --- dedektör profili (YER TUTUCU, gerçek ölçümle değiştirilecek)
    p_frame: float = 0.5
    fp_frame: float = 0.002
    # --- ağ
    link_bps: float = 250_000.0
    coord_kb: float = 0.15
    crop_kb: float = 8.0
    hello_bytes: int = 40
    rreq_bytes: int = 40
    route_ttl: int = 10
    max_tx_per_step: int = 3
    link_loss: float = 0.0          # paket kaybı olasılığı (ideal disk = 0)
    fail_hazard: float = 0.0        # İHA başına saniyelik arıza olasılığı
    # --- politika / v2 bayrakları
    policy: str = "ABC"             # ABC | GREEDY | AODV
    w1: float = 0.6
    w2: float = 0.4
    role_min_pct: float = 20.0
    k_confirm: int = 1
    crop: bool = False
    ack: bool = False
    ack_timeout: int = 60
    rtb: bool = True
    wait_mode: str = "1s"           # none | 1s (şema, 1 Hz) | 5hz (sabit sinyal arama 5/s) | adaptive (30 s / 5 s)
    buf_enable: bool = True         # False: izolasyonda paket tamponlanmaz, düşer
    # --- merkezi mimari (N6) ve zorunlu arıza
    central: bool = False           # True: İHA ham video akıtır, tespit merkezde (lider İHA 0) yapılır
    video_bps: float = 1.5e6        # makaledeki 1-2 Mbps ham video varsayımı
    force_fail_uav: int = -1        # t = force_fail_t anında bu İHA düşer (lider arızası)
    force_fail_t: int = -1
    mopso_particles: int = 20
    mopso_iters: int = 25
    mopso_lambda: float = 1.0       # MOPSO maliyeti: hop + lambda * sum(1 - E_rem/E_max) (skalerleştirilmiş çok amaçlı)
    # --- yeniden raporlama engeli
    cooldown: int = 300
    # --- rota
    wp_file: str = ""               # waypoint .csv (uav_id,wp_index,x_m,y_m); make_waypoints.py üretir


def _lawnmower(x0, x1, y0, y1, step):
    """Şerit tarama: y boyunca ileri-geri, x boyunca ilerleyen şeritler (güneyden kuzeye)."""
    pts, ys, up = [], np.arange(y0 + step / 2, y1, step), True
    for y in ys:
        a, b = (x0, x1) if up else (x1, x0)
        pts += [(a, y), (b, y)]
        up = not up
    return np.array(pts, float)


def build_paths(c):
    """Görev öncesi plan: alan İHA sayısına bölünür, her bölge şerit tarama deseniyle gezilir."""
    paths = []
    if c.split == "y":
        w = c.area_y / c.n_uav
        for i in range(c.n_uav):
            y0 = -c.area_y / 2 + i * w
            wp = _lawnmower(200.0, c.area_x, y0, y0 + w, 2 * c.r_s)
            paths.append(wp if len(wp) else np.array([[c.area_x / 2, y0 + w / 2]]))
    else:   # "x": her İHA GS'den farklı uzaklıktaki bir x-bandını tarar (zincir)
        w = (c.area_x - 200.0) / c.n_uav
        for i in range(c.n_uav):
            x0 = 200.0 + i * w
            wp = _lawnmower(-c.area_y / 2, c.area_y / 2, x0, x0 + w, 2 * c.r_s)[:, ::-1]
            paths.append(wp if len(wp) else np.array([[x0 + w / 2, 0.0]]))
    return paths


def load_waypoints(path, n_uav):
    """Waypoint dosyasını satır satır okur; her İHA için wp_index sırasında nokta listesi döner."""
    rows = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.setdefault(int(r["uav_id"]), []).append((int(r["wp_index"]), float(r["x_m"]), float(r["y_m"])))
    if sorted(rows) != list(range(n_uav)):
        raise ValueError(f"{path}: İHA kimlikleri {sorted(rows)}, beklenen 0..{n_uav - 1}")
    return [np.array([(x, y) for _, x, y in sorted(rows[i])], float) for i in range(n_uav)]


class Sim:
    def __init__(self, cfg: Cfg, seed: int):
        self.c, self.seed = cfg, seed
        c = cfg
        rs = np.random.default_rng(seed)                   # senaryo akışı (politikalar arası ortak)
        self.vic = np.column_stack([rs.uniform(300, c.area_x, c.n_victims),
                                    rs.uniform(-c.area_y / 2, c.area_y / 2, c.n_victims)])
        self.vic_cls = rs.integers(0, 2, c.n_victims)      # 0 sağlam, 1 yaralı
        batt = rs.uniform(c.batt_lo, c.batt_hi, c.n_uav) / 100.0 * c.e_max_wh
        # rastgele sayılar önceden üretilir -> aynı tohumda tüm politikalarda aynı tespit/arıza olayları
        rd = np.random.default_rng(seed + 10_000)
        self.u_det = rd.random((c.t_max, c.n_uav, c.n_victims))
        self.u_fa = rd.random((c.t_max, c.n_uav))
        self.u_fail = rd.random((c.t_max, c.n_uav))
        self.u_loss = rd.random((c.t_max, c.n_uav, c.max_tx_per_step))
        # rota: waypoint .csv dosyası verilmişse satır satır okunur; verilmemişse aynı desen bellekte üretilir
        self.paths = load_waypoints(c.wp_file, c.n_uav) if c.wp_file else build_paths(c)
        self.pos = np.zeros((c.n_uav, 2))
        self.e = batt.copy()                               # Wh
        self.e0 = batt.copy()
        self.alive = np.ones(c.n_uav, bool)
        self.mode = ["patrol"] * c.n_uav                   # patrol | rtb | landed | dead
        self.wp = [0] * c.n_uav
        self.queue: List[List[dict]] = [[] for _ in range(c.n_uav)]
        self.unacked: List[List[dict]] = [[] for _ in range(c.n_uav)]
        self.consec = np.zeros((c.n_uav, c.n_victims), int)
        self.last_rep: Dict = {}
        self.next_hello = [0] * c.n_uav
        self.route: Dict[int, tuple] = {}
        self.pid = 0
        # sonuçlar
        self.delivered: Dict[int, dict] = {}
        self.created: Dict[int, dict] = {}
        self.lost_ids = set()
        self.bytes_data = 0.0
        self.bytes_ctrl = 0.0
        self.n_hello = 0
        self.n_rreq = 0
        self.forwarded = np.zeros(c.n_uav, int)
        self.first_death: Optional[int] = None
        self.crashes = 0
        self.dropped = 0
        self.q = np.ones(cfg.n_uav)
        self.util_max = 0.0
        self.max_step_bytes = 0.0
        self.q_sum = 0.0; self.q_n = 0
        self.dropped_iso = 0
        self.rf_wh = 0.0
        self.pso_evals = 0
        self.mopso_route: Dict[int, tuple] = {}
        self.mopso_fail: Dict[int, int] = {}
        self.min_batt_pct = 100.0

    # ---------------------------------------------------------------- yardımcılar
    def pct(self, i):
        return 100.0 * self.e[i] / self.c.e_max_wh

    def e_return_pct(self, i):
        d = float(np.linalg.norm(self.pos[i] - GS))
        return 100.0 * (d / self.c.speed) * self.c.p_move / 3600.0 / self.c.e_max_wh

    def neighbors(self, i):
        d = np.linalg.norm(self.pos - self.pos[i], axis=1)
        return [j for j in range(self.c.n_uav) if j != i and self.alive[j] and self.mode[j] in ("patrol", "rtb") and d[j] <= self.c.r_c]

    def in_gs(self, i):
        return np.linalg.norm(self.pos[i] - GS) <= self.c.r_c

    def spend(self, i, wh):
        self.e[i] -= wh

    def pkt_kb(self):
        return self.c.coord_kb + (self.c.crop_kb if self.c.crop else 0.0)

    def kill(self, i, crash):
        if not self.alive[i]:
            return
        self.alive[i] = False
        self.mode[i] = "dead"
        self.queue[i], self.unacked[i] = [], []   # düğümdeki veri kopyaları kaybolur
        if self.first_death is None:
            self.first_death = self.t
        if crash:
            self.crashes += 1

    # ---------------------------------------------------------------- yönlendirme
    def aodv_next(self, i):
        """BFS ile en az sekmeli yol; rota keşfi kontrol trafiği üretir (RREQ taşması)."""
        r = self.route.get(i)
        if r and self.t - r[1] <= self.c.route_ttl and all(self.alive[j] for j in r[0]):
            path = r[0]
            ok = all(np.linalg.norm(self.pos[a] - self.pos[b]) <= self.c.r_c for a, b in zip([i] + list(path[:-1]), path))
            if ok:
                return path[0] if path else None
        # keşif: tüm canlı düğümlere RREQ
        live = [j for j in range(self.c.n_uav) if self.alive[j] and self.mode[j] in ("patrol", "rtb")]
        self.n_rreq += len(live)
        self.bytes_ctrl += len(live) * self.c.rreq_bytes
        # BFS
        prev, frontier, seen = {i: None}, [i], {i}
        goal = None
        while frontier and goal is None:
            nxt = []
            for a in frontier:
                if np.linalg.norm(self.pos[a] - GS) <= self.c.r_c:
                    goal = a
                    break
                for b in live:
                    if b not in seen and np.linalg.norm(self.pos[a] - self.pos[b]) <= self.c.r_c:
                        seen.add(b)
                        prev[b] = a
                        nxt.append(b)
            frontier = nxt
        if goal is None:
            return None
        path, x = [], goal
        while x is not None:
            path.append(x)
            x = prev[x]
        path = path[::-1][1:]       # i hariç
        self.route[i] = (path, self.t)
        return path[0] if path else "GS"

    # ---------------------------------------------------------------- MOPSO yönlendirme (taban)
    def _decode(self, i, prio, live_set):
        """Öncelik vektörü kodlaması: i'den başlayıp en yüksek öncelikli ziyaret edilmemiş komşuya gider; GS menziline varınca biter."""
        path, cur, seen = [], i, {i}
        for _ in range(self.c.n_uav):
            if self.in_gs(cur):
                return path
            cand = [j for j in live_set if j not in seen and np.linalg.norm(self.pos[cur] - self.pos[j]) <= self.c.r_c]
            if not cand:
                return None
            nx = max(cand, key=lambda j: prio[j])
            path.append(nx); seen.add(nx); cur = nx
        return path if self.in_gs(cur) else None

    def _cost(self, path):
        return len(path) + self.c.mopso_lambda * sum(1.0 - self.pct(j) / 100.0 for j in path)

    def mopso_next(self, i):
        c = self.c
        r = self.mopso_route.get(i)
        if r and self.t - r[1] <= c.route_ttl and all(self.alive[j] and self.mode[j] in ("patrol", "rtb") for j in r[0]):
            if all(np.linalg.norm(self.pos[a] - self.pos[b]) <= c.r_c for a, b in zip([i] + list(r[0][:-1]), r[0])):
                return r[0][0] if r[0] else "GS"
        if self.t - self.mopso_fail.get(i, -10**9) < 5:      # başarısız keşif: 5 s boyunca yeniden denenmez
            return None
        live = [j for j in range(c.n_uav) if j != i and self.alive[j] and self.mode[j] in ("patrol", "rtb")]
        rng = np.random.default_rng((self.seed * 1_000_003 + self.t * 131 + i) % (2**32))
        P, n = c.mopso_particles, c.n_uav
        X = rng.random((P, n)); V = np.zeros((P, n))
        def fit(p):
            pa = self._decode(i, p, live); self.pso_evals += 1
            return (self._cost(pa), pa) if pa is not None else (1e9, None)
        pb = X.copy(); pf = np.empty(P); pp = [None] * P
        for k in range(P):
            pf[k], pp[k] = fit(X[k])
        g = int(np.argmin(pf)); gb, gf, gp = pb[g].copy(), pf[g], pp[g]
        for _ in range(c.mopso_iters):
            r1, r2 = rng.random((P, n)), rng.random((P, n))
            V = 0.7 * V + 1.5 * r1 * (pb - X) + 1.5 * r2 * (gb - X); X = np.clip(X + V, 0, 1)
            for k in range(P):
                f, pa = fit(X[k])
                if f < pf[k]:
                    pf[k], pb[k], pp[k] = f, X[k].copy(), pa
                    if f < gf: gf, gb, gp = f, X[k].copy(), pa
        if gp is None:
            self.mopso_fail[i] = self.t
            return None
        self.mopso_route[i] = (gp, self.t)
        return gp[0] if gp else "GS"

    def choose_next(self, i, pkt):
        c = self.c
        if self.in_gs(i):
            return "GS"
        if c.policy == "MOPSO":
            return self.mopso_next(i)
        if c.policy == "AODV":
            return self.aodv_next(i)
        nb = [j for j in self.neighbors(i) if j not in pkt["visited"]]
        dself = np.linalg.norm(self.pos[i] - GS)
        nb = [j for j in nb if np.linalg.norm(self.pos[j] - GS) < dself]     # geri sekme yok
        if c.policy == "GREEDY":
            return min(nb, key=lambda j: np.linalg.norm(self.pos[j] - GS)) if nb else None
        # ABC: işçi (menzilde GS) -> yukarıda; gözcü: fitness; alt sınırın altındaki düğüm rotadan çıkar
        nb = [j for j in nb if self.pct(j) > c.role_min_pct]
        if not nb:
            return None
        def fit(j):
            d = np.linalg.norm(self.pos[i] - self.pos[j])
            return c.w1 * self.pct(j) / 100.0 + c.w2 * (c.r_c - d) / c.r_c
        return max(nb, key=fit)

    # ---------------------------------------------------------------- bir adım
    def step(self, t):
        c = self.c
        self.t = t
        if c.force_fail_t == t and c.force_fail_uav >= 0:
            self.kill(c.force_fail_uav, crash=True)
        if c.central and t % 10 == 0:
            self.update_q()
        # 1) arıza enjeksiyonu
        if c.fail_hazard > 0:
            for i in range(c.n_uav):
                if self.alive[i] and self.mode[i] in ("patrol", "rtb") and self.u_fail[t, i] < c.fail_hazard:
                    self.kill(i, crash=True)
        # 2) tespit (yalnızca devriye uçan İHA)
        for i in range(c.n_uav):
            if not self.alive[i] or self.mode[i] != "patrol":
                continue
            if c.central and not self.alive[0]:      # lider (merkezi işlemci) öldü: tüm tespit durur
                continue
            qi = float(self.q[i]) if c.central else 1.0
            for k in range(c.n_victims):
                if np.linalg.norm(self.pos[i] - self.vic[k]) <= c.r_s:
                    if self.u_det[t, i, k] < c.p_frame * qi:
                        self.consec[i, k] += 1
                    else:
                        self.consec[i, k] = 0
                    if self.consec[i, k] >= c.k_confirm and t - self.last_rep.get((i, k), -10**9) > c.cooldown:
                        self.last_rep[(i, k)] = t
                        self.new_packet(i, k)
                else:
                    self.consec[i, k] = 0
            # yanlış alarm: k ardışık karede aynı yanlış tespit olasılığı ~ fp^k
            if self.u_fa[t, i] < c.fp_frame ** c.k_confirm * (qi if c.central else 1.0):
                self.new_packet(i, -1)
        # 3) iletişim
        self.comms(t)
        # 4) hareket + enerji
        for i in range(c.n_uav):
            if not self.alive[i] or self.mode[i] in ("landed", "dead"):
                continue
            self.spend(i, (c.p_move + c.p_radio_idle) / 3600.0)
            if self.mode[i] == "patrol":
                tgt = self.paths[i][self.wp[i] % len(self.paths[i])]
                d = tgt - self.pos[i]
                dist = float(np.linalg.norm(d))
                if dist <= c.speed:
                    self.pos[i] = tgt
                    self.wp[i] += 1
                else:
                    self.pos[i] = self.pos[i] + d / dist * c.speed
            elif self.mode[i] == "rtb":
                d = GS - self.pos[i]
                dist = float(np.linalg.norm(d))
                if dist <= c.speed:
                    self.pos[i] = GS.copy()
                    self.mode[i] = "landed"
                    for p in list(self.queue[i]):
                        self.deliver(p, i, direct=True)
                    self.queue[i] = []
                else:
                    self.pos[i] = self.pos[i] + d / dist * c.speed
            self.min_batt_pct = min(self.min_batt_pct, self.pct(i))
            if self.e[i] <= 0:
                self.e[i] = 0
                self.kill(i, crash=True)
                continue
            if c.rtb and self.mode[i] == "patrol" and self.pct(i) <= self.e_return_pct(i) + c.e_margin_pct:
                self.mode[i] = "rtb"
        # ACK zaman aşımı: teslim edilmemiş kopyalar yeniden kuyruğa
        if c.ack:
            for i in range(c.n_uav):
                if not self.alive[i]:
                    continue
                keep = []
                for p in self.unacked[i]:
                    if p["id"] in self.delivered:
                        continue
                    if t - p["sent_at"] >= c.ack_timeout:
                        q = dict(p, visited=set([i]))
                        self.enqueue(i, q)
                    else:
                        keep.append(p)
                self.unacked[i] = keep

    def enqueue(self, j, p):
        if len(self.queue[j]) >= self.c.buf_cap:     # drop-tail
            self.dropped += 1
            return False
        self.queue[j].append(p)
        return True

    def update_q(self):
        """Merkezi mimaride her İHA'nın ham video akışının GS'e ulaşabilen oranı (hop ağacı, paylaşımlı link kapasitesi link_bps)."""
        c = self.c; n = c.n_uav
        nodes = [i for i in range(n) if self.alive[i] and self.mode[i] in ("patrol", "rtb")]
        level = {}; parent = {}
        frontier = [i for i in nodes if self.in_gs(i)]
        for i in frontier: level[i] = 1; parent[i] = None
        while frontier:
            nxt = []
            for a in frontier:
                for b in nodes:
                    if b not in level and np.linalg.norm(self.pos[a] - self.pos[b]) <= c.r_c:
                        level[b] = level[a] + 1; parent[b] = a; nxt.append(b)
            frontier = nxt
        load = {i: c.video_bps for i in level}
        for i in sorted(level, key=lambda k: -level[k]):
            if parent[i] is not None: load[parent[i]] += load[i]
        q = np.zeros(n)
        for i in sorted(level, key=lambda k: level[k]):
            lk = min(1.0, c.link_bps / load[i])
            q[i] = lk if parent[i] is None else min(q[parent[i]], lk)
        self.q = q
        if load: self.util_max = max(self.util_max, max(load.values()) / c.link_bps)
        self.q_sum += float(q[nodes].mean()) if nodes else 0.0; self.q_n += 1

    def new_packet(self, i, k):
        self.pid += 1
        if self.c.central:       # tespit merkezde: ağ paketi yok, video akışı zaten GS'e gitti
            self.created[self.pid] = {"victim": k, "origin": i, "t0": self.t}
            self.delivered[self.pid] = {"t": self.t, "hops": 0, "lat": 0, "victim": k}
            return
        p = {"id": self.pid, "victim": k, "origin": i, "t0": self.t, "kb": self.pkt_kb(), "hops": 0,
             "visited": {i}, "sent_at": self.t}
        self.created[self.pid] = {"victim": k, "origin": i, "t0": self.t}
        self.enqueue(i, p)

    def deliver(self, p, via, direct=False):
        if p["id"] in self.delivered:
            return
        self.delivered[p["id"]] = {"t": self.t, "hops": p["hops"], "lat": self.t - p["t0"], "victim": p["victim"]}

    def comms(self, t):
        c = self.c
        for i in range(c.n_uav):
            if not self.alive[i] or not self.queue[i] or self.mode[i] == "landed":
                continue
            sent = 0
            rest = []
            step_bytes = 0.0
            for pkt in self.queue[i]:
                if pkt["id"] in self.delivered:       # başka kopya zaten teslim edildi
                    continue
                if sent >= c.max_tx_per_step:
                    rest.append(pkt)
                    continue
                nxt = self.choose_next(i, pkt)
                if nxt is None:
                    # Faz 3: tamponda bekle; Kaşif: Hello yayını (T_wait)
                    if not c.buf_enable:                 # tampon yok: izole düğümde paket kaybolur
                        self.dropped_iso += 1
                        continue
                    if c.wait_mode != "none" and t >= self.next_hello[i]:
                        nh = 5 if c.wait_mode == "5hz" else 1       # adım başına Hello sayısı (dt = 1 s)
                        e = nh * c.p_tx * 8 * c.hello_bytes / c.link_bps / 3600.0
                        self.n_hello += nh
                        self.bytes_ctrl += nh * c.hello_bytes
                        self.spend(i, e); self.rf_wh += e
                        if c.wait_mode == "adaptive":
                            self.next_hello[i] = t + (30 if self.pct(i) > 50 else 5)
                        else:
                            self.next_hello[i] = t + 1
                    rest.append(pkt)
                    continue
                # iletim
                air = pkt["kb"] * 1024 * 8 / c.link_bps
                self.spend(i, c.p_tx * air / 3600.0); self.rf_wh += c.p_tx * air / 3600.0
                self.bytes_data += pkt["kb"] * 1024; step_bytes += pkt["kb"] * 1024
                self.max_step_bytes = max(self.max_step_bytes, step_bytes)
                sent += 1
                lost = c.link_loss > 0 and self.u_loss[t, i, min(sent - 1, c.max_tx_per_step - 1)] < c.link_loss
                if lost:
                    rest.append(pkt)
                    continue
                if nxt == "GS":
                    pkt["hops"] += 1
                    self.deliver(pkt, i)
                    continue
                q = dict(pkt, hops=pkt["hops"] + 1, visited=pkt["visited"] | {nxt})
                self.enqueue(nxt, q)
                self.forwarded[nxt] += 1
                if c.ack:
                    self.unacked[i].append(dict(pkt, sent_at=t))
            self.queue[i] = rest

    def run(self):
        for t in range(self.c.t_max):
            self.step(t)
        return self.metrics()

    def metrics(self):
        c = self.c
        real = {d["victim"] for d in self.delivered.values() if d["victim"] >= 0}
        fa_deliv = sum(1 for d in self.delivered.values() if d["victim"] < 0)
        detected = {v["victim"] for v in self.created.values() if v["victim"] >= 0}
        n_created = len(self.created)
        n_deliv = len(self.delivered)
        lat = [d["lat"] for d in self.delivered.values()]
        tot_fw = int(self.forwarded.sum())
        return {
            "found_victims": len(real) / c.n_victims,
            "detected_victims": len(detected) / c.n_victims,
            "detected_not_delivered": len(detected - real),
            "false_alarms_delivered": fa_deliv,
            "delivery_ratio": n_deliv / n_created if n_created else float("nan"),
            "packets_created": n_created,
            "mean_latency_s": float(np.mean(lat)) if lat else float("nan"),
            "data_kb": self.bytes_data / 1024,
            "ctrl_kb": self.bytes_ctrl / 1024,
            "n_hello": self.n_hello,
            "n_rreq": self.n_rreq,
            "crashes": self.crashes,
            "buffer_drops": self.dropped,
            "dropped_isolated": self.dropped_iso,
            "rf_energy_wh": self.rf_wh,
            "total_energy_wh": float((self.e0 - self.e).sum()),
            "pso_evals": self.pso_evals,
            "bottleneck_util": float(self.util_max if c.central else self.max_step_bytes / (c.link_bps / 8.0)),
            "mean_video_q": float(self.q_sum / self.q_n) if self.q_n else float("nan"),
            "first_death_s": self.first_death if self.first_death is not None else c.t_max,
            "max_load_share": float(self.forwarded.max() / tot_fw) if tot_fw else 0.0,
            "min_batt_pct": self.min_batt_pct,
        }


def run_one(cfg: Cfg, seed: int) -> dict:
    return Sim(cfg, seed).run()


if __name__ == "__main__":
    import json, sys
    cfg = Cfg()
    print(json.dumps(run_one(cfg, 0), indent=2))
