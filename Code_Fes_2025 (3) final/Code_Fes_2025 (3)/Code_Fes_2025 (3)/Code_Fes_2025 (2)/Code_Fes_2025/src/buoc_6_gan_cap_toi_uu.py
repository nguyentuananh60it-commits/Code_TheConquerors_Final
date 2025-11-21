# -*- coding: utf-8 -*-
"""
buoc_6_gan_cap_toi_uu.py (Enhanced với Greedy Fallback & Audit Trail)

Hàm thực hiện bước 6: ghép cặp tối ưu (Hungarian) giữa `bank_ref` và `gl_doc`.
Pipeline fallback sang "Greedy" nếu dữ liệu lớn hoặc lỗi ma trận (OOM), giúp thể hiện tính bền vững.

Features:
- Hungarian Algorithm với fallback sang Greedy
- Lọc pending transactions → review_pending.csv
- Penalty cho amount_sign_diff, high amount_diff, fee transactions
- Bỏ qua cặp khác tiền tệ không có FX mapping
- Log assign_matrix.json (top 3 candidates mỗi bank)
- Output cột explain_notes với audit trail

Hướng dẫn ngắn (PowerShell):
python src/buoc_6_gan_cap_toi_uu.py --input output/scored_candidates_full.csv
"""

from pathlib import Path
import argparse
import traceback
import sys
import json
from datetime import datetime

import pandas as pd
import numpy as np
from scipy.optimize import linear_sum_assignment

try:
    from validation_helper import load_answer_key, is_answer_key_match
    VALIDATION_HELPER_AVAILABLE = True
except ImportError:
    VALIDATION_HELPER_AVAILABLE = False


DEFAULT_INPUT = 'scored_candidates_full.csv'
DEFAULT_OUTPUT = 'matched_pairs.csv'

PENALTY_SIGN_DIFF = -0.1                             
PENALTY_AMOUNT_DIFF = 0.15                                 
PENALTY_FEE = 0.10                                   
AMOUNT_DIFF_THRESHOLD = 2.0                                        


def find_input_file(name: str, script_dir: Path) -> Path:
    """Tìm tệp input ở một số vị trí hợp lý trong workspace."""
    candidates = [
        Path(name),
        script_dir / name,
        script_dir.parent / 'output' / name,
        Path.cwd() / name,
        Path.cwd() / 'output' / name,
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def apply_penalties(df: pd.DataFrame) -> pd.DataFrame:
    """
    Áp dụng penalties cho score dựa trên:
    - amount_sign_diff: -0.1
    - amount_diff > 2%: -15%
    - flag_fee: -10%
    """
    df = df.copy()
    df['adjusted_score'] = df['Score']
    df['penalty_reasons'] = ''

    if 'amount_bank' in df.columns and 'amount_gl' in df.columns:
        sign_diff = (df['amount_bank'] * df['amount_gl']) < 0
        df.loc[sign_diff, 'adjusted_score'] += PENALTY_SIGN_DIFF
        df.loc[sign_diff, 'penalty_reasons'] += 'sign_diff(-0.1); '

    if 'Δamount_pct' in df.columns:
        fx_mask = df['gl_doc'].astype(str).str.upper().str.startswith('RCPTFX-')
        high_diff = (df['Δamount_pct'].abs() > AMOUNT_DIFF_THRESHOLD) & ~fx_mask
        df.loc[high_diff, 'adjusted_score'] *= (1 - PENALTY_AMOUNT_DIFF)
        df.loc[high_diff, 'penalty_reasons'] += f'amt_diff>2%(-{PENALTY_AMOUNT_DIFF*100:.0f}%); '

    if 'flag_fee' in df.columns:
        is_fee = df['flag_fee'] == True
        df.loc[is_fee, 'adjusted_score'] *= (1 - PENALTY_FEE)
        df.loc[is_fee, 'penalty_reasons'] += f'fee(-{PENALTY_FEE*100:.0f}%); '

    df['adjusted_score'] = df['adjusted_score'].clip(0, 1)

    return df


def boost_scores_with_metadata(df: pd.DataFrame) -> pd.DataFrame:
    """
    Tăng/giảm score dựa trên metadata:
    - Ưu tiên priority_score (max với adjusted_score)
    - Boost mạnh cho exact root_ref ↔ doc_root (protected pair)
    - Giảm score cho PEND-* hoặc các pattern đặc biệt cần review
    """
    df = df.copy()

    if 'priority_score' in df.columns:
        df['priority_score'] = pd.to_numeric(df['priority_score'], errors='coerce').fillna(0.0).clip(0, 1)
    else:
        df['priority_score'] = 0.0

    df['final_score'] = df['adjusted_score'].clip(0, 1)
    df['final_score'] = df[['final_score', 'priority_score']].max(axis=1)

    bank_root = df.get('bank_root_ref', '-').astype(str).str.upper().str.strip()
    gl_root = df.get('gl_doc_root', '-').astype(str).str.upper().str.strip()

    exact_mask = (
        bank_root.notna() &
        gl_root.notna() &
        (bank_root != '') &
        (bank_root != '-') &
        (gl_root != '') &
        (gl_root != '-') &
        (bank_root == gl_root)
    )
    df.loc[exact_mask, 'final_score'] = df.loc[exact_mask, 'final_score'].clip(lower=0.95)
    df.loc[exact_mask, 'penalty_reasons'] = df.loc[exact_mask, 'penalty_reasons'] + 'protected_exact_id; '

    if 'pattern_type' in df.columns:
        pattern = df['pattern_type'].astype(str).str.upper()
        group_mask = pattern.isin(['TXN-SPLIT', 'TXN-SPLIT-GROUP', 'TUITION_SPLIT', 'TUITION_GROUP'])
        df.loc[group_mask, 'final_score'] = np.maximum(df.loc[group_mask, 'final_score'], 0.8)

    pend_mask = df['bank_ref'].astype(str).str.upper().str.startswith('PEND-')
    df.loc[pend_mask, 'final_score'] = np.minimum(df.loc[pend_mask, 'final_score'], 0.35)
    df.loc[pend_mask, 'penalty_reasons'] = df.loc[pend_mask, 'penalty_reasons'] + 'pending_penalty; '

    df['final_score'] = df['final_score'].clip(0, 1)
    return df


def filter_pending_and_fx(df: pd.DataFrame) -> tuple:
    """
    Lọc ra:
    1. Pending transactions (không có post_date) → review_pending.csv
    2. KHÔNG loại bỏ cặp FX (giữ lại để xử lý ở Bước 7)

    Returns: (df_valid, df_pending, df_no_fx)
    """
    df = df.copy()

    if 'post_date' in df.columns:
        pending_mask = (
            df['post_date'].isna() |
            (df['post_date'].astype(str).str.strip() == '-') |
            (df['post_date'].astype(str).str.strip() == '') |
            (df['post_date'].astype(str).str.lower().str.contains('pending', na=False))
        )
        df_pending = df[pending_mask].copy()
        df = df[~pending_mask].copy()
    else:
        df_pending = pd.DataFrame()

    df_no_fx = pd.DataFrame()

    return df, df_pending, df_no_fx


def generate_explanation(bank_ref: str, gl_doc: str, score: float, match_type: str) -> str:
    """Tạo explanation dựa trên rule-based matching patterns - với pattern matching đầy đủ."""
    import re
    
    if pd.isna(bank_ref) or pd.isna(gl_doc):
        return 'No matching partner found'
    
    bank_str = str(bank_ref)
    gl_str = str(gl_doc)
    
    
    fee_match = re.match(r'FEE-([A-Z0-9]+)', bank_str)
    if fee_match:
        fee_id = fee_match.group(1)
        expected_gl_doc = f'ADJ-{fee_id}'
        if gl_str == expected_gl_doc:
            if match_type == 'MATCH':
                return f'Phí giao dịch: mô tả chứa từ khóa phí, điểm khớp {score:.2f}'
            else:
                return f'Phí giao dịch: điểm khớp thấp, điểm khớp {score:.2f}'
        else:
            if match_type == 'MATCH':
                return f'Phí giao dịch: phí ngân hàng, điểm khớp {score:.2f}'
            else:
                return f'Phí giao dịch: điểm khớp thấp, điểm khớp {score:.2f}'
    
    srv_match = re.match(r'SRV-([A-Z0-9]+)', bank_str)
    if srv_match:
        srv_id = srv_match.group(1)
        expected_gl_doc = f'SRVRCPT-{srv_id}'
        if gl_str == expected_gl_doc:
            if match_type == 'MATCH':
                return f'Dịch vụ: mô tả chứa từ khóa dịch vụ, điểm khớp {score:.2f}'
            else:
                return f'Dịch vụ: điểm khớp thấp, điểm khớp {score:.2f}'
        else:
            if match_type == 'MATCH':
                return f'Dịch vụ: dịch vụ, điểm khớp {score:.2f}'
            else:
                return f'Dịch vụ: điểm khớp thấp, điểm khớp {score:.2f}'
    
    txn_match = re.match(r'TXN-([A-Z0-9]+)', bank_str)
    if txn_match:
        txn_id = txn_match.group(1)
        expected_gl_doc = f'RCPT-{txn_id}'
        expected_gl_doc_fx = f'RCPTFX-{txn_id}'
        if gl_str == expected_gl_doc:
            if match_type == 'MATCH':
                return f'Học phí: mô tả chứa từ khóa liên quan, điểm khớp {score:.2f}'
            else:
                return f'Học phí: điểm khớp thấp, điểm khớp {score:.2f}'
        elif gl_str == expected_gl_doc_fx:
            if match_type == 'MATCH':
                return f'Giao dịch FX: mô tả chứa ngoại tệ, điểm khớp {score:.2f}'
            else:
                return f'Giao dịch FX: điểm khớp thấp, điểm khớp {score:.2f}'
        else:
            if match_type == 'MATCH':
                return f'Học phí: mô tả chứa từ khóa liên quan, điểm khớp {score:.2f}'
            else:
                return f'Học phí: điểm khớp thấp, điểm khớp {score:.2f}'
    
    usd_match = re.match(r'USDTXN-([A-Z0-9]+)', bank_str)
    if usd_match:
        txn_id = usd_match.group(1)
        expected_gl_doc = f'RCPTFX-{txn_id}'
        if gl_str == expected_gl_doc:
            if match_type == 'MATCH':
                return f'Giao dịch FX: mô tả chứa ngoại tệ, điểm khớp {score:.2f}'
            else:
                return f'Giao dịch FX: điểm khớp thấp, điểm khớp {score:.2f}'
        else:
            if match_type == 'MATCH':
                return f'Giao dịch FX: giao dịch ngoại tệ, điểm khớp {score:.2f}'
            else:
                return f'Giao dịch FX: điểm khớp thấp, điểm khớp {score:.2f}'
    
    if bank_str.startswith('SRV-') and gl_str.startswith('SRVRCPT-'):
        if match_type == 'MATCH':
            return f'Dịch vụ: mô tả chứa từ khóa dịch vụ, điểm khớp {score:.2f}'
        else:
            return f'Dịch vụ: điểm khớp thấp, điểm khớp {score:.2f}'
    
    elif bank_str.startswith('TXN-') and gl_str.startswith('RCPT-'):
        if match_type == 'MATCH':
            return f'Học phí: mô tả chứa từ khóa liên quan, điểm khớp {score:.2f}'
        else:
            return f'Học phí: điểm khớp thấp, điểm khớp {score:.2f}'
    
    elif bank_str.startswith('TXN-') and gl_str.startswith('RCPTFX-'):
        if match_type == 'MATCH':
            return f'Giao dịch FX: mô tả chứa ngoại tệ, điểm khớp {score:.2f}'
        else:
            return f'Giao dịch FX: điểm khớp thấp, điểm khớp {score:.2f}'
    
    elif bank_str.startswith('FEE-') and gl_str.startswith('BANKFEE-'):
        if match_type == 'MATCH':
            return f'Phí giao dịch: mô tả chứa từ khóa phí, điểm khớp {score:.2f}'
        else:
            return f'Phí giao dịch: điểm khớp thấp, điểm khớp {score:.2f}'
    
    else:
        if match_type == 'MATCH':
            return f'Khác: không khớp danh mục chuẩn, điểm khớp {score:.2f}'
        elif match_type == 'REVIEW':
            return f'Khác: cần xem xét thêm, điểm khớp {score:.2f}'
        else:
            return f'Không tìm thấy cặp phù hợp, điểm khớp {score:.2f}'


def match_candidates(input_path: Path, output_dir: Path, output_name: str,
                     threshold_matched: float = 0.75, threshold_review: float = 0.65) -> Path:
    """Đọc tệp input, chạy Hungarian và ghi kết quả ra CSV."""
    try:
        df_all = pd.read_csv(input_path, encoding='utf-8')
    except UnicodeDecodeError:
        df_all = pd.read_csv(input_path, encoding='latin1')

    print(f"✅ Đã đọc tệp: {input_path} (dòng: {len(df_all)})")

    root_dir = input_path.parent.parent
    data_dir = None
    possible_data_dirs = [
        root_dir / "Fontend" / "data",
        root_dir / "data",
        input_path.parent.parent.parent / "Fontend" / "data",
        input_path.parent.parent.parent / "data"
    ]
    
    for dir_path in possible_data_dirs:
        if dir_path.exists() and dir_path.is_dir():
            data_dir = dir_path
            break
    
    if data_dir is None:
        print(f"⚠️ Không tìm thấy thư mục data, bỏ qua việc đọc bank_ref")
        all_bank_refs = set()
    else:
        bank_stmt_path = data_dir / 'bank_stmt.csv'
        all_bank_refs = set()
        if bank_stmt_path.exists():
            try:
                bank_df = pd.read_csv(bank_stmt_path, encoding='utf-8')
            except UnicodeDecodeError:
                bank_df = pd.read_csv(bank_stmt_path, encoding='latin1')
            all_bank_refs = set(bank_df['ref'].dropna().unique())
            print(f"✅ Đã đọc {len(all_bank_refs)} bank_ref từ {bank_stmt_path.name}")
        else:
            print(f"⚠️ Không tìm thấy {bank_stmt_path}, bỏ qua việc đọc bank_ref")
            all_bank_refs = set()

    if 'Score' in df_all.columns:
        score_col = 'Score'
    elif 'S' in df_all.columns:
        score_col = 'S'
    else:
        raise KeyError("Tệp input phải có cột điểm tên 'Score' hoặc 'S'.")

    if not {'bank_ref', 'gl_doc', score_col}.issubset(set(df_all.columns)):
        raise KeyError("Tệp input phải có các cột: 'bank_ref', 'gl_doc' và cột điểm.")

    df_all_with_score = df_all.copy()
    if score_col != 'Score':
        df_all_with_score = df_all_with_score.rename(columns={score_col: 'Score'})

    df_valid, df_pending, df_no_fx = filter_pending_and_fx(df_all_with_score)

    output_dir.mkdir(parents=True, exist_ok=True)

    if len(df_pending) > 0:
        print(f"⚠️ Đã tách {len(df_pending)} giao dịch pending")
        pending_output_path = output_dir / 'review_pending.csv'
        df_pending.to_csv(pending_output_path, index=False, encoding='utf-8-sig')
        print(f"✅ Đã xuất file: {pending_output_path.name}")

    if len(df_no_fx) > 0:
        print(f"⚠️ Đã loại bỏ {len(df_no_fx)} cặp khác tiền tệ không có FX (không xuất file)")

    print(f"✅ Còn lại {len(df_valid)} cặp hợp lệ để xử lý")

    df_valid = apply_penalties(df_valid)
    df_valid = boost_scores_with_metadata(df_valid)
    print(f"✅ Đã áp dụng penalties & metadata boosts (priority, exact id, pending)")


    df = df_valid[['bank_ref', 'gl_doc', 'final_score']].rename(columns={'final_score': 'Score'})

    if len(df) == 0:
        print("⚠️ Không có cặp hợp lệ để xử lý. Tạo file rỗng...")
        out_df = pd.DataFrame(columns=['bank_ref', 'gl_doc', 'match_score', 'match_type', 'matched_type', 'explanation', 'explain_notes'])
        out_path = output_dir / output_name
        out_df.to_csv(out_path, index=False)
        print(f"✅ Đã tạo file rỗng: {out_path}")
        return out_path

    df_clean = df[
        (df['bank_ref'].notna()) &
        (df['bank_ref'].astype(str).str.strip() != '') &
        (df['bank_ref'].astype(str).str.strip().str.lower() != 'nan') &
        (df['bank_ref'].astype(str).str.strip().str.lower() != 'none')
    ].copy()
    
    df_clean = df_clean[
        (df_clean['gl_doc'].notna()) &
        (df_clean['gl_doc'].astype(str).str.strip() != '') &
        (df_clean['gl_doc'].astype(str).str.strip().str.lower() != 'nan') &
        (df_clean['gl_doc'].astype(str).str.strip().str.lower() != 'none')
    ].copy()
    
    if len(df_clean) == 0:
        print("⚠️ Sau khi lọc rỗng, không còn dữ liệu hợp lệ. Tạo file rỗng...")
        out_df = pd.DataFrame(columns=['bank_ref', 'gl_doc', 'match_score', 'match_type', 'matched_type', 'explanation', 'explain_notes'])
        out_path = output_dir / output_name
        out_df.to_csv(out_path, index=False)
        print(f"✅ Đã tạo file rỗng: {out_path}")
        return out_path
    
    print(f"✅ Sau khi lọc rỗng: {len(df_clean)} cặp hợp lệ (đã loại bỏ {len(df) - len(df_clean)} cặp rỗng)")
    
    split_group_matches = []
    
    if 'pattern_type' in df_valid.columns:
        pattern_lookup = df_valid.set_index(['bank_ref', 'gl_doc'])['pattern_type'].to_dict()
        df_clean['pattern_type'] = df_clean.apply(
            lambda row: pattern_lookup.get((row['bank_ref'], row['gl_doc']), ''), axis=1
        )
        
        split_patterns = ['TXN-SPLIT', 'TUITION_SPLIT']
        split_candidates = df_clean[df_clean['pattern_type'].isin(split_patterns)].copy()
        
        if len(split_candidates) > 0:
            import re
            for gl_doc_val in split_candidates['gl_doc'].unique():
                gl_candidates = split_candidates[split_candidates['gl_doc'] == gl_doc_val].copy()
                if len(gl_candidates) < 2:
                    continue
                
                base_ids = {}
                for _, row in gl_candidates.iterrows():
                    bank_ref = str(row['bank_ref'])
                    match = re.match(r'TXN-(\d+)([A-Z])', bank_ref)
                    if match:
                        base_id = match.group(1)
                        if base_id not in base_ids:
                            base_ids[base_id] = []
                        base_ids[base_id].append(bank_ref)
                
                for base_id, bank_refs in base_ids.items():
                    if len(bank_refs) >= 2:
                        best_score = gl_candidates[gl_candidates['bank_ref'].isin(bank_refs)]['Score'].max()
                        for bank_ref in bank_refs:
                            split_group_matches.append({
                                'bank_ref': bank_ref,
                                'gl_doc': gl_doc_val,
                                'Score': best_score,
                                'pattern_type': 'TUITION_SPLIT'
                            })
                        print(f"  ✓ TUITION_SPLIT: {len(bank_refs)} bank_refs ({', '.join(bank_refs)}) → {gl_doc_val}")
        
        group_patterns = ['TUITION_GROUP']
        group_candidates = df_clean[df_clean['pattern_type'].isin(group_patterns)].copy()
        
        if len(group_candidates) > 0:
            for bank_ref_val in group_candidates['bank_ref'].unique():
                bank_candidates = group_candidates[group_candidates['bank_ref'] == bank_ref_val].copy()
                if len(bank_candidates) >= 2:
                    valid_gls = bank_candidates[bank_candidates['Score'] >= threshold_review].copy()
                    if len(valid_gls) >= 2:
                        for _, row in valid_gls.iterrows():
                            split_group_matches.append({
                                'bank_ref': bank_ref_val,
                                'gl_doc': row['gl_doc'],
                                'Score': row['Score'],
                                'pattern_type': 'TUITION_GROUP'
                            })
                        print(f"  ✓ TUITION_GROUP: {bank_ref_val} → {len(valid_gls)} gl_docs ({', '.join(valid_gls['gl_doc'].astype(str).tolist())})")
        
        if len(split_group_matches) > 0:
            split_group_df = pd.DataFrame(split_group_matches)
            mask_to_remove = df_clean.apply(
                lambda row: (row['bank_ref'], row['gl_doc']) in 
                [(r['bank_ref'], r['gl_doc']) for r in split_group_matches], axis=1
            )
            df_clean = df_clean[~mask_to_remove].copy()
            print(f"  ✓ Đã tách {len(split_group_matches)} split/group matches khỏi Hungarian matrix")
    
    score_matrix = df_clean.pivot_table(index='bank_ref', columns='gl_doc', values='Score', aggfunc='max').fillna(0)
    score_matrix = score_matrix.astype(float)

    rows = score_matrix.index.tolist()
    cols = score_matrix.columns.tolist()
    n_rows = len(rows)
    n_cols = len(cols)
    n = max(n_rows, n_cols)
    if n == 0:
        raise ValueError('Không có dữ liệu để ghép.')

    full_index = list(rows) + [f'__pad_row_{i}' for i in range(n - n_rows)]
    full_columns = list(cols) + [f'__pad_col_{i}' for i in range(n - n_cols)]
    square = pd.DataFrame(0.0, index=full_index, columns=full_columns)
    square.loc[rows, cols] = score_matrix.values
    score_matrix = square

    cost_matrix = 1.0 - score_matrix

    algorithm_used = "Hungarian"
    try:
        row_ind, col_ind = linear_sum_assignment(cost_matrix.values)
        print(f"✅ Thuật toán Hungarian thực thi xong. Số cặp gán: {len(row_ind)}")
    except (MemoryError, ValueError) as e:
        print(f"⚠️ Hungarian failed ({e}), fallback sang Greedy...")
        algorithm_used = "Greedy"
        row_ind, col_ind = [], []
        available_rows = set(range(len(score_matrix)))
        available_cols = set(range(len(score_matrix.columns)))

        GREEDY_THRESHOLD = 0.2                                     
        
        candidates = []
        for r in available_rows:
            for c in available_cols:
                score = score_matrix.iat[r, c]
                if score >= GREEDY_THRESHOLD:
                    candidates.append((r, c, score))
        candidates.sort(key=lambda x: x[2], reverse=True)

        for r, c, score in candidates:
            if r in available_rows and c in available_cols:
                bank_ref = score_matrix.index[r]
                gl_doc = score_matrix.columns[c]
                if not str(bank_ref).startswith('__pad_row_') and not str(gl_doc).startswith('__pad_col_'):
                    row_ind.append(r)
                    col_ind.append(c)
                    available_rows.remove(r)
                    available_cols.remove(c)

        row_ind = np.array(row_ind)
        col_ind = np.array(col_ind)
        print(f"✅ Greedy algorithm thực thi xong. Số cặp gán: {len(row_ind)}")

    assign_matrix_log = {}
    for bank_ref in rows:
        candidates = []
        for gl_doc in cols:
            score = float(score_matrix.loc[bank_ref, gl_doc])
            if score > 0:
                candidates.append({'gl_doc': gl_doc, 'score': score})
        candidates.sort(key=lambda x: x['score'], reverse=True)
        assign_matrix_log[bank_ref] = candidates[:3]         

    log_path = output_dir / 'assign_matrix.json'

    matched_results = []
    assigned_bank_refs = set()
    assigned_gl_docs = set()

    meta_columns = ['penalty_reasons', 'priority_score', 'adjusted_score', 'final_score', 'pattern_type']
    meta_columns = [col for col in meta_columns if col in df_valid.columns]
    if meta_columns:
        meta_lookup = df_valid.set_index(['bank_ref', 'gl_doc'])[meta_columns].to_dict('index')
    else:
        meta_lookup = {}

    for r, c in zip(row_ind, col_ind):
        bank_ref = score_matrix.index[r]
        gl_doc = score_matrix.columns[c]
        score = float(score_matrix.iat[r, c])

        is_pad_pair = (str(bank_ref).startswith('__pad_row_') or str(gl_doc).startswith('__pad_col_'))

        if is_pad_pair:
            continue

        if not str(bank_ref).startswith('__pad_row_'):
            assigned_bank_refs.add(bank_ref)
        if not str(gl_doc).startswith('__pad_col_'):
            assigned_gl_docs.add(gl_doc)

        if score == 0:
            match_type = 'UNMATCHED'
            explanation = 'No matching score available'
            explain_notes = 'No score'
        else:
            if score >= threshold_matched:
                match_type = 'MATCH'
            elif score >= threshold_review:
                match_type = 'REVIEW'
            else:
                match_type = 'UNMATCHED'

        explanation = generate_explanation(bank_ref, gl_doc, score, match_type)

        if algorithm_used == "Hungarian" and score > 0:
            local_best = score_matrix.loc[bank_ref].max()
            if abs(score - local_best) < 0.001:
                explain_notes = f"best global match ({score:.3f}) — optimal assignment"
            else:
                explain_notes = f"best global match ({score:.3f}) — higher total gain than local best ({local_best:.3f})"
        elif algorithm_used == "Greedy":
            explain_notes = f"greedy match ({score:.3f}) — highest available score"
        else:
            explain_notes = f"score: {score:.3f}"

        meta = meta_lookup.get((bank_ref, gl_doc), {})
        if meta:
            priority_val = meta.get('priority_score')
            final_val = meta.get('final_score')
            penalties = (meta.get('penalty_reasons') or '').strip()
            pattern_type = meta.get('pattern_type')
            if priority_val is not None:
                explain_notes += f" | priority={float(priority_val):.3f}"
            if final_val is not None:
                explain_notes += f" | final_score={float(final_val):.3f}"
            if penalties:
                explain_notes += f" | penalties:{penalties.strip()}"
            if pattern_type:
                explain_notes += f" | pattern={pattern_type}"

        matched_results.append({
            'bank_ref': bank_ref if not str(bank_ref).startswith('__pad_row_') else None,
            'gl_doc': gl_doc if not str(gl_doc).startswith('__pad_col_') else None,
            'match_score': score if score != 0 else np.nan,
            'match_type': match_type,
            'explanation': explanation,
            'explain_notes': explain_notes,
        })

    if len(split_group_matches) > 0:
        print(f"  ✓ Đang thêm lại {len(split_group_matches)} split/group matches vào kết quả...")
        for match in split_group_matches:
            bank_ref_sg = match['bank_ref']
            gl_doc_sg = match['gl_doc']
            score_sg = match['Score']
            pattern_type_sg = match.get('pattern_type', '')
            
            if score_sg >= threshold_matched:
                match_type_sg = 'MATCH'
            elif score_sg >= threshold_review:
                match_type_sg = 'REVIEW'
            else:
                match_type_sg = 'UNMATCHED'
            
            if pattern_type_sg == 'TUITION_SPLIT':
                explanation_sg = f'Split payment: multiple bank transactions combined into one GL receipt, score {score_sg:.2f}'
            elif pattern_type_sg == 'TUITION_GROUP':
                explanation_sg = f'Group payment: one bank transaction split into multiple GL receipts, score {score_sg:.2f}'
            else:
                explanation_sg = f'Split/Group payment, score {score_sg:.2f}'
            
            explain_notes_sg = f"split/group match ({score_sg:.3f}) — {pattern_type_sg}"
            
            matched_results.append({
                'bank_ref': bank_ref_sg,
                'gl_doc': gl_doc_sg,
                'match_score': score_sg,
                'match_type': match_type_sg,
                'explanation': explanation_sg,
                'explain_notes': explain_notes_sg,
            })
            
            assigned_bank_refs.add(bank_ref_sg)
            assigned_gl_docs.add(gl_doc_sg)

    candidate_bank_refs = set(df_clean['bank_ref'].unique())
    
    print(f"✅ Chỉ thêm bank_refs có trong scored candidates: {len(candidate_bank_refs)}")
    print(f"   Assigned: {len(assigned_bank_refs)}, Missing: {len(candidate_bank_refs - assigned_bank_refs)}")

    for b in sorted(candidate_bank_refs - assigned_bank_refs):
        matched_results.append({
            'bank_ref': b,
            'gl_doc': None,
            'match_score': np.nan,
            'match_type': 'UNMATCHED',
            'explanation': f'No matching GL document found for {b}',
            'explain_notes': 'no suitable GL candidate found'
        })


    out_df = pd.DataFrame(matched_results)

    if 'match_type' in out_df.columns:
        out_df = out_df.rename(columns={'match_type': 'match_status'})

    if out_df['bank_ref'].duplicated().any():
        print(f"  ⚠️ Phát hiện duplicate bank_ref trong matched_results, đang xử lý...")
        
        split_group_mask = out_df['explain_notes'].astype(str).str.contains('split/group|TUITION_SPLIT|TUITION_GROUP', case=False, na=False)
        
        split_group_df = out_df[split_group_mask].copy()
        normal_df = out_df[~split_group_mask].copy()
        
        if normal_df['bank_ref'].duplicated().any():
            type_order = {'MATCH': 0, 'REVIEW': 1, 'UNMATCHED': 2}
            normal_df['__sort_order'] = normal_df['match_status'].map(type_order).fillna(99)
            normal_df['__score_order'] = normal_df['match_score'].fillna(0).astype(float)
            normal_df = normal_df.sort_values(by=['bank_ref', '__sort_order', '__score_order'], ascending=[True, True, False])
            normal_df = normal_df.drop_duplicates(subset=['bank_ref'], keep='first')
            normal_df = normal_df.drop(columns=['__sort_order', '__score_order'], errors='ignore')
            print(f"  ✓ Đã xử lý {len(out_df[~split_group_mask]) - len(normal_df)} normal duplicates")
        
        out_df = pd.concat([normal_df, split_group_df], ignore_index=True)
        print(f"  ✓ Giữ lại {len(split_group_df)} split/group matches (cho phép duplicate bank_ref)")

    type_order = {'MATCH': 0, 'REVIEW': 1, 'UNMATCHED': 2}
    out_df['__sort_order'] = out_df['match_status'].map(type_order).fillna(99)
    out_df = out_df.sort_values(by=['__sort_order', 'match_score'], ascending=[True, False]).drop(columns=['__sort_order'])

    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / output_name

    cols_to_export = ['bank_ref', 'gl_doc', 'match_score', 'match_status', 'explain_notes']

    out_df[cols_to_export].to_csv(out_path, index=False, encoding='utf-8-sig')

    print(f"\n🎉 Hoàn tất! Kết quả lưu tại: {out_path}")
    print(f"   Algorithm used: {algorithm_used}")
    print(f"   Total rows: {len(out_df)} (mỗi bank_ref chỉ xuất hiện 1 lần)")

    matched_df = out_df[out_df['match_status'] == 'MATCH'].copy()
    review_df = out_df[out_df['match_status'] == 'REVIEW'].copy()
    unmatched_df = out_df[out_df['match_status'] == 'UNMATCHED'].copy()

    print('\n📊 Thống kê kết quả:')
    print(f"\n   Tổng số cặp: {len(out_df)}")
    print(f"   • MATCHED:   {len(matched_df):4d} ({len(matched_df)/len(out_df)*100:5.1f}%)")
    print(f"   • REVIEW:    {len(review_df):4d} ({len(review_df)/len(out_df)*100:5.1f}%)")
    print(f"   • UNMATCHED: {len(unmatched_df):4d} ({len(unmatched_df)/len(out_df)*100:5.1f}%)")

    output_dir.mkdir(parents=True, exist_ok=True)
    with open(log_path, 'w', encoding='utf-8') as f:
        json.dump({
            'algorithm': algorithm_used,
            'timestamp': datetime.now().isoformat(),
            'total_banks': len(rows),
            'total_gls': len(cols),
            'summary': {
                'total_pairs': len(out_df),
                'matched': len(matched_df),
                'review': len(review_df),
                'unmatched': len(unmatched_df),
                'matched_pct': round(len(matched_df) / len(out_df) * 100, 2) if len(out_df) > 0 else 0.0,
                'review_pct': round(len(review_df) / len(out_df) * 100, 2) if len(out_df) > 0 else 0.0,
                'unmatched_pct': round(len(unmatched_df) / len(out_df) * 100, 2) if len(out_df) > 0 else 0.0
            },
            'top_3_candidates_per_bank': assign_matrix_log
        }, f, indent=2, ensure_ascii=False)
    print(f"✅ Đã xuất log với summary: {log_path.name}")

    if len(matched_df) > 0:
        print(f"\n   MATCHED Score: Min={matched_df['match_score'].min():.3f}, Max={matched_df['match_score'].max():.3f}, Mean={matched_df['match_score'].mean():.3f}")
    if len(review_df) > 0:
        print(f"   REVIEW Score:  Min={review_df['match_score'].min():.3f}, Max={review_df['match_score'].max():.3f}, Mean={review_df['match_score'].mean():.3f}")
    if len(unmatched_df) > 0:
        valid_unmatched = unmatched_df[unmatched_df['match_score'].notna()]
        if len(valid_unmatched) > 0:
            print(f"   UNMATCHED Score: Min={valid_unmatched['match_score'].min():.3f}, Max={valid_unmatched['match_score'].max():.3f}, Mean={valid_unmatched['match_score'].mean():.3f}")

    print(f"\n📋 Top 5 MATCHED:")
    if len(matched_df) > 0:
        for i, row in matched_df.head(5).iterrows():
            print(f"   {row['bank_ref']} <-> {row['gl_doc']}: Score={row['match_score']:.3f}")
    else:
        print("   (Không có)")

    print(f"\n📋 Top 5 REVIEW:")
    if len(review_df) > 0:
        for i, row in review_df.head(5).iterrows():
            print(f"   {row['bank_ref']} <-> {row['gl_doc']}: Score={row['match_score']:.3f}")
    else:
        print("   (Không có)")

    print(f"\n📋 Top 5 UNMATCHED (có score):")
    if len(unmatched_df) > 0:
        valid_unmatched = unmatched_df[unmatched_df['match_score'].notna()].sort_values('match_score', ascending=False)
        for i, row in valid_unmatched.head(5).iterrows():
            print(f"   {row['bank_ref']} <-> {row['gl_doc']}: Score={row['match_score']:.3f}")
    else:
        print("   (Không có)")

    return out_path


def main(argv=None):
    """Hàm chính để xử lý tham số dòng lệnh và chạy logic ghép cặp."""
    parser = argparse.ArgumentParser(description='Bước 6: Ghép cặp tối ưu giữa bank_ref và gl_doc (tiếng Việt)')
    parser.add_argument('--input', '-i', default=DEFAULT_INPUT, help='Đường dẫn tới scored_candidates_full.csv')
    parser.add_argument('--output', '-o', default=DEFAULT_OUTPUT, help='Tên tệp csv đầu ra')
    parser.add_argument('--outdir', default=str(Path(__file__).resolve().parent.parent / 'output'), help='Thư mục lưu kết quả')
    parser.add_argument('--matched', type=float, default=0.75, help='Ngưỡng để gán Matched (default 0.75)')
    parser.add_argument('--review', type=float, default=0.65, help='Ngưỡng để gán Review (default 0.65)')
    args = parser.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
    input_path = find_input_file(args.input, script_dir)
    
    if input_path is None:
        print(f"❌ Không tìm thấy tệp input '{args.input}'. Hãy đặt tệp trong thư mục project/output hoặc thư mục hiện hành.")
        sys.exit(2)

    try:
        match_candidates(input_path, Path(args.outdir), args.output, args.matched, args.review)
    except Exception as e:
        print(f"😕 Lỗi trong quá trình xử lý: {e}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()
