#!/usr/bin/env python3
#
# This source file is part of the HEARD-ANCHOR open-source project
#
# SPDX-FileCopyrightText: 2026 Schmiedmayer Lab and the project authors (see CONTRIBUTORS.md)
#
# SPDX-License-Identifier: MIT
#

"""Ten-year total cardiovascular disease risk from the published PREVENT
equations (Khan et al. 2024, Supplementary Table S25), computed per patient.

The script validates its own implementation against the published reference
value before it touches any data, then reads the risk equation inputs, applies
the equations within their age range and variable bounds, and writes the
predicted risk together with a flag for the 20 percent threshold.

Reads  ${WORK_DATASET}.cohort_prevent_input
Writes ${WORK_DATASET}.cohort_prevent_result

Requires PROJECT_ID and WORK_DATASET in the environment; see
config/pipeline.env.example.
"""
import math
import os

import pandas as pd
from google.cloud import bigquery

PROJECT = os.environ["PROJECT_ID"]
DATASET = os.environ["WORK_DATASET"]
SRC = f"`{PROJECT}.{DATASET}.cohort_prevent_input`"
DST = f"{PROJECT}.{DATASET}.cohort_prevent_result"

COEF = {
 'female': {'const':-3.307728,'age':0.793933,'age2':0.0,'nonhdl':0.030524,'hdl':-0.160686,
   'sbp_lt':-0.239400,'sbp_ge':0.360078,'dm':0.866760,'smk':0.536074,'bmi_lt':0.0,'bmi_gt':0.0,
   'egfr_lt':0.604592,'egfr_ge':0.043377,'bpmed':0.315167,'statin':-0.147765,'tx_sbp':-0.066361,
   'tx_nonhdl':0.119788,'a_nonhdl':-0.081972,'a_hdl':0.030677,'a_sbp_ge':-0.094635,'a_dm':-0.270570,
   'a_smk':-0.078715,'a_bmi_gt':0.0,'a_egfr_lt':-0.163781},
 'male': {'const':-3.031168,'age':0.768853,'age2':0.0,'nonhdl':0.073617,'hdl':-0.095443,
   'sbp_lt':-0.434735,'sbp_ge':0.336266,'dm':0.769286,'smk':0.438687,'bmi_lt':0.0,'bmi_gt':0.0,
   'egfr_lt':0.537898,'egfr_ge':0.016483,'bpmed':0.288879,'statin':-0.133735,'tx_sbp':-0.047592,
   'tx_nonhdl':0.150273,'a_nonhdl':-0.051787,'a_hdl':0.019117,'a_sbp_ge':-0.104948,'a_dm':-0.225195,
   'a_smk':-0.089507,'a_bmi_gt':0.0,'a_egfr_lt':-0.154370},
}
BOUNDS = {'sbp': (90, 180), 'total_c': (130, 320), 'hdl_c': (20, 100), 'egfr': (15, 140)}
AGE_MIN, AGE_MAX = 30, 79

def _clamp(x, lo, hi):
    return lo if x < lo else (hi if x > hi else x)

def prevent_cvd_10yr(sex, age, total_c, hdl_c, sbp, dm, smoking, egfr, bp_tx, statin, bmi=30.0):
    if (pd.isna(sex) or pd.isna(age) or pd.isna(total_c) or pd.isna(hdl_c)
            or pd.isna(sbp) or pd.isna(egfr)):
        return None
    if age < AGE_MIN or age > AGE_MAX:
        return None
    c = COEF['female' if str(sex).lower().startswith('f') else 'male']
    sbp     = _clamp(sbp,     *BOUNDS['sbp'])
    total_c = _clamp(total_c, *BOUNDS['total_c'])
    hdl_c   = _clamp(hdl_c,   *BOUNDS['hdl_c'])
    egfr    = _clamp(egfr,    *BOUNDS['egfr'])
    bmi     = 30.0 if pd.isna(bmi) else bmi
    a       = (age - 55) / 10
    nonhdl  = (total_c - hdl_c) * 0.02586 - 3.5
    hdl     = (hdl_c * 0.02586 - 1.3) / 0.3
    sbp_lt  = (min(sbp, 110) - 110) / 20
    sbp_ge  = (max(sbp, 110) - 130) / 20
    bmi_lt  = (min(bmi, 30) - 25) / 5
    bmi_gt  = (max(bmi, 30) - 30) / 5
    egfr_lt = (min(egfr, 60) - 60) / -15
    egfr_ge = (max(egfr, 60) - 90) / -15
    dm = int(bool(dm)); smk = int(bool(smoking)); bpmed = int(bool(bp_tx)); stat = int(bool(statin))
    lp = (c['const'] + c['age']*a + c['age2']*a*a + c['nonhdl']*nonhdl + c['hdl']*hdl
          + c['sbp_lt']*sbp_lt + c['sbp_ge']*sbp_ge + c['dm']*dm + c['smk']*smk
          + c['bmi_lt']*bmi_lt + c['bmi_gt']*bmi_gt + c['egfr_lt']*egfr_lt + c['egfr_ge']*egfr_ge
          + c['bpmed']*bpmed + c['statin']*stat + c['tx_sbp']*(sbp_ge*bpmed)
          + c['tx_nonhdl']*(nonhdl*stat) + c['a_nonhdl']*(a*nonhdl) + c['a_hdl']*(a*hdl)
          + c['a_sbp_ge']*(a*sbp_ge) + c['a_dm']*(a*dm) + c['a_smk']*(a*smk)
          + c['a_bmi_gt']*(a*bmi_gt) + c['a_egfr_lt']*(a*egfr_lt))
    return math.exp(lp) / (1 + math.exp(lp))

def _self_validate():
    r = prevent_cvd_10yr(sex='female', age=50, total_c=200, hdl_c=45, sbp=160, dm=True,
                         smoking=False, egfr=90, bp_tx=True, statin=False, bmi=35)
    print(f"Validation: 10-yr total CVD = {r:.6f}  (published reference Table S25: 0.147)")
    assert abs(r - 0.147) < 0.0006, "PREVENT self-validation failed; do not trust the output."
    print("Validation PASSED.")

if __name__ == "__main__":
    _self_validate()
    client = bigquery.Client(project=PROJECT)
    df = client.query(f"SELECT * FROM {SRC}").to_dataframe()
    for col in ["bp_tx", "statin", "dm", "smoking"]:
        df[col] = df[col].astype("boolean").fillna(False).astype(bool)
    df["prevent_cvd_10y"] = df.apply(
        lambda r: prevent_cvd_10yr(r["sex"], r["age"], r["total_c"], r["hdl_c"], r["sbp"],
                                   r["dm"], r["smoking"], r["egfr"], r["bp_tx"], r["statin"],
                                   r.get("bmi", 30.0)), axis=1)
    df["prevent_ge20"] = (df["prevent_cvd_10y"] >= 0.20).fillna(False).astype(int)
    out = df[["pat_map_id", "prevent_cvd_10y", "prevent_ge20"]]
    client.load_table_from_dataframe(
        out, DST, job_config=bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")).result()
    n_comp = int(df["prevent_cvd_10y"].notna().sum())
    n_ge20 = int(df["prevent_ge20"].sum())
    print(f"wrote {DST} | rows: {len(df)} | computable: {n_comp} | >=20%: {n_ge20} "
          f"({100*n_ge20/max(1,n_comp):.1f}% of computable)")
