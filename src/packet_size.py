#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""N1: Packet_telemetry boyutu (makale Denklem 3: UAV_ID, P_target(x,y,z), Durum, t_zaman).
Gerçek serileştirme ile bayt ölçülür (hesaplanmaz): ikili (struct), JSON, + protokol başlıkları, + isteğe bağlı kanıt kesiti.
Çıktı: results/N1_packet_size.csv"""
import csv, json, os, struct
from pathlib import Path
import numpy as np
from PIL import Image
import io

OUT = str(Path(__file__).resolve().parents[1] / "results"); os.makedirs(OUT, exist_ok=True)
pkt = dict(uav_id=3, x=812.4375, y=-301.25, z=35.0, state=1, t=1734567890)

def binary_min(p):        # UAV_ID u8, x,y,z f32, durum u8, zaman u32
    return struct.pack("<BfffBI", p["uav_id"], p["x"], p["y"], p["z"], p["state"], p["t"])
def binary_seq(p):        # + 2 B paket numarası (ACK/yeniden iletim için)
    return binary_min(p) + struct.pack("<H", 1234)
def js(p):
    return json.dumps({"id": p["uav_id"], "pos": [p["x"], p["y"], p["z"]], "state": "Wounded", "t": p["t"]}, separators=(",", ":")).encode()
def js_pretty(p):
    return json.dumps({"UAV_ID": p["uav_id"], "P_target": {"x": p["x"], "y": p["y"], "z": p["z"]}, "Durum": "Wounded", "t_zaman": p["t"]}).encode()

# Başlıklar (bayt): IEEE 802.11 veri çerçevesi MAC başlığı 24 + FCS 4 = 28 (802.11ah kısa başlık daha küçüktür; üst sınır alındı)
HDR_MAC = 28; HDR_LLC_SNAP = 8; HDR_IPV4 = 20; HDR_UDP = 8; HDR_IPV6 = 40

# Kanıt kesiti: 96x96 JPEG kalite 50 örneği (gerçek dedektör kırpımı değil; boyut mertebesi içindir)
rng = np.random.default_rng(0)
img = (rng.random((96, 96, 3)) * 255).astype("uint8")
b = io.BytesIO(); Image.fromarray(img).save(b, "JPEG", quality=50); crop_noisy = len(b.getvalue())
grad = np.linspace(0, 255, 96).astype("uint8"); img2 = np.stack([np.tile(grad, (96, 1))] * 3, -1)
b = io.BytesIO(); Image.fromarray(img2).save(b, "JPEG", quality=50); crop_smooth = len(b.getvalue())

rows = []
def add(name, payload, overhead, note=""):
    rows.append(dict(encoding=name, payload_B=payload, header_B=overhead, total_B=payload + overhead, total_KB=round((payload + overhead) / 1024, 3),
                     under_2KB=(payload + overhead) < 2048, note=note))

for nm, f in [("binary_min", binary_min), ("binary_seq", binary_seq), ("json_compact", js), ("json_verbose", js_pretty)]:
    n = len(f(pkt))
    add(nm + "+MAC", n, HDR_MAC)
    add(nm + "+MAC+LLC+IPv4+UDP", n, HDR_MAC + HDR_LLC_SNAP + HDR_IPV4 + HDR_UDP)
    add(nm + "+MAC+LLC+IPv6+UDP", n, HDR_MAC + HDR_LLC_SNAP + HDR_IPV6 + HDR_UDP)
base = len(js_pretty(pkt)) + HDR_MAC + HDR_LLC_SNAP + HDR_IPV6 + HDR_UDP
add("json_verbose+IPv6+evidence_crop(noisy 96x96 JPEG q50)", len(js_pretty(pkt)) + crop_noisy, HDR_MAC + HDR_LLC_SNAP + HDR_IPV6 + HDR_UDP, "kanıt kesiti (v2) açık; gürültülü = en kötü durum")
add("json_verbose+IPv6+evidence_crop(smooth 96x96 JPEG q50)", len(js_pretty(pkt)) + crop_smooth, HDR_MAC + HDR_LLC_SNAP + HDR_IPV6 + HDR_UDP, "kanıt kesiti (v2) açık; düz = en iyi durum")
with open(os.path.join(OUT, "N1_packet_size.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
for r in rows: print(f"{r['encoding']:62s} {r['total_B']:6d} B  <2KB:{r['under_2KB']}")
print("crop_noisy",crop_noisy,"crop_smooth",crop_smooth)
