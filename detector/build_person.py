#!/usr/bin/env python3
"""T1 matrisi için tek sınıflı ('person') kaynak-bazlı veri setleri üretir (merged'den, salt okunur).
data/person_inria, data/person_efpds: görüntüler sabit bağ, etiketler tüm sınıflar -> 0."""
import os, shutil
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
SRC = os.path.join(ROOT, "merged")
for tag, prefix in (("inria", "inria_"), ("efpds", "efpds_")):
    out = os.path.join(ROOT, f"person_{tag}")
    if os.path.isdir(out):
        shutil.rmtree(out)
    for s in ("train", "val", "test"):
        os.makedirs(os.path.join(out, s, "images")); os.makedirs(os.path.join(out, s, "labels"))
        n = 0
        for f in sorted(os.listdir(os.path.join(SRC, s, "labels"))):
            if not f.startswith(prefix):
                continue
            lines = [l.split() for l in open(os.path.join(SRC, s, "labels", f)).read().splitlines() if l.strip()]
            open(os.path.join(out, s, "labels", f), "w").write("".join(f"0 {' '.join(p[1:])}\n" for p in lines))
            img = next(os.path.join(SRC, s, "images", f[:-4] + e) for e in (".png", ".jpg", ".jpeg") if os.path.isfile(os.path.join(SRC, s, "images", f[:-4] + e)))
            dst = os.path.join(out, s, "images", os.path.basename(img))
            try: os.link(img, dst)
            except OSError: shutil.copy2(img, dst)
            n += 1
        print(tag, s, n)
    open(os.path.join(ROOT, f"person_{tag}.yaml"), "w").write(
        f"path: {out.replace(chr(92), '/')}\ntrain: train/images\nval: val/images\ntest: test/images\nnc: 1\nnames:\n  0: person\n")
