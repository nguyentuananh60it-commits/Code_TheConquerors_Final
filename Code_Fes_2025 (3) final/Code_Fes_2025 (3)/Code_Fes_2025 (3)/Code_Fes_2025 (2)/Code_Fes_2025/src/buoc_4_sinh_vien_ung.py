# -*- coding: utf-8 -*-
"""
Bước 4 — Sinh ứng viên ±biên độ ngày/số tiền (Cập nhật output)
"""

import pandas as pd
import numpy as np
from pathlib import Path
import warnings
import json
import re
from collections import defaultdict
from itertools import combinations
from datetime import datetime
warnings.filterwarnings('ignore')

try:
    from validation_helper import load_answer_key, get_answer_key_match
    VALIDATION_HELPER_AVAILABLE = True
except ImportError:
    VALIDATION_HELPER_AVAILABLE = False

DAY_TOL = 3                                   
DAY_TOL_DELAYED = 7                                                             
AMT_TOL_PCT = 0.005                         
AMT_TOL_ABS = 5_000                              

ROOT_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = None
possible_data_dirs = [
    ROOT_DIR / "Fontend" / "data",
    ROOT_DIR / "data",
    Path(__file__).resolve().parent / "data"
]

for dir_path in possible_data_dirs:
    if dir_path.exists() and dir_path.is_dir():
        DATA_DIR = dir_path
        break

if DATA_DIR is None:
    raise FileNotFoundError(f"Không tìm thấy thư mục data trong các đường dẫn: {[str(d) for d in possible_data_dirs]}")

OUTPUT_DIR = ROOT_DIR / "output"

print(f"📁 Root dir: {ROOT_DIR}")
print(f"📁 Data dir: {DATA_DIR}")
print(f"📁 Output dir: {OUTPUT_DIR}")

IN_BANK = OUTPUT_DIR / "bank_fx.csv"                                        
IN_GL_CLEAN = OUTPUT_DIR / "gl_clean.csv"                                               
IN_GL_RAW = DATA_DIR / "gl_entries.csv"                                  
IN_FX = DATA_DIR / "fx_rates.csv"                     
OUT_CAND = OUTPUT_DIR / "candidate_pairs.csv"                               
OUT_JSON = OUTPUT_DIR / "candidate.json"                      

def read_csv_safe(filepath):
    """Đọc CSV với xử lý encoding tự động"""
    encodings = ['utf-8', 'latin1', 'cp1252', 'iso-8859-1']
    for enc in encodings:
        try:
            df = pd.read_csv(filepath, encoding=enc, na_values=['-', 'N/A', 'NA', ''])
            df.dropna(how='all', inplace=True)
            df = df.dropna(axis=1, how='all')
            return df
        except (UnicodeDecodeError, Exception):
            continue
    raise ValueError(f"Không thể đọc file {filepath} với các encoding: {encodings}")

def main():
    print("\n=== BƯỚC 4: SINH ỨNG VIÊN (OUTPUT CHI TIẾT) ===")

    try:
        bank_fx = read_csv_safe(IN_BANK)
        if IN_GL_CLEAN.exists():
            gl = read_csv_safe(IN_GL_CLEAN)
            gl_source = "gl_clean.csv"
        else:
            gl = read_csv_safe(IN_GL_RAW)
            gl_source = "gl_entries.csv"
        fx_rates = read_csv_safe(IN_FX)
    except FileNotFoundError as e:
        print(f"❌ Lỗi: Không tìm thấy file đầu vào. Hãy đảm bảo các file sau tồn tại:")
        print(f"   - {IN_BANK}")
        print(f"   - {IN_GL_CLEAN} (hoặc {IN_GL_RAW})")
        print(f"   - {IN_FX}")
        return

    try:
        bank = bank_fx.copy()

        date_col = 'txn_date' if 'txn_date' in bank.columns else 'date'
        
        bank['date'] = pd.to_datetime(bank[date_col], format='%Y-%m-%d', errors='coerce')
        if bank['date'].isna().any():
            bank['date'] = pd.to_datetime(bank[date_col], errors='coerce', dayfirst=False, infer_datetime_format=True)
        
        gl['date'] = pd.to_datetime(gl['post_date'], errors='coerce', dayfirst=False, infer_datetime_format=True)
        
        if bank['date'].dt.tz is not None:
            bank['date'] = bank['date'].dt.tz_localize(None)
        if gl['date'].dt.tz is not None:
            gl['date'] = gl['date'].dt.tz_localize(None)
        
        bank['date'] = bank['date'].dt.normalize()
        gl['date'] = gl['date'].dt.normalize()

        if 'amount_vnd' in bank.columns:
            bank['amount'] = pd.to_numeric(bank['amount_vnd'].astype(str).str.replace(',', ''), errors='coerce')
        else:
            bank['amount'] = bank['amount'].astype(str).str.replace(',', '')
            bank['amount'] = pd.to_numeric(bank['amount'], errors='coerce')

        if 'amount (VND)' in gl.columns:
            gl['amount'] = gl['amount (VND)'].astype(str).str.replace(',', '')
        else:
            gl['amount'] = gl['amount'].astype(str).str.replace(',', '')

        gl['amount'] = pd.to_numeric(gl['amount'], errors='coerce')
        
        bank['amount'] = bank['amount'].abs()
        gl['amount'] = gl['amount'].abs()

        if 'ref_clean' in bank.columns:
            bank['bank_ref'] = bank['ref_clean'].fillna('-').astype(str)
            bank['bank_ref'] = bank['bank_ref'].replace(['', 'nan', 'None', 'NaN'], '-')
        else:
            bank['bank_ref'] = bank['ref'].fillna('-').astype(str)
            bank['bank_ref'] = bank['bank_ref'].replace(['', 'nan', 'None', 'NaN'], '-')
        gl['gl_doc'] = gl['doc_no']

        if 'desc_clean' in bank.columns:
            bank['desc_clean'] = bank['desc_clean'].fillna('').astype(str).str.lower()
        else:
            bank['desc_clean'] = bank['desc'].fillna('').astype(str).str.lower()

        def _extract_root_ref(ref_val):
            if pd.isna(ref_val):
                return '-'
            ref_str = str(ref_val).strip().upper()
            if ref_str in ['', '-']:
                return '-'
            if ref_str.endswith('-R'):
                return ref_str[:-2]
            return ref_str

        if 'root_ref' not in bank.columns:
            bank['root_ref'] = bank['bank_ref'].apply(_extract_root_ref)
        else:
            bank['root_ref'] = bank['root_ref'].fillna('-').astype(str)

        if 'partner' not in bank.columns:
            bank['partner'] = bank.get('partner_name', 'UNKNOWN')
        bank['partner'] = bank['partner'].fillna('UNKNOWN').astype(str)
        if 'partner_clean' not in bank.columns:
            bank['partner_clean'] = bank['partner'].astype(str).str.lower()
        if 'txn_category' not in bank.columns:
            bank['txn_category'] = bank.get('txn_type_ner', 'OTHER')
        if 'sign_flag' not in bank.columns:
            bank['sign_flag'] = bank['amount'].apply(lambda x: 'NEGATIVE' if x < 0 else 'POSITIVE')
        if 'amount_vnd' not in bank.columns:
            bank['amount_vnd'] = bank['amount']
        bank['amount_vnd'] = pd.to_numeric(bank['amount_vnd'], errors='coerce').fillna(0.0)
        bank['amount_vnd'] = bank['amount_vnd'].abs()
        if 'rate_used' not in bank.columns:
            bank['rate_used'] = pd.NA
        if 'fx_direction' not in bank.columns:
            bank['fx_direction'] = 'native'
        if 'fx_days_diff' not in bank.columns:
            bank['fx_days_diff'] = pd.NA
        if 'pending_fx' not in bank.columns:
            bank['pending_fx'] = False

        bank['currency'] = bank['currency'].str.upper()
        gl['currency'] = gl['currency'].str.upper()
        bank['currency'] = bank['currency'].fillna('VND')
        gl['currency'] = gl['currency'].fillna('VND')

        bank_desc_lower = bank['desc_clean'].astype(str)
        bank['is_pending'] = bank_desc_lower.str.contains(r'\b(pending|visa|card|authorization|authorisation)\b', regex=True, na=False)
        bank['is_fee_refund'] = (
            bank['txn_category'].astype(str).str.upper().isin(['FEE', 'REFUND']) |
            bank_desc_lower.str.contains(r'\b(fee|refund|chargeback|reversal|hoàn|phí)\b', regex=True, na=False)
        )
        bank['group_hint'] = (
            bank['txn_category'].astype(str).str.upper().isin(['TUITION_GROUP', 'TUITION_SPLIT']) |
            bank_desc_lower.str.contains(r'\b(group|batch|split|tuition split)\b', regex=True, na=False)
        )

        def detect_actual_currency(row):
            """Phát hiện currency thực tế dựa trên amount và doc_no pattern"""
            amount = abs(row['amount'])
            currency = str(row.get('currency', 'VND')).upper()
            doc_no = str(row.get('doc_no', '')).upper()

            if currency == 'VND':
                return 'VND'

            if doc_no.startswith('RCPTFX-') or doc_no.startswith('RCPTFC-'):
                if amount > 100_000:
                    return 'VND'

            if amount > 100_000 and currency in ['USD', 'EUR']:
                return 'VND'

            return currency

        gl['actual_currency'] = gl.apply(detect_actual_currency, axis=1)
        currency_mismatch_count = len(gl[gl['actual_currency'] != gl['currency']])
        if currency_mismatch_count > 0:
            print(f"✓ Phát hiện {currency_mismatch_count} GL entries đã quy đổi sang VND nhưng currency ghi sai")
            mismatch_samples = gl[gl['actual_currency'] != gl['currency']][['doc_no', 'currency', 'actual_currency', 'amount']].head(3)
            if len(mismatch_samples) > 0:
                print("   Ví dụ:")
                for _, sample in mismatch_samples.iterrows():
                    print(f"     - {sample['doc_no']}: {sample['currency']} → {sample['actual_currency']} (amount: {sample['amount']:,.0f})")

        if 'partner' not in gl.columns:
            gl['partner'] = gl.get('partner_name', 'UNKNOWN')
        gl['partner'] = gl['partner'].fillna('UNKNOWN').astype(str)
        if 'partner_clean' not in gl.columns:
            gl['partner_clean'] = gl['partner'].astype(str).str.lower()
        if 'desc_clean' not in gl.columns:
            desc_col_candidates = [c for c in ['description', 'memo', 'note', 'details'] if c in gl.columns]
            if desc_col_candidates:
                gl['desc_clean'] = gl[desc_col_candidates[0]].fillna('').astype(str).str.lower()
            else:
                gl['desc_clean'] = ''
        if 'txn_category' not in gl.columns:
            gl['txn_category'] = gl.get('account_group', 'OTHER')
        if 'sign_flag' not in gl.columns:
            gl['sign_flag'] = gl['amount'].apply(lambda x: 'NEGATIVE' if x < 0 else 'POSITIVE')

        if 'doc_root' not in gl.columns:
            def _extract_doc_root(doc_val):
                if pd.isna(doc_val):
                    return '-'
                doc_str = str(doc_val).strip().upper()
                match = re.match(r'^[A-Z]+-H?([A-Z0-9]+)$', doc_str)
                if match:
                    return match.group(1)
                parts = doc_str.split('-')
                return parts[-1] if len(parts) > 1 else doc_str
            gl['doc_root'] = gl['gl_doc'].apply(_extract_doc_root)
        else:
            gl['doc_root'] = gl['doc_root'].fillna('-').astype(str)

        fx_rates['date'] = pd.to_datetime(fx_rates['date'], errors='coerce', dayfirst=True, infer_datetime_format=True)
        
        if fx_rates['date'].dt.tz is not None:
            fx_rates['date'] = fx_rates['date'].dt.tz_localize(None)
        fx_rates['date'] = fx_rates['date'].dt.normalize()

        currency_cols = [col for col in fx_rates.columns if col.endswith('_VND') and col != 'date']
        supported_currencies = [col.replace('_VND', '') for col in currency_cols]

        for col in currency_cols:
            fx_rates[col] = pd.to_numeric(fx_rates[col], errors='coerce')

        fx_rates = fx_rates.sort_values('date').reset_index(drop=True)

        print(f"✓ Đã tải:\n   - Bank: {len(bank):,} dòng\n   - GL: {len(gl):,} dòng (nguồn: {gl_source})\n   - FX Rates: {len(fx_rates):,} dòng")
        print(f"✓ Hỗ trợ các loại tiền tệ: {', '.join(supported_currencies)} → VND")

    except Exception as e:
        print(f"❌ Lỗi khi xử lý dữ liệu: {str(e)}")
        import traceback
        traceback.print_exc()
        return

    def convert_to_vnd(amount, currency, txn_date, fx_rates, currency_cols):
        """Quy đổi bất kỳ loại tiền tệ nào sang VND dựa trên tỷ giá gần nhất"""
        if pd.isna(amount) or amount == 0:
            return amount

        if currency == 'VND':
            return amount

        rate_col = f'{currency}_VND'
        if rate_col not in currency_cols:
            print(f"⚠️ Cảnh báo: Không tìm thấy tỷ giá cho {currency}, giữ nguyên giá trị")
            return amount

        fx_before = fx_rates[fx_rates['date'] <= txn_date]
        if not fx_before.empty:
            rate = fx_before.iloc[-1][rate_col]
            return amount * rate

        fx_after = fx_rates[fx_rates['date'] > txn_date]
        if not fx_after.empty:
            rate = fx_after.iloc[0][rate_col]
            return amount * rate

        print(f"⚠️ Cảnh báo: Không tìm thấy tỷ giá cho {currency} vào ngày {txn_date}, giữ nguyên giá trị")
        return amount


    candidates = []
    import re                        
    
    def calculate_candidate_score(bank_ref, gl_doc, days_diff, amt_diff_pct, same_currency, pattern_matched, pattern_type=None):
        """
        Tính score cho candidate (score càng thấp càng tốt - ưu tiên)
        Score = weighted sum của các yếu tố:
        - Exact pattern match (ID match): -100 points
        - Pattern type match (USDTXN→RCPTFX): -50 points
        - same_currency: -20 points
        - Δdays nhỏ: -10 * (3 - |Δdays|) nếu |Δdays| <= 3, else +10 * |Δdays|
        - Δamount nhỏ: -10 * (1 - amt_diff_pct) nếu amt_diff_pct <= 1%, else +10 * amt_diff_pct
        """
        score = 0.0
        
        if pattern_matched and pattern_type:
            ref_id = None
            doc_id = None
            if pattern_type == 'USDTXN':
                match = re.match(r'USDTXN-([A-Z0-9]+)', bank_ref)
                if match:
                    ref_id = match.group(1)
                    doc_match = re.match(r'RCPTFX-([A-Z0-9]+)', gl_doc)
                    if doc_match:
                        doc_id = doc_match.group(1)
                        if ref_id == doc_id:
                            score -= 100               
            elif pattern_type == 'EURTXN':
                match = re.match(r'EURTXN-([A-Z0-9]+)', bank_ref)
                if match:
                    ref_id = match.group(1)
                    doc_match = re.match(r'RCPTFX-([A-Z0-9]+)', gl_doc)
                    if doc_match:
                        doc_id = doc_match.group(1)
                        if ref_id == doc_id:
                            score -= 100               
            elif pattern_type == 'TXN':
                match = re.match(r'TXN-([A-Z0-9]+)', bank_ref)
                if match:
                    ref_id = match.group(1)
                    doc_match = re.match(r'RCPT-([A-Z0-9]+)', gl_doc)
                    if doc_match:
                        doc_id = doc_match.group(1)
                        if ref_id == doc_id:
                            score -= 100               
            elif pattern_type == 'FEE':
                match = re.match(r'FEE-([A-Z0-9]+)', bank_ref) or re.match(r'FE-([A-Z0-9]+)', bank_ref)
                if match:
                    ref_id = match.group(1)
                    doc_match = re.match(r'(?:ADJ|BANKFEE)-([A-Z0-9]+)', gl_doc)
                    if doc_match:
                        doc_id = doc_match.group(1)
                        if ref_id == doc_id:
                            score -= 100               
        
        if pattern_matched and pattern_type:
            score -= 50
        
        if same_currency:
            score -= 20
        
        days_abs = abs(days_diff)
        if days_abs <= 3:
            score -= 10 * (3 - days_abs)
        else:
            score += 10 * days_abs
        
        if amt_diff_pct <= 1.0:
            score -= 10 * (1.0 - amt_diff_pct)
        else:
            score += 10 * amt_diff_pct
        
        return round(score, 2)

    for idx, bank_row in bank.iterrows():
        bank_ref = str(bank_row['bank_ref'])
        bank_date = bank_row.get('date')
        pattern_matched = False
        is_fee_entry = False                                
        
        fee_match = re.match(r'FEE-([A-Z0-9]+)', bank_ref) or re.match(r'FE-([A-Z0-9]+)', bank_ref)
        if fee_match:
            is_fee_entry = True
            
            bank_amount = bank_row['amount']                       
            bank_date = bank_row['date']
            
            gl_adjustments = gl[
                (gl['gl_doc'].str.startswith('ADJ-', na=False)) |
                (gl['gl_doc'].str.startswith('BANKFEE-', na=False))
            ].copy()
            
            if not gl_adjustments.empty:
                adjustment_day_tol = 30
                adjustment_amt_tol_pct = 0.10       
                
                if pd.notna(bank_date):
                    mask_date_adj = abs((gl_adjustments['date'] - bank_date).dt.days) <= adjustment_day_tol
                    gl_adjustments_filtered = gl_adjustments[mask_date_adj].copy()
                else:
                    gl_adjustments_filtered = gl_adjustments.copy()
                
                if not gl_adjustments_filtered.empty:
                    gl_adjustments_filtered['amount_abs'] = gl_adjustments_filtered['amount'].abs()
                    gl_adjustments_filtered['amount_diff_pct'] = (
                        abs(gl_adjustments_filtered['amount_abs'] - bank_amount) / 
                        np.maximum(bank_amount, gl_adjustments_filtered['amount_abs']) * 100
                    )
                    gl_adjustments_filtered = gl_adjustments_filtered[
                        gl_adjustments_filtered['amount_diff_pct'] <= adjustment_amt_tol_pct * 100
                    ]
                    
                    for _, gl_row_adj in gl_adjustments_filtered.iterrows():
                        gl_doc_adj = gl_row_adj['gl_doc']
                        days_diff_adj = (gl_row_adj['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_adj['date']) else 0
                        amt_diff_pct_adj = gl_row_adj['amount_diff_pct']
                        
                        score = calculate_candidate_score(
                            bank_ref, gl_doc_adj, days_diff_adj, amt_diff_pct_adj, 
                            True, True, 'FEE'
                        )
                        if gl_doc_adj.startswith('ADJ-') or gl_doc_adj.startswith('BANKFEE-'):
                            candidates.append({
                                'bank_ref': bank_ref,
                                'gl_doc': gl_doc_adj,
                                'Δdays': days_diff_adj,
                                'Δamount': f"{amt_diff_pct_adj:.2f}%",
                                'same_currency': True,
                                'pattern_warning': False,                                     
                                'score': score,
                                'pattern_type': 'FEE'
                            })
                            pattern_matched = True
        
        if not pattern_matched:
            srv_match = re.match(r'SRV-([A-Z0-9]+)', bank_ref)
            if srv_match:
                bank_amount = bank_row['amount']                       
                bank_date = bank_row['date']
                
                gl_service = gl[
                    (gl['gl_doc'].str.startswith('SRVRCPT-', na=False)) |
                    (gl['gl_doc'].str.startswith('RCPT-', na=False))
                ].copy()
                
                if not gl_service.empty:
                    if pd.notna(bank_date):
                        mask_date_srv = abs((gl_service['date'] - bank_date).dt.days) <= 30
                        gl_service_filtered = gl_service[mask_date_srv].copy()
                    else:
                        gl_service_filtered = gl_service.copy()
                    
                    if not gl_service_filtered.empty:
                        gl_service_filtered['amount_abs'] = gl_service_filtered['amount'].abs()
                        gl_service_filtered['amount_diff'] = abs(gl_service_filtered['amount_abs'] - bank_amount)
                        tol_pct = AMT_TOL_PCT * bank_amount
                        tol_final = np.maximum(AMT_TOL_ABS, tol_pct)
                        gl_service_filtered = gl_service_filtered[gl_service_filtered['amount_diff'] <= tol_final]
                        
                        for _, gl_row_srv in gl_service_filtered.iterrows():
                            gl_doc_srv = gl_row_srv['gl_doc']
                            days_diff_srv = (gl_row_srv['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_srv['date']) else 0
                            amt_diff_pct_srv = (gl_row_srv['amount_diff'] / bank_amount * 100) if bank_amount > 0 else 0
                            
                            score = calculate_candidate_score(
                                bank_ref, gl_doc_srv, days_diff_srv, amt_diff_pct_srv,
                                True, True, 'SRV'
                            )
                            candidates.append({
                                'bank_ref': bank_ref,
                                'gl_doc': gl_doc_srv,
                                'Δdays': days_diff_srv,
                                'Δamount': f"{amt_diff_pct_srv:.2f}%",
                                'same_currency': True,
                                'pattern_warning': False,
                                'score': score,
                                'pattern_type': 'SRV'
                            })
                            pattern_matched = True
        
        txn_r_match = re.match(r'TXN-([A-Z0-9]+)-R$', bank_ref)
        if txn_r_match and not pattern_matched:
            bank_amount = bank_row['amount']                       
            bank_date = bank_row['date']
            
            gl_adj_refund = gl[gl['gl_doc'].str.startswith('ADJ-', na=False)].copy()
            
            if not gl_adj_refund.empty:
                refund_day_tol = 7
                refund_amt_tol_pct = 0.005        
                
                if pd.notna(bank_date):
                    mask_date_refund = abs((gl_adj_refund['date'] - bank_date).dt.days) <= refund_day_tol
                    gl_adj_refund_filtered = gl_adj_refund[mask_date_refund].copy()
                else:
                    gl_adj_refund_filtered = gl_adj_refund.copy()
                
                if not gl_adj_refund_filtered.empty:
                    gl_adj_refund_filtered['amount_abs'] = gl_adj_refund_filtered['amount'].abs()
                    gl_adj_refund_filtered['amount_diff'] = abs(gl_adj_refund_filtered['amount_abs'] - bank_amount)
                    tol_pct = refund_amt_tol_pct * bank_amount
                    tol_final = np.maximum(AMT_TOL_ABS, tol_pct)
                    gl_adj_refund_filtered = gl_adj_refund_filtered[gl_adj_refund_filtered['amount_diff'] <= tol_final]
                    
                    for _, gl_row_refund in gl_adj_refund_filtered.iterrows():
                        gl_doc_refund = gl_row_refund['gl_doc']
                        days_diff_refund = (gl_row_refund['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_refund['date']) else 0
                        amt_diff_pct_refund = (gl_row_refund['amount_diff'] / bank_amount * 100) if bank_amount > 0 else 0
                        
                        score = calculate_candidate_score(
                            bank_ref, gl_doc_refund, days_diff_refund, amt_diff_pct_refund,
                            True, True, 'TXN-R'
                        )
                        candidates.append({
                            'bank_ref': bank_ref,
                            'gl_doc': gl_doc_refund,
                            'Δdays': days_diff_refund,
                            'Δamount': f"{amt_diff_pct_refund:.2f}%",
                            'same_currency': True,
                            'pattern_warning': False,
                            'score': score,
                            'pattern_type': 'TXN-R'
                        })
                        pattern_matched = True
        
        if not pattern_matched:
            is_fee_or_fe = bank_ref.upper().startswith('FE-') or bank_ref.upper().startswith('FEE-')
            if is_fee_or_fe:
                pass
            else:
                txn_match = re.match(r'TXN-([A-Z0-9]+)(?!-R)', bank_ref)                                             
                if not txn_match:
                    txn_match = re.match(r'TXN-([A-Z0-9]+)', bank_ref)
                    if txn_match and bank_ref.endswith('-R'):
                        txn_match = None                                             
                
                if txn_match:
                    bank_amount = bank_row['amount']                       
                    bank_date = bank_row['date']
                    bank_currency = bank_row.get('currency', 'VND')
                    
                    gl_receipt = gl[
                        (gl['gl_doc'].str.startswith('RCPT-', na=False)) |
                        (gl['gl_doc'].str.startswith('RCPTFX-', na=False))
                    ].copy()
                    
                    if not gl_receipt.empty:
                        if pd.notna(bank_date):
                            mask_date_txn = abs((gl_receipt['date'] - bank_date).dt.days) <= DAY_TOL
                            gl_receipt_filtered = gl_receipt[mask_date_txn].copy()
                        else:
                            gl_receipt_filtered = gl_receipt.copy()
                        
                        if not gl_receipt_filtered.empty:
                            gl_receipt_filtered['amount_abs'] = gl_receipt_filtered['amount'].abs()
                            gl_receipt_filtered['amount_diff'] = abs(gl_receipt_filtered['amount_abs'] - bank_amount)
                            tol_pct = AMT_TOL_PCT * bank_amount
                            tol_final = np.maximum(AMT_TOL_ABS, tol_pct)
                            gl_receipt_filtered = gl_receipt_filtered[gl_receipt_filtered['amount_diff'] <= tol_final]
                            
                            for _, gl_row_txn in gl_receipt_filtered.iterrows():
                                gl_doc_txn = gl_row_txn['gl_doc']
                                if is_fee_or_fe and (gl_doc_txn.startswith('RCPT-') or gl_doc_txn.startswith('RCPTFX-')):
                                    continue
                                
                                days_diff_txn = (gl_row_txn['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_txn['date']) else 0
                                amt_diff_pct_txn = (gl_row_txn['amount_diff'] / bank_amount * 100) if bank_amount > 0 else 0
                                
                                score = calculate_candidate_score(
                                    bank_ref, gl_doc_txn, days_diff_txn, amt_diff_pct_txn,
                                    True, True, 'TXN'
                                )
                                candidates.append({
                                    'bank_ref': bank_ref,
                                    'gl_doc': gl_doc_txn,
                                    'I"days': days_diff_txn,
                                    'I"amount': f"{amt_diff_pct_txn:.2f}%",
                                    'same_currency': True,
                                    'pattern_warning': False,
                                    'score': score,
                                    'pattern_type': 'TXN'
                                })
                                pattern_matched = True
        usd_match = re.match(r'USDTXN-([A-Z0-9]+)', bank_ref)
        if usd_match:
            bank_amount = bank_row['amount']                       
            bank_date = bank_row['date']
            
            gl_fx_entries = gl[
                (gl['gl_doc'].str.startswith('RCPTFX-', na=False)) |
                (gl['gl_doc'].str.startswith('RCPTFC-', na=False))
            ].copy()
            
            if not gl_fx_entries.empty:
                fx_day_tol = 30
                fx_amt_tol_pct = 0.20                                             
                
                if pd.notna(bank_date):
                    mask_date_fx = abs((gl_fx_entries['date'] - bank_date).dt.days) <= fx_day_tol
                    gl_fx_filtered = gl_fx_entries[mask_date_fx].copy()
                else:
                    gl_fx_filtered = gl_fx_entries.copy()
                
                if not gl_fx_filtered.empty:
                    if 'amount_vnd' in bank_row and pd.notna(bank_row.get('amount_vnd')):
                        bank_amount_compare = abs(bank_row['amount_vnd'])
                    else:
                        bank_amount_compare = bank_amount
                    
                    gl_fx_filtered['amount_abs'] = gl_fx_filtered['amount'].abs()
                    gl_fx_filtered['amount_diff_pct'] = (
                        abs(gl_fx_filtered['amount_abs'] - bank_amount_compare) / 
                        np.maximum(bank_amount_compare, gl_fx_filtered['amount_abs']) * 100
                    )
                    gl_fx_filtered = gl_fx_filtered[
                        gl_fx_filtered['amount_diff_pct'] <= fx_amt_tol_pct * 100
                    ]
                    
                    desc_lower_fx = str(bank_row.get('desc_clean', '')).lower()
                    if 'partner' in gl_fx_entries.columns and desc_lower_fx:
                        partner_match = gl_fx_entries[
                            gl_fx_entries['partner'].astype(str).str.lower().apply(
                                lambda p: p and p in desc_lower_fx
                            )
                        ].copy()
                        if not partner_match.empty:
                            partner_match['amount_abs'] = partner_match['amount'].abs()
                            partner_match['amount_diff_pct'] = (
                                abs(partner_match['amount_abs'] - bank_amount_compare) / 
                                np.maximum(bank_amount_compare, partner_match['amount_abs']) * 100
                            )
                            gl_fx_filtered = pd.concat(
                                [gl_fx_filtered, partner_match],
                                ignore_index=True
                            ).drop_duplicates(subset=['gl_doc'], keep='first')
                    
                    for _, gl_row_fx in gl_fx_filtered.iterrows():
                        gl_doc_fx = gl_row_fx['gl_doc']
                        days_diff_fx = (gl_row_fx['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_fx['date']) else 0
                        amt_diff_pct_fx = gl_row_fx['amount_diff_pct']
                        
                        score = calculate_candidate_score(
                            bank_ref, gl_doc_fx, days_diff_fx, amt_diff_pct_fx,
                            True, True, 'USDTXN'
                        )
                        candidates.append({
                            'bank_ref': bank_ref,
                            'gl_doc': gl_doc_fx,
                            'Δdays': days_diff_fx,
                            'Δamount': f"{amt_diff_pct_fx:.2f}%",
                            'same_currency': True,
                            'pattern_warning': False,                                          
                            'score': score,
                            'pattern_type': 'USDTXN'
                        })
                        pattern_matched = True
        
        eurtxn_match = re.match(r'EURTXN-([A-Z0-9]+)', bank_ref)
        if eurtxn_match:
            bank_amount = bank_row['amount']                       
            bank_date = bank_row['date']
            
            gl_fx_entries = gl[
                (gl['gl_doc'].str.startswith('RCPTFX-', na=False)) |
                (gl['gl_doc'].str.startswith('RCPTFC-', na=False))
            ].copy()
            
            if not gl_fx_entries.empty:
                fx_day_tol = 30
                fx_amt_tol_pct = 0.20                                             
                
                if pd.notna(bank_date):
                    mask_date_fx = abs((gl_fx_entries['date'] - bank_date).dt.days) <= fx_day_tol
                    gl_fx_filtered = gl_fx_entries[mask_date_fx].copy()
                else:
                    gl_fx_filtered = gl_fx_entries.copy()
                
                if not gl_fx_filtered.empty:
                    if 'amount_vnd' in bank_row and pd.notna(bank_row.get('amount_vnd')):
                        bank_amount_compare = abs(bank_row['amount_vnd'])
                    else:
                        bank_amount_compare = bank_amount
                    
                    gl_fx_filtered['amount_abs'] = gl_fx_filtered['amount'].abs()
                    gl_fx_filtered['amount_diff_pct'] = (
                        abs(gl_fx_filtered['amount_abs'] - bank_amount_compare) / 
                        np.maximum(bank_amount_compare, gl_fx_filtered['amount_abs']) * 100
                    )
                    gl_fx_filtered = gl_fx_filtered[
                        gl_fx_filtered['amount_diff_pct'] <= fx_amt_tol_pct * 100
                    ]
                    
                    desc_lower_fx = str(bank_row.get('desc_clean', '')).lower()
                    if 'partner' in gl_fx_entries.columns and desc_lower_fx:
                        partner_match = gl_fx_entries[
                            gl_fx_entries['partner'].astype(str).str.lower().apply(
                                lambda p: p and p in desc_lower_fx
                            )
                        ].copy()
                        if not partner_match.empty:
                            partner_match['amount_abs'] = partner_match['amount'].abs()
                            partner_match['amount_diff_pct'] = (
                                abs(partner_match['amount_abs'] - bank_amount_compare) / 
                                np.maximum(bank_amount_compare, partner_match['amount_abs']) * 100
                            )
                            gl_fx_filtered = pd.concat(
                                [gl_fx_filtered, partner_match],
                                ignore_index=True
                            ).drop_duplicates(subset=['gl_doc'], keep='first')
                    
                    for _, gl_row_fx in gl_fx_filtered.iterrows():
                        gl_doc_fx = gl_row_fx['gl_doc']
                        days_diff_fx = (gl_row_fx['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_fx['date']) else 0
                        amt_diff_pct_fx = gl_row_fx['amount_diff_pct']
                        
                        score = calculate_candidate_score(
                            bank_ref, gl_doc_fx, days_diff_fx, amt_diff_pct_fx,
                            True, True, 'EURTXN'
                        )
                        candidates.append({
                            'bank_ref': bank_ref,
                            'gl_doc': gl_doc_fx,
                            'Δdays': days_diff_fx,
                            'Δamount': f"{amt_diff_pct_fx:.2f}%",
                            'same_currency': True,
                            'pattern_warning': False,
                            'score': score,
                            'pattern_type': 'EURTXN'
                        })
                        pattern_matched = True
        
        
        desc_lower = str(bank_row.get('desc_clean', '')).lower()
        is_pending = ('visa' in desc_lower or 'pending authorization' in desc_lower or
                     'pending' in desc_lower)

        is_fee_or_refund = (bank_row['amount'] < 0 and
                           ('fee' in desc_lower or 'refund' in desc_lower))

        amt_tol_pct = AMT_TOL_PCT        

        day_tol = DAY_TOL_DELAYED if is_pending else DAY_TOL

        bank_currency = bank_row['currency']
        bank_amount = bank_row['amount']                                   

        if bank_currency == 'VND':
            bank_amount_vnd = bank_amount
        else:
            bank_amount_vnd = convert_to_vnd(bank_amount, bank_currency, bank_row['date'], fx_rates, currency_cols)

        mask_date = abs((gl['date'] - bank_row['date']).dt.days) <= day_tol
        gl_matched = gl[mask_date].copy()

        if not gl_matched.empty:
            gl_matched['amount_vnd'] = gl_matched.apply(
                lambda row: row['amount'] if row['actual_currency'] == 'VND'
                else convert_to_vnd(row['amount'], row['actual_currency'], row['date'], fx_rates, currency_cols),
                axis=1
            )

            delta_amt = abs(gl_matched['amount_vnd'] - bank_amount_vnd)

            if is_fee_or_refund:
                pass
            else:
                tol_pct = amt_tol_pct * abs(bank_amount_vnd)
                tol_final = np.maximum(AMT_TOL_ABS, tol_pct)
                gl_matched = gl_matched[delta_amt <= tol_final]

            for _, gl_row in gl_matched.iterrows():
                bank_ref_check = bank_row['bank_ref']
                gl_doc_check = gl_row['gl_doc']
                is_fee_or_fe_check = str(bank_ref_check).upper().startswith('FE-') or str(bank_ref_check).upper().startswith('FEE-')
                if is_fee_or_fe_check and (str(gl_doc_check).startswith('RCPT-') or str(gl_doc_check).startswith('RCPTFX-')):
                    continue
                
                if pattern_matched:
                    pass                                                          
                
                days_diff = (gl_row['date'] - bank_row['date']).days          
                amt_diff_pct = abs(bank_amount_vnd - gl_row['amount_vnd']) / abs(bank_amount_vnd) * 100 if bank_amount_vnd != 0 else 0

                score = calculate_candidate_score(
                    bank_row['bank_ref'], gl_row['gl_doc'], days_diff, amt_diff_pct,
                    bank_currency == gl_row['actual_currency'], False, None
                )
                candidates.append({
                    'bank_ref': bank_row['bank_ref'],
                    'gl_doc': gl_row['gl_doc'],
                    'Δdays': days_diff,
                    'Δamount': f"{amt_diff_pct:.2f}%",                              
                    'same_currency': bank_currency == gl_row['actual_currency'],
                    'pattern_warning': False,                                        
                    'score': score,
                    'pattern_type': None                          
                })
    
    print("\n✓ Đang xử lý split/group payments...")
    split_candidates = []
    existing_candidate_keys = set()
    
    for idx, bank_row in bank.iterrows():
        bank_ref = str(bank_row['bank_ref'])
        desc_lower = str(bank_row.get('desc_clean', '')).lower()
        bank_amount = bank_row['amount']
        bank_date = bank_row['date']
        
        is_split_candidate = False
        split_base_id = None
        
        txn_split_match = re.match(r'TXN-(\d+)([A-Z])', bank_ref)
        if txn_split_match:
            split_base_id = txn_split_match.group(1)
            is_split_candidate = True
        
        if not is_split_candidate:
            if any(keyword in desc_lower for keyword in ['group', 'batch', 'split', 'tuition split']):
                is_split_candidate = True
        
        if is_split_candidate:
            gl_receipts = gl[gl['gl_doc'].str.startswith('RCPT-', na=False)].copy()
            
            if not gl_receipts.empty:
                if pd.notna(bank_date):
                    mask_date_split = abs((gl_receipts['date'] - bank_date).dt.days) <= 7
                    gl_receipts_filtered = gl_receipts[mask_date_split].copy()
                else:
                    gl_receipts_filtered = gl_receipts.copy()
                
                if split_base_id:
                    gl_same_base = gl_receipts_filtered[
                        gl_receipts_filtered['gl_doc'].str.contains(f'-H{split_base_id}', na=False, regex=False)
                    ].copy()
                    
                    if not gl_same_base.empty:
                        for _, gl_row_split in gl_same_base.iterrows():
                            gl_doc_split = gl_row_split['gl_doc']
                            days_diff_split = (gl_row_split['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_split['date']) else 0
                            amt_diff = abs(gl_row_split['amount'] - bank_amount)
                            amt_diff_pct_split = (amt_diff / bank_amount * 100) if bank_amount > 0 else 0
                            
                            score = calculate_candidate_score(
                                bank_ref, gl_doc_split, days_diff_split, amt_diff_pct_split,
                                True, True, 'TXN-SPLIT'
                            )
                            key = (bank_ref.upper(), gl_doc_split.upper())
                            if key not in existing_candidate_keys:
                                split_candidates.append({
                                    'bank_ref': bank_ref,
                                    'gl_doc': gl_doc_split,
                                    'Δdays': days_diff_split,
                                    'Δamount': f"{amt_diff_pct_split:.2f}%",
                                    'same_currency': True,
                                    'pattern_warning': False,
                                    'score': score,
                                    'pattern_type': 'TXN-SPLIT',
                                    'pattern_meta_size': np.nan,
                                    'pattern_total_amount': np.nan
                                })
                                existing_candidate_keys.add(key)
                
                if len(split_candidates) == 0 or not split_base_id:
                    gl_receipts_filtered['amount_abs'] = gl_receipts_filtered['amount'].abs()
                    gl_receipts_filtered['amount_diff_pct'] = (
                        abs(gl_receipts_filtered['amount_abs'] - bank_amount) / 
                        np.maximum(bank_amount, gl_receipts_filtered['amount_abs']) * 100
                    )
                    gl_receipts_split = gl_receipts_filtered[
                        gl_receipts_filtered['amount_diff_pct'] <= 5.0                          
                    ].copy()
                    
                    for _, gl_row_split in gl_receipts_split.iterrows():
                        gl_doc_split = gl_row_split['gl_doc']
                        days_diff_split = (gl_row_split['date'] - bank_date).days if pd.notna(bank_date) and pd.notna(gl_row_split['date']) else 0
                        amt_diff_pct_split = gl_row_split['amount_diff_pct']
                        
                        score = calculate_candidate_score(
                            bank_ref, gl_doc_split, days_diff_split, amt_diff_pct_split,
                            True, True, 'TXN-SPLIT'
                        )
                        key = (bank_ref.upper(), gl_doc_split.upper())
                        if key not in existing_candidate_keys:
                            split_candidates.append({
                                'bank_ref': bank_ref,
                                'gl_doc': gl_doc_split,
                                'Δdays': days_diff_split,
                                'Δamount': f"{amt_diff_pct_split:.2f}%",
                                'same_currency': True,
                                'pattern_warning': False,
                                'score': score,
                                'pattern_type': 'TXN-SPLIT',
                                'pattern_meta_size': np.nan,
                                'pattern_total_amount': np.nan
                            })
                            existing_candidate_keys.add(key)
    
    split_groups = defaultdict(list)
    for _, row in bank.iterrows():
        bank_ref = str(row.get('bank_ref', '') or '')
        match = re.match(r'^(TXN-(\d+))([A-Z])$', bank_ref.upper())
        if not match:
            continue
        base_code = match.group(1)                 
        digits = match.group(2)                
        split_groups[(base_code, digits)].append(row)
    
    for (base_code, digits), items in split_groups.items():
        if len(items) < 2:
            continue
        gl_candidates = gl[
            gl['gl_doc'].astype(str).str.upper().str.startswith('RCPT-') &
            (
                (gl['doc_root'].astype(str) == digits) |
                (gl['gl_doc'].astype(str).str.upper().str.contains(f"-H{digits}"))
            )
        ].copy()
        if gl_candidates.empty:
            continue
        total_bank_amount = sum(abs(float(item.get('amount', 0))) for item in items)
        for _, gl_row in gl_candidates.iterrows():
            gl_doc = str(gl_row.get('gl_doc', ''))
            gl_amount = abs(float(gl_row.get('amount', 0)))
            if gl_amount == 0:
                continue
            total_diff_pct = abs(gl_amount - total_bank_amount) / max(gl_amount, total_bank_amount) if max(gl_amount, total_bank_amount) else 0.0
            if total_diff_pct > 0.02:
                continue
            gl_date = gl_row.get('date')
            for item in items:
                bank_ref = str(item.get('bank_ref', ''))
                bank_amount = abs(float(item.get('amount', 0)))
                bank_date = item.get('date')
                days_diff = 0
                if pd.notna(gl_date) and pd.notna(bank_date):
                    days_diff = int((gl_date - bank_date).days)
                amt_diff_pct = abs(gl_amount - bank_amount) / max(gl_amount, bank_amount) * 100 if max(gl_amount, bank_amount) else 0.0
                score = calculate_candidate_score(
                    bank_ref,
                    gl_doc,
                    days_diff,
                    amt_diff_pct,
                    True,
                    True,
                    pattern_type='TUITION_SPLIT'
                )
                key = (bank_ref.upper(), gl_doc.upper())
                if key in existing_candidate_keys:
                    continue
                split_candidates.append({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc,
                    'Δdays': days_diff,
                    'Δamount': f"{amt_diff_pct:.2f}%",
                    'same_currency': True,
                    'pattern_warning': False,
                    'score': score,
                    'pattern_type': 'TUITION_SPLIT',
                    'pattern_meta_size': len(items),
                    'pattern_total_amount': total_bank_amount
                })
                existing_candidate_keys.add(key)
    
    group_candidates = []
    group_banks = []
    for _, bank_row in bank.iterrows():
        bank_ref = str(bank_row.get('bank_ref', '') or '')
        desc_lower = str(bank_row.get('desc_clean', '')).lower()
        is_group = False
        if any(kw in desc_lower for kw in ['group payment', 'group', 'batch']):
            is_group = True
        m = re.match(r'^TXN-(\d+)([A-Z]?)$', bank_ref.upper())
        if m and not is_group:
            bank_amount = abs(float(bank_row.get('amount', 0)))
            if bank_amount > 10_000_000 or 'group payment' in desc_lower:
                is_group = True
        
        if is_group:
            group_banks.append(bank_row)
    
    for bank_row in group_banks:
        bank_ref = str(bank_row.get('bank_ref', '') or '')
        bank_amount = abs(float(bank_row.get('amount', 0)))
        if bank_amount == 0:
            continue
        bank_date = bank_row.get('date')
        gl_window = gl[
            gl['gl_doc'].astype(str).str.upper().str.startswith('RCPT-') &
            (abs((gl['date'] - bank_date).dt.days) <= 7)
        ].copy() if pd.notna(bank_date) else gl[
            gl['gl_doc'].astype(str).str.upper().str.startswith('RCPT-')
        ].copy()
        if gl_window.empty:
            continue
        desc_tokens = set(t for t in re.split(r'[\s&/,.-]+', str(bank_row.get('desc_clean', '')).lower()) if len(t) >= 3)
        if desc_tokens:
            gl_window['token_match'] = gl_window['partner_clean'].astype(str).apply(
                lambda p: any(tok in p for tok in desc_tokens)
            )
            matched_window = gl_window[gl_window['token_match']]
            if not matched_window.empty:
                gl_window = matched_window
            gl_window = gl_window.drop(columns=['token_match'], errors='ignore')
        gl_window = gl_window.sort_values(by='amount', key=lambda s: abs(s - bank_amount / 2)).head(8)
        if len(gl_window) < 2:
            continue
        best_combo = None
        best_diff = float('inf')
        indices = list(gl_window.index)
        max_parts = min(4, len(indices))
        for r in range(2, max_parts + 1):
            for combo in combinations(indices, r):
                total_gl = sum(abs(float(gl_window.loc[idx, 'amount'])) for idx in combo)
                diff_pct = abs(total_gl - bank_amount) / bank_amount if bank_amount else 1.0
                if diff_pct <= 0.02 and diff_pct < best_diff:
                    best_combo = combo
                    best_diff = diff_pct
        if not best_combo:
            continue
        for idx in best_combo:
            gl_row = gl_window.loc[idx]
            gl_doc = str(gl_row.get('gl_doc', ''))
            gl_amount = abs(float(gl_row.get('amount', 0)))
            gl_date = gl_row.get('date')
            days_diff = 0
            if pd.notna(gl_date) and pd.notna(bank_date):
                days_diff = int((gl_date - bank_date).days)
            amt_diff_pct = abs(gl_amount - bank_amount / len(best_combo)) / max(gl_amount, bank_amount) * 100 if max(gl_amount, bank_amount) else 0.0
            score = calculate_candidate_score(
                bank_ref,
                gl_doc,
                days_diff,
                amt_diff_pct,
                True,
                True,
                pattern_type='TUITION_GROUP'
            )
            key = (bank_ref.upper(), gl_doc.upper())
            if key in existing_candidate_keys:
                continue
            group_candidates.append({
                'bank_ref': bank_ref,
                'gl_doc': gl_doc,
                'Δdays': days_diff,
                'Δamount': f"{amt_diff_pct:.2f}%",
                'same_currency': True,
                'pattern_warning': False,
                'score': score,
                'pattern_type': 'TUITION_GROUP',
                'pattern_meta_size': len(best_combo),
                'pattern_total_amount': bank_amount
            })
            existing_candidate_keys.add(key)
    
    if split_candidates or group_candidates:
        total_special = len(split_candidates) + len(group_candidates)
        candidates.extend(split_candidates)
        candidates.extend(group_candidates)
        print(f"✓ Đã tìm thấy {total_special} split/group payment candidates (Split: {len(split_candidates)}, Group: {len(group_candidates)})")
    
    if candidates:
        out = pd.DataFrame(candidates)

        if 'score' in out.columns:
            out = out.rename(columns={'score': 'legacy_score'})
        else:
            out['legacy_score'] = 0.0

        out['Δamount_pct'] = (
            out['Δamount']
            .astype(str)
            .str.replace('%', '', regex=False)
            .str.strip()
        )
        out['Δamount_pct'] = pd.to_numeric(out['Δamount_pct'], errors='coerce').fillna(0.0)
        out['Δdays'] = pd.to_numeric(out['Δdays'], errors='coerce').fillna(0).astype(int)
        out['Δdays_abs'] = out['Δdays'].abs()

        bank_meta_cols = [
            'bank_ref', 'date', 'amount', 'amount_vnd', 'currency', 'partner',
            'partner_clean', 'desc_clean', 'txn_category', 'sign_flag', 'root_ref',
            'rate_used', 'fx_direction', 'fx_days_diff', 'pending_fx',
            'is_pending', 'is_fee_refund', 'group_hint'
        ]
        bank_meta = (
            bank[bank_meta_cols]
            .drop_duplicates(subset=['bank_ref'])
            .rename(columns={
                'date': 'bank_date',
                'amount': 'bank_amount_raw',
                'amount_vnd': 'bank_amount_vnd',
                'currency': 'bank_currency',
                'partner': 'bank_partner',
                'partner_clean': 'bank_partner_clean',
                'desc_clean': 'bank_desc_clean',
                'txn_category': 'bank_txn_category',
                'sign_flag': 'bank_sign_flag',
                'root_ref': 'bank_root_ref',
                'rate_used': 'bank_rate_used',
                'fx_direction': 'bank_fx_direction',
                'fx_days_diff': 'bank_fx_days_diff',
                'pending_fx': 'bank_pending_fx',
                'is_pending': 'bank_is_pending',
                'is_fee_refund': 'bank_is_fee_refund',
                'group_hint': 'bank_group_hint'
            })
        )

        gl_meta_cols = [
            'gl_doc', 'date', 'amount', 'actual_currency', 'partner', 'partner_clean',
            'desc_clean', 'txn_category', 'sign_flag', 'doc_root'
        ]
        gl_meta = (
            gl[gl_meta_cols]
            .drop_duplicates(subset=['gl_doc'])
            .rename(columns={
                'date': 'gl_date',
                'amount': 'gl_amount_raw',
                'actual_currency': 'gl_currency',
                'partner': 'gl_partner',
                'partner_clean': 'gl_partner_clean',
                'desc_clean': 'gl_desc_clean',
                'txn_category': 'gl_txn_category',
                'sign_flag': 'gl_sign_flag',
                'doc_root': 'gl_doc_root'
            })
        )

        out = out.merge(bank_meta, on='bank_ref', how='left')
        out = out.merge(gl_meta, on='gl_doc', how='left')

        out['bank_amount_vnd'] = pd.to_numeric(out.get('bank_amount_vnd'), errors='coerce').fillna(0.0).abs()
        out['bank_amount_raw'] = pd.to_numeric(out.get('bank_amount_raw'), errors='coerce').fillna(out['bank_amount_vnd']).abs()
        out['gl_amount_raw'] = pd.to_numeric(out.get('gl_amount_raw'), errors='coerce').fillna(0.0)
        out['gl_currency'] = out.get('gl_currency', 'VND').fillna('VND').astype(str).str.upper()
        out['bank_currency'] = out.get('bank_currency', 'VND').fillna('VND').astype(str).str.upper()

        out['bank_date_dt'] = pd.to_datetime(out.get('bank_date'), errors='coerce')
        out['gl_date_dt'] = pd.to_datetime(out.get('gl_date'), errors='coerce')
        mask_dates = out['bank_date_dt'].notna() & out['gl_date_dt'].notna()
        out.loc[mask_dates, 'Δdays'] = (out.loc[mask_dates, 'gl_date_dt'] - out.loc[mask_dates, 'bank_date_dt']).dt.days
        out['Δdays'] = out['Δdays'].fillna(0).astype(int)
        out['Δdays_abs'] = out['Δdays'].abs()

        if 'gl_amount_vnd' not in out.columns:
            out['gl_amount_vnd'] = np.nan

        def compute_gl_amount_vnd(row):
            if pd.notna(row.get('gl_amount_vnd')):
                return abs(to_float(row.get('gl_amount_vnd')))
            amount = to_float(row.get('gl_amount_raw'))
            currency = str(row.get('gl_currency', 'VND')).upper()
            if amount == 0.0 or currency in ['', 'VND', 'NONE']:
                return abs(amount)
            gl_date = row.get('gl_date_dt')
            if pd.isna(gl_date):
                gl_date = row.get('bank_date_dt')
            if pd.isna(gl_date):
                return abs(amount)
            return abs(to_float(convert_to_vnd(amount, currency, gl_date, fx_rates, currency_cols)))

        def to_float(val, default=0.0):
            try:
                return float(val)
            except Exception:
                return default

        out['gl_amount_vnd'] = out.apply(compute_gl_amount_vnd, axis=1)

        out['same_currency'] = (out['bank_currency'] == out['gl_currency'])
        fx_mask = out['pattern_type'].isin(['USDTXN', 'EURTXN'])
        out.loc[fx_mask, 'same_currency'] = True                                       

        out['bank_is_pending'] = out['bank_is_pending'].fillna(False)
        out['bank_is_fee_refund'] = out['bank_is_fee_refund'].fillna(False)
        out['bank_group_hint'] = out['bank_group_hint'].fillna(False)
        out['bank_sign_flag'] = out['bank_sign_flag'].fillna('POSITIVE')
        out['gl_sign_flag'] = out['gl_sign_flag'].fillna('POSITIVE')

        PRIORITY_WEIGHTS = {'amount': 0.5, 'date': 0.3, 'currency': 0.2}
        PATTERN_PRIORITY_BONUS = {
            'USDTXN': 0.08,
            'EURTXN': 0.08,
            'TXN': 0.05,
            'TXN-R': 0.07,
            'FEE': 0.06,
            'SRV': 0.05,
            'TXN-SPLIT': 0.07,
            'TXN-SPLIT-GROUP': 0.07,
            'TUITION_SPLIT': 0.07,
            'TUITION_GROUP': 0.07
        }
        GROUP_PATTERN_TYPES = {'TXN-SPLIT', 'TXN-SPLIT-GROUP', 'TUITION_SPLIT', 'TUITION_GROUP'}

        def compute_priority(row):
            amt_pct = float(row.get('Δamount_pct', 0.0))
            amt_scale = 15.0
            if row.get('pattern_type') in ['USDTXN', 'EURTXN']:
                amt_scale = 40.0
            elif row.get('pattern_type') in GROUP_PATTERN_TYPES:
                amt_scale = 30.0
            amt_score = max(0.0, 1.0 - min(1.0, amt_pct / max(1.0, amt_scale)))

            days_abs = abs(int(row.get('Δdays', 0)))
            date_scale = 10.0
            if row.get('bank_is_pending'):
                date_scale = 20.0
            date_score = max(0.0, 1.0 - min(1.0, days_abs / max(1.0, date_scale)))

            currency_score = 1.0 if row.get('same_currency') else 0.6
            if row.get('pattern_type') in ['USDTXN', 'EURTXN'] and not row.get('same_currency'):
                currency_score = 0.9

            pattern_bonus = PATTERN_PRIORITY_BONUS.get(row.get('pattern_type', ''), 0.0)
            group_bonus = 0.05 if (row.get('pattern_type') in GROUP_PATTERN_TYPES or row.get('bank_group_hint')) else 0.0

            base = (
                PRIORITY_WEIGHTS['amount'] * amt_score +
                PRIORITY_WEIGHTS['date'] * date_score +
                PRIORITY_WEIGHTS['currency'] * currency_score
            )
            return round(min(1.0, base + pattern_bonus + group_bonus), 4)

        out['priority_score'] = out.apply(compute_priority, axis=1)

        out['is_tight_match'] = (out['Δdays_abs'] <= 3) & (out['Δamount_pct'] <= 1.0)
        out['is_high_confidence'] = out['is_tight_match'] | (out['priority_score'] >= 0.8)

        out = out.sort_values(
            by=['priority_score', 'is_tight_match', 'Δdays_abs', 'Δamount_pct'],
            ascending=[False, False, True, True]
        )
        out = out.drop_duplicates(subset=['bank_ref', 'gl_doc'], keep='first')

        top_n_per_ref = 5
        trimmed = []
        for bank_ref_val in out['bank_ref'].unique():
            ref_candidates = out[out['bank_ref'] == bank_ref_val].copy()
            if len(ref_candidates) > top_n_per_ref:
                ref_candidates = ref_candidates.head(top_n_per_ref)
            trimmed.append(ref_candidates)
        if trimmed:
            out = pd.concat(trimmed, ignore_index=True)

        out['Δamount_pct'] = out['Δamount_pct'].round(4)
        out['Δamount'] = out['Δamount_pct'].apply(lambda v: f"{v:.2f}%")
        out['bank_date'] = out['bank_date_dt'].dt.strftime('%Y-%m-%d')
        out['gl_date'] = out['gl_date_dt'].dt.strftime('%Y-%m-%d')
        out = out.sort_values(by=['bank_ref', 'priority_score'], ascending=[True, False])

        base_columns = [
            'bank_ref', 'gl_doc', 'Δdays', 'Δamount', 'Δamount_pct', 'Δdays_abs',
            'same_currency', 'pattern_warning', 'pattern_type', 'legacy_score',
            'priority_score', 'is_tight_match', 'is_high_confidence',
            'bank_date', 'gl_date', 'bank_amount_raw', 'bank_amount_vnd',
            'gl_amount_raw', 'gl_amount_vnd', 'bank_currency', 'gl_currency',
            'bank_partner', 'gl_partner', 'bank_partner_clean', 'gl_partner_clean',
            'bank_desc_clean', 'gl_desc_clean', 'bank_txn_category', 'gl_txn_category',
            'bank_sign_flag', 'gl_sign_flag', 'bank_rate_used', 'bank_fx_direction',
            'bank_fx_days_diff', 'bank_pending_fx', 'bank_is_pending',
            'bank_is_fee_refund', 'bank_group_hint', 'bank_root_ref', 'gl_doc_root'
        ]
        for col in base_columns:
            if col not in out.columns:
                if col in ['bank_ref', 'gl_doc', 'Δamount', 'bank_partner', 'gl_partner',
                           'bank_partner_clean', 'gl_partner_clean', 'bank_desc_clean',
                           'gl_desc_clean', 'pattern_type', 'bank_currency', 'gl_currency',
                           'bank_txn_category', 'gl_txn_category', 'bank_sign_flag',
                           'gl_sign_flag', 'bank_fx_direction', 'bank_root_ref',
                           'gl_doc_root', 'bank_date', 'gl_date']:
                    out[col] = ''
                elif col in ['same_currency', 'pattern_warning', 'is_tight_match',
                             'is_high_confidence', 'bank_is_pending', 'bank_is_fee_refund',
                             'bank_group_hint', 'bank_pending_fx']:
                    out[col] = False
                else:
                    out[col] = 0.0
    else:
        out = pd.DataFrame(columns=[
            'bank_ref', 'gl_doc', 'Δdays', 'Δamount', 'Δamount_pct', 'Δdays_abs',
            'same_currency', 'pattern_warning', 'pattern_type', 'legacy_score',
            'priority_score', 'is_tight_match', 'is_high_confidence',
            'bank_date', 'gl_date', 'bank_amount_raw', 'bank_amount_vnd',
            'gl_amount_raw', 'gl_amount_vnd', 'bank_currency', 'gl_currency',
            'bank_partner', 'gl_partner', 'bank_partner_clean', 'gl_partner_clean',
            'bank_desc_clean', 'gl_desc_clean', 'bank_txn_category', 'gl_txn_category',
            'bank_sign_flag', 'gl_sign_flag', 'bank_rate_used', 'bank_fx_direction',
            'bank_fx_days_diff', 'bank_pending_fx', 'bank_is_pending',
            'bank_is_fee_refund', 'bank_group_hint', 'bank_root_ref', 'gl_doc_root'
        ])

    suspicious_candidates = pd.DataFrame()
    if len(out) > 0 and 'Δamount_pct' in out.columns:
        if out['Δamount_pct'].dtype == 'object':
            out['Δamount_pct'] = out['Δamount'].astype(str).str.replace('%', '').str.strip()
            out['Δamount_pct'] = pd.to_numeric(out['Δamount_pct'], errors='coerce').fillna(0.0)
        
        fx_types = out['pattern_type'].fillna('')
        split_patterns = {'TXN-SPLIT', 'TXN-SPLIT-GROUP', 'TUITION_SPLIT', 'TUITION_GROUP'}
        high_delta_mask = (out['Δamount_pct'] > 50.0)
        suspicious_mask = high_delta_mask & ~fx_types.isin(['USDTXN', 'EURTXN']) & ~fx_types.isin(split_patterns)
        if suspicious_mask.sum() > 0:
            suspicious_candidates = out[suspicious_mask].copy()
            out = out[~suspicious_mask].copy()
            print(f"⚠️ Đã loại bỏ {len(suspicious_candidates)} cặp có Δamount_pct > 50% (chuyển sang suspicious)")
        
        retained_split_mask = high_delta_mask & fx_types.isin(split_patterns)
        if retained_split_mask.sum() > 0:
            print(f"ℹ️ Giữ lại {retained_split_mask.sum()} ứng viên split/group với Δamount_pct cao để xử lý đặc biệt")
    
    drop_helpers = ['bank_date_dt', 'gl_date_dt']
    out = out.drop(columns=[c for c in drop_helpers if c in out.columns])

    if len(suspicious_candidates) > 0:
        suspicious_path = OUTPUT_DIR / "suspicious_candidates.csv"
        suspicious_candidates = suspicious_candidates.drop(columns=[c for c in drop_helpers if c in suspicious_candidates.columns])
        suspicious_candidates.to_csv(suspicious_path, index=False)
        print(f"✓ Đã ghi suspicious candidates: {suspicious_path} ({len(suspicious_candidates)} cặp)")
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT_CAND, index=False)
    
    if len(out) > 0:
        high_conf_list = []
        for bank_ref_val in out['bank_ref'].unique():
            ref_candidates = out[out['bank_ref'] == bank_ref_val].copy()
            high_conf_ref = ref_candidates[ref_candidates['is_high_confidence']].copy()
            if len(high_conf_ref) > 0:
                high_conf_list.append(high_conf_ref)
            else:
                top1 = ref_candidates.head(1)
                if len(top1) > 0 and top1.iloc[0]['priority_score'] >= 0.7:
                    high_conf_list.append(top1)
        
        if high_conf_list:
            high_conf = pd.concat(high_conf_list, ignore_index=True)
            high_conf = high_conf.drop_duplicates(subset=['bank_ref', 'gl_doc'], keep='first')
            high_conf_path = OUTPUT_DIR / "high_confidence_candidates.csv"
            high_conf.to_csv(high_conf_path, index=False)
            print(f"✓ Đã ghi high confidence candidates: {high_conf_path} ({len(high_conf)} cặp)")
        else:
            print("⚠️ Không có high confidence candidates")
        
        if 'is_high_confidence' in out.columns:
            low_conf = out[~out['is_high_confidence']].copy()
            low_conf_filtered = low_conf[
                (low_conf['Δamount_pct'] > 10.0) | (low_conf['priority_score'] < 0.4)
            ].copy()
            if len(low_conf_filtered) > 0:
                low_conf_path = OUTPUT_DIR / "low_confidence_candidates.csv"
                low_conf_filtered.to_csv(low_conf_path, index=False)
                print(f"✓ Đã ghi low confidence candidates: {low_conf_path} ({len(low_conf_filtered)} cặp)")
        
        top1_candidates = []
        for bank_ref_val in out['bank_ref'].unique():
            ref_candidates = out[out['bank_ref'] == bank_ref_val].copy()
            if len(ref_candidates) > 0:
                top1_candidates.append(ref_candidates.iloc[0:1])
        
        if top1_candidates:
            top1_out = pd.concat(top1_candidates, ignore_index=True)
            top1_path = OUTPUT_DIR / "top1_candidates.csv"
            top1_out.to_csv(top1_path, index=False)
            print(f"✓ Đã ghi top 1 candidates per bank_ref: {top1_path} ({len(top1_out)} cặp)")

    total_possible_pairs = len(bank) * len(gl)
    pairs_removed_date = 0                                              
    pairs_removed_amount = 0                                              

    print(f"\n✓ Đã tìm thấy {len(out):,} cặp ứng viên.")
    print(f"✓ Đã ghi file: {OUT_CAND}")

    candidate_metadata = {
        "scenario": "bank_gl_reconciliation",
        "run_id": datetime.now().strftime("%Y-%m-%d_%H%M%S"),
        "pipeline_stage": "Step 4 - Candidate Generation",
        "created_at": datetime.now().isoformat() + "Z",
        "thresholds": {
            "date_tolerance_days": DAY_TOL,
            "amount_tolerance_pct": AMT_TOL_PCT,
            "amount_tolerance_abs": AMT_TOL_ABS
        },
        "summary": {
            "total_bank_txns": len(bank),
            "total_gl_entries": len(gl),
            "candidate_pairs_generated": len(out),
            "pairs_removed_date": pairs_removed_date,
            "pairs_removed_amount": pairs_removed_amount
        },
        "notes": "Filter logic applied successfully. Candidates ready for Step 5 (Scoring)."
    }

    with open(OUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(candidate_metadata, f, indent=2, ensure_ascii=False)

    print(f"✓ Đã ghi metadata: {OUT_JSON}")

    print("\nXem trước kết quả:")
    if len(out) > 0:
        print(out.head(10).to_string(index=False))
    else:
        print("(Không có ứng viên nào)")

if __name__ == '__main__':
    main()
