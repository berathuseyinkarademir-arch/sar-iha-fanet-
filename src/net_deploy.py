#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N5: dallanma düğümü stratejisi - deterministik yerleşim geometrisi (rastgelelik yok).
Hedef düşen ana hat (trunk) + dallanma düğümü ile ayrı zincirler karşılaştırılır.
Baz istasyon (0,0); K hedef, yarıçap d etrafında açısal dağılım. Röle sayısı m=ceil(max(d-R_S,0)/R_C) (bağlantı: R_C=360 m, algılama R_S=60 m).
Strateji A (ayrı zincirler): her hedef için bağımsız zincir. Strateji B (dallanma): hedefler açısal kümelere ayrılır,
küme için ortak gövde küme merkezine kadar, sonra dal düğümünden hedeflere kısa dallar. Gövde ve dal yerleşimi: en kısa Steiner (küme ağırlık merkezi) yaklaşımı.
Metrikler: toplam İHA, azami atlama, gövde yükü payı (en yüklü düğümün taşıdığı hedef sayısı / K).
"""
import csv, json, math, os, itertools
RC, RS = 360.0, 60.0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results", "net")

def relays(d):
    return max(0, math.ceil(max(d - RS, 0) / RC) - 0)

def targets(K, d, spread_deg, jitter):
    # simetrik açısal dağılım (deterministik)
    angs = [(-spread_deg / 2 + spread_deg * i / max(K - 1, 1)) if K > 1 else 0 for i in range(K)]
    return [(d * (1 + jitter * ((i % 2) - 0.5)) * math.cos(math.radians(a)),
             d * (1 + jitter * ((i % 2) - 0.5)) * math.sin(math.radians(a))) for i, a in enumerate(angs)]

def separate(ts):
    n = sum(relays(math.hypot(*t)) for t in ts)
    hops = max(relays(math.hypot(*t)) + 1 for t in ts)
    return dict(uav=n + len(ts) * 0, hops=hops, max_share=1 / len(ts))

def branch(ts, r_cluster):
    # küme: ardışık hedefler arası mesafe < 2*RC ise aynı küme
    ts = sorted(ts, key=lambda t: math.atan2(t[1], t[0]))
    clusters, cur = [], [ts[0]]
    for t in ts[1:]:
        if math.dist(t, cur[-1]) < r_cluster: cur.append(t)
        else: clusters.append(cur); cur = [t]
    clusters.append(cur)
    n, hops, share = 0, 0, 0
    for c in clusters:
        cx = sum(t[0] for t in c) / len(c); cy = sum(t[1] for t in c) / len(c)
        dj = math.hypot(cx, cy)
        trunk = relays(dj) + (1 if len(c) > 1 else 0)  # dallanma düğümü dahil
        legs = [relays(math.dist((cx, cy), t)) for t in c]
        n += trunk + sum(legs)
        hops = max(hops, trunk + max(legs) + 1)
        share = max(share, len(c) / len(ts))
    return dict(uav=n, hops=hops, max_share=share)

def main():
    rows = []
    for K, d, spread, jitter in itertools.product([3, 5], [600, 1000, 1500], [30, 60, 120], [0.0, 0.2]):
        ts = targets(K, d, spread, jitter)
        a = separate(ts); b = branch(ts, r_cluster=2 * RC)
        for nm, r in (("ayri_zincir", a), ("dallanma", b)):
            rows.append(dict(K=K, d=d, spread_deg=spread, jitter=jitter, strategy=nm, **r))
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "N5_branching.csv")
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    # özet
    import collections
    s = collections.defaultdict(list)
    for r in rows: s[(r["K"], r["d"], r["spread_deg"], r["jitter"])].append(r)
    win = lose = tie = 0
    for k, v in s.items():
        a = [x for x in v if x["strategy"] == "ayri_zincir"][0]["uav"]; b = [x for x in v if x["strategy"] == "dallanma"][0]["uav"]
        win += b < a; lose += b > a; tie += b == a
    print(f"N5: {len(s)} yapılandırma; dallanma daha az İHA: {win}, daha çok: {lose}, eşit: {tie} -> {p}")
    json.dump(dict(win=win, lose=lose, tie=tie, n=len(s)), open(os.path.join(OUT, "N5_summary.json"), "w"))

if __name__ == "__main__":
    main()
