"""make_report.py içinden exec edilir: results/*.csv için tablo yardımcıları."""
K = pd.read_csv(R / "experiments.csv")
KB = pd.read_csv(R / "checks.csv")
KC = pd.read_csv(R / "sensitivity.csv")
KD = pd.read_csv(R / "battery.csv")


def piv(df, exp, scen, metric):
    x = df[(df.exp == exp) & (df.scenario == scen)]
    return x.pivot(index="seed", columns="variant", values=metric)


def mean(df, exp, scen, variant, metric):
    x = df[(df.exp == exp) & (df.scenario == scen) & (df.variant == variant)]
    assert len(x), (exp, scen, variant)
    return x[metric].mean()


def marks(P, ref, variants, higher):
    """Referansa göre eşleştirilmiş t + Holm. +1: seçenek anlamlı iyi, -1: anlamlı kötü."""
    res = [compare(P[ref], P[v]) for v in variants]
    q = np.asarray(holm(pd.Series([1.0 if pd.isna(r[2]) else r[2] for r in res])))
    return {v: 0 if (qq >= 0.05 or r[1] == 0) else (1 if (r[1] > 0) == higher else -1) for v, r, qq in zip(variants, res, q)}


def cell(txt, k):
    return f"<td class='win'>{txt} +</td>" if k == 1 else f"<td class='lose'>{txt} −</td>" if k == -1 else txt


def cmp_table(df, exp, scens, rows, ref, metric, d, head, cap=""):
    """rows: [(variant, etiket)]; renkler referans satırına göredir."""
    higher = metric in ("delivery_ratio", "found_victims")
    M = {}
    for s, _ in scens:
        P = piv(df, exp, s, metric)
        M[s] = marks(P, ref, [v for v, _ in rows if v != ref], higher)
    out = [[n] + [cell(num(mean(df, exp, s, v, metric), d), M[s].get(v, 0)) for s, _ in scens] for v, n in rows]
    return table([head] + [l for _, l in scens], out, cap=cap)
