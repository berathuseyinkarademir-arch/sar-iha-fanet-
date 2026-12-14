#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dedektör değerlendirme çekirdeği (kendi ölçümümüz; yayımlanmış değerler yalnızca literatür referansı).
- Eşleştirme: IoU>=0.5, güven sırasına göre açgözlü, sınıf-duyarlı (veya --agnostic: tüm sınıflar 'person').
- mAP50, mAP50-95 (101 nokta), P/R/F1 işletim eşiğinde; eşik YALNIZCA val kümesinde max F1 ile seçilir; test bir kez raporlanır.
- Boyuta göre recall (GT yüksekliği px: <32, 32-64, 64-128, >=128), görüntü düzeyinde bootstrap %95 GA (1000).
- FPS: batch=1, FP16, ısınma sonrası model+NMS (ms/görüntü).
- 'tiles' modu: hazır kesit kümeleri; 'full' modu: HERIDAL tam çözünürlük, tek geçiş veya döşemeli çıkarım (overlap).
"""
import os, sys, json, glob, time, math, argparse
import numpy as np, torch, cv2
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "yolov5")); sys.path.insert(0, os.path.dirname(__file__))
from models.common import DetectMultiBackend
from utils.general import non_max_suppression, scale_boxes
from utils.augmentations import letterbox
from utils.metrics import box_iou, compute_ap
import torchvision

DEV = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
IOUV = np.linspace(0.5, 0.95, 10)
BINS = [(0, 32), (32, 64), (64, 128), (128, 1e9)]


def load(w, fp16=True):
    return DetectMultiBackend(w, device=DEV, fp16=fp16 and DEV.type == "cuda")


@torch.no_grad()
def infer(model, ims, imgsz, conf=0.001, iou=0.6, agnostic=False):
    """ims: list of BGR uint8 -> list of (n,6) xyxy,conf,cls (orijinal piksel)."""
    batch = []
    for im in ims:
        l = letterbox(im, (imgsz, imgsz), auto=False)[0][:, :, ::-1].transpose(2, 0, 1)
        batch.append(np.ascontiguousarray(l))
    x = torch.from_numpy(np.stack(batch)).to(DEV)
    x = (x.half() if model.fp16 else x.float()) / 255
    out = non_max_suppression(model(x), conf, iou, agnostic=agnostic, max_det=300)
    res = []
    for o, im in zip(out, ims):
        o = o.clone().float()
        if len(o): o[:, :4] = scale_boxes((imgsz, imgsz), o[:, :4], im.shape).round()
        res.append(o.cpu().numpy())
    return res


def read_gt(lp, w, h, agn):
    g = []
    if os.path.isfile(lp):
        for l in open(lp, encoding="utf-8"):
            p = l.split()
            if len(p) >= 5:
                c, x, y, bw, bh = int(p[0]), *map(float, p[1:5])
                g.append([0 if agn else c, (x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
    return np.array(g, dtype=np.float32).reshape(-1, 5)


def match(pred, gt):
    """pred (n,6) gt (m,5) -> tp (n,10) bool, gt_matched@0.5 (m,)"""
    n, m = len(pred), len(gt)
    tp = np.zeros((n, 10), bool); gm = np.zeros(m, bool)
    if n == 0 or m == 0: return tp, gm
    iou = box_iou(torch.from_numpy(gt[:, 1:]), torch.from_numpy(pred[:, :4])).numpy()  # m,n
    same = gt[:, 0:1] == pred[None, :, 5]
    iou = iou * same
    order = np.argsort(-pred[:, 4])
    for k, thr in enumerate(IOUV):
        used = np.zeros(m, bool)
        for j in order:
            cand = np.where((iou[:, j] >= thr) & ~used)[0]
            if len(cand):
                i = cand[np.argmax(iou[cand, j])]
                used[i] = True; tp[j, k] = True
                if k == 0: gm[i] = True
    return tp, gm


def collect(model, items, imgsz, agn, mode="tiles", overlap=0.0, bs=16, tile=640):
    """items: [(img_path, gt_array)] -> per-image records."""
    recs = []
    t0 = time.time()
    for b in range(0, len(items), bs):
        chunk = items[b:b + bs]
        ims = [cv2.imread(p) for p, _ in chunk]
        if mode == "tiles":
            preds = infer(model, ims, imgsz, agnostic=agn)
        else:
            preds = [tiled(model, im, imgsz, overlap, tile, agn) for im in ims]
        for (p, gt), pr in zip(chunk, preds):
            if agn and len(pr): pr[:, 5] = 0
            tp, gm = match(pr, gt)
            recs.append(dict(conf=pr[:, 4], cls=pr[:, 5], tp=tp, gcls=gt[:, 0], gh=(gt[:, 4] - gt[:, 2]), gm=gm))
        if (b // bs) % 20 == 0: print(f"  {b+len(chunk)}/{len(items)} {time.time()-t0:.0f}s", flush=True)
    return recs


def tiled(model, im, imgsz, overlap, tile, agn):
    H, W = im.shape[:2]
    if overlap is None or tile <= 0:  # tek geçiş: tüm görüntü imgsz'ye küçültülür
        return infer(model, [im], imgsz, agnostic=agn)[0]
    step = max(1, int(tile * (1 - overlap)))
    xs = list(range(0, max(W - tile, 0) + 1, step)); ys = list(range(0, max(H - tile, 0) + 1, step))
    if xs[-1] + tile < W: xs.append(max(W - tile, 0))
    if ys[-1] + tile < H: ys.append(max(H - tile, 0))
    crops, offs = [], []
    for y in ys:
        for x in xs:
            crops.append(im[y:y + tile, x:x + tile]); offs.append((x, y))
    allp = []
    for b in range(0, len(crops), 16):
        for pr, (x, y) in zip(infer(model, crops[b:b + 16], imgsz, agnostic=agn), offs[b:b + 16]):
            if len(pr): pr[:, [0, 2]] += x; pr[:, [1, 3]] += y; allp.append(pr)
    if not allp: return np.zeros((0, 6), np.float32)
    P = torch.from_numpy(np.concatenate(allp))
    keep = torchvision.ops.batched_nms(P[:, :4], P[:, 4], P[:, 5] * 0 if agn else P[:, 5], 0.5)[:300]
    return P[keep].numpy()


def present(recs, classes):
    """Kümede en az bir gerçek kutusu olan sınıflar; olmayan sınıf ortalamaya 0 olarak katılmaz."""
    p = [c for c in classes if any((r["gcls"] == c).any() for r in recs)]
    return p or list(classes)


def pr_at(recs, thr, classes):
    """sınıf-makro P, R, F1 (eşikte)."""
    classes = present(recs, classes)
    Ps, Rs = [], []
    for c in classes:
        tp = fp = ng = 0
        for r in recs:
            m = (r["cls"] == c) & (r["conf"] >= thr)
            t = r["tp"][m, 0].sum(); tp += t; fp += m.sum() - t; ng += (r["gcls"] == c).sum()
        Ps.append(tp / max(tp + fp, 1)); Rs.append(tp / max(ng, 1))
    P, R = float(np.mean(Ps)), float(np.mean(Rs))
    return P, R, 2 * P * R / max(P + R, 1e-9)


def ap_all(recs, classes, k=None):
    """k=None -> mAP50-95; k=0 -> AP50 (sınıf ortalaması)."""
    aps = []
    for c in present(recs, classes):
        conf = np.concatenate([r["conf"][r["cls"] == c] for r in recs]) if recs else np.zeros(0)
        tp = np.concatenate([r["tp"][r["cls"] == c] for r in recs]) if recs else np.zeros((0, 10), bool)
        ng = sum((r["gcls"] == c).sum() for r in recs)
        if ng == 0 or len(conf) == 0: aps.append(0.0); continue
        o = np.argsort(-conf); tp = tp[o]
        ks = range(10) if k is None else [k]
        a = []
        for i in ks:
            ctp = np.cumsum(tp[:, i]); cfp = np.cumsum(~tp[:, i])
            rec = ctp / ng; prec = ctp / np.maximum(ctp + cfp, 1)
            a.append(compute_ap(rec, prec)[0])
        aps.append(float(np.mean(a)))
    return float(np.mean(aps))


def best_thr(recs, classes):
    grid = np.round(np.arange(0.05, 0.96, 0.05), 2)
    f = [pr_at(recs, t, classes)[2] for t in grid]
    return float(grid[int(np.argmax(f))])


def bootstrap(recs, thr, classes, n=1000, seed=0):
    rng = np.random.default_rng(seed); N = len(recs)
    vals = {"P": [], "R": [], "F1": [], "AP50": []}
    for _ in range(n):
        idx = rng.integers(0, N, N)
        s = [recs[i] for i in idx]
        P, R, F = pr_at(s, thr, classes)
        vals["P"].append(P); vals["R"].append(R); vals["F1"].append(F); vals["AP50"].append(ap_all(s, classes, 0))
    return {k: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))] for k, v in vals.items()}


def fps(model, items, imgsz, n=200):
    ims = [cv2.imread(p) for p, _ in items[:n]]
    for im in ims[:10]: infer(model, [im], imgsz)
    if DEV.type == "cuda": torch.cuda.synchronize()
    t = time.time()
    for im in ims: infer(model, [im], imgsz)
    if DEV.type == "cuda": torch.cuda.synchronize()
    ms = (time.time() - t) / len(ims) * 1000
    return dict(ms_per_img=ms, fps=1000 / ms, n=len(ims), device=str(DEV))


def tiles_items(yaml_dir, split, agn):
    d = os.path.join(yaml_dir, split)
    items = []
    for p in sorted(glob.glob(os.path.join(d, "images", "*"))):
        im = cv2.imread(p); h, w = im.shape[:2]
        lp = os.path.join(d, "labels", os.path.splitext(os.path.basename(p))[0] + ".txt")
        items.append((p, read_gt(lp, w, h, agn)))
    return items


def full_items(split):
    from prepare_data import read_voc, SRC
    src = os.path.join(SRC, "dataset2_benchmark", "heridal_keras_retinanet_voc")
    ids = [l.strip() for l in open(os.path.join(src, "ImageSets", "Main", split + ".txt"), encoding="utf-8") if l.strip()]
    items = []
    for iid in ids:
        ip, xp = os.path.join(src, "JPEGImages", iid + ".jpg"), os.path.join(src, "Annotations", iid + ".xml")
        if os.path.isfile(ip) and os.path.isfile(xp):
            g = np.array([[0, *b] for b in read_voc(xp)], dtype=np.float32).reshape(-1, 5)
            items.append((ip, g))
    return items


def summarize(recs, classes, thr, boot=True, with_size=True):
    P, R, F = pr_at(recs, thr, classes)
    fp = sum(int(((r["cls"] == c) & (r["conf"] >= thr) & ~r["tp"][:, 0]).sum()) for r in recs for c in classes)
    out = dict(thr=thr, P=P, R=R, F1=F, fp_per_image=fp / max(len(recs), 1), AP50=ap_all(recs, classes, 0), mAP50_95=ap_all(recs, classes, None),
               n_images=len(recs), n_gt=int(sum(len(r["gcls"]) for r in recs)))
    absent = [c for c in classes if c not in present(recs, classes)]
    if absent:  # gerçek kutusu olmayan sınıfa verilen tahminler ayrıca raporlanır
        out["absent_class_preds"] = {int(c): int(sum(((r["cls"] == c) & (r["conf"] >= thr)).sum() for r in recs)) for c in absent}
    if len(present(recs, classes)) > 1:
        out["per_class"] = {int(c): dict(zip(("P", "R", "F1"), pr_at(recs, thr, [c]))) | dict(AP50=ap_all(recs, [c], 0)) for c in classes}
    if boot: out["ci95"] = bootstrap(recs, thr, classes)
    return out


def evaluate(weights, items_val, items_test, imgsz, agn, classes, mode, overlap, tile, out_path, tag, extra=None, do_fps=True):
    model = load(weights)
    print(f"[{tag}] val", flush=True)
    rv = collect(model, items_val, imgsz, agn, mode, overlap, tile=tile) if items_val else None
    thr = best_thr(rv, classes) if rv else 0.25
    val_sum = summarize(rv, classes, thr, boot=False) if rv else None
    if not items_test:  # yalnızca val (seçim aşaması): test'e dokunulmaz
        res = dict(tag=tag, weights=weights, imgsz=imgsz, mode=mode, overlap=overlap, thr_from_val=thr, val=val_sum, test=None)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        json.dump(res, open(out_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print(f"[{tag}] val-only AP50={val_sum['AP50']:.3f}", flush=True); return res
    print(f"[{tag}] test thr={thr}", flush=True)
    rt = collect(model, items_test, imgsz, agn, mode, overlap, tile=tile)
    res = dict(tag=tag, weights=weights, imgsz=imgsz, mode=mode, overlap=overlap, agnostic=agn, thr_from_val=thr,
               val=val_sum, test=summarize(rt, classes, thr))
    # boyuta göre recall (eşikte): conf>=thr tahmin tp@0.5 sayısını boy kovasına dağıtmak için GT eşleşmesi gerekir
    res["test"]["size_recall"] = size_recall_eval(model, items_test, imgsz, agn, mode, overlap, tile, thr)
    if do_fps: res["fps"] = fps(model, items_test, imgsz)
    if extra: res.update(extra)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    json.dump(res, open(out_path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"[{tag}] P={res['test']['P']:.3f} R={res['test']['R']:.3f} AP50={res['test']['AP50']:.3f} thr={thr}", flush=True)
    del model; torch.cuda.empty_cache()
    return res


def size_recall_eval(model, items, imgsz, agn, mode, overlap, tile, thr):
    bins = {f"{lo}-{hi if hi<1e9 else 'inf'}": [0, 0] for lo, hi in BINS}
    for b in range(0, len(items), 16):
        chunk = items[b:b + 16]
        ims = [cv2.imread(p) for p, _ in chunk]
        preds = infer(model, ims, imgsz, conf=thr, agnostic=agn) if mode == "tiles" else [tiled_conf(model, im, imgsz, overlap, tile, agn, thr) for im in ims]
        for (p, gt), pr in zip(chunk, preds):
            if agn and len(pr): pr[:, 5] = 0
            _, gm = match(pr[pr[:, 4] >= thr] if len(pr) else pr, gt)
            h = gt[:, 4] - gt[:, 2] if len(gt) else np.zeros(0)
            for lo, hi in BINS:
                k = f"{lo}-{hi if hi<1e9 else 'inf'}"; s = (h >= lo) & (h < hi)
                bins[k][0] += int(s.sum()); bins[k][1] += int((gm & s).sum())
    return {k: dict(n=v[0], recall=(v[1] / v[0] if v[0] else None)) for k, v in bins.items()}


def tiled_conf(model, im, imgsz, overlap, tile, agn, thr):
    pr = tiled(model, im, imgsz, overlap, tile, agn)
    return pr[pr[:, 4] >= thr] if len(pr) else pr


def lim(x):
    n = int(os.environ.get("EVAL_LIMIT", "0"))
    return x[:n] if (n and x) else x


def run(args):
    d = lambda n: os.path.join(_ROOT, "data", n)
    agn_of = {"person_inria": True, "person_efpds": True, "heridal": True, "merged": False}
    if args.mode == "tiles":
        iv = tiles_items(d(args.data), "val", args.agnostic) if args.val else None
        it = tiles_items(d(args.data), "test", args.agnostic)
        if args.test_filter:
            it = [x for x in it if os.path.basename(x[0]).startswith(args.test_filter)]
            if iv: iv = [x for x in iv if os.path.basename(x[0]).startswith(args.test_filter)]
    else:
        iv, it = (full_items("val") if args.val else None), full_items("test")
    iv, it = lim(iv), lim(it)
    if args.val_only: it = []
    classes = [0] if args.agnostic or args.data != "merged" else [0, 1]
    evaluate(args.weights, iv, it, args.imgsz, args.agnostic, classes, args.mode, args.overlap, args.tile, args.out, args.tag)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True); ap.add_argument("--data", required=True)
    ap.add_argument("--imgsz", type=int, default=640); ap.add_argument("--mode", default="tiles", choices=["tiles", "full"])
    ap.add_argument("--overlap", type=float, default=None); ap.add_argument("--tile", type=int, default=640)
    ap.add_argument("--agnostic", action="store_true"); ap.add_argument("--val", action="store_true", default=True)
    ap.add_argument("--val-only", action="store_true"); ap.add_argument("--test-filter", default=None); ap.add_argument("--out", required=True); ap.add_argument("--tag", default="x")
    run(ap.parse_args())
