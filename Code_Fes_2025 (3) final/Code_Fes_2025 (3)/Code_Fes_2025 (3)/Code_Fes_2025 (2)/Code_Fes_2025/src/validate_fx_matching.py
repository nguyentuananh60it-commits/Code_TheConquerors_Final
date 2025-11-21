# -*- coding: utf-8 -*-
"""
Script validation để kiểm tra các vấn đề FX matching được báo cáo
"""
import pandas as pd
import re
from pathlib import Path

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent
output_dir = root_dir / "output"
data_dir = root_dir / "Fontend" / "data"

reconcile_result = pd.read_csv(output_dir / "reconcile_result.csv", dtype=str)
bank_stmt = pd.read_csv(data_dir / "bank_stmt.csv", dtype=str)
gl_entries = pd.read_csv(data_dir / "gl_entries.csv", dtype=str)

print("=" * 80)
print("VALIDATION REPORT - FX MATCHING ISSUES")
print("=" * 80)

def extract_id(ref_or_doc):
    """Extract ID từ bank_ref hoặc gl_doc"""
    if pd.isna(ref_or_doc) or str(ref_or_doc).strip() == '':
        return None
    m = re.match(r'[A-Z]+-H?([A-Z0-9]+)', str(ref_or_doc).upper())
    if m:
        return m.group(1)
    return None

print("\n1. EURTXN-25Y và RCPTFX-H29:")
eur_25y = reconcile_result[reconcile_result['bank_ref'].str.contains('EURTXN-25Y', case=False, na=False)]
rcptfx_h29 = reconcile_result[reconcile_result['gl_doc'].str.contains('RCPTFX-H29', case=False, na=False)]
print(f"   EURTXN-25Y trong kết quả: {len(eur_25y)} dòng")
if len(eur_25y) > 0:
    print(f"   - gl_doc: {eur_25y.iloc[0].get('gl_doc', 'N/A')}")
    print(f"   - match_status: {eur_25y.iloc[0].get('match_status', 'N/A')}")
print(f"   RCPTFX-H29 trong kết quả: {len(rcptfx_h29)} dòng")
if len(rcptfx_h29) > 0:
    print(f"   - bank_ref: {rcptfx_h29.iloc[0].get('bank_ref', 'N/A')}")
    print(f"   - match_status: {rcptfx_h29.iloc[0].get('match_status', 'N/A')}")

print("\n2. USDTXN-28BB và RCPTFX-H40, RCPTFX-H32:")
usd_28bb = reconcile_result[reconcile_result['bank_ref'].str.contains('USDTXN-28BB', case=False, na=False)]
rcptfx_h40 = reconcile_result[reconcile_result['gl_doc'].str.contains('RCPTFX-H40', case=False, na=False)]
rcptfx_h32 = reconcile_result[reconcile_result['gl_doc'].str.contains('RCPTFX-H32', case=False, na=False)]
print(f"   USDTXN-28BB: {len(usd_28bb)} dòng")
if len(usd_28bb) > 0:
    print(f"   - gl_doc: {usd_28bb.iloc[0].get('gl_doc', 'N/A')}")
    print(f"   - match_status: {usd_28bb.iloc[0].get('match_status', 'N/A')}")
    usd_28bb_id = extract_id(usd_28bb.iloc[0].get('bank_ref', ''))
    usd_28bb_gl_id = extract_id(usd_28bb.iloc[0].get('gl_doc', ''))
    print(f"   - ID match: bank_id={usd_28bb_id}, gl_id={usd_28bb_gl_id}, match={usd_28bb_id == usd_28bb_gl_id}")
print(f"   RCPTFX-H40: {len(rcptfx_h40)} dòng")
if len(rcptfx_h40) > 0:
    print(f"   - bank_ref: {rcptfx_h40.iloc[0].get('bank_ref', 'N/A')}")
print(f"   RCPTFX-H32: {len(rcptfx_h32)} dòng")
if len(rcptfx_h32) > 0:
    print(f"   - bank_ref: {rcptfx_h32.iloc[0].get('bank_ref', 'N/A')}")

print("\n3. USDTXN-32FF và RCPTFX-H14, RCPTFX-H36:")
usd_32ff = reconcile_result[reconcile_result['bank_ref'].str.contains('USDTXN-32FF', case=False, na=False)]
rcptfx_h14 = reconcile_result[reconcile_result['gl_doc'].str.contains('RCPTFX-H14', case=False, na=False)]
rcptfx_h36 = reconcile_result[reconcile_result['gl_doc'].str.contains('RCPTFX-H36', case=False, na=False)]
print(f"   USDTXN-32FF: {len(usd_32ff)} dòng")
if len(usd_32ff) > 0:
    print(f"   - gl_doc: {usd_32ff.iloc[0].get('gl_doc', 'N/A')}")
    usd_32ff_id = extract_id(usd_32ff.iloc[0].get('bank_ref', ''))
    usd_32ff_gl_id = extract_id(usd_32ff.iloc[0].get('gl_doc', ''))
    print(f"   - ID match: bank_id={usd_32ff_id}, gl_id={usd_32ff_gl_id}, match={usd_32ff_id == usd_32ff_gl_id}")
print(f"   RCPTFX-H14: {len(rcptfx_h14)} dòng")
if len(rcptfx_h14) > 0:
    print(f"   - bank_ref: {rcptfx_h14.iloc[0].get('bank_ref', 'N/A')}")
print(f"   RCPTFX-H36: {len(rcptfx_h36)} dòng")
if len(rcptfx_h36) > 0:
    print(f"   - bank_ref: {rcptfx_h36.iloc[0].get('bank_ref', 'N/A')}")

print("\n4. PEND-03C:")
pend_03c = reconcile_result[reconcile_result['bank_ref'].str.contains('PEND-03C', case=False, na=False)]
print(f"   PEND-03C: {len(pend_03c)} dòng")
if len(pend_03c) > 0:
    print(f"   - gl_doc: {pend_03c.iloc[0].get('gl_doc', 'N/A')}")
    print(f"   - match_status: {pend_03c.iloc[0].get('match_status', 'N/A')}")
    print(f"   - Đúng phải là UNMATCHED: {pend_03c.iloc[0].get('match_status', '') == 'UNMATCHED'}")

print("\n5. FE-04 và RCPTFX-H61, ADJ-H39:")
fe_04 = reconcile_result[reconcile_result['bank_ref'].str.contains('FE-04', case=False, na=False)]
rcptfx_h61 = reconcile_result[reconcile_result['gl_doc'].str.contains('RCPTFX-H61', case=False, na=False)]
adj_h39 = reconcile_result[reconcile_result['gl_doc'].str.contains('ADJ-H39', case=False, na=False)]
print(f"   FE-04: {len(fe_04)} dòng")
if len(fe_04) > 0:
    print(f"   - gl_doc: {fe_04.iloc[0].get('gl_doc', 'N/A')}")
    print(f"   - match_status: {fe_04.iloc[0].get('match_status', 'N/A')}")
    fe_04_gl = str(fe_04.iloc[0].get('gl_doc', '')).upper()
    print(f"   - Đang match với RCPTFX/RCPT (SAI): {fe_04_gl.startswith('RCPTFX') or fe_04_gl.startswith('RCPT')}")
print(f"   RCPTFX-H61: {len(rcptfx_h61)} dòng")
if len(rcptfx_h61) > 0:
    print(f"   - bank_ref: {rcptfx_h61.iloc[0].get('bank_ref', 'N/A')}")
print(f"   ADJ-H39: {len(adj_h39)} dòng")
if len(adj_h39) > 0:
    print(f"   - bank_ref: {adj_h39.iloc[0].get('bank_ref', 'N/A')}")
    print(f"   - match_status: {adj_h39.iloc[0].get('match_status', 'N/A')}")

print("\n6. USDTXN-35II và RCPTFX-H40:")
usd_35ii = reconcile_result[reconcile_result['bank_ref'].str.contains('USDTXN-35II', case=False, na=False)]
rcptfx_h40_2 = reconcile_result[reconcile_result['gl_doc'].str.contains('RCPTFX-H40', case=False, na=False)]
print(f"   USDTXN-35II: {len(usd_35ii)} dòng")
if len(usd_35ii) > 0:
    print(f"   - gl_doc: {usd_35ii.iloc[0].get('gl_doc', 'N/A')}")
print(f"   RCPTFX-H40: {len(rcptfx_h40_2)} dòng")
if len(rcptfx_h40_2) > 0:
    print(f"   - bank_ref: {rcptfx_h40_2.iloc[0].get('bank_ref', 'N/A')}")

print("\n7. Tổng hợp FX transactions bị mất:")
expected_fx = [
    'EURTXN-25Y', 'EURTXN-33G', 'EURTXN-53AA1', 'EURTXN-60HH1',
    'USDTXN-35II', 'USDTXN-37KK'
]
missing_fx = []
for fx_ref in expected_fx:
    found = reconcile_result[reconcile_result['bank_ref'].str.contains(fx_ref, case=False, na=False)]
    if len(found) == 0:
        missing_fx.append(fx_ref)
print(f"   FX transactions bị mất: {missing_fx}")

print("\n8. Tổng hợp RCPTFX bị unmatch:")
expected_rcptfx = [
    'RCPTFX-H29', 'RCPTFX-H32', 'RCPTFX-H36', 'RCPTFX-H37',
    'RCPTFX-H40', 'RCPTFX-H61', 'RCPTFX-H68', 'RCPTFX-H69'
]
unmatched_rcptfx = []
for rcptfx in expected_rcptfx:
    found = reconcile_result[reconcile_result['gl_doc'].str.contains(rcptfx, case=False, na=False)]
    if len(found) > 0:
        status = found.iloc[0].get('match_status', '')
        if status == 'UNMATCHED':
            unmatched_rcptfx.append(rcptfx)
    else:
        unmatched_rcptfx.append(f"{rcptfx} (không có trong kết quả)")
print(f"   RCPTFX bị unmatch: {unmatched_rcptfx}")

print("\n9. FX ID Mismatches (bank_ref ID != gl_doc ID):")
fx_rows = reconcile_result[
    (reconcile_result['bank_ref'].str.contains('USDTXN|EURTXN', case=False, na=False)) &
    (reconcile_result['gl_doc'].str.contains('RCPTFX', case=False, na=False))
].copy()
if len(fx_rows) > 0:
    fx_rows['bank_id'] = fx_rows['bank_ref'].apply(extract_id)
    fx_rows['gl_id'] = fx_rows['gl_doc'].apply(extract_id)
    fx_rows['id_match'] = fx_rows['bank_id'] == fx_rows['gl_id']
    mismatches = fx_rows[~fx_rows['id_match']]
    print(f"   Tổng số FX matches: {len(fx_rows)}")
    print(f"   ID mismatches: {len(mismatches)}")
    if len(mismatches) > 0:
        print("   Chi tiết:")
        for _, row in mismatches.head(10).iterrows():
            print(f"     - {row['bank_ref']} → {row['gl_doc']} (bank_id={row['bank_id']}, gl_id={row['gl_id']}, status={row.get('match_status', 'N/A')})")

print("\n" + "=" * 80)
print("VALIDATION COMPLETE")
print("=" * 80)
