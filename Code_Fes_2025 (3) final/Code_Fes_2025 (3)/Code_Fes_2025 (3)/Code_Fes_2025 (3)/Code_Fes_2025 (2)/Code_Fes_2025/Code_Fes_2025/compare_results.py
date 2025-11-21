# -*- coding: utf-8 -*-
"""Script so sánh reconcile_result.csv với answer_key_samples.csv"""
import pandas as pd

# Đọc files
print("=== SO SÁNH KẾT QUẢ ===\n")
reconcile = pd.read_csv('output/reconcile_result.csv')
answer = pd.read_csv('Fontend/data/answer_key_samples.csv', header=None, names=['bank_ref', 'gl_doc', 'match_type'])

print(f"Reconcile: {len(reconcile)} dòng")
print(f"Answer key: {len(answer)} dòng")

# Lấy các cặp MATCH trong reconcile (bao gồm cả match_type)
matched = reconcile[reconcile['match_status'] == 'MATCH'][['bank_ref', 'gl_doc', 'match_type']].copy()
matched['bank_ref'] = matched['bank_ref'].astype(str).str.strip()
matched['gl_doc'] = matched['gl_doc'].astype(str).str.strip()
matched['match_type'] = matched['match_type'].fillna('OTHER').astype(str).str.strip()

answer['bank_ref'] = answer['bank_ref'].astype(str).str.strip()
answer['gl_doc'] = answer['gl_doc'].astype(str).str.strip()
answer['match_type'] = answer['match_type'].astype(str).str.strip()

print(f"Matched trong reconcile: {len(matched)}")

# So sánh cặp (bank_ref, gl_doc)
answer_pairs = set(zip(answer['bank_ref'], answer['gl_doc']))
rec_pairs = set(zip(matched['bank_ref'], matched['gl_doc']))

missing_pairs = sorted(answer_pairs - rec_pairs)
extra_pairs = sorted(rec_pairs - answer_pairs)

print(f"\n🔍 Thiếu cặp (trong answer, không có trong reconcile): {len(missing_pairs)}")
for i, (b, g) in enumerate(missing_pairs[:15], 1):
    # Tìm match_type trong answer
    mt = answer[(answer['bank_ref']==b) & (answer['gl_doc']==g)]['match_type'].values
    mt_str = mt[0] if len(mt) > 0 else '?'
    # Kiểm tra xem có trong reconcile không (status khác MATCH)
    rec_row = reconcile[reconcile['bank_ref'].astype(str).str.strip() == b]
    if len(rec_row) > 0:
        status = rec_row.iloc[0]['match_status']
        gl_current = rec_row.iloc[0]['gl_doc'] if pd.notna(rec_row.iloc[0]['gl_doc']) else 'None'
        score = rec_row.iloc[0]['match_score'] if 'match_score' in rec_row.columns else '?'
        print(f"  {i}. {b} -> {g} ({mt_str}) | Hiện tại: status={status}, gl_doc={gl_current}, score={score}")
    else:
        print(f"  {i}. {b} -> {g} ({mt_str}) | MISSING COMPLETELY")

print(f"\n🔍 Thừa cặp (trong reconcile, không có trong answer): {len(extra_pairs)}")
for i, (b, g) in enumerate(extra_pairs[:10], 1):
    print(f"  {i}. {b} -> {g}")

# So sánh match_type cho các cặp đã khớp
print(f"\n🔍 Kiểm tra match_type cho các cặp đúng:")
answer_dict = {(row['bank_ref'], row['gl_doc']): row['match_type'] for _, row in answer.iterrows()}
matched_dict = {(row['bank_ref'], row['gl_doc']): row['match_type'] for _, row in matched.iterrows()}

wrong_type = []
for (b, g), expected_type in answer_dict.items():
    if (b, g) in matched_dict:
        actual_type = matched_dict[(b, g)]
        if actual_type != expected_type and actual_type != 'OTHER':
            wrong_type.append((b, g, expected_type, actual_type))

print(f"Số cặp có match_type sai: {len(wrong_type)}")
for i, (b, g, exp, act) in enumerate(wrong_type[:10], 1):
    print(f"  {i}. {b} -> {g}: expected={exp}, actual={act}")

# Kiểm tra REVIEW status
print(f"\n🔍 Kiểm tra REVIEW status:")
review_in_answer = answer[answer['match_type'] == 'REVIEW']
print(f"Answer key có {len(review_in_answer)} cặp REVIEW:")
for _, row in review_in_answer.iterrows():
    b, g = row['bank_ref'], row['gl_doc']
    rec_row = reconcile[reconcile['bank_ref'].astype(str).str.strip() == b]
    if len(rec_row) > 0:
        status = rec_row.iloc[0]['match_status']
        score = rec_row.iloc[0]['match_score'] if 'match_score' in rec_row.columns else '?'
        gl_current = rec_row.iloc[0]['gl_doc'] if pd.notna(rec_row.iloc[0]['gl_doc']) else 'None'
        print(f"  {b} -> {g}: status={status}, score={score}, gl_doc={gl_current}")


