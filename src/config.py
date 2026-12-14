"""Bütün ağ deneylerinin ortak ayarları: senaryolar, kanal düzeyleri, yöntemler, dedektör profili."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RESULTS = ROOT / "results"
WP_MESH = str(DATA / "waypoints" / "waypoints_mesh.csv")
WP_CHAIN = str(DATA / "waypoints" / "waypoints_chain.csv")

_AREA = dict(split="y", area_x=1400.0, area_y=1200.0, batt_lo=40.0, batt_hi=100.0)
_MESH = dict(_AREA, wp_file=WP_MESH)
_BIG = dict(_AREA, wp_file="", n_victims=40, cooldown=60)
CASE = {
    "mesh_hetero": _MESH,
    "mesh_homog": dict(_MESH, batt_lo=100.0),
    "chain_hetero": dict(split="x", area_x=3000.0, area_y=240.0, batt_lo=40.0, batt_hi=100.0, wp_file=WP_CHAIN),
    "mesh_40": dict(_MESH, n_victims=40, cooldown=60),
    "U12": dict(_BIG, n_uav=12),
    "U20w": dict(_BIG, n_uav=20, area_y=2000.0),
    "U30": dict(_BIG, n_uav=30, area_y=3600.0),
}
CASE["mesh_40_dusuk"] = dict(CASE["mesh_40"], batt_lo=20.0, batt_hi=60.0)
CASE["U20w_dusuk"] = dict(CASE["U20w"], batt_lo=20.0, batt_hi=60.0)
SIZES = ["mesh_hetero", "mesh_homog", "chain_hetero", "mesh_40", "U12", "U20w", "U30"]

# kanal düzeyleri: "orta" ana ayar (Cfg31 varsayılanları)
CH = {
    "hafif": dict(kappa=0.25, hid_w=1.0, per_max=0.25),
    "orta": {},
    "agir": dict(kappa=1.0, hid_w=4.0, per_max=0.75),
    "doygun": dict(t_mac=0.02, kappa=2.0, hid_w=6.0, per_max=0.8, per_exp=6.0, retry_limit=7),
    "kapali": dict(chan=False),
}
FAIR = dict(mopso_charge=True, disc_backoff=5)          # keşif maliyeti bütün yöntemlere aynı kuralla
OFF = dict(confirm_m=1, confirm_n=1, dedup=False)       # filtresiz

# yöntemler. Simülatörde policy="ABC" adı EİAK'ın komşu seçim ailesidir;
# yapay arı kolonisi yöntemi rabc="path" ile seçilir.
VV = {
    "EIAK": dict(policy="ABC", role_min_pct=5.0, backpressure=True, x_head=True, x_gate=True, x_gate_h=5, x_gate_w=300),
    "AODV": dict(policy="AODV"),
    "OLSR": dict(policy="OLSR"),
    "GPSR": dict(policy="GPSR"),
    "GPSR+cevre": dict(policy="GPSRP"),
    "Epidemic": dict(policy="EPI"),
    "SW4": dict(policy="SW", sw_copies=4),
    "GeoSaW": dict(policy="GEOSAW"),
    "Melez": dict(policy="ABC", hyb="G"),
    "Melez+GB": dict(policy="ABC", hyb="G", backpressure=True),
    "LECAR-A": dict(policy="LECAR", lecar_psi="A"),
    "LECAR-B": dict(policy="LECAR", lecar_psi="B"),
    "AO-AOMDV": dict(policy="AOAOMDV"),
    "MOPSO": dict(policy="MOPSO"),
    "ABC": dict(policy="ABC", rabc="path"),
}


def weights():
    """EİAK puan ağırlıkları (pil, ilerleme, boş tampon); ayar tohumlarında seçildi."""
    w = json.loads((DATA / "eiak_weights.json").read_text(encoding="utf-8"))["selected"]
    return dict(w_e=w[0], w_p=w[1], w_q=w[2])


def load_profile(name="measured"):
    """Ölçülen dedektör profili: p_frame (kişi başına tespit), fp_frame (kare başına yanlış alarm)."""
    return json.loads((DATA / "detector_profile.json").read_text(encoding="utf-8"))
