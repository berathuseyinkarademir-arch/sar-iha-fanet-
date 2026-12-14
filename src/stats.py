"""Eşleştirilmiş t-testi ve Holm düzeltmesi."""
import numpy as np
from scipy import stats


def compare(piv_a, piv_b):
    """b - a eşleştirilmiş farkı: (n, ortalama fark, p, güven aralığı alt, üst)."""
    d = (piv_b - piv_a).dropna()
    mean, sd = d.mean(), d.std(ddof=1)
    if sd == 0:
        return len(d), mean, 1.0 if mean == 0 else 0.0, mean, mean
    p = stats.ttest_1samp(d, 0.0).pvalue
    h = stats.t.ppf(0.975, len(d) - 1) * sd / np.sqrt(len(d))
    return len(d), mean, p, mean - h, mean + h


def holm(p):
    p = np.asarray(p, float); o = np.argsort(p); m = len(p); adj = np.empty(m); run = 0
    for i, k in enumerate(o):
        run = max(run, (m - i) * p[k]); adj[k] = min(1.0, run)
    return adj
