"""results/detector/*.json dosyalarından AP50 şeklini üretir -> results/figures/c6.png"""
import glob, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
BARS = [("Eğitim alanı\n(INRIA+E-FPDS)", "D1_merged_s?_all", "#0072B2"), ("HERIDAL\nince ayarsız", "D2_merged_s?_heridal_tiles", "#D55E00"),
        ("HERIDAL ince ayarlı\ntek geçiş", "D5_ftbest_s?_single", "#D55E00"), ("HERIDAL ince ayarlı\nkesit", "D4_ftbest_640_default_s?", "#009E73"),
        ("HERIDAL ince ayarlı\ndöşemeli", "D5_ftbest_s?_tiled", "#009E73")]
v = []
for lab, pat, _ in BARS:
    f = sorted(glob.glob(str(ROOT / "results" / "detector" / (pat + ".json"))))
    assert len(f) == 3, (pat, len(f))
    v.append(float(np.mean([json.load(open(x, encoding="utf-8"))["test"]["AP50"] for x in f])))
fig, ax = plt.subplots(figsize=(7.2, 2.9))
b = ax.bar([x[0] for x in BARS], v, color=[x[2] for x in BARS], width=.6)
for r, x in zip(b, v):
    ax.text(r.get_x() + r.get_width() / 2, x + .015, f"{x:.3f}".replace(".", ","), ha="center")
ax.set_ylabel("AP50"); ax.set_ylim(0, 1.05); ax.tick_params(labelsize=7.5)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout(); fig.savefig(ROOT / "results" / "figures" / "c6.png", dpi=220)
print([round(x, 3) for x in v])
