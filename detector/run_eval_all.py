#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Eğitim bitince otonom: D1-D6 değerlendirmeleri -> ft_best eğitimi (seed 1,2) -> dedektör profili (data/detector_profile.json).
Aşamalar tekrar başlatılabilir (var olan JSON atlanır). Seçimler yalnızca val ile yapılır; test bir kez okunur.
"""
import os, sys, json, subprocess, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PY = sys.executable
R = os.path.join(ROOT, "results", "detector"); os.makedirs(R, exist_ok=True)
SEEDS = [0, 1, 2]
os.makedirs(os.path.join(ROOT, "runs"), exist_ok=True)
LOG = os.path.join(ROOT, "runs", "pipeline.log")

def log(*a):
    m = time.strftime("%H:%M:%S ") + " ".join(map(str, a)); print(m, flush=True)
    open(LOG, "a", encoding="utf-8").write(m + "\n")

def busy():
    ps = "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'run_train_queue' } | Measure-Object | % Count"
    o = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    return int(o or 0) > 0

def ev(tag, weights, data, **kw):
    out = os.path.join(R, tag + ".json")
    if os.path.isfile(out): return json.load(open(out, encoding="utf-8"))
    if not os.path.isfile(weights): log("[yok]", weights); return None
    cmd = [PY, "-X", "utf8", os.path.join(ROOT, "detector", "eval_detector.py"), "--weights", weights, "--data", data, "--out", out, "--tag", tag]
    for k, v in kw.items():
        if v is True: cmd.append("--" + k.replace("_", "-"))
        elif k == "overlap" and v is None: continue
        elif v is not None and v is not False: cmd += ["--" + k.replace("_", "-"), str(v)]
    log("eval", tag)
    r = subprocess.run(cmd, env=dict(os.environ, PYTHONUTF8="1"), capture_output=True, text=True)
    if r.returncode: log("HATA", tag, r.stderr[-600:]); return None
    return json.load(open(out, encoding="utf-8"))

W = lambda g, n: os.path.join(ROOT, "runs", g, n, "weights", "best.pt")

def main():
    while busy():
        time.sleep(120)
    log("eğitim kuyruğu bitti; değerlendirme başlıyor")
    # D1: birleşik model, kendi alanı (INRIA / E-FPDS / hepsi), sınıf-duyarlı
    for s in SEEDS:
        ev(f"D1_merged_s{s}_all", W("T1", f"merged_s{s}"), "merged")
        ev(f"D1_merged_s{s}_inria", W("T1", f"merged_s{s}"), "merged", test_filter="inria_")
        ev(f"D1_merged_s{s}_efpds", W("T1", f"merged_s{s}"), "merged", test_filter="efpds_")
        # D2: sıfır-atış HERIDAL (kesit test + tam görüntü)
        ev(f"D2_merged_s{s}_heridal_tiles", W("T1", f"merged_s{s}"), "heridal", agnostic=True)
    # D3: alanlar-arası matris
    for s in SEEDS:
        for tr in ("person_inria", "person_efpds", "heridal"):
            for te in ("person_inria", "person_efpds", "heridal"):
                ev(f"D3_{tr}_s{s}__on__{te}", W("T1", f"{tr}_s{s}"), te, agnostic=True)
    # D4: ızgara seçimi (seed 0, val AP50)
    cfgs = {"640_default": 640, "640_strong": 640, "1280_default": 1280, "1280_strong": 1280}
    sel = {}
    for c, sz in cfgs.items():
        r = ev(f"D4sel_ft_{c}_s0", W("T2", f"ft_{c}_s0"), "heridal", agnostic=True, imgsz=sz, val_only=True)
        if r: sel[c] = r["val"]["AP50"]
    if not sel: log("ızgara sonucu yok, durduruldu"); return
    best = max(sel, key=sel.get); log("seçilen yapılandırma (val AP50):", best, sel)
    json.dump(dict(selected=best, val_ap50=sel), open(os.path.join(R, "D4_selection.json"), "w"), indent=1)
    if True:  # run_job tamamlanmış koşuları kendisi atlar
        subprocess.run([PY, os.path.join(ROOT, "detector", "run_train_queue.py"), "ft_best", "--cfg", best, "--seeds", "1", "2"], cwd=ROOT)
    sz = cfgs[best]
    for s in SEEDS:
        ev(f"D4_ftbest_{best}_s{s}", W("T2", f"ft_{best}_s{s}"), "heridal", agnostic=True, imgsz=sz)
    # D5: döşemeli çıkarım, tam görüntü; üst-bindirme val'de seçilir (seed 0)
    ov_val = {}
    for ov in (0.0, 0.2, 0.4):
        r = ev(f"D5sel_overlap{ov}", W("T2", f"ft_{best}_s0"), "heridal", agnostic=True, imgsz=sz, mode="full", overlap=ov, val_only=True)
        if r: ov_val[ov] = r["val"]["AP50"]
    ov_best = max(ov_val, key=ov_val.get); log("seçilen bindirme:", ov_best, ov_val)
    json.dump(dict(selected=ov_best, val_ap50=ov_val), open(os.path.join(R, "D5_selection.json"), "w"), indent=1)
    for s in SEEDS:
        ev(f"D5_ftbest_s{s}_tiled", W("T2", f"ft_{best}_s{s}"), "heridal", agnostic=True, imgsz=sz, mode="full", overlap=ov_best)
        ev(f"D5_ftbest_s{s}_single", W("T2", f"ft_{best}_s{s}"), "heridal", agnostic=True, imgsz=sz, mode="full", overlap=None, tile=0)
        ev(f"D5_zeroshot_s{s}_tiled", W("T1", f"merged_s{s}"), "heridal", agnostic=True, mode="full", overlap=ov_best)
    # profil
    tag = f"D5_ftbest_s0_tiled"
    prof_rows = [json.load(open(os.path.join(R, f"D5_ftbest_s{s}_tiled.json"), encoding="utf-8"))["test"] for s in SEEDS
                 if os.path.isfile(os.path.join(R, f"D5_ftbest_s{s}_tiled.json"))]
    if prof_rows:
        import numpy as np
        prof = dict(source="measured:ft_best tiled full-image test (mean of seeds)", p_frame=float(np.mean([r["R"] for r in prof_rows])),
                    fp_frame=float(min(1.0, np.mean([r["fp_per_image"] for r in prof_rows]))), n_seeds=len(prof_rows), config=best, overlap=ov_best,
                    note="p_frame=kişi başına tespit olasılığı (recall, val-eşiğinde); fp_frame=görüntü başına yanlış alarm (HERIDAL tam görüntü = 1 kare)")
        json.dump(prof, open(os.path.join(ROOT, "data", "detector_profile.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        log("profil:", prof)
    log("TAMAM")

if __name__ == "__main__":
    main()
