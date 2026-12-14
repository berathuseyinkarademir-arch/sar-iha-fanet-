#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
prepare_data.py - PROTOKOL.md bölüm 2'ye göre veri hazırlığı.

Çıktılar (data/):
  merged/{train,val,test}      INRIA + E-FPDS (Healthy=0, Wounded=1)
  heridal/{train,val,test}     HERIDAL 640x640 kesitleri (tek sınıf: person)
  merged.yaml, heridal.yaml
  split_manifest.json          her görüntünün hangi bölünmede olduğu (izlenebilirlik)
  dataset_report.json         sayımlar

Bölünmeler:
  E-FPDS  train = split01,02,03,10,11 | val = split12,13 | test = split04-08 (yerelde YOK; --efpds-test-dir ile verilir)
  INRIA   kendi train/valid/test
  HERIDAL resmî ImageSets/Main train/val/test listeleri
"""
import argparse, glob, json, os, random, shutil, sys, xml.etree.ElementTree as ET
from collections import Counter

import cv2
import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

IMG_EXTS = (".jpg", ".jpeg", ".png", ".bmp")
SRC = os.environ.get("DATASETS_DIR", os.path.join(_ROOT, "datasets"))   # indirilen ham veri kümeleri
OUT = os.path.join(_ROOT, "data")
EFPDS_TRAIN = {"split01", "split02", "split03", "split10", "split11"}
EFPDS_VAL = {"split12", "split13"}
EFPDS_TEST = {"split04", "split05", "split06", "split07", "split08"}


def link_or_copy(src, dst):
    if os.path.exists(dst):
        os.remove(dst)
    try:
        os.link(src, dst)  # aynı sürücüde disk alanı harcamaz
    except OSError:
        shutil.copy2(src, dst)


def yolo_line(cls, x1, y1, x2, y2, w, h):
    x1, x2 = max(0.0, min(x1, x2)), min(float(w), max(x1, x2))
    y1, y2 = max(0.0, min(y1, y2)), min(float(h), max(y1, y2))
    bw, bh = x2 - x1, y2 - y1
    if bw < 2 or bh < 2:
        return None
    return f"{cls} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {bw / w:.6f} {bh / h:.6f}"


def mk(root, splits):
    for s in splits:
        for k in ("images", "labels"):
            os.makedirs(os.path.join(root, s, k), exist_ok=True)


class Stats:
    def __init__(self):
        self.img, self.box, self.empty, self.skip = Counter(), Counter(), Counter(), Counter()
        self.manifest = {}

    def add(self, split, src, name, lines):
        self.img[f"{split}/{src}"] += 1
        if not lines:
            self.empty[f"{split}/{src}"] += 1
        for ln in lines:
            self.box[f"{split}/{src}/cls{ln.split()[0]}"] += 1
        self.manifest.setdefault(split, []).append({"name": name, "source": src})


def write_label(path, lines):
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))


# ---------------------------------------------------------------- INRIA
def do_inria(out, st):
    base = os.path.join(SRC, "inria")
    for s_src, s_dst in (("train", "train"), ("valid", "val"), ("test", "test")):
        imgd, lbld = os.path.join(base, s_src, "images"), os.path.join(base, s_src, "labels")
        for img in sorted(os.listdir(imgd)):
            if not img.lower().endswith(IMG_EXTS):
                continue
            stem, ext = os.path.splitext(img)
            lines = []
            lp = os.path.join(lbld, stem + ".txt")
            if os.path.isfile(lp):
                for ln in open(lp, encoding="utf-8").read().splitlines():
                    p = ln.split()
                    if len(p) != 5:
                        st.skip["inria_bad_line"] += 1
                        continue
                    v = [float(x) for x in p[1:]]
                    if not all(0 <= x <= 1 for x in v) or v[2] <= 0 or v[3] <= 0:
                        st.skip["inria_out_of_range"] += 1
                        continue
                    lines.append("0 " + " ".join(p[1:]))
            name = "inria_" + stem
            link_or_copy(os.path.join(imgd, img), os.path.join(out, s_dst, "images", name + ext.lower()))
            write_label(os.path.join(out, s_dst, "labels", name + ".txt"), lines)
            st.add(s_dst, "INRIA", name, lines)


# ---------------------------------------------------------------- E-FPDS
def do_efpds_dir(base, allowed, s_dst, out, st):
    pngs = sorted(glob.glob(os.path.join(base, "**", "*.png"), recursive=True))
    n = 0
    for png in pngs:
        sp = os.path.basename(png).split("_")[0]          # örn. split1, split12
        num = int(sp.replace("split", ""))
        canon = f"split{num:02d}"
        if canon not in allowed:
            continue
        txt = png[:-4] + ".txt"
        if not os.path.isfile(txt):
            st.skip["efpds_no_label"] += 1
            continue
        im = cv2.imread(png, cv2.IMREAD_COLOR)
        if im is None:
            st.skip["efpds_unreadable"] += 1
            continue
        h, w = im.shape[:2]
        lines = []
        for ln in open(txt, encoding="utf-8").read().splitlines():
            p = ln.split()
            if len(p) != 5:
                continue
            c, x1, x2, y1, y2 = int(p[0]), *map(float, p[1:])  # biçim: sınıf xmin xmax ymin ymax
            yl = yolo_line(1 if c == 1 else 0, x1, y1, x2, y2, w, h)  # fallen->Wounded(1), non-fallen->Healthy(0)
            if yl is None:
                st.skip["efpds_bad_box"] += 1
                continue
            lines.append(yl)
        name = "efpds_" + os.path.splitext(os.path.basename(png))[0]
        link_or_copy(png, os.path.join(out, s_dst, "images", name + ".png"))
        write_label(os.path.join(out, s_dst, "labels", name + ".txt"), lines)
        st.add(s_dst, "E-FPDS", name, lines)
        n += 1
    return n


def do_efpds(out, st, test_dir):
    n_tr = do_efpds_dir(os.path.join(SRC, "fallen", "train"), EFPDS_TRAIN, "train", out, st)
    n_va = do_efpds_dir(os.path.join(SRC, "fallen", "valid"), EFPDS_VAL, "val", out, st)
    n_te = 0
    if test_dir:
        n_te = do_efpds_dir(test_dir, EFPDS_TEST, "test", out, st)
    else:
        print("[uyarı] E-FPDS resmî test (split04-08) verilmedi: merged/test yalnızca INRIA test içerir.")
    print(f"[merged] E-FPDS train={n_tr} val={n_va} test={n_te}")


# ---------------------------------------------------------------- HERIDAL
def read_voc(p):
    out = []
    for o in ET.parse(p).getroot().iter("object"):
        bb = o.find("bndbox")
        if bb is None:
            continue
        v = {k: float(bb.find(k).text) for k in ("xmin", "xmax", "ymin", "ymax")}
        out.append((v["xmin"], v["ymin"], v["xmax"], v["ymax"]))
    return out


def tile_starts(length, size):
    if length <= size:
        return [0]
    s = list(range(0, length - size + 1, size))
    if s[-1] + size < length:
        s.append(length - size)
    return s


def do_heridal(out, st, seed, empty_ratio=1.0, size=640):
    src = os.path.join(SRC, "dataset2_benchmark", "heridal_keras_retinanet_voc")
    rng = random.Random(seed)
    info = {}
    for s in ("train", "val", "test"):
        ids = [l.strip() for l in open(os.path.join(src, "ImageSets", "Main", s + ".txt"), encoding="utf-8") if l.strip()]
        n_img = n_person = n_pt = n_et = miss = 0
        heights = []
        for k, iid in enumerate(ids):
            ip, xp = os.path.join(src, "JPEGImages", iid + ".jpg"), os.path.join(src, "Annotations", iid + ".xml")
            if not (os.path.isfile(ip) and os.path.isfile(xp)):
                miss += 1
                continue
            im = cv2.imread(ip, cv2.IMREAD_COLOR)
            H, W = im.shape[:2]
            boxes = read_voc(xp)
            n_img += 1
            n_person += len(boxes)
            heights += [d - b for (a, b, c, d) in boxes]
            ptiles, etiles = [], []
            for y0 in tile_starts(H, size):
                for x0 in tile_starts(W, size):
                    kept, partial = [], False
                    for (a, b, c, d) in boxes:
                        ix1, iy1, ix2, iy2 = max(a, x0), max(b, y0), min(c, x0 + size), min(d, y0 + size)
                        if ix2 <= ix1 or iy2 <= iy1:
                            continue
                        vis = (ix2 - ix1) * (iy2 - iy1) / max((c - a) * (d - b), 1e-6)
                        if vis >= 0.6:
                            kept.append((ix1 - x0, iy1 - y0, ix2 - x0, iy2 - y0))
                        else:
                            partial = True
                    if kept:
                        ptiles.append((x0, y0, kept))
                    elif not partial:
                        etiles.append((x0, y0))
            ne = min(len(etiles), max(1, int(round(len(ptiles) * empty_ratio))))
            chosen = rng.sample(etiles, ne) if etiles else []
            for (x0, y0, kept) in ptiles:
                name = f"{iid}_x{x0}_y{y0}"
                cv2.imwrite(os.path.join(out, s, "images", name + ".jpg"), im[y0:y0 + size, x0:x0 + size], [cv2.IMWRITE_JPEG_QUALITY, 95])
                lines = [l for l in (yolo_line(0, a, b, c, d, size, size) for (a, b, c, d) in kept) if l]
                write_label(os.path.join(out, s, "labels", name + ".txt"), lines)
                st.add(s, "HERIDAL", name, lines)
                n_pt += 1
            for (x0, y0) in chosen:
                name = f"{iid}_x{x0}_y{y0}"
                cv2.imwrite(os.path.join(out, s, "images", name + ".jpg"), im[y0:y0 + size, x0:x0 + size], [cv2.IMWRITE_JPEG_QUALITY, 95])
                write_label(os.path.join(out, s, "labels", name + ".txt"), [])
                st.add(s, "HERIDAL", name, [])
                n_et += 1
            if (k + 1) % 100 == 0:
                print(f"[heridal/{s}] {k + 1}/{len(ids)}", flush=True)
        info[s] = {"list_size": len(ids), "images_used": n_img, "missing": miss, "persons": n_person,
                   "box_height_px_median": float(np.median(heights)) if heights else None,
                   "tiles_with_person": n_pt, "tiles_empty": n_et}
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--efpds-test-dir", default=None, help="E-FPDS split04-08 klasörü (varsa)")
    ap.add_argument("--skip-heridal", action="store_true")
    ap.add_argument("--skip-merged", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    st = Stats()
    report = {}
    if not a.skip_merged:
        out = os.path.join(OUT, "merged")
        if os.path.isdir(out):
            shutil.rmtree(out)
        mk(out, ("train", "val", "test"))
        do_inria(out, st)
        do_efpds(out, st, a.efpds_test_dir)
        open(os.path.join(OUT, "merged.yaml"), "w", encoding="utf-8").write(
            f"path: {out.replace(os.sep, '/')}\ntrain: train/images\nval: val/images\ntest: test/images\nnc: 2\nnames:\n  0: Healthy\n  1: Wounded\n")
    if not a.skip_heridal:
        out = os.path.join(OUT, "heridal")
        if os.path.isdir(out):
            shutil.rmtree(out)
        mk(out, ("train", "val", "test"))
        report["heridal"] = do_heridal(out, st, a.seed)
        open(os.path.join(OUT, "heridal.yaml"), "w", encoding="utf-8").write(
            f"path: {out.replace(os.sep, '/')}\ntrain: train/images\nval: val/images\ntest: test/images\nnc: 1\nnames:\n  0: person\n")
    # Önceki koşudan kalan bilgiyi koru: yalnızca bu koşuda yeniden üretilen kaynaklar değiştirilir.
    regen = set()
    if not a.skip_merged:
        regen |= {"INRIA", "E-FPDS"}
    if not a.skip_heridal:
        regen |= {"HERIDAL"}
    rp, mp = os.path.join(OUT, "dataset_report.json"), os.path.join(OUT, "split_manifest.json")
    old = json.load(open(rp, encoding="utf-8")) if os.path.isfile(rp) else {}
    oldm = json.load(open(mp, encoding="utf-8")) if os.path.isfile(mp) else {}
    final = dict(old)
    if "heridal" in report:
        final["heridal"] = report["heridal"]
    for key, new in (("images", st.img), ("boxes", st.box), ("empty", st.empty), ("skipped", st.skip)):
        merged = {k: v for k, v in old.get(key, {}).items() if not any(src in k for src in regen)}
        merged.update(dict(new))
        final[key] = merged
    manifest = {}
    for split, items in oldm.items():
        manifest[split] = [e for e in items if e["source"] not in regen]
    for split, items in st.manifest.items():
        manifest.setdefault(split, []).extend(items)
    json.dump(final, open(rp, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    json.dump(manifest, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps(final, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
