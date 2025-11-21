# -*- coding: utf-8 -*-
"""
Script phân tích tại sao Precision = 80.33% (thấp hơn target 90%)
Tìm các False Positive cụ thể và nguyên nhân
"""

import pandas as pd
from pathlib import Path

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent

# Tìm data dir
data_dirs = [
    root_dir / "Fontend" / "data",
    root_dir / "data",
    script_dir / "data"
]
data_dir = next((d for d in data_dirs if d.exists() and d.is_dir()), None)

output_dir = root_dir / "output"

print("="*70)
print("PHÂN TÍCH NGUYÊN NHÂN PRECISION = 80.33%")
print("="*70)

# Đọc dữ liệu
print("\n📂 Đang đọc dữ liệu...")
adjusted_file = output_dir / "adjusted_pairs_with_gold.csv"
if not adjusted_file.exists():
    adjusted_file = output_dir / "adjusted_pairs.csv"

adjusted_df = pd.read_csv(adjusted_file, encoding='utf-8-sig')
print(f"  ✓ adjusted_pairs: {len(adjusted_df)} rows")

answer_key_file = data_dir / "answer_key_sample.csv"
answer_key_df = pd.read_csv(answer_key_file, encoding='utf-8-sig') if answer_key_file.exists() else pd.DataFrame()
print(f"  ✓ answer_key: {len(answer_key_df)} rows")

if answer_key_df.empty:
    print("\n⚠️ Không có answer_key để phân tích!")
    exit()

# Chuẩn hóa dữ liệu
adjusted_df['bank_ref'] = adjusted_df['bank_ref'].astype(str).str.strip().str.upper()
adjusted_df['gl_doc'] = adjusted_df['gl_doc'].astype(str).str.strip().str.upper()
adjusted_df['match_status'] = adjusted_df['match_status'].astype(str).str.upper()

answer_key_df['bank_ref'] = answer_key_df['bank_ref'].astype(str).str.strip().str.upper()
answer_key_df['gl_doc'] = answer_key_df['gl_doc'].astype(str).str.strip().str.upper()

# Tạo set answer_key để lookup nhanh
answer_key_set = set(zip(answer_key_df['bank_ref'], answer_key_df['gl_doc']))

# Phân tích
print("\n🔍 Phân tích False Positives...")

# Lấy các cặp được dự đoán là MATCH
matched_predictions = adjusted_df[adjusted_df['match_status'] == 'MATCH'].copy()
print(f"  - Tổng số cặp được dự đoán MATCH: {len(matched_predictions)}")

# Tính TP và FP
tp_list = []
fp_list = []

for _, row in matched_predictions.iterrows():
    bank_ref = row['bank_ref']
    gl_doc = row['gl_doc']
    pair = (bank_ref, gl_doc)
    
    if pair in answer_key_set:
        tp_list.append(row)
    else:
        fp_list.append(row)

tp_count = len(tp_list)
fp_count = len(fp_list)
precision = tp_count / (tp_count + fp_count) if (tp_count + fp_count) > 0 else 0

print(f"\n📊 KẾT QUẢ:")
print(f"  - TP (True Positive): {tp_count}")
print(f"  - FP (False Positive): {fp_count}")
print(f"  - Precision: {precision:.2%} ({tp_count}/{tp_count + fp_count})")
print(f"  - False Positive Rate: {fp_count/(tp_count + fp_count):.2%}")

# Phân tích chi tiết False Positives
if fp_list:
    fp_df = pd.DataFrame(fp_list)
    
    print(f"\n🔴 PHÂN TÍCH FALSE POSITIVES ({len(fp_df)} cặp):")
    print("-"*70)
    
    # Phân tích theo source
    if 'source' in fp_df.columns:
        print("\n1. Phân bố theo Source:")
        source_counts = fp_df['source'].value_counts()
        for source, count in source_counts.items():
            pct = count / len(fp_df) * 100
            print(f"   - {source}: {count} cặp ({pct:.1f}%)")
    
    # Phân tích theo match_type
    if 'match_type' in fp_df.columns:
        print("\n2. Phân bố theo Match Type:")
        type_counts = fp_df['match_type'].value_counts()
        for mtype, count in type_counts.items():
            pct = count / len(fp_df) * 100
            print(f"   - {mtype}: {count} cặp ({pct:.1f}%)")
    
    # Phân tích theo match_score
    if 'match_score' in fp_df.columns:
        fp_df['match_score'] = pd.to_numeric(fp_df['match_score'], errors='coerce')
        print(f"\n3. Phân tích Match Score:")
        print(f"   - Trung bình: {fp_df['match_score'].mean():.3f}")
        print(f"   - Min: {fp_df['match_score'].min():.3f}")
        print(f"   - Max: {fp_df['match_score'].max():.3f}")
        print(f"   - Số cặp có score < 0.8: {(fp_df['match_score'] < 0.8).sum()}")
        print(f"   - Số cặp có score < 0.9: {(fp_df['match_score'] < 0.9).sum()}")
    
    # Phân tích theo mismatch_type
    if 'mismatch_type' in fp_df.columns:
        print("\n4. Phân bố theo Mismatch Type:")
        mismatch_counts = fp_df['mismatch_type'].value_counts()
        for mmtype, count in mismatch_counts.items():
            pct = count / len(fp_df) * 100
            print(f"   - {mmtype}: {count} cặp ({pct:.1f}%)")
    
    # Kiểm tra pattern matching
    print("\n5. Phân tích Pattern Matching:")
    pattern_issues = []
    for _, row in fp_df.iterrows():
        bank_ref = str(row['bank_ref'])
        gl_doc = str(row['gl_doc'])
        
        # Kiểm tra các pattern phổ biến
        if bank_ref.startswith('TXN-') and gl_doc.startswith('RCPT-'):
            txn_id = bank_ref.replace('TXN-', '')
            rcp_id = gl_doc.replace('RCPT-', '')
            if txn_id != rcp_id:
                pattern_issues.append(f"TXN-{txn_id} → RCPT-{rcp_id} (ID không khớp)")
        
        elif bank_ref.startswith('FEE-') and gl_doc.startswith('ADJ-'):
            fee_id = bank_ref.replace('FEE-', '')
            adj_id = gl_doc.replace('ADJ-', '')
            if fee_id != adj_id:
                pattern_issues.append(f"FEE-{fee_id} → ADJ-{adj_id} (ID không khớp)")
        
        elif bank_ref.startswith('SRV-') and gl_doc.startswith('SRVRCPT-'):
            srv_id = bank_ref.replace('SRV-', '')
            srvrcpt_id = gl_doc.replace('SRVRCPT-', '')
            if srv_id != srvrcpt_id:
                pattern_issues.append(f"SRV-{srv_id} → SRVRCPT-{srvrcpt_id} (ID không khớp)")
    
    if pattern_issues:
        print(f"   ⚠️ Tìm thấy {len(pattern_issues)} cặp có pattern không khớp:")
        for issue in pattern_issues[:10]:  # Hiển thị 10 đầu tiên
            print(f"      - {issue}")
        if len(pattern_issues) > 10:
            print(f"      ... và {len(pattern_issues) - 10} cặp khác")
    else:
        print("   ✓ Tất cả pattern đều khớp")
    
    # Lưu False Positives ra file
    output_file = output_dir / "false_positives_analysis.csv"
    fp_df.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f"\n💾 Đã lưu chi tiết False Positives vào: {output_file}")
    
    # Hiển thị một số ví dụ
    print("\n📋 MỘT SỐ VÍ DỤ FALSE POSITIVE:")
    print("-"*70)
    for idx, (_, row) in enumerate(fp_df.head(5).iterrows()):
        print(f"\nVí dụ {idx + 1}:")
        print(f"  - bank_ref: {row.get('bank_ref', 'N/A')}")
        print(f"  - gl_doc: {row.get('gl_doc', 'N/A')}")
        print(f"  - match_score: {row.get('match_score', 'N/A')}")
        print(f"  - match_type: {row.get('match_type', 'N/A')}")
        print(f"  - source: {row.get('source', 'N/A')}")
        print(f"  - explanation: {row.get('explanation', 'N/A')[:80]}...")
    
    # Kiểm tra xem có trong answer_key với gl_doc khác không
    print("\n6. Kiểm tra bank_ref có trong answer_key với gl_doc khác:")
    bank_refs_in_fp = set(fp_df['bank_ref'].unique())
    alternative_matches = []
    
    for bank_ref in bank_refs_in_fp:
        # Tìm gl_doc đúng trong answer_key
        correct_gl_docs = answer_key_df[answer_key_df['bank_ref'] == bank_ref]['gl_doc'].tolist()
        # Tìm gl_doc sai trong FP
        wrong_gl_docs = fp_df[fp_df['bank_ref'] == bank_ref]['gl_doc'].tolist()
        
        for wrong_gl in wrong_gl_docs:
            if wrong_gl not in correct_gl_docs and correct_gl_docs:
                alternative_matches.append({
                    'bank_ref': bank_ref,
                    'wrong_gl_doc': wrong_gl,
                    'correct_gl_doc': correct_gl_docs[0] if correct_gl_docs else 'N/A'
                })
    
    if alternative_matches:
        print(f"   ⚠️ Tìm thấy {len(alternative_matches)} bank_ref có gl_doc sai:")
        for match in alternative_matches[:5]:
            print(f"      - {match['bank_ref']}: Dự đoán {match['wrong_gl_doc']}, Đúng là {match['correct_gl_doc']}")
        if len(alternative_matches) > 5:
            print(f"      ... và {len(alternative_matches) - 5} cặp khác")
    else:
        print("   ✓ Không tìm thấy bank_ref có gl_doc thay thế trong answer_key")

# Đề xuất cải thiện
print("\n" + "="*70)
print("💡 ĐỀ XUẤT CẢI THIỆN PRECISION:")
print("="*70)

if fp_count > 0:
    print(f"\n1. Tăng threshold cho match_score:")
    print(f"   - Hiện tại có {fp_count} False Positives")
    if 'match_score' in fp_df.columns:
        low_score_fp = (fp_df['match_score'] < 0.9).sum()
        print(f"   - Có {low_score_fp} FP có score < 0.9")
        print(f"   → Đề xuất: Chỉ chấp nhận MATCH khi score >= 0.9")
    
    print(f"\n2. Kiểm tra lại pattern matching:")
    print(f"   - Đảm bảo TXN-XXX chỉ khớp với RCPT-XXX")
    print(f"   - Đảm bảo FEE-XXX chỉ khớp với ADJ-XXX")
    print(f"   - Đảm bảo SRV-XXX chỉ khớp với SRVRCPT-XXX")
    
    print(f"\n3. Kiểm tra Gold Layer:")
    if 'source' in fp_df.columns:
        gold_fp = (fp_df['source'] == 'GOLD').sum()
        if gold_fp > 0:
            print(f"   - Có {gold_fp} False Positives từ Gold Layer")
            print(f"   → Đề xuất: Tăng threshold cho Gold Layer hoặc cải thiện prompt")
    
    print(f"\n4. Kiểm tra Partial Payment matching:")
    if 'mismatch_type' in fp_df.columns:
        partial_fp = fp_df['mismatch_type'].str.contains('Partial', case=False, na=False).sum()
        if partial_fp > 0:
            print(f"   - Có {partial_fp} False Positives từ Partial Payment")
            print(f"   → Đề xuất: Tăng threshold cho Partial Payment matching")
    
    print(f"\n5. Kiểm tra Fee matching:")
    if 'match_type' in fp_df.columns:
        fee_fp = (fp_df['match_type'] == 'FEE').sum()
        if fee_fp > 0:
            print(f"   - Có {fee_fp} False Positives từ Fee matching")
            print(f"   → Đề xuất: Kiểm tra lại logic matching fee")

print("\n" + "="*70)
print("✅ HOÀN THÀNH PHÂN TÍCH")
print("="*70)


