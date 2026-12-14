#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Görev öncesi planlanan şerit tarama rotalarını .csv dosyasına kaydeder (data/waypoints).
Bunlar gerçek uçuş kaydı DEĞİLDİR; planlanmış rotalardır. Alan engelsiz kabul edilir. Simülasyon 2 boyutludur (irtifa yok).
Koordinat: metre, yer istasyonu (0,0). Sütunlar: uav_id, wp_index, x_m, y_m."""
import csv, os
from netsim import Cfg, build_paths
from config import CASE, WP_MESH, WP_CHAIN

for path, scen in ((WP_MESH, "mesh_hetero"), (WP_CHAIN, "chain_hetero")):
    cfg = Cfg(**{k: v for k, v in CASE[scen].items() if k != "wp_file"})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["uav_id", "wp_index", "x_m", "y_m"])
        n = 0
        for i, wp in enumerate(build_paths(cfg)):
            for k, (x, y) in enumerate(wp):
                w.writerow([i, k, repr(float(x)), repr(float(y))]); n += 1
    print(f"{path}: {cfg.n_uav} İHA, {n} waypoint")
