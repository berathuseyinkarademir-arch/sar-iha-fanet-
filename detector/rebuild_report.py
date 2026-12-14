#!/usr/bin/env python3
"""data/merged içeriğini (salt okunur) tarayıp dataset_report.json ve split_manifest.json'a ekler.
Eğitim sürerken merged verisini yeniden üretmeden raporu tamamlamak için kullanılır."""
import json, os
from collections import Counter

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
rp, mp = os.path.join(OUT, "dataset_report.json"), os.path.join(OUT, "split_manifest.json")
rep = json.load(open(rp, encoding="utf-8"))
man = json.load(open(mp, encoding="utf-8"))
img, box, empty = Counter(), Counter(), Counter()
new_man = {s: [e for e in items if e["source"] == "HERIDAL"] for s, items in man.items()}
for s in ("train", "val", "test"):
    ldir = os.path.join(OUT, "merged", s, "labels")
    for f in sorted(os.listdir(ldir)):
        src = "INRIA" if f.startswith("inria_") else "E-FPDS"
        lines = [l for l in open(os.path.join(ldir, f), encoding="utf-8").read().splitlines() if l.strip()]
        key = f"{s}/{src}"
        img[key] += 1
        if not lines:
            empty[key] += 1
        for l in lines:
            box[f"{key}/cls{l.split()[0]}"] += 1
        new_man.setdefault(s, []).append({"name": f[:-4], "source": src})
for key, new in (("images", img), ("boxes", box), ("empty", empty)):
    d = {k: v for k, v in rep.get(key, {}).items() if "HERIDAL" in k}
    d.update(dict(new))
    rep[key] = d
json.dump(rep, open(rp, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
json.dump(new_man, open(mp, "w", encoding="utf-8"), ensure_ascii=False)
print(json.dumps({"images": rep["images"], "boxes": rep["boxes"]}, indent=1))
