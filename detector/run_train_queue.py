#!/usr/bin/env python3
"""
Sıralı eğitim kuyruğu (orijinal YOLOv5 v7.0 train.py).
Tamamlanmış işi (weights/best.pt var) atlar; her iş için config.json ve log yazar.
  python run_train_queue.py merged              # T1 ana model (2 sınıf), 3 seed
  python run_train_queue.py matrix              # T1 çapraz-alan matrisi: person_inria, person_efpds, heridal x 3 seed
  python run_train_queue.py ft --seeds 0        # T2 ince ayar ızgarası (merged_sN başlangıcı), 4 yapılandırma
  python run_train_queue.py ft_best --cfg 1280_strong   # val'de seçilen yapılandırma, kalan seed'ler
Not: T2 ızgara seçimi yalnızca seed 0 + val ile yapılır; seçilen yapılandırma seed 1,2'de koşulur (PROTOKOL günlüğü).
"""
import argparse, json, os, platform, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YOLO = os.path.join(ROOT, "yolov5")
D = lambda n: os.path.join(ROOT, "data", n + ".yaml")
DATA = {"merged": D("merged"), "person_inria": D("person_inria"), "person_efpds": D("person_efpds"), "heridal": D("heridal")}
PRETRAINED = os.path.join(ROOT, "weights_pretrained", "yolov5s.pt")
HYP_STRONG = os.path.join(ROOT, "detector", "hyp.strong_aug.yaml")


def run_job(group, name, data, seed, epochs=40, batch=16, imgsz=640, weights=PRETRAINED, extra=()):
    out = os.path.join(ROOT, "runs", group)
    os.makedirs(out, exist_ok=True)
    best = os.path.join(out, name, "weights", "best.pt")
    res = os.path.join(out, name, "results.csv")
    rows = sum(1 for _ in open(res, encoding="utf-8")) - 1 if os.path.isfile(res) else 0
    if os.path.isfile(best) and rows >= epochs:  # yarım kalan koşu tamam sayılmaz, baştan eğitilir (--exist-ok)
        print(f"[atla] {group}/{name} tamam")
        return
    if os.path.isfile(res):
        os.remove(res)  # YOLOv5 results.csv'ye ekleme yapar; yarım satırlar karışmasın
    cfg = dict(group=group, name=name, data=data, seed=seed, epochs=epochs, batch=batch, imgsz=imgsz,
               weights=weights, extra=list(extra), python=sys.version, platform=platform.platform(),
               started=time.strftime("%Y-%m-%d %H:%M:%S"))
    json.dump(cfg, open(os.path.join(out, name + ".config.json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    cmd = [sys.executable, "-W", "ignore", "train.py", "--weights", weights, "--data", data,
           "--epochs", str(epochs), "--batch-size", str(batch), "--imgsz", str(imgsz), "--workers", "4",
           "--seed", str(seed), "--project", out, "--name", name, "--exist-ok", "--noplots", *extra]
    print("[çalıştır]", " ".join(cmd), flush=True)
    with open(os.path.join(out, name + ".log"), "w", encoding="utf-8") as lf:
        rc = subprocess.call(cmd, cwd=YOLO, stdout=lf, stderr=subprocess.STDOUT)
    print(f"[bitti] {group}/{name} rc={rc}", flush=True)


FT_CFGS = {  # ad: (imgsz, batch, ekstra)  — 1280'de 4 GB için batch 4
    "640_default": (640, 16, ()),
    "640_strong": (640, 16, ("--hyp", HYP_STRONG)),
    "1280_default": (1280, 4, ()),
    "1280_strong": (1280, 4, ("--hyp", HYP_STRONG)),
}


def ft(seed, cfgname):
    imgsz, batch, extra = FT_CFGS[cfgname]
    w = os.path.join(ROOT, "runs", "T1", f"merged_s{seed}", "weights", "best.pt")
    if not os.path.isfile(w):
        print(f"[uyarı] başlangıç ağırlığı yok: {w}"); return
    run_job("T2", f"ft_{cfgname}_s{seed}", DATA["heridal"], seed, epochs=30, batch=batch, imgsz=imgsz, weights=w, extra=extra)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["merged", "matrix", "ft", "ft_best"])
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--cfg", default=None)
    a = ap.parse_args()
    if a.what == "merged":
        for s in a.seeds:
            run_job("T1", f"merged_s{s}", DATA["merged"], s)
    elif a.what == "matrix":
        for s in a.seeds:
            for d in ("person_inria", "person_efpds", "heridal"):
                run_job("T1", f"{d}_s{s}", DATA[d], s)
    elif a.what == "ft":
        for s in a.seeds:
            for c in FT_CFGS:
                ft(s, c)
    else:
        for s in a.seeds:
            ft(s, a.cfg)
