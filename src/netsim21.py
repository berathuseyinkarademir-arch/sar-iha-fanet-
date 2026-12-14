"""Deneyler 2.1 simülatörü (PROTOKOL.md "Deneyler 2.1"). netsim.py değiştirilmez; burada alt sınıflanır.

Eklenenler: (1) konumlu yanlış alarm dünyası + M/N teyit + konumsal tekilleştirme, (2) kuyruk farkındalıklı ABC uygunluğu,
(3) kopuk İHA'nın yalnız beacon döngüsünde yeniden bağlanması, (4) tamponlu merkezi video.
Tüm yeni davranışlar kapatıldığında (LEGACY) sonuçlar netsim.py ile birebir aynıdır.
"""
from dataclasses import dataclass

import numpy as np

from netsim import GS, Cfg, Sim


@dataclass
class Cfg21(Cfg):
    # 1) yanlış alarm dünyası ve filtre
    fa_world: bool = True       # False: 2.0'daki konumsuz yanlış alarm
    fa_rho: float = 0.5         # yanlış alarmların sabit yanlış nesnelerden gelen payı
    confirm_m: int = 2
    confirm_n: int = 3
    dedup: bool = True
    match_r: float = 15.0
    # 2) ABC uygunluğu
    abc_new: bool = True
    w_e: float = 0.4
    w_p: float = 0.4
    w_q: float = 0.2
    # 3) bağlantı kurma
    link_gate: bool = True
    # 4) tamponlu merkezi video
    central_buf: bool = False


LEGACY = dict(fa_world=False, confirm_m=1, confirm_n=1, dedup=False, abc_new=False, link_gate=False)


class Sim21(Sim):
    def __init__(self, c: Cfg21, seed: int):
        super().__init__(c, seed)
        n = c.n_uav
        self.hist = [[] for _ in range(n)]          # (t, [konum, ...]) son kareler
        self.reported = [[] for _ in range(n)]      # (t, konum) üretilmiş raporlar
        self.linked = np.ones(n, bool)              # görev başında herkes yer istasyonunda
        self.next_beacon = [0] * n
        self.raw_fa = 0
        self.patrol_frames = 0
        self.state_hello_bytes = 0.0
        self.frames_captured = 0
        self.frames_processed = 0
        if c.fa_world:
            r = np.random.default_rng(seed + 30_000)    # anlık yanlış alarm konumları
            self.u_fa_r = np.sqrt(r.random((c.t_max, n))) * c.r_s
            self.u_fa_a = r.random((c.t_max, n)) * 2 * np.pi
            ro = np.random.default_rng(seed + 40_000)   # sabit yanlış nesneler
            m = c.r_s
            x0, x1, y0, y1 = -m, c.area_x + m, -c.area_y / 2 - m, c.area_y / 2 + m
            per_footprint = c.fa_rho * c.fp_frame / max(c.p_frame, 1e-9)
            n_obj = int(round(per_footprint * (x1 - x0) * (y1 - y0) / (np.pi * c.r_s ** 2)))
            self.obj = np.column_stack([ro.uniform(x0, x1, n_obj), ro.uniform(y0, y1, n_obj)])
            self.u_obj = ro.random((c.t_max, n, n_obj)).astype(np.float32)

    # ------------------------------------------------------------ tespit -> paket
    def detections(self, t, i, qi):
        """Bu karedeki ham algılamalar: [(konum, afetzede no veya -1)]."""
        c, out = self.c, []
        d = np.linalg.norm(self.vic - self.pos[i], axis=1)
        for k in np.nonzero(d <= c.r_s)[0]:
            if self.u_det[t, i, k] < c.p_frame * qi:
                out.append((self.vic[k], int(k)))
        if c.fa_world:
            if len(self.obj):
                near = np.nonzero(np.linalg.norm(self.obj - self.pos[i], axis=1) <= c.r_s)[0]
                for j in near:
                    if self.u_obj[t, i, j] < c.p_frame * qi:
                        out.append((self.obj[j], -1))
            if self.u_fa[t, i] < (1.0 - c.fa_rho) * c.fp_frame * qi:
                a = self.u_fa_a[t, i]
                out.append((self.pos[i] + self.u_fa_r[t, i] * np.array([np.cos(a), np.sin(a)]), -1))
        elif self.u_fa[t, i] < c.fp_frame * qi:
            out.append((None, -1))
        return out

    def frame(self, t, i, dets):
        """Teyit + tekilleştirme; geçen algılamalardan paket üretir. t: karenin çekildiği an."""
        c = self.c
        self.patrol_frames += 1
        self.raw_fa += sum(1 for _, k in dets if k < 0)
        past = [h for h in self.hist[i] if 0 < t - h[0] < c.confirm_n]
        for x, k in dets:
            if c.confirm_m > 1:
                hits = 1 + sum(1 for _, ps in past if any(np.hypot(*(x - p)) <= c.match_r for p in ps))
                if hits < c.confirm_m:
                    continue
            if c.dedup:
                if any(abs(t - tr) <= c.cooldown and np.hypot(*(x - p)) <= c.match_r for tr, p in self.reported[i]):
                    continue
                self.reported[i].append((t, x))
            elif k >= 0:                       # 2.0: yalnız gerçek afetzede için bekleme süresi
                if t - self.last_rep.get((i, k), -10**9) <= c.cooldown:
                    continue
                self.last_rep[(i, k)] = t
            self.new_packet(i, k)
        self.hist[i] = past + [(t, [x for x, _ in dets if x is not None])]

    # ------------------------------------------------------------ bir adım
    def step(self, t):
        c = self.c
        self.t = t
        if c.force_fail_t == t and c.force_fail_uav >= 0:
            self.kill(c.force_fail_uav, crash=True)
        if c.central and not c.central_buf and t % 10 == 0:
            self.update_q()
        if c.fail_hazard > 0:
            for i in range(c.n_uav):
                if self.alive[i] and self.mode[i] in ("patrol", "rtb") and self.u_fail[t, i] < c.fail_hazard:
                    self.kill(i, crash=True)
        for i in range(c.n_uav):
            if not self.alive[i] or self.mode[i] != "patrol":
                continue
            if c.central_buf:
                self.capture(t, i)
                continue
            if c.central and not self.alive[0]:
                continue
            qi = float(self.q[i]) if c.central else 1.0
            self.frame(t, i, self.detections(t, i, qi))
        self.comms(t)
        self.move(t)

    def move(self, t):
        c = self.c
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
                        if c.central_buf:
                            self.process(p)
                        else:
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

    # ------------------------------------------------------------ bağlantı kurma
    def update_links(self, t):
        c = self.c
        for i in range(c.n_uav):
            if not self.alive[i] or self.mode[i] not in ("patrol", "rtb"):
                continue
            physical = bool(self.in_gs(i)) or bool(self.neighbors(i))   # maske yokken: fiziksel menzil
            if not physical:
                self.linked[i] = False
            if self.linked[i] or c.wait_mode == "none" or t < self.next_beacon[i]:
                continue
            nh = 5 if c.wait_mode == "5hz" else 1
            e = nh * c.p_tx * 8 * c.hello_bytes / c.link_bps / 3600.0
            self.n_hello += nh
            self.bytes_ctrl += nh * c.hello_bytes
            self.spend(i, e)
            self.rf_wh += e
            self.next_beacon[i] = t + ((30 if self.pct(i) > 50 else 5) if c.wait_mode == "adaptive" else 1)
            if physical:
                self.linked[i] = True

    def comms(self, t):
        c = self.c
        if c.central_buf:
            return self.comms_video(t)
        if c.central:
            return
        if not c.link_gate:
            return super().comms(t)
        self.update_links(t)
        self.state_hello_bytes += c.hello_bytes * sum(
            1 for i in range(c.n_uav) if self.alive[i] and self.linked[i] and self.mode[i] in ("patrol", "rtb"))
        for i in range(c.n_uav):
            if not c.buf_enable and not self.linked[i] and self.alive[i] and self.mode[i] != "landed":
                self.dropped_iso += len(self.queue[i])
                self.queue[i] = []
        alive = self.alive.copy()
        self.alive = alive & self.linked      # kopuk düğüm ne gönderir ne alır
        super().comms(t)
        self.alive = alive

    # ------------------------------------------------------------ ABC
    def choose_next(self, i, pkt):
        c = self.c
        if c.policy != "ABC" or not c.abc_new or self.in_gs(i):
            return super().choose_next(i, pkt)
        dself = np.linalg.norm(self.pos[i] - GS)
        nb = [j for j in self.neighbors(i) if j not in pkt["visited"]
              and np.linalg.norm(self.pos[j] - GS) < dself and self.pct(j) > c.role_min_pct]
        if not nb:
            return None
        return max(nb, key=lambda j: c.w_e * self.pct(j) / 100.0
                   + c.w_p * (dself - np.linalg.norm(self.pos[j] - GS)) / c.r_c
                   + c.w_q * (1.0 - len(self.queue[j]) / c.buf_cap))

    # ------------------------------------------------------------ tamponlu merkezi video
    def capture(self, t, i):
        """Kare çekilir ve tampona konur; tespit kare yer istasyonuna ulaşınca yapılır."""
        self.frames_captured += 1
        self.pid += 1
        self.enqueue(i, {"id": self.pid, "origin": i, "t0": t, "visited": {i},
                         "dets": self.detections(t, i, 1.0)})

    def process(self, p):
        if not self.alive[0]:       # lider (merkezi işlemci) düştü
            return
        self.frames_processed += 1
        i = p["origin"]
        self.frame(p["t0"], i, p["dets"])

    def new_packet(self, i, k):
        if not self.c.central_buf:
            return super().new_packet(i, k)
        self.pid += 1
        self.created[self.pid] = {"victim": k, "origin": i, "t0": self.t}
        self.delivered[self.pid] = {"t": self.t, "hops": 0, "lat": 0, "victim": k}

    def comms_video(self, t):
        c = self.c
        per_step = max(1, int(c.link_bps // c.video_bps))
        arrivals = []
        for i in range(c.n_uav):
            if not self.alive[i] or self.mode[i] == "landed":
                continue
            sent = 0
            while self.queue[i] and sent < per_step:
                p = self.queue[i][0]
                nxt = self.choose_next(i, p)
                if nxt is None:
                    break
                self.queue[i].pop(0)
                sent += 1
                air = c.video_bps / c.link_bps
                self.spend(i, c.p_tx * air / 3600.0)
                self.rf_wh += c.p_tx * air / 3600.0
                self.bytes_data += c.video_bps / 8.0
                if nxt == "GS":
                    self.process(p)
                else:
                    arrivals.append((nxt, dict(p, visited=p["visited"] | {nxt})))
                    self.forwarded[nxt] += 1
        for j, p in arrivals:                 # aynı adımda ikinci kez iletilmez
            self.enqueue(j, p)

    def metrics(self):
        m = super().metrics()
        m["raw_fa_per_frame"] = self.raw_fa / self.patrol_frames if self.patrol_frames else float("nan")
        m["state_hello_kb"] = self.state_hello_bytes / 1024
        m["fa_created"] = sum(1 for v in self.created.values() if v["victim"] < 0)
        return m


def run_one(cfg: Cfg21, seed: int) -> dict:
    return Sim21(cfg, seed).run()
