# -*- coding: utf-8 -*-
"""
Pipeline Integrity Check Script
Chẩn đoán các vấn đề trong pipeline matching
"""
import pandas as pd
import json
from pathlib import Path
from collections import defaultdict
import re

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent

data_dirs = [
    root_dir / "Fontend" / "data",
    root_dir / "data",
    script_dir / "data"
]
data_dir = next((d for d in data_dirs if d.exists() and d.is_dir()), None)

output_dir = root_dir / "output"

if data_dir is None:
    raise FileNotFoundError(f"Không tìm thấy thư mục data: {data_dirs}")

print("="*70)
print("PIPELINE INTEGRITY CHECK")
print("="*70)

print("\n📂 Đang đọc dữ liệu...")
bank_stmt = pd.read_csv(data_dir / "bank_stmt.csv", encoding='utf-8-sig')
gl_entries = pd.read_csv(data_dir / "gl_entries.csv", encoding='utf-8-sig')
answer_key = pd.read_csv(data_dir / "answer_key_samples.csv", encoding='utf-8-sig') if (data_dir / "answer_key_samples.csv").exists() else pd.DataFrame()

intermediate_files = {
    'scored_candidates': output_dir / "scored_candidates_full.csv",
    'matched_pairs': output_dir / "matched_pairs.csv",
    'adjusted_pairs': output_dir / "adjusted_pairs.csv",
    'silver_candidates': output_dir / "silver_candidates.csv",
    'reconcile_result': output_dir / "reconcile_result.csv"
}

data = {}
for name, path in intermediate_files.items():
    if path.exists():
        try:
            data[name] = pd.read_csv(path, encoding='utf-8-sig', low_memory=False)
            print(f"  ✓ {name}: {len(data[name])} rows")
        except Exception as e:
            print(f"  ✗ {name}: Lỗi đọc - {e}")
            data[name] = pd.DataFrame()
    else:
        print(f"  ⊘ {name}: Không tìm thấy")
        data[name] = pd.DataFrame()

bank_stmt['ref'] = bank_stmt['ref'].fillna('').astype(str).str.strip()
if 'ref_clean' in bank_stmt.columns:
    bank_stmt['ref'] = bank_stmt['ref_clean'].fillna(bank_stmt['ref']).astype(str).str.strip()

gl_entries['doc_no'] = gl_entries['doc_no'].fillna('').astype(str).str.strip()

report = {
    'missing_bank_refs': [],
    'unmatched_gl_docs': [],
    'one_to_many_gl': {},
    'suspicious_candidates': [],
    'amount_issues': [],
    'key_mismatches': []
}

if 'reconcile_result' in data and len(data['reconcile_result']) > 0:
    result_bank_refs = set(data['reconcile_result']['bank_ref'].dropna().astype(str).str.strip().unique())
    input_bank_refs = set(bank_stmt['ref'].unique())
    missing = input_bank_refs - result_bank_refs
    report['missing_bank_refs'] = sorted(list(missing))
    
    print(f"\n🔍 Missing bank_refs: {len(missing)}")
    for ref in sorted(missing)[:10]:
        print(f"   - {ref}")

if 'reconcile_result' in data and len(data['reconcile_result']) > 0:
    result_gl_docs = set(data['reconcile_result']['gl_doc'].dropna().astype(str).str.strip().unique())
    input_gl_docs = set(gl_entries['doc_no'].unique())
    unmatched = input_gl_docs - result_gl_docs
    report['unmatched_gl_docs'] = sorted(list(unmatched))
    
    print(f"\n🔍 Unmatched GL docs: {len(unmatched)}")
    for doc in sorted(unmatched)[:10]:
        print(f"   - {doc}")

if 'reconcile_result' in data and len(data['reconcile_result']) > 0:
    result_df = data['reconcile_result']
    valid_gl = result_df[result_df['gl_doc'].notna() & (result_df['gl_doc'].astype(str).str.strip() != '')]
    gl_counts = valid_gl['gl_doc'].value_counts()
    duplicates = gl_counts[gl_counts > 1]
    
    for gl_doc, count in duplicates.items():
        banks = valid_gl[valid_gl['gl_doc'] == gl_doc]['bank_ref'].tolist()
        report['one_to_many_gl'][str(gl_doc)] = {
            'count': int(count),
            'bank_refs': [str(b) for b in banks]
        }
    
    print(f"\n🔍 One-to-many GL: {len(duplicates)}")
    for gl_doc, info in list(report['one_to_many_gl'].items())[:5]:
        print(f"   - {gl_doc}: {info['bank_refs']}")

if 'scored_candidates' in data and len(data['scored_candidates']) > 0:
    scored = data['scored_candidates']
    for _, row in scored.iterrows():
        bank_ref = str(row.get('bank_ref', '')).strip()
        gl_doc = str(row.get('gl_doc', '')).strip()
        
        if not bank_ref or not gl_doc or bank_ref == 'nan' or gl_doc == 'nan':
            continue
        
        ref_id = None
        for pattern in [r'USDTXN-([A-Z0-9]+)', r'EURTXN-([A-Z0-9]+)', r'TXN-([A-Z0-9]+)']:
            m = re.match(pattern, bank_ref.upper())
            if m:
                ref_id = m.group(1)
                break
        
        if ref_id:
            doc_id = None
            for pattern in [r'RCPTFX-H([A-Z0-9]+)', r'RCPT-H([A-Z0-9]+)']:
                m = re.match(pattern, gl_doc.upper())
                if m:
                    doc_id = m.group(1)
                    break
            
            if doc_id and ref_id != doc_id:
                score = row.get('Score', 0)
                report['suspicious_candidates'].append({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc,
                    'ref_id': ref_id,
                    'doc_id': doc_id,
                    'score': float(score) if pd.notna(score) else 0
                })
    
    print(f"\n🔍 Suspicious candidates (ID mismatch): {len(report['suspicious_candidates'])}")
    for item in report['suspicious_candidates'][:10]:
        print(f"   - {item['bank_ref']} → {item['gl_doc']} (IDs: {item['ref_id']} vs {item['doc_id']}, score={item['score']:.3f})")

if 'scored_candidates' in data and len(data['scored_candidates']) > 0:
    scored = data['scored_candidates']
    for col in ['amount_vnd', 'amount_final', 'amount']:
        if col in scored.columns:
            na_count = scored[col].isna().sum()
            zero_count = (scored[col] == 0).sum()
            if na_count > 0 or zero_count > 0:
                report['amount_issues'].append({
                    'column': col,
                    'na_count': int(na_count),
                    'zero_count': int(zero_count)
                })

key_variants = defaultdict(set)
for name, df in data.items():
    if len(df) == 0:
        continue
    for col in ['ref', 'ref_clean', 'bank_ref']:
        if col in df.columns:
            key_variants[col].update(df[col].dropna().astype(str).str.strip().unique())

report['key_mismatches'] = {
    'variants_found': list(key_variants.keys()),
    'sample_keys': {k: sorted(list(v))[:5] for k, v in key_variants.items()}
}

specific_issues = {
    'EURTXN-25Y': {'expected': 'RCPTFX-H29', 'found': None},
    'USDTXN-28BB': {'expected': 'RCPTFX-H32', 'found': None},
    'USDTXN-32FF': {'expected': 'RCPTFX-H36', 'found': None},
    'EURTXN-33GG': {'expected': 'RCPTFX-H37', 'found': None},
    'USDTXN-35II': {'expected': 'RCPTFX-H40', 'found': None},
    'USDTXN-37KK': {'expected': 'RCPTFX-H42', 'found': None},
    'EURTXN-53AA1': {'expected': 'RCPTFX-H61', 'found': None},
    'USDTXN-59GG1': {'expected': 'RCPTFX-H68', 'found': None},
    'EURTXN-60HH1': {'expected': 'RCPTFX-H69', 'found': None},
    'FE-04': {'expected': 'ADJ-H39', 'found': None},
    'PEND-03C': {'expected': None, 'found': None}  # Should be UNMATCHED
}

if 'reconcile_result' in data and len(data['reconcile_result']) > 0:
    result_df = data['reconcile_result']
    for bank_ref, info in specific_issues.items():
        matches = result_df[result_df['bank_ref'].astype(str).str.strip() == bank_ref]
        if len(matches) > 0:
            info['found'] = matches.iloc[0]['gl_doc'] if pd.notna(matches.iloc[0]['gl_doc']) else None
            info['status'] = matches.iloc[0].get('match_status', 'UNKNOWN')
        else:
            info['found'] = None
            info['status'] = 'MISSING'

report['specific_issues'] = specific_issues

print("\n" + "="*70)
print("SPECIFIC ISSUES CHECK")
print("="*70)
for bank_ref, info in specific_issues.items():
    expected = info['expected']
    found = info['found']
    status = info.get('status', 'UNKNOWN')
    
    if expected is None:  # PEND-03C should be UNMATCHED
        if found is None and status == 'UNMATCHED':
            print(f"  ✓ {bank_ref}: UNMATCHED (đúng)")
        else:
            print(f"  ✗ {bank_ref}: Expected UNMATCHED, found {found} (status: {status})")
    else:
        if found == expected:
            print(f"  ✓ {bank_ref}: {found} (đúng)")
        else:
            print(f"  ✗ {bank_ref}: Expected {expected}, found {found} (status: {status})")

report_path = output_dir / "integrity_report.json"
with open(report_path, 'w', encoding='utf-8') as f:
    json.dump(report, f, indent=2, ensure_ascii=False)

print(f"\n✅ Báo cáo đã lưu: {report_path}")
print("="*70)
