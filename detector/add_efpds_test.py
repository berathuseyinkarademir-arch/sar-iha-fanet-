#!/usr/bin/env python3
"""E-FPDS resmî test (split04-08) ekler; yalnızca data/merged/test'e yazar (train/val'e dokunmaz,
eğitim sürerken güvenlidir). Ardından rebuild_report.py çalıştırılmalıdır."""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import prepare_data as pd
out = os.path.join(pd.OUT, "merged")
st = pd.Stats()
n = pd.do_efpds_dir(sys.argv[1], pd.EFPDS_TEST, "test", out, st)
print("E-FPDS test eklendi:", n, dict(st.skip))
