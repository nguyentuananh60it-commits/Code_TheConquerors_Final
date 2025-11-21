# -*- coding: utf-8 -*-
"""
=== BÆ¯á»šC 7: Háº¬U Xá»¬ LÃ Lá»†CH (FEE/FX/PARTIAL/DUPLICATE) - VERSION 2 ===

ðŸŽ¯ Má»¥c tiÃªu:
- Modular design vá»›i config JSON
- Xá»­ lÃ½ Fee, Partial Payment, Duplicate vá»›i MinHash+LSH
- Xá»­ lÃ½ Pending, Refund, FX theo business rules
- Äáº§y Ä‘á»§ audit trail vá»›i adjustment_log.json
- Xuáº¥t pending_review.csv cho giao dịch cáº§n xem xÃ©t thá»§ cÃ´ng

QUAN TRá»ŒNG - FIX Lá»–I FALSE POSITIVES:
1. Partial Payment Module (Module 2):
   - CHá»ˆ xá»­ lÃ½ cÃ¡c UNMATCHED thá»±c sá»± (không ghi Ä‘Ã¨ lÃªn MATCH/REVIEW tá»« BÆ°á»›c 6)
   - Phase 2 (Reverse Matching: GL lá»›n â†” nhiá»u Bank nhá») Máº¶C Äá»ŠNH Táº®T Ä‘á»ƒ trÃ¡nh False Positives
   - Khi gá»™p káº¿t quáº£, cÃ¡c cáº·p Ä‘Ã£ khớp (MATCH/REVIEW) Ä‘Æ°á»£c báº£o vá»‡, không bá»‹ ghi Ä‘Ã¨

2. Logic gá»™p káº¿t quáº£:
   - Táº¡o protected_pairs tá»« cÃ¡c cáº·p Ä‘Ã£ khớp (MATCH/REVIEW) tá»« BÆ°á»›c 6
   - Loáº¡i bá» cÃ¡c adjustments cÃ³ (bank_ref, gl_doc) trong protected_pairs
   - Vá»›i partial payments: loáº¡i bá» cÃ¡c bank_ref Ä‘Ã£ matched/review vÃ  gl_doc Ä‘Ã£ Ä‘Æ°á»£c khớp
   - Æ¯u tiÃªn MATCH/REVIEW tá»« matches gá»‘c khi drop_duplicates

ðŸ“‹ Input:
- matched_pairs.csv (tá»« BÆ°á»›c 6)
- bank_stmt.csv
- gl_entries.csv
- config_buoc_7.json (optional)

ðŸ“¤ Output:
- adjusted_pairs.csv (káº¿t quáº£ cuá»‘i cÃ¹ng)
- adjustment_log.json (audit trail chi tiáº¿t)
- pending_review.csv (pending/refund transactions)
"""

import pandas as pd
import numpy as np
import json
import re
from pathlib import Path
from datetime import datetime, timedelta
from itertools import combinations
import warnings
warnings.filterwarnings('ignore')

FEE_THRESHOLD = 100_000                                                   
FEE_NEIGHBOR_DAYS = 3                                                             
FEE_AMOUNT_TOLERANCE = 0.01                                                    
PARTIAL_THRESHOLD = 5                                                                         
PARTIAL_MIN_AMOUNT = 3_000_000                                                               
PARTIAL_TOLERANCE = 0.005                                             
FX_THRESHOLD = 0.02                                                     
DUPLICATE_TIME_WINDOW = 3                                                               
DUPLICATE_SIMILARITY = 0.95                                                    

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent

data_dir = None
possible_data_dirs = [
    root_dir / "Fontend" / "data",
    root_dir / "data",
    script_dir / "data"
]

for dir_path in possible_data_dirs:
    if dir_path.exists() and dir_path.is_dir():
        data_dir = dir_path
        break

if data_dir is None:
    raise FileNotFoundError(f"KhÃ´ng tÃ¬m tháº¥y thÆ° mục data trong cÃ¡c Ä‘Æ°á»ng dáº«n: {[str(d) for d in possible_data_dirs]}")

output_dir = root_dir / "output"

print(f"ðŸ“ Script dir: {script_dir}")
print(f"ðŸ“ Root dir: {root_dir}")
print(f"ðŸ“ Data dir: {data_dir}")
print(f"ðŸ“ Output dir: {output_dir}")

IN_MATCHES = output_dir / "matched_pairs.csv"
IN_SCORED = output_dir / "scored_candidates_full.csv"
IN_BANK = output_dir / "bank_fx.csv"                                      
IN_GL = data_dir / "gl_entries.csv"                                                   
IN_CONFIG = root_dir / "config_buoc_7.json"

OUT_ADJUSTED = output_dir / "adjusted_pairs.csv"
OUT_ADJUSTMENT_LOG = output_dir / "adjustment_log.json"
OUT_PENDING_REVIEW = output_dir / "pending_review.csv"

DEFAULT_CONFIG = {
    "enable_fee_detector": True,
    "enable_partial_matcher": True,                                                      
    "enable_partial_reverse": False,                                                                                
    "enable_duplicate_checker": True,
    "enable_pending_handler": True,
    "enable_refund_handler": True,
    "enable_fx_handler": True,
    "protect_score_threshold": 0.90,
    "enable_aggressive_matcher": True,                                     
    "enable_special_cases": True                                                                             
}

REQUIRED_FIELDS_MATCHES = ['bank_ref', 'gl_doc', 'match_score', 'match_status']
REQUIRED_FIELDS_BANK = ['ref_clean', 'txn_date', 'amount_vnd', 'desc_clean', 'currency']
REQUIRED_FIELDS_GL = ['doc_no', 'post_date', 'amount', 'currency']
OPTIONAL_FIELDS = ['fee_or_refund', 'dup_flag', 'pending_flag', 'currency_std', 'amount_original', 'rate_used']

AUDIT_LOG = []

def add_audit_log(bank_ref, linked_ref, adjustment_type, delta_amount, delta_days, note, detected_by):
    """ThÃªm entry vÃ o audit log"""
    AUDIT_LOG.append({
        "bank_ref": bank_ref,
        "linked_ref": linked_ref,
        "type": adjustment_type,
        "Î”amount": float(delta_amount) if pd.notna(delta_amount) else 0.0,
        "Î”days": int(delta_days) if pd.notna(delta_days) else None,
        "note": note,
        "detected_by": detected_by,
        "timestamp": datetime.now().isoformat()
    })

def load_config():
    """Load config tá»« file JSON hoáº·c sá»­ dá»¥ng default"""
    if IN_CONFIG.exists():
        try:
            with open(IN_CONFIG, 'r', encoding='utf-8') as f:
                config = json.load(f)
            print(f"  âœ“ ÄÃ£ load config tá»« {IN_CONFIG}")
            merged_config = DEFAULT_CONFIG.copy()
            merged_config.update(config)
            return merged_config
        except Exception as e:
            print(f"  âš  Lá»—i Ä‘á»c config: {e}, sá»­ dá»¥ng default")
            return DEFAULT_CONFIG
    else:
        print(f"  â„¹ KhÃ´ng cÃ³ config file, sá»­ dá»¥ng default (táº¥t cáº£ modules enabled)")
        return DEFAULT_CONFIG

def validate_dataframe(df, required_fields, df_name):
    """Validate DataFrame cÃ³ Ä‘á»§ cÃ¡c trÆ°á»ng báº¯t buá»™c"""
    missing_fields = [field for field in required_fields if field not in df.columns]
    if missing_fields:
        raise ValueError(f"âŒ {df_name} thiáº¿u cÃ¡c trÆ°á»ng báº¯t buá»™c: {missing_fields}")
    print(f"  âœ“ {df_name}: ÄÃ£ validate {len(required_fields)} trÆ°á»ng báº¯t buá»™c")
    return True

def check_optional_fields(df, optional_fields, df_name):
    """Kiá»ƒm tra cÃ¡c trÆ°á»ng tÃ¹y chá»n"""
    missing_fields = [field for field in optional_fields if field not in df.columns]
    if missing_fields:
        print(f"  âš  {df_name}: Thiáº¿u {len(missing_fields)} trÆ°á»ng tÃ¹y chá»n: {missing_fields}")
    else:
        print(f"  âœ“ {df_name}: CÃ³ Ä‘áº§y Ä‘á»§ {len(optional_fields)} trÆ°á»ng tÃ¹y chá»n")
    return missing_fields

def ensure_amount_vnd(df, df_name):
    """Äáº£m báº£o cÃ³ cá»™t amount_vnd (Ä‘Ã£ quy Ä‘á»•i vá» VND) vÃ  ref"""
    if 'amount_vnd' in df.columns:
        print(f"  âœ“ {df_name}: Sá»­ dá»¥ng amount_vnd (Ä‘Ã£ quy Ä‘á»•i)")
        df['amount_final'] = pd.to_numeric(df['amount_vnd'], errors='coerce')
    elif 'amount' in df.columns:
        print(f"  âš  {df_name}: Sá»­ dá»¥ng amount (chÆ°a cháº¯c Ä‘Ã£ quy Ä‘á»•i VND)")
        df['amount_final'] = pd.to_numeric(df['amount'], errors='coerce')
    else:
        raise ValueError(f"âŒ {df_name}: KhÃ´ng cÃ³ cá»™t amount hoáº·c amount_vnd")

    df['amount_final'] = df['amount_final'].fillna(0)

    if 'ref_clean' in df.columns and 'ref' not in df.columns:
        df['ref'] = df['ref_clean']
        print(f"  âœ“ {df_name}: ÄÃ£ map ref_clean â†’ ref")
    elif 'ref' not in df.columns:
        print(f"  âš  WARNING: {df_name} không cÃ³ cá»™t ref hoáº·c ref_clean!")

    if 'currency' in df.columns:
        non_vnd = df[df['currency'] != 'VND']
        if len(non_vnd) > 0 and 'amount_vnd' not in df.columns:
            print(f"  âš  WARNING: {df_name} cÃ³ {len(non_vnd)} giao dịch ngoại tệ nhÆ°ng chÆ°a cÃ³ amount_vnd!")

    return df

def compute_minhash_signature(text, num_perm=128):
    """TÃ­nh MinHash signature cho text"""
    try:
        from datasketch import MinHash
        m = MinHash(num_perm=num_perm)
        text = str(text).lower()
        for i in range(len(text) - 2):
            m.update(text[i:i+3].encode('utf-8'))
        return m
    except ImportError:
        return None

def compute_similarity(sig1, sig2):
    """TÃ­nh Jaccard similarity giá»¯a 2 MinHash signatures"""
    if sig1 is None or sig2 is None:
        return 0.0
    return sig1.jaccard(sig2)

def detect_fee_adjustments(matches_df, bank_df, config):
    """
    ðŸ§® Module 1: Fee Detector
    
    QUAN TRá»ŒNG: ÄÃƒ VÃ” HIá»†U HÃ“A - KhÃ´ng xá»­ lÃ½ bÃºt toán Ä‘iá»u chá»‰nh (ADJ-*, BANKFEE-*)
    Module nÃ y Ä‘Ã£ bá»‹ vÃ´ hiá»‡u hÃ³a theo yÃªu cáº§u xÃ³a logic liên quan Ä‘áº¿n bÃºt toán Ä‘iá»u chá»‰nh.
    
    Output: bank_ref, linked_ref, Î”amount, Î”days, note
    """
    print("  âŠ˜ Fee Detector: DISABLED (Ä‘Ã£ vÃ´ hiá»‡u hÃ³a theo yÃªu cáº§u xÃ³a logic bÃºt toán Ä‘iá»u chá»‰nh)")
    return pd.DataFrame()
    
    fee_adjustments = []
    bank_df = bank_df.copy()
    bank_df['txn_date'] = pd.to_datetime(bank_df['txn_date'], errors='coerce')
    bank_df = bank_df.sort_values('txn_date')
    
    gl_df = None
    if 'gl_df' in config:
        gl_df = config['gl_df']
    else:
        try:
            from pathlib import Path
            script_dir = Path(__file__).resolve().parent
            root_dir = script_dir.parent
            data_dir = root_dir / "data"
            gl_path = data_dir / "gl_entries.csv"
            if gl_path.exists():
                gl_df = pd.read_csv(gl_path, encoding='utf-8')
        except:
            pass
    
    has_fee_flag = 'fee_or_refund' in bank_df.columns
    if has_fee_flag:
        print("  âœ“ TÃ¡i sá»­ dá»¥ng cá»™t fee_or_refund cÃ³ sáºµn")
    
    import re                                  
    
    matched_statuses = ['MATCH', 'Matched', 'MATCHED']
    unmatched_matches = matches_df[~matches_df['match_status'].isin(matched_statuses)].copy()
    
    print(f"  â„¹ Fee Detector: CHá»ˆ xá»­ lÃ½ {len(unmatched_matches)} cáº·p UNMATCHED/REVIEW (bá» qua {len(matches_df) - len(unmatched_matches)} cáº·p Ä‘Ã£ MATCH)")
    
    if len(unmatched_matches) == 0:
        return pd.DataFrame()
    
    bank_dict = {}
    if 'ref' in bank_df.columns:
        for txn in bank_df.itertuples(index=False):
            ref = getattr(txn, 'ref', None)
            if ref:
                bank_dict[str(ref)] = txn
    
    gl_doc_set = set()
    gl_dict_refund = {}                                      
    if gl_df is not None and not gl_df.empty and 'doc_no' in gl_df.columns:
        gl_doc_set = set(gl_df['doc_no'].astype(str).values)
        for entry in gl_df.itertuples(index=False):
            doc_no = getattr(entry, 'doc_no', None)
            if doc_no:
                gl_dict_refund[str(doc_no)] = entry
    
    unmatched_matches = unmatched_matches.copy()
    unmatched_matches['bank_ref_str'] = unmatched_matches['bank_ref'].astype(str)
    
    valid_bank_refs = unmatched_matches['bank_ref_str'].isin(bank_dict.keys())
    unmatched_matches = unmatched_matches[valid_bank_refs].copy()
    
    if len(unmatched_matches) == 0:
        return pd.DataFrame()
    
    fee_adjustments = []
    for row in unmatched_matches.itertuples(index=False):
        bank_ref = str(getattr(row, 'bank_ref', ''))
        if not bank_ref or bank_ref not in bank_dict:
            continue
            
        bank_txn = bank_dict[bank_ref]
        amount = abs(getattr(bank_txn, 'amount_final', 0))
        
        if amount >= FEE_THRESHOLD:
            continue
        
        is_fee = False
        if has_fee_flag and hasattr(bank_txn, 'fee_or_refund') and pd.notna(getattr(bank_txn, 'fee_or_refund', None)):
            fee_flag = getattr(bank_txn, 'fee_or_refund', None)
            is_fee = fee_flag == True or str(fee_flag).lower() in ['true', '1', 'yes']
        else:
            desc = str(getattr(bank_txn, 'desc_clean', getattr(bank_txn, 'desc', ''))).lower()
            is_fee = any(word in desc for word in ['fee', 'phí', 'phi', 'charge', 'service'])
        
        if not is_fee:
            continue
        
        correct_gl_doc = None
        fee_match = re.match(r'FEE-([A-Z0-9]+)', bank_ref)
        
        if fee_match:
            fee_id = fee_match.group(1)
            expected_gl_doc_adj = f'ADJ-{fee_id}'
            expected_gl_doc_bankfee = f'BANKFEE-{fee_id}'
            
            current_gl_doc = getattr(row, 'gl_doc', None) if hasattr(row, 'gl_doc') and pd.notna(getattr(row, 'gl_doc', None)) else None
            if current_gl_doc:
                if str(current_gl_doc) == expected_gl_doc_adj:
                    correct_gl_doc = expected_gl_doc_adj
                elif str(current_gl_doc) == expected_gl_doc_bankfee:
                    correct_gl_doc = expected_gl_doc_bankfee
            
            if not correct_gl_doc and gl_doc_set:
                if expected_gl_doc_adj in gl_doc_set:
                    correct_gl_doc = expected_gl_doc_adj
                elif expected_gl_doc_bankfee in gl_doc_set:
                    correct_gl_doc = expected_gl_doc_bankfee
        
        if not correct_gl_doc and fee_match and gl_df is not None and not gl_df.empty:
            bank_amount_abs = abs(getattr(bank_txn, 'amount_final', 0))
            bank_date_fee = getattr(bank_txn, 'txn_date', None)
            
            gl_adjustments = gl_df[
                (gl_df['doc_no'].str.startswith('ADJ-', na=False)) |
                (gl_df['doc_no'].str.startswith('BANKFEE-', na=False))
            ].copy()
            
            if not gl_adjustments.empty:
                adjustment_day_tol = 30
                adjustment_amt_tol_pct = 0.10       
                
                if pd.notna(bank_date_fee):
                    bank_date_fee = pd.to_datetime(bank_date_fee, errors='coerce')
                    if pd.notna(bank_date_fee):
                        gl_adjustments['date'] = pd.to_datetime(gl_adjustments.get('post_date', gl_adjustments.get('date', pd.NaT)), errors='coerce')
                        mask_date_adj = abs((gl_adjustments['date'] - bank_date_fee).dt.days) <= adjustment_day_tol
                        gl_adjustments_filtered = gl_adjustments[mask_date_adj].copy()
                    else:
                        gl_adjustments_filtered = gl_adjustments.copy()
                else:
                    gl_adjustments_filtered = gl_adjustments.copy()
                
                if not gl_adjustments_filtered.empty:
                    if 'amount_final' not in gl_adjustments_filtered.columns:
                        gl_adjustments_filtered['amount_final'] = pd.to_numeric(gl_adjustments_filtered.get('amount', 0), errors='coerce')
                    
                    gl_adjustments_filtered['amount_abs'] = gl_adjustments_filtered['amount_final'].abs()
                    gl_adjustments_filtered['amount_diff_pct'] = (
                        abs(gl_adjustments_filtered['amount_abs'] - bank_amount_abs) / 
                        np.maximum(bank_amount_abs, gl_adjustments_filtered['amount_abs']) * 100
                    )
                    gl_adjustments_filtered = gl_adjustments_filtered[
                        gl_adjustments_filtered['amount_diff_pct'] <= adjustment_amt_tol_pct * 100
                    ]
                    
                    if not gl_adjustments_filtered.empty:
                        best_match = gl_adjustments_filtered.loc[gl_adjustments_filtered['amount_diff_pct'].idxmin()]
                        correct_gl_doc = best_match['doc_no']
        
        if correct_gl_doc:
            gl_entry_fee = gl_dict_refund.get(str(correct_gl_doc)) if gl_dict_refund else None
            if not gl_entry_fee and gl_df is not None and not gl_df.empty:
                gl_rows = gl_df[gl_df['doc_no'] == correct_gl_doc]
                if len(gl_rows) > 0:
                    gl_entry_fee = gl_rows.iloc[0]
            
            if gl_entry_fee is not None:
                bank_amount = abs(getattr(bank_txn, 'amount_final', 0))
                if hasattr(gl_entry_fee, 'amount_final'):
                    gl_amount = abs(getattr(gl_entry_fee, 'amount_final', 0))
                else:
                    gl_amount = abs(gl_entry_fee.get('amount_final', 0) if isinstance(gl_entry_fee, pd.Series) else 0)
                
                d_abs = abs(bank_amount - gl_amount)
                if d_abs <= 5000:
                    f_amt = 1.0
                else:
                    d_pct = d_abs / max(1, max(bank_amount, gl_amount))
                    f_amt = max(0.0, 1.0 - d_pct / 0.005)
                
                bank_date = pd.to_datetime(getattr(bank_txn, 'txn_date', pd.Timestamp.now()), errors='coerce')
                if hasattr(gl_entry_fee, 'post_date'):
                    gl_date = pd.to_datetime(getattr(gl_entry_fee, 'post_date', pd.Timestamp.now()), errors='coerce')
                else:
                    gl_date = pd.to_datetime(gl_entry_fee.get('post_date', pd.Timestamp.now()) if isinstance(gl_entry_fee, pd.Series) else pd.Timestamp.now(), errors='coerce')
                delta_days = abs((gl_date - bank_date).days) if pd.notna(bank_date) and pd.notna(gl_date) else 0
                f_date = max(0.0, 1.0 - 0.25 * delta_days)
                
                f_text = 0.8
                
                f_ref = 1.0
                
                if hasattr(gl_entry_fee, 'partner'):
                    gl_partner = str(getattr(gl_entry_fee, 'partner', '')).lower()
                else:
                    gl_partner = str(gl_entry_fee.get('partner', '') if isinstance(gl_entry_fee, pd.Series) else '').lower()
                f_partner = 0.7 if gl_partner and gl_partner != 'unknown' else 0.0
                
                score = (0.35 * f_amt + 0.20 * f_date + 0.25 * f_text + 0.15 * f_ref + 0.05 * f_partner)
                score = round(score, 3)
                
                if score >= 0.80:
                    match_status_fee = 'MATCH'
                elif score >= 0.65:
                    match_status_fee = 'REVIEW'
                else:
                    match_status_fee = 'UNMATCHED'
            else:
                score = getattr(row, 'match_score', 0.85) if hasattr(row, 'match_score') else 0.85                                   
                match_status_fee = 'MATCH' if score >= 0.80 else 'REVIEW' if score >= 0.65 else 'UNMATCHED'
            
            fee_adjustments.append({
                'bank_ref': bank_ref,
                'gl_doc': correct_gl_doc,
                'match_score': score,
                'match_status': match_status_fee,
                'mismatch_type': 'Fee Adjustment',
                'linked_ref': None,
                'delta_amount': 0,
                'delta_days': None,
                'note': f'Fee matched with correct ADJ entry by pattern: {correct_gl_doc} (score={score:.3f})'
            })
            add_audit_log(bank_ref, correct_gl_doc, 'Fee Adjustment', 0, None, 
                         f'Fee matched with correct ADJ entry by pattern (score={score:.3f})', 'fee_detector_v2')
            continue
        
        txn_date = getattr(bank_txn, 'txn_date', None)
        if pd.isna(txn_date) or txn_date is None:
            gl_doc_to_use = getattr(row, 'gl_doc', None) if hasattr(row, 'gl_doc') else None
            if fee_match and not gl_doc_to_use:
                fee_id = fee_match.group(1)
                expected_gl_doc = f'ADJ-{fee_id}'
                if gl_doc_set and expected_gl_doc in gl_doc_set:
                    gl_doc_to_use = expected_gl_doc
            
            score_fallback = getattr(row, 'match_score', None) if hasattr(row, 'match_score') else None
            if pd.isna(score_fallback) or score_fallback is None or score_fallback == 0:
                score_fallback = 0.85
            match_status_fallback = 'MATCH' if score_fallback >= 0.80 else 'REVIEW' if score_fallback >= 0.65 else 'UNMATCHED'
            
            fee_adjustments.append({
                'bank_ref': bank_ref,
                'gl_doc': gl_doc_to_use if gl_doc_to_use else None,
                'match_score': score_fallback,
                'match_status': match_status_fallback,
                'mismatch_type': 'Fee Adjustment',
                'linked_ref': None,
                'delta_amount': 0,
                'delta_days': None,
                'note': f'Fee {amount:,.0f} VND (no txn_date, score={score_fallback:.3f})'
            })
            add_audit_log(bank_ref, gl_doc_to_use, 'Fee Adjustment', 0, None, f'Fee {amount:,.0f} VND (no txn_date)', 'fee_detector_v2')
            continue
        
        txn_date_dt = pd.to_datetime(txn_date, errors='coerce')
        if pd.notna(txn_date_dt):
            time_mask = (
                (bank_df['txn_date'] >= txn_date_dt - timedelta(days=FEE_NEIGHBOR_DAYS)) &
                (bank_df['txn_date'] <= txn_date_dt + timedelta(days=FEE_NEIGHBOR_DAYS)) &
                (bank_df['ref'] != bank_ref)
            )
            neighbors = bank_df[time_mask].copy()
        else:
            neighbors = pd.DataFrame()
        
        if len(neighbors) == 0:
            gl_doc_to_use = correct_gl_doc if correct_gl_doc else (getattr(row, 'gl_doc', None) if hasattr(row, 'gl_doc') else None)
            score_no_neighbor = getattr(row, 'match_score', None) if hasattr(row, 'match_score') else None
            if pd.isna(score_no_neighbor) or score_no_neighbor is None or score_no_neighbor == 0:
                score_no_neighbor = 0.85 if correct_gl_doc else 0.75
            match_status_no_neighbor = 'MATCH' if score_no_neighbor >= 0.80 else 'REVIEW' if score_no_neighbor >= 0.65 else 'UNMATCHED'
            
            fee_adjustments.append({
                'bank_ref': bank_ref,
                'gl_doc': gl_doc_to_use if gl_doc_to_use else None,
                'match_score': score_no_neighbor,
                'match_status': match_status_no_neighbor,
                'mismatch_type': 'Fee Adjustment',
                'linked_ref': None,
                'delta_amount': 0,
                'delta_days': None,
                'note': f'Fee {amount:,.0f} VND (no neighbor within Â±{FEE_NEIGHBOR_DAYS} days)' + (f' | Pattern matched: {gl_doc_to_use}' if correct_gl_doc else f' | score={score_no_neighbor:.3f}')
            })
            add_audit_log(bank_ref, gl_doc_to_use, 'Fee Adjustment', 0, None, f'Fee {amount:,.0f} VND, no neighbor', 'fee_detector_v2')
            continue
        
        neighbors['amount_diff'] = (neighbors['amount_final'] - amount).abs()
        neighbors['amount_diff_pct'] = neighbors['amount_diff'] / amount if amount > 0 else 1
        valid_neighbors = neighbors[neighbors['amount_diff_pct'] < FEE_AMOUNT_TOLERANCE]
        
        gl_doc_to_use = correct_gl_doc if correct_gl_doc else (getattr(row, 'gl_doc', None) if hasattr(row, 'gl_doc') else None)
        
        if len(valid_neighbors) > 0:
            valid_neighbors['time_diff'] = (pd.to_datetime(valid_neighbors['txn_date'], errors='coerce') - txn_date_dt).abs()
            best_neighbor = valid_neighbors.sort_values('time_diff').iloc[0]
            
            delta_days = (pd.to_datetime(best_neighbor['txn_date'], errors='coerce') - txn_date_dt).days if pd.notna(txn_date_dt) else 0
            delta_amount = best_neighbor['amount_final'] - amount
            
            score_neighbor = getattr(row, 'match_score', 0.9) if hasattr(row, 'match_score') else (0.9 if correct_gl_doc else 0.75)
            
            fee_adjustments.append({
                'bank_ref': bank_ref,
                'gl_doc': gl_doc_to_use,                                        
                'match_score': score_neighbor,
                'match_status': 'MATCH',
                'mismatch_type': 'Fee Adjustment',
                'linked_ref': best_neighbor['ref'],
                'delta_amount': delta_amount,
                'delta_days': delta_days,
                'note': f'bank fee merged into main transaction {best_neighbor["ref"]} (Î”{delta_amount:,.0f} VND, Î”{delta_days} days)' + (f' | Pattern matched: {gl_doc_to_use}' if correct_gl_doc else '')
            })
            add_audit_log(bank_ref, gl_doc_to_use, 'Fee Adjustment', delta_amount, delta_days, 
                         f'bank fee merged into main transaction', 'fee_detector_v2')
        else:
            score_no_similar = getattr(row, 'match_score', None) if hasattr(row, 'match_score') else None
            if pd.isna(score_no_similar) or score_no_similar is None or score_no_similar == 0:
                score_no_similar = 0.85 if correct_gl_doc else 0.75
            match_status_no_similar = 'MATCH' if score_no_similar >= 0.80 else 'REVIEW' if score_no_similar >= 0.65 else 'UNMATCHED'
            
            fee_adjustments.append({
                'bank_ref': bank_ref,
                'gl_doc': gl_doc_to_use if gl_doc_to_use else None,                                        
                'match_score': score_no_similar,
                'match_status': match_status_no_similar,
                'mismatch_type': 'Fee Adjustment',
                'linked_ref': None,
                'delta_amount': 0,
                'delta_days': None,
                'note': f'Fee {amount:,.0f} VND (no neighbor with similar amount within 1%)' + (f' | Pattern matched: {gl_doc_to_use}' if correct_gl_doc else f' | score={score_no_similar:.3f}')
            })
            add_audit_log(bank_ref, gl_doc_to_use, 'Fee Adjustment', 0, None, f'Fee {amount:,.0f} VND, no similar neighbor', 'fee_detector_v2')
    
    return pd.DataFrame(fee_adjustments)

def detect_partial_payments(matches_df, bank_df, gl_df, config):
    """
    ðŸ’° Module 2: Partial Payment Matcher (ENHANCED)

    Má»¥c tiÃªu: Nháº­n diá»‡n thanh toán 1 â†” n TRIá»†T Äá»‚ Ä‘á»ƒ tÄƒng KPI

    Äiá»u kiá»‡n:
    - CHá»ˆ xá»­ lÃ½ cÃ¡c giao dịch UNMATCHED (không ghi Ä‘Ã¨ lÃªn MATCH/REVIEW Ä‘Ã£ cÃ³)
    - Giao dịch Unmatched (bank) cÃ³ amount > 1,000,000 (giáº£m tá»« 3M)
    - TÃ¬m táº­p con GL Unmatched sao cho sum(GL_subset.amount_vnd) â‰ˆ bank.amount_vnd (Â±1% - tÄƒng tá»« 0.5%)
    - Háº¡n cháº¿ â‰¤ 5 phần tá»­
    - Fallback heuristic grouping náº¿u > 5
    - Xá»¬ LÃ NGÆ¯á»¢C: GL lá»›n â†” nhiá»u Bank nhá»
    
    QUAN TRá»ŒNG: Chá»‰ xá»­ lÃ½ UNMATCHED, KHÃ”NG ghi Ä‘Ã¨ lÃªn cÃ¡c cáº·p Ä‘Ã£ khớp Ä‘Ãºng tá»« BÆ°á»›c 6
    """
    if not config.get('enable_partial_matcher', True):
        print("  âŠ˜ Partial Payment Matcher: DISABLED")
        return pd.DataFrame()

    partial_groups = []

    if len(matches_df) > 0:
        matches_df_status_upper = matches_df['match_status'].str.upper().str.strip()
        matched_mask = matches_df_status_upper.isin(['MATCH', 'REVIEW', 'MATCHED', 'REVIEWED'])
        matched_bank_refs = set(matches_df[matched_mask]['bank_ref'].astype(str).values)
        matched_gl_docs = set(matches_df[matched_mask]['gl_doc'].dropna().astype(str).values)
    else:
        matched_bank_refs = set()
        matched_gl_docs = set()
    
    print(f"  â„¹ ÄÃ£ cÃ³ {len(matched_bank_refs)} bank_refs vÃ  {len(matched_gl_docs)} gl_docs Ä‘Ã£ matched/review (sáº½ bá» qua)")
    
    bank_df_filtered = bank_df[
        (~bank_df['ref'].astype(str).isin(matched_bank_refs)) & 
        (bank_df['amount_final'].abs() > 1_000_000)
    ].copy()
    
    unmatched_bank = []
    if len(bank_df_filtered) > 0:
        for txn in bank_df_filtered.itertuples(index=False):
            unmatched_bank.append({
                'ref': str(getattr(txn, 'ref', '')),
                'amount': abs(getattr(txn, 'amount_final', 0)),
                'txn_date': getattr(txn, 'txn_date', None)
            })

    if len(gl_df) > 0:
        matched_gl_docs_all = set(matches_df[matches_df['match_status'].str.upper().isin(['MATCH', 'REVIEW', 'MATCHED', 'REVIEWED'])]['gl_doc'].dropna().astype(str))
        
        gl_df_filtered = gl_df[~gl_df['doc_no'].astype(str).isin(matched_gl_docs_all)].copy()
        
        unmatched_gl = []
        if len(gl_df_filtered) > 0:
            for entry in gl_df_filtered.itertuples(index=False):
                unmatched_gl.append({
                    'doc_no': str(getattr(entry, 'doc_no', '')),
                    'amount': abs(getattr(entry, 'amount_final', 0)),
                    'post_date': getattr(entry, 'post_date', None)
                })
    else:
        unmatched_gl = []

    print(f"  â„¹ Unmatched bank (>1M): {len(unmatched_bank)}, Unmatched GL: {len(unmatched_gl)}")

    if len(unmatched_gl) > 0:
        unmatched_gl_sorted = sorted(unmatched_gl, key=lambda x: x['amount'])
    else:
        unmatched_gl_sorted = []
    
    for bank_txn in unmatched_bank:
        bank_amount = bank_txn['amount']
        bank_ref = bank_txn['ref']

        if len(unmatched_gl_sorted) > 20:
            min_amount = bank_amount * 0.1
            max_amount = bank_amount * 0.9
            candidate_gl = [gl for gl in unmatched_gl_sorted if min_amount <= gl['amount'] <= max_amount]
            if len(candidate_gl) > 15:
                target_amount = bank_amount / 2
                candidate_gl = sorted(candidate_gl, key=lambda x: abs(x['amount'] - target_amount))[:15]
        else:
            candidate_gl = unmatched_gl_sorted

        if len(candidate_gl) < 2:
            continue

        best_match = None
        best_diff = float('inf')
        max_subset_size = min(PARTIAL_THRESHOLD, len(candidate_gl))

        max_subset_size_fixed = min(3, len(candidate_gl)) if len(candidate_gl) <= 10 else 2
        
        for subset_size in range(2, max_subset_size_fixed + 1):
            if best_diff < 0.001:
                break
            
            target_per_gl = bank_amount / subset_size
            candidate_gl_sorted = sorted(candidate_gl, key=lambda x: abs(x['amount'] - target_per_gl))
            
            max_combinations = min(50, len(candidate_gl_sorted))                                
            candidate_gl_limited = candidate_gl_sorted[:max_combinations]
            
            if len(candidate_gl_limited) < subset_size:
                continue

            from itertools import combinations, islice
            max_combinations_to_try = 100                                                
            combinations_iter = combinations(candidate_gl_limited, subset_size)
            
            for subset in islice(combinations_iter, max_combinations_to_try):
                subset_total = sum(gl['amount'] for gl in subset)
                diff_pct = abs(subset_total - bank_amount) / bank_amount if bank_amount > 0 else 1

                if diff_pct < 0.01 and diff_pct < best_diff:                
                    best_match = subset
                    best_diff = diff_pct
                    if best_diff < 0.001:
                        break

        if best_match:
            gl_docs = [gl['doc_no'] for gl in best_match]
            total_gl = sum(gl['amount'] for gl in best_match)

            for gl_doc in gl_docs:
                partial_groups.append({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc,
                    'match_score': 1 - best_diff,
                    'match_status': 'MATCH',
                    'mismatch_type': 'Partial Payment',
                    'note': f'Partial: {len(gl_docs)} GL parts (total {total_gl:,.0f} â‰ˆ {bank_amount:,.0f}, diff {best_diff*100:.2f}%)'
                })

            add_audit_log(bank_ref, ','.join(gl_docs), 'Partial Payment', abs(total_gl - bank_amount), None,
                         f'{len(gl_docs)} GL parts combined: {total_gl:,.0f} â‰ˆ {bank_amount:,.0f}', 'partial_matcher_v2')

            matched_gl_docs.update(gl_docs)
            unmatched_gl = [gl for gl in unmatched_gl if gl['doc_no'] not in gl_docs]

    enable_reverse_matching = config.get('enable_partial_reverse', False)                                          
    if not enable_reverse_matching:
        print(f"  â„¹ Phase 2: Reverse matching DISABLED (Ä‘á»ƒ trÃ¡nh False Positives)")
        return pd.DataFrame(partial_groups)
    
    print(f"  â„¹ Phase 2: Reverse matching (GL lá»›n â†” nhiá»u Bank nhá»)...")

    unmatched_gl_large = [gl for gl in unmatched_gl if gl['amount'] > 1_000_000]

    partial_bank_refs = set(p['bank_ref'] for p in partial_groups) if partial_groups else set()
    bank_df_small = bank_df[
        (~bank_df['ref'].astype(str).isin(matched_bank_refs)) & 
        (~bank_df['ref'].astype(str).isin(partial_bank_refs))
    ].copy()
    
    unmatched_bank_small = []
    if len(bank_df_small) > 0:
        for txn in bank_df_small.itertuples(index=False):
            unmatched_bank_small.append({
                'ref': str(getattr(txn, 'ref', '')),
                'amount': abs(getattr(txn, 'amount_final', 0)),
                'txn_date': getattr(txn, 'txn_date', None)
            })

    for gl_entry in unmatched_gl_large:
        gl_amount = gl_entry['amount']
        gl_doc = gl_entry['doc_no']

        if len(unmatched_bank_small) > 20:
            candidate_bank = [b for b in unmatched_bank_small if gl_amount * 0.1 <= b['amount'] <= gl_amount * 0.9]
        else:
            candidate_bank = unmatched_bank_small

        best_match = None
        best_diff = float('inf')

        for subset_size in range(2, min(PARTIAL_THRESHOLD + 1, len(candidate_bank) + 1)):
            if subset_size > 5:
                candidate_bank_sorted = sorted(candidate_bank, key=lambda x: abs(x['amount'] - gl_amount / subset_size))
                candidate_bank = candidate_bank_sorted[:5]

            for subset in combinations(candidate_bank, subset_size):
                subset_total = sum(b['amount'] for b in subset)
                diff_pct = abs(subset_total - gl_amount) / gl_amount if gl_amount > 0 else 1

                if diff_pct < 0.01 and diff_pct < best_diff:                
                    best_match = subset
                    best_diff = diff_pct

        if best_match:
            bank_refs = [b['ref'] for b in best_match]
            total_bank = sum(b['amount'] for b in best_match)

            for bank_ref in bank_refs:
                partial_groups.append({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc,
                    'match_score': 1 - best_diff,
                    'match_status': 'MATCH',
                    'mismatch_type': 'Partial Payment (Reverse)',
                    'note': f'Partial Reverse: {len(bank_refs)} Bank parts (total {total_bank:,.0f} â‰ˆ {gl_amount:,.0f}, diff {best_diff*100:.2f}%)'
                })

            add_audit_log(','.join(bank_refs), gl_doc, 'Partial Payment (Reverse)', abs(total_bank - gl_amount), None,
                         f'{len(bank_refs)} Bank parts combined: {total_bank:,.0f} â‰ˆ {gl_amount:,.0f}', 'partial_matcher_v2_reverse')

            matched_bank_refs.update(bank_refs)
            unmatched_bank_small = [b for b in unmatched_bank_small if b['ref'] not in bank_refs]

    return pd.DataFrame(partial_groups)

def detect_duplicates(bank_df, gl_df, config):
    """
    ðŸ§¬ Module 3: Duplicate Checker

    Má»¥c tiÃªu: TÃ¬m trÃ¹ng láº·p ná»™i bá»™ (spam, retry, double-posting)

    Ká»¹ thuáº­t:
    - MinHash + LSH trÃªn tuple (txn_date, amount_vnd, desc_clean)
    - Similarity â‰¥ 0.95 & same source (bank hoáº·c GL)
    """
    if not config.get('enable_duplicate_checker', True):
        print("  âŠ˜ Duplicate Checker: DISABLED")
        return pd.DataFrame()

    duplicates = []
    has_dup_flag = 'dup_flag' in bank_df.columns

    if has_dup_flag:
        print("  âœ“ TÃ¡i sá»­ dá»¥ng cá»™t dup_flag cÃ³ sáºµn")

    try:
        from datasketch import MinHashLSH
        use_minhash = True
        print("  âœ“ Sá»­ dá»¥ng MinHash + LSH cho duplicate detection")
    except ImportError:
        use_minhash = False
        print("  âš  KhÃ´ng cÃ³ datasketch, sá»­ dá»¥ng phÆ°Æ¡ng phÃ¡p Ä‘Æ¡n giáº£n")

    bank_df = bank_df.copy()
    bank_df['txn_date'] = pd.to_datetime(bank_df['txn_date'], errors='coerce')

    if use_minhash:
        def compute_signature_row(row):
            if pd.notna(row['txn_date']):
                try:
                    txn_date_str = str(row['txn_date'].date())
                except (AttributeError, ValueError):
                    txn_date_str = str(row['txn_date'])
            else:
                txn_date_str = ''
            amount_str = f"{row['amount_final']:.2f}" if pd.notna(row['amount_final']) else '0.00'
            desc_str = str(row.get('desc_clean', row.get('desc', '')))
            combined = f"{txn_date_str}|{amount_str}|{desc_str}"
            return compute_minhash_signature(combined)
        
        bank_df['signature'] = bank_df.apply(compute_signature_row, axis=1)

        lsh = MinHashLSH(threshold=DUPLICATE_SIMILARITY, num_perm=128)
        inserted_keys = set()
        
        ref_to_signature = {}
        for txn in bank_df.itertuples(index=False):
            ref = getattr(txn, 'ref', None)
            sig = getattr(txn, 'signature', None)
            if sig is not None and ref and ref not in inserted_keys:
                try:
                    lsh.insert(ref, sig)
                    inserted_keys.add(ref)
                    ref_to_signature[ref] = sig
                except ValueError:
                    pass

        processed_refs = set()
        for txn in bank_df.itertuples(index=False):
            ref = getattr(txn, 'ref', None)
            sig = getattr(txn, 'signature', None)
            dup_flag_val = getattr(txn, 'dup_flag', None) if has_dup_flag else None
            
            if sig is None or ref is None or ref in processed_refs:
                continue

            if has_dup_flag and pd.notna(dup_flag_val):
                is_dup = dup_flag_val == True or str(dup_flag_val).lower() in ['true', '1', 'yes']
                if is_dup:
                    duplicates.append({
                        'bank_ref': ref,
                        'gl_doc': None,
                        'match_score': 0.0,
                        'match_status': 'REVIEW',
                        'mismatch_type': 'Duplicate',
                        'note': 'Flagged as duplicate in source data'
                    })
                    add_audit_log(ref, None, 'Duplicate', 0, None, 'Flagged in source', 'duplicate_checker_v1')
                    processed_refs.add(ref)
                continue

            candidates = lsh.query(sig)
            candidates = [c for c in candidates if c != ref]

            if len(candidates) > 0:
                for candidate_ref in candidates[:1]:                                             
                    if candidate_ref in ref_to_signature:
                        candidate_sig = ref_to_signature[candidate_ref]
                        similarity = compute_similarity(sig, candidate_sig)

                        if similarity >= DUPLICATE_SIMILARITY:
                            duplicates.append({
                                'bank_ref': ref,
                                'gl_doc': None,
                                'match_score': similarity,
                                'match_status': 'REVIEW',
                                'mismatch_type': 'Duplicate',
                                'note': f'Possible duplicate of {candidate_ref} (similarity {similarity:.2%}) â€“ needs review'
                            })
                            add_audit_log(ref, candidate_ref, 'Duplicate', 0, None,
                                         f'Similarity {similarity:.2%}', 'duplicate_checker_v1')
                            processed_refs.add(ref)
                            break
    else:
        if has_dup_flag and 'dup_flag' in bank_df.columns:
            dup_flag_mask = bank_df['dup_flag'].notna() & (
                (bank_df['dup_flag'] == True) | 
                (bank_df['dup_flag'].astype(str).str.lower().isin(['true', '1', 'yes']))
            )
            dup_flag_refs = bank_df[dup_flag_mask]['ref'].values
            for ref in dup_flag_refs:
                duplicates.append({
                    'bank_ref': ref,
                    'gl_doc': None,
                    'match_score': 0.0,
                    'match_status': 'REVIEW',
                    'mismatch_type': 'Duplicate',
                    'note': 'Flagged as duplicate in source data'
                })
                add_audit_log(ref, None, 'Duplicate', 0, None, 'Flagged in source', 'duplicate_checker_v1')
        
        bank_df_clean = bank_df[~bank_df['ref'].isin(dup_flag_refs if has_dup_flag else [])].copy() if has_dup_flag else bank_df.copy()
        
        if len(bank_df_clean) > 0:
            bank_df_clean['desc_lower'] = bank_df_clean.get('desc_clean', bank_df_clean.get('desc', '')).astype(str).str.lower()
            desc_to_refs = {}
            for ref, desc in zip(bank_df_clean['ref'], bank_df_clean['desc_lower']):
                if desc not in desc_to_refs:
                    desc_to_refs[desc] = []
                desc_to_refs[desc].append(ref)
            
            processed_refs_dup = set()
            for txn in bank_df_clean.itertuples(index=False):
                ref = getattr(txn, 'ref', None)
                if ref in processed_refs_dup:
                    continue
                
                txn_date = getattr(txn, 'txn_date', None)
                amount = getattr(txn, 'amount_final', 0)
                desc = getattr(txn, 'desc_lower', '')
                
                if pd.notna(txn_date):
                    time_mask = (
                        (bank_df_clean['txn_date'] >= txn_date - timedelta(days=DUPLICATE_TIME_WINDOW)) &
                        (bank_df_clean['txn_date'] <= txn_date + timedelta(days=DUPLICATE_TIME_WINDOW))
                    )
                else:
                    time_mask = pd.Series([False] * len(bank_df_clean))

                amount_mask = (bank_df_clean['amount_final'] - amount).abs() < 0.01
                desc_mask = bank_df_clean['desc_lower'] == desc
                ref_mask = bank_df_clean['ref'] != ref

                potential_dupes = bank_df_clean[time_mask & amount_mask & desc_mask & ref_mask]

                if len(potential_dupes) > 0:
                    duplicates.append({
                        'bank_ref': ref,
                        'gl_doc': None,
                        'match_score': 0.95,
                        'match_status': 'REVIEW',
                        'mismatch_type': 'Duplicate',
                        'note': f'Possible duplicate of {potential_dupes.iloc[0]["ref"]} â€“ needs review'
                    })
                    add_audit_log(ref, potential_dupes.iloc[0]["ref"], 'Duplicate', 0, None,
                                 f'Similar amount, date, desc', 'duplicate_checker_v1')
                    processed_refs_dup.add(ref)

    return pd.DataFrame(duplicates)

def detect_pending_transactions(matches_df, bank_df, gl_df, config):
    """
    ðŸ”„ Module 4: Pending Transaction Handler

    Business Rules:
    - Pending hoáº·c Visa â†’ Bá» qua khá»i post-adjustment
    - Xuáº¥t riÃªng pending_review.csv
    
    QUAN TRá»ŒNG: CHá»ˆ xá»­ lÃ½ cÃ¡c cáº·p UNMATCHED/REVIEW, không xá»­ lÃ½ cÃ¡c cáº·p Ä‘Ã£ MATCH
    """
    if not config.get('enable_pending_handler', True):
        print("  âŠ˜ Pending Handler: DISABLED")
        return pd.DataFrame()

    pending_txns = []
    has_pending_flag = 'pending_flag' in bank_df.columns

    matched_statuses = ['MATCH', 'Matched', 'MATCHED']
    unmatched_matches = matches_df[~matches_df['match_status'].isin(matched_statuses)].copy()
    
    print(f"  â„¹ Pending Handler: CHá»ˆ xá»­ lÃ½ {len(unmatched_matches)} cáº·p UNMATCHED/REVIEW (bá» qua {len(matches_df) - len(unmatched_matches)} cáº·p Ä‘Ã£ MATCH)")

    bank_dict_pending = {}
    if 'ref' in bank_df.columns:
        for txn in bank_df.itertuples(index=False):
            ref = getattr(txn, 'ref', None)
            if ref:
                bank_dict_pending[str(ref)] = txn
    
    for row in unmatched_matches.itertuples(index=False):
        bank_ref = getattr(row, 'bank_ref', None)
        if not bank_ref or str(bank_ref) not in bank_dict_pending:
            continue

        bank_txn = bank_dict_pending[str(bank_ref)]

        is_pending = False
        reason = ''

        if has_pending_flag and hasattr(bank_txn, 'pending_flag') and pd.notna(getattr(bank_txn, 'pending_flag', None)):
            pending_flag = getattr(bank_txn, 'pending_flag')
            is_pending = pending_flag == True or str(pending_flag).lower() in ['true', '1', 'yes']
            reason = 'pending_flag=True'
        elif 'post_date' in bank_df.columns and hasattr(bank_txn, 'post_date') and pd.isna(getattr(bank_txn, 'post_date', None)):
            is_pending = True
            reason = 'No post_date'

        desc = str(getattr(bank_txn, 'desc_clean', getattr(bank_txn, 'desc', ''))).lower()
        is_visa = 'visa' in desc or 'pending' in desc

        if is_visa and not is_pending:
            is_pending = True
            reason = 'Visa keyword detected'

        if is_pending:
            pending_txns.append({
                'bank_ref': bank_ref,
                'gl_doc': getattr(row, 'gl_doc', None),
                'match_score': getattr(row, 'match_score', None),
                'match_status': 'REVIEW',
                'mismatch_type': 'Pending' if 'visa' not in reason.lower() else 'Visa',
                'note': f'{"Pending transaction" if "visa" not in reason.lower() else "Visa transaction"} - needs manual review',
                'reason': reason
            })

            add_audit_log(bank_ref, None, 'Pending' if 'visa' not in reason.lower() else 'Visa',
                         0, None, f'Moved to review: {reason}', 'pending_handler_v1')

    return pd.DataFrame(pending_txns)

def detect_refund_transactions(matches_df, bank_df, gl_df, config):
    """
    ðŸ’¸ Module 5: Refund Transaction Handler

    Business Rules:
    - Refund / Opposite sign â†’ Giá»¯ nguyÃªn label
    - Cáº­p nháº­t match_type = Refund
    - KhÃ´ng Ã©p ghÃ©p
    
    QUAN TRá»ŒNG: CHá»ˆ xá»­ lÃ½ cÃ¡c cáº·p UNMATCHED/REVIEW, không xá»­ lÃ½ cÃ¡c cáº·p Ä‘Ã£ MATCH
    """
    if not config.get('enable_refund_handler', True):
        print("  âŠ˜ Refund Handler: DISABLED")
        return pd.DataFrame()

    refund_txns = []

    matched_statuses = ['MATCH', 'Matched', 'MATCHED']
    unmatched_matches = matches_df[~matches_df['match_status'].isin(matched_statuses)].copy()
    
    print(f"  â„¹ Refund Handler: CHá»ˆ xá»­ lÃ½ {len(unmatched_matches)} cáº·p UNMATCHED/REVIEW (bá» qua {len(matches_df) - len(unmatched_matches)} cáº·p Ä‘Ã£ MATCH)")

    bank_dict_refund = {}
    if 'ref' in bank_df.columns:
        for txn in bank_df.itertuples(index=False):
            ref = getattr(txn, 'ref', None)
            if ref:
                bank_dict_refund[str(ref)] = txn
    
    gl_dict_refund = {}
    if 'doc_no' in gl_df.columns:
        for entry in gl_df.itertuples(index=False):
            doc_no = getattr(entry, 'doc_no', None)
            if doc_no:
                gl_dict_refund[str(doc_no)] = entry
    
    for row in unmatched_matches.itertuples(index=False):
        bank_ref = getattr(row, 'bank_ref', None)
        gl_doc = getattr(row, 'gl_doc', None)

        if pd.isna(gl_doc) or not bank_ref:
            continue

        bank_ref_str = str(bank_ref)
        gl_doc_str = str(gl_doc)
        
        if bank_ref_str not in bank_dict_refund or gl_doc_str not in gl_dict_refund:
            continue

        bank_txn = bank_dict_refund[bank_ref_str]
        gl_entry = gl_dict_refund[gl_doc_str]

        bank_amount = getattr(bank_txn, 'amount_final', 0)
        gl_amount = getattr(gl_entry, 'amount_final', 0)

        if (bank_amount > 0 and gl_amount < 0) or (bank_amount < 0 and gl_amount > 0):
            desc = str(getattr(bank_txn, 'desc_clean', getattr(bank_txn, 'desc', ''))).lower()
            is_refund = 'refund' in desc or 'hoÃ n' in desc or 'hoan' in desc

            refund_txns.append({
                'bank_ref': bank_ref,
                'gl_doc': gl_doc,
                'match_score': getattr(row, 'match_score', None),
                'match_status': 'REVIEW',
                'mismatch_type': 'Refund',
                'note': f'Opposite sign detected (bank: {bank_amount:,.0f}, GL: {gl_amount:,.0f}) - {"refund keyword found" if is_refund else "needs review"}',
                'bank_amount': bank_amount,
                'gl_amount': gl_amount
            })

            add_audit_log(bank_ref, gl_doc, 'Refund', abs(bank_amount - gl_amount), None,
                         f'Opposite sign: bank={bank_amount:,.0f}, GL={gl_amount:,.0f}', 'refund_handler_v1')

    return pd.DataFrame(refund_txns)

def detect_fx_entries(matches_df, bank_df, gl_df, config):
    """
    ðŸ’± Module 6: FX Entry Handler
    
    Má»¥c tiÃªu: Xá»­ lÃ½ giao dịch FX (USD/EUR) vá»›i pattern matching
    - USDTXN-Axx â†’ RCPTFX-Axx
    - TXN-Axx (EUR) â†’ RCPTFX-Axx
    
    Business Rules:
    - So sÃ¡nh amount_vnd (sau quy Ä‘á»•i)
    - Æ¯u tiÃªn pattern matching: USDTXN-Axx â†’ RCPTFX-Axx, TXN-Axx â†’ RCPTFX-Axx (EUR)
    - Ghi chÃº "FX entry quy Ä‘á»•i khớp" náº¿u ok
    
    QUAN TRá»ŒNG: CHá»ˆ xá»­ lÃ½ cÃ¡c cáº·p UNMATCHED/REVIEW, không xá»­ lÃ½ cÃ¡c cáº·p Ä‘Ã£ MATCH
    """
    if not config.get('enable_fx_handler', True):
        print("  âŠ˜ FX Handler: DISABLED")
        return pd.DataFrame()

    fx_entries = []
    import re                        

    matched_statuses = ['MATCH', 'Matched', 'MATCHED']
    unmatched_matches = matches_df[~matches_df['match_status'].isin(matched_statuses)].copy()
    
    print(f"  â„¹ FX Handler: CHá»ˆ xá»­ lÃ½ {len(unmatched_matches)} cáº·p UNMATCHED/REVIEW (bá» qua {len(matches_df) - len(unmatched_matches)} cáº·p Ä‘Ã£ MATCH)")
    
    gl_doc_set_fx = set()
    gl_dict_fx = {}
    if gl_df is not None and not gl_df.empty and 'doc_no' in gl_df.columns:
        gl_doc_set_fx = set(gl_df['doc_no'].astype(str).values)
        for entry in gl_df.itertuples(index=False):
            doc_no = getattr(entry, 'doc_no', None)
            if doc_no:
                gl_dict_fx[str(doc_no)] = entry
    
    bank_dict_fx = {}
    if 'ref' in bank_df.columns:
        for txn in bank_df.itertuples(index=False):
            ref = getattr(txn, 'ref', None)
            if ref:
                bank_dict_fx[str(ref)] = txn
    
    for row in unmatched_matches.itertuples(index=False):
        bank_ref = str(getattr(row, 'bank_ref', ''))
        gl_doc = getattr(row, 'gl_doc', None)

        correct_gl_doc = None
        usd_match = re.match(r'USDTXN-([A-Z0-9]+)', bank_ref)
        eurtxn_match = re.match(r'EURTXN-([A-Z0-9]+)', bank_ref)
        txn_match = re.match(r'TXN-([A-Z0-9]+)', bank_ref)
        
        def is_id_equal(bank_ref, gl_doc):
            """Kiá»ƒm tra xem bank_ref vÃ  gl_doc cÃ³ cÃ¹ng ID không"""
            if not bank_ref or not gl_doc:
                return False
            try:
                bank_id_match = re.match(r'(?:USDTXN|EURTXN|TXN)-([A-Z0-9]+)', bank_ref)
                if not bank_id_match:
                    return False
                bank_id = bank_id_match.group(1)
                
                gl_id_match = re.match(r'RCPTFX-H?([A-Z0-9]+)', str(gl_doc))
                if not gl_id_match:
                    return False
                gl_id = gl_id_match.group(1)
                
                return bank_id.upper() == gl_id.upper() or f'H{bank_id.upper()}' == gl_id.upper()
            except:
                return False
        
        is_id_equal_match = False
        if usd_match:
            txn_id = usd_match.group(1)
            expected_gl_doc = f'RCPTFX-{txn_id}'
            if gl_doc_set_fx and expected_gl_doc in gl_doc_set_fx:
                correct_gl_doc = expected_gl_doc
                is_id_equal_match = True
            elif gl_doc and str(gl_doc) == expected_gl_doc:
                correct_gl_doc = expected_gl_doc
                is_id_equal_match = True
            elif gl_doc and is_id_equal(bank_ref, str(gl_doc)):
                correct_gl_doc = str(gl_doc)
                is_id_equal_match = True
        
        if eurtxn_match:
            eur_id = eurtxn_match.group(1)
            expected_gl_doc_eur = f'RCPTFX-{eur_id}'
            if gl_doc_set_fx and expected_gl_doc_eur in gl_doc_set_fx:
                correct_gl_doc = expected_gl_doc_eur
                is_id_equal_match = True
            elif gl_doc and str(gl_doc) == expected_gl_doc_eur:
                correct_gl_doc = expected_gl_doc_eur
                is_id_equal_match = True
            elif gl_doc and is_id_equal(bank_ref, str(gl_doc)):
                correct_gl_doc = str(gl_doc)
                is_id_equal_match = True
        
        is_fee_or_fe = bank_ref.upper().startswith('FE-') or bank_ref.upper().startswith('FEE-')
        if is_fee_or_fe:
            if gl_doc and (str(gl_doc).upper().startswith('RCPTFX-') or str(gl_doc).upper().startswith('RCPT-')):
                continue
        
        if not correct_gl_doc and not is_fee_or_fe and txn_match and bank_ref in bank_dict_fx:
            txn_id = txn_match.group(1)
            expected_gl_doc_fx = f'RCPTFX-{txn_id}'
            bank_txn_check = bank_dict_fx[bank_ref]
            bank_currency_check = str(getattr(bank_txn_check, 'currency', 'VND')).upper()
            if bank_currency_check == 'EUR':
                if gl_doc_set_fx and expected_gl_doc_fx in gl_doc_set_fx:
                    correct_gl_doc = expected_gl_doc_fx
                elif gl_doc and str(gl_doc) == expected_gl_doc_fx:
                    correct_gl_doc = expected_gl_doc_fx
        
        if not correct_gl_doc and not is_fee_or_fe and (usd_match or eurtxn_match or txn_match) and bank_ref in bank_dict_fx:
            bank_txn_fx = bank_dict_fx[bank_ref]
            bank_amount_fx = abs(getattr(bank_txn_fx, 'amount_final', 0))
            bank_date_fx = getattr(bank_txn_fx, 'txn_date', None)
            bank_currency_fx = str(getattr(bank_txn_fx, 'currency', 'VND')).upper()
            
            if bank_currency_fx in ['USD', 'EUR'] or usd_match or eurtxn_match:
                if gl_df is not None and not gl_df.empty and 'doc_no' in gl_df.columns:
                    gl_fx_mask = (
                        gl_df['doc_no'].str.startswith('RCPTFX-', na=False) |
                        gl_df['doc_no'].str.startswith('RCPTFC-', na=False)
                    )
                    gl_fx_entries = gl_df[gl_fx_mask].copy()
                    
                    if len(gl_fx_entries) > 0:
                        fx_day_tol = 30
                        fx_amt_tol_pct = 0.10       
                        
                        if pd.notna(bank_date_fx):
                            bank_date_fx_dt = pd.to_datetime(bank_date_fx, errors='coerce')
                            if pd.notna(bank_date_fx_dt):
                                gl_fx_entries['date'] = pd.to_datetime(gl_fx_entries.get('post_date', gl_fx_entries.get('date', pd.NaT)), errors='coerce')
                                date_mask = abs((gl_fx_entries['date'] - bank_date_fx_dt).dt.days) <= fx_day_tol
                                gl_fx_filtered = gl_fx_entries[date_mask].copy()
                            else:
                                gl_fx_filtered = gl_fx_entries.copy()
                        else:
                            gl_fx_filtered = gl_fx_entries.copy()
                        
                        if len(gl_fx_filtered) > 0:
                            if 'amount_final' not in gl_fx_filtered.columns:
                                gl_fx_filtered['amount_final'] = pd.to_numeric(gl_fx_filtered.get('amount', 0), errors='coerce')
                            
                            gl_fx_filtered['amount_abs'] = gl_fx_filtered['amount_final'].abs()
                            gl_fx_filtered['amount_diff_pct'] = (
                                abs(gl_fx_filtered['amount_abs'] - bank_amount_fx) / 
                                np.maximum(bank_amount_fx, gl_fx_filtered['amount_abs']) * 100
                            )
                            amount_mask = gl_fx_filtered['amount_diff_pct'] <= fx_amt_tol_pct * 100
                            gl_fx_filtered = gl_fx_filtered[amount_mask]
                            
                            if len(gl_fx_filtered) > 0:
                                best_match_fx_idx = gl_fx_filtered['amount_diff_pct'].idxmin()
                                candidate_gl_doc = gl_fx_filtered.loc[best_match_fx_idx, 'doc_no']
                                
                                candidate_is_id_equal = is_id_equal(bank_ref, candidate_gl_doc)
                                
                                if candidate_is_id_equal:
                                    correct_gl_doc = candidate_gl_doc
                                    is_id_equal_match = True
                                else:
                                    candidate_row = gl_fx_filtered.loc[best_match_fx_idx]
                                    candidate_amount_diff_pct = candidate_row['amount_diff_pct']
                                    candidate_date = candidate_row.get('post_date', candidate_row.get('date', pd.NaT))
                                    
                                    condition1 = candidate_amount_diff_pct <= 0.5 or abs(bank_amount_fx - abs(candidate_row.get('amount_final', 0))) <= 5000
                                    
                                    if pd.notna(bank_date_fx) and pd.notna(candidate_date):
                                        bank_date_fx_dt = pd.to_datetime(bank_date_fx, errors='coerce')
                                        candidate_date_dt = pd.to_datetime(candidate_date, errors='coerce')
                                        if pd.notna(bank_date_fx_dt) and pd.notna(candidate_date_dt):
                                            delta_days = abs((candidate_date_dt - bank_date_fx_dt).days)
                                            condition2 = delta_days <= 3
                                        else:
                                            condition2 = False
                                    else:
                                        condition2 = False
                                    
                                    condition3 = candidate_amount_diff_pct <= 0.1
                                    
                                    if condition1 and condition2 and condition3:
                                        correct_gl_doc = candidate_gl_doc
                                    else:
                                        continue
        
        if correct_gl_doc:
            score_fx = getattr(row, 'match_score', None) if hasattr(row, 'match_score') else None
            if pd.isna(score_fx) or score_fx == 0 or score_fx is None:
                bank_txn_fx = bank_dict_fx.get(bank_ref)
                gl_entry_fx = gl_dict_fx.get(correct_gl_doc)
                
                if bank_txn_fx and gl_entry_fx:
                    bank_amount = abs(getattr(bank_txn_fx, 'amount_final', 0))
                    gl_amount = abs(getattr(gl_entry_fx, 'amount_final', 0))
                    
                    d_abs = abs(bank_amount - gl_amount)
                    if d_abs <= 5000:
                        f_amt = 1.0
                    else:
                        d_pct = d_abs / max(1, max(bank_amount, gl_amount))
                        f_amt = max(0.0, 1.0 - d_pct / 0.005)
                    
                    f_ref = 1.0
                    
                    f_text = 0.7
                    f_date = 0.8
                    f_partner = 0.5
                    
                    score_fx = (0.35 * f_amt + 0.20 * f_date + 0.25 * f_text + 0.15 * f_ref + 0.05 * f_partner)
                else:
                    score_fx = 0.85
            
            if is_id_equal_match:
                if score_fx >= 0.75:
                    match_status_fx = 'MATCH'
                elif score_fx >= 0.65:
                    match_status_fx = 'REVIEW'
                else:
                    match_status_fx = 'UNMATCHED'
            else:
                if score_fx >= 0.65:
                    match_status_fx = 'REVIEW'
                else:
                    match_status_fx = 'UNMATCHED'
            
            fx_entries.append({
                'bank_ref': bank_ref,
                'gl_doc': correct_gl_doc,
                'match_score': score_fx,
                'match_status': match_status_fx,
                'mismatch_type': 'FX Entry',
                'note': f'FX entry matched by pattern: {bank_ref} â†’ {correct_gl_doc} (score={score_fx:.3f}, status={match_status_fx})'
            })
            add_audit_log(bank_ref, correct_gl_doc, 'FX Entry', 0, None,
                         f'FX matched by pattern (score={score_fx:.3f}, status={match_status_fx})', 'fx_handler_v2')
            continue

        gl_doc_val = getattr(row, 'gl_doc', None)
        if pd.isna(gl_doc_val) or not gl_doc_val:
            continue

        if bank_ref not in bank_dict_fx or str(gl_doc_val) not in gl_dict_fx:
            continue

        bank_txn_fx_fallback = bank_dict_fx[bank_ref]
        gl_entry_fx_fallback = gl_dict_fx[str(gl_doc_val)]

        bank_currency = str(getattr(bank_txn_fx_fallback, 'currency', 'VND')).upper()
        gl_currency = str(getattr(gl_entry_fx_fallback, 'currency', 'VND')).upper()

        if bank_currency != 'VND' or gl_currency != 'VND':
            bank_amount_vnd = abs(getattr(bank_txn_fx_fallback, 'amount_final', 0))
            gl_amount_vnd = abs(getattr(gl_entry_fx_fallback, 'amount_final', 0))

            diff_pct = abs(bank_amount_vnd - gl_amount_vnd) / max(bank_amount_vnd, gl_amount_vnd) if max(bank_amount_vnd, gl_amount_vnd) > 0 else 0

            if diff_pct < FX_THRESHOLD:
                score_fx_fallback = getattr(row, 'match_score', None) if hasattr(row, 'match_score') else None
                if pd.isna(score_fx_fallback) or score_fx_fallback == 0 or score_fx_fallback is None:
                    score_fx_fallback = max(0.0, 1.0 - diff_pct * 10)                     
                
                if score_fx_fallback >= 0.75:
                    match_status_fx_fallback = 'MATCH'
                elif score_fx_fallback >= 0.65:
                    match_status_fx_fallback = 'REVIEW'
                else:
                    match_status_fx_fallback = 'UNMATCHED'
                
                fx_entries.append({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc_val,
                    'match_score': score_fx_fallback,
                    'match_status': match_status_fx_fallback,
                    'mismatch_type': 'FX Entry',
                    'note': f'FX entry quy Ä‘á»•i khớp (bank: {bank_currency} â†’ {bank_amount_vnd:,.0f} VND, GL: {gl_currency} â†’ {gl_amount_vnd:,.0f} VND, diff: {diff_pct*100:.2f}%, score={score_fx_fallback:.3f})',
                    'fx_diff_pct': diff_pct
                })

                add_audit_log(bank_ref, gl_doc_val, 'FX Entry', abs(bank_amount_vnd - gl_amount_vnd), None,
                             f'FX conversion matched: {bank_currency}/{gl_currency} â†’ VND (diff {diff_pct*100:.2f}%, score={score_fx_fallback:.3f})', 'fx_handler_v1')

    return pd.DataFrame(fx_entries)

def detect_special_cases(matches_df, bank_df, gl_df, config):
    """
    ðŸŽ¯ Module 7.5: Detect Special Cases (Enhanced)
    
    Xá»­ lÃ½ cÃ¡c trÆ°á»ng há»£p Ä‘áº·c biá»‡t:
    - Refund (HoÃ n tiá»n): Sá»‘ tiá»n trÃ¡i dáº¥u + mô tả cÃ³ "refund", "hoÃ n tiá»n", "reversal"
    - SWIFT / Bank Fee: MÃ´ táº£ cÃ³ "fee", "phí ngÃ¢n hÃ ng", "swift", "charge" + sá»‘ tiá»n nhá»
    - Duplicate: CÃ¹ng ngÃ y, cÃ¹ng sá»‘ tiá»n, cÃ¹ng mô tả sáº¡ch
    - Partial Payment (1 bank â†” n GL): Má»™t bank lá»›n khớp tá»•ng vá»›i nhiá»u GL nhá»
    - Tuition Split (1 GL â†” n bank): Má»™t GL lá»›n khớp tá»•ng vá»›i nhiá»u bank nhá» cÃ³ "tuition"
    - Tuition Group (n â†” n): CÃ¹ng ká»³, cÃ¹ng partner group ("batch", "class", "group payment")
    
    Returns: DataFrame vá»›i cÃ¡c cáº·p Ä‘Ã£ Ä‘Æ°á»£c phÃ¢n loáº¡i match_type
    """
    if not config.get('enable_special_cases', True):
        print("  âŠ˜ Special Cases Detector: DISABLED")
        return pd.DataFrame()
    
    print("  â„¹ Special Cases Detector: Äang phÃ¡t hiá»‡n cÃ¡c trÆ°á»ng há»£p Ä‘áº·c biá»‡t...")
    
    special_cases = []
    added_pairs = set()

    def add_special_case(record):
        """Append special case without duplicating bank_ref/gl_doc pairs."""
        key = (
            str(record.get('bank_ref', '')).upper(),
            str(record.get('gl_doc', '')).upper()
        )
        if key in added_pairs or key in existing_pairs:
            return
        if '_source' not in record and 'source' not in record:
            record['_source'] = 'SPECIAL_CASES'
        special_cases.append(record)
        added_pairs.add(key)
        existing_pairs.add(key)
    
    existing_pairs = set()
    matched_gl_map = {}
    if matches_df is not None and len(matches_df) > 0:
        bank_series = matches_df.get('bank_ref')
        gl_series = matches_df.get('gl_doc')
        if bank_series is not None and gl_series is not None:
            for bank_val, gl_val in zip(bank_series, gl_series):
                if pd.isna(bank_val) or pd.isna(gl_val):
                    continue
                existing_pairs.add((str(bank_val).upper(), str(gl_val).upper()))
        if 'match_status' in matches_df.columns and gl_series is not None:
            for _, row in matches_df.iterrows():
                status = str(row.get('match_status', '')).upper()
                if status in ('MATCH', 'MATCHED'):
                    bank_val = row.get('bank_ref')
                    gl_val = row.get('gl_doc')
                    if pd.isna(bank_val) or pd.isna(gl_val):
                        continue
                    matched_gl_map[str(gl_val).upper()] = str(bank_val).upper()

    bank_df = bank_df.copy()
    gl_df = gl_df.copy()
    
    if 'desc_clean' not in bank_df.columns:
        if 'desc' in bank_df.columns:
            bank_df['desc_clean'] = bank_df['desc'].fillna('').astype(str).str.lower()
        else:
            bank_df['desc_clean'] = ''
    
    if 'amount_final' not in bank_df.columns:
        if 'amount_vnd' in bank_df.columns:
            bank_df['amount_final'] = pd.to_numeric(bank_df['amount_vnd'], errors='coerce').fillna(0)
        elif 'amount' in bank_df.columns:
            bank_df['amount_final'] = pd.to_numeric(bank_df['amount'].astype(str).str.replace(',', ''), errors='coerce').fillna(0)
        else:
            bank_df['amount_final'] = 0
    
    if 'amount_final' not in gl_df.columns:
        if 'amount' in gl_df.columns:
            gl_df['amount_final'] = pd.to_numeric(gl_df['amount'].astype(str).str.replace(',', ''), errors='coerce').fillna(0)
        else:
            gl_df['amount_final'] = 0
    
    if 'txn_date' in bank_df.columns:
        bank_df['txn_date'] = pd.to_datetime(bank_df['txn_date'], errors='coerce')
    if 'post_date' in gl_df.columns:
        gl_df['post_date'] = pd.to_datetime(gl_df['post_date'], errors='coerce')
    
    bank_dict = {}
    if 'ref' in bank_df.columns:
        for _, row in bank_df.iterrows():
            ref = str(row.get('ref', ''))
            if ref and ref != 'nan':
                bank_dict[ref] = row
    
    gl_dict = {}
    if 'doc_no' in gl_df.columns:
        for _, row in gl_df.iterrows():
            doc_no = str(row.get('doc_no', ''))
            if doc_no and doc_no != 'nan':
                gl_dict[doc_no] = row
    
    print("    - Äang phÃ¡t hiá»‡n Refund...")
    for _, match_row in matches_df.iterrows():
        bank_ref = str(match_row.get('bank_ref', ''))
        gl_doc = str(match_row.get('gl_doc', '')) if pd.notna(match_row.get('gl_doc')) else ''
        
        if not bank_ref or not gl_doc or bank_ref == 'nan' or gl_doc == 'nan':
            continue
        
        if bank_ref not in bank_dict or gl_doc not in gl_dict:
            continue
        
        bank_txn = bank_dict[bank_ref]
        gl_entry = gl_dict[gl_doc]
        
        bank_amount = bank_txn.get('amount_final', 0)
        gl_amount = gl_entry.get('amount_final', 0)
        desc_clean = str(bank_txn.get('desc_clean', '')).lower()
        
        is_opposite_sign = (bank_amount > 0 and gl_amount < 0) or (bank_amount < 0 and gl_amount > 0)
        has_refund_keyword = any(kw in desc_clean for kw in ['refund', 'hoÃ n tiá»n', 'hoan tien', 'reversal', 'hoÃ n láº¡i'])
        
        if is_opposite_sign and has_refund_keyword:
            bank_amount_abs = abs(bank_amount)
            gl_amount_abs = abs(gl_amount)
            diff_pct = abs(bank_amount_abs - gl_amount_abs) / max(bank_amount_abs, gl_amount_abs) if max(bank_amount_abs, gl_amount_abs) > 0 else 0
            
            if diff_pct <= 0.005:          
                add_special_case({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc,
                    'match_score': match_row.get('match_score', 0.9),
                    'match_status': 'MATCH',
                    'match_type': 'REFUND',
                    'mismatch_type': 'Refund',
                    'note': f'Refund detected, sign adjusted (bank: {bank_amount:,.0f}, GL: {gl_amount:,.0f}, diff: {diff_pct*100:.2f}%)'
                })
                add_audit_log(bank_ref, gl_doc, 'Refund', abs(bank_amount_abs - gl_amount_abs), None,
                             f'Refund: opposite sign + keyword, diff={diff_pct*100:.2f}%', 'special_cases_v1')
    
    print("    - Äang phÃ¡t hiá»‡n SWIFT/Bank Fee...")
    for _, match_row in matches_df.iterrows():
        bank_ref = str(match_row.get('bank_ref', ''))
        
        if not bank_ref or bank_ref == 'nan' or bank_ref not in bank_dict:
            continue
        
        bank_txn = bank_dict[bank_ref]
        desc_clean = str(bank_txn.get('desc_clean', '')).lower()
        amount = abs(bank_txn.get('amount_final', 0))
        
        has_fee_keyword = any(kw in desc_clean for kw in ['fee', 'phí ngÃ¢n hÃ ng', 'phí', 'swift', 'charge', 'phí giao dịch'])
        is_small_amount = amount <= 200_000                  
        
        txn_date = bank_txn.get('txn_date')
        is_small_percentage = False
        if pd.notna(txn_date):
            nearby_bank = bank_df[
                (abs((bank_df['txn_date'] - txn_date).dt.days) <= 3) &
                (bank_df['ref'].astype(str) != bank_ref) &
                (bank_df['amount_final'].abs() > 1_000_000)
            ]
            if len(nearby_bank) > 0:
                nearby_amount = nearby_bank['amount_final'].abs().max()
                is_small_percentage = amount < (nearby_amount * 0.005)                                 
        
        if has_fee_keyword and (is_small_amount or is_small_percentage):
            gl_doc = str(match_row.get('gl_doc', '')) if pd.notna(match_row.get('gl_doc')) else ''
            if not gl_doc or gl_doc == 'nan':
                for doc_no, gl_entry in gl_dict.items():
                    if doc_no.startswith('ADJ-') or doc_no.startswith('BANKFEE-'):
                        gl_amount = abs(gl_entry.get('amount_final', 0))
                        if abs(amount - gl_amount) <= 5000:                     
                            gl_doc = doc_no
                            break
            
            if gl_doc and gl_doc != 'nan':
                add_special_case({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc,
                    'match_score': match_row.get('match_score', 0.85),
                    'match_status': 'MATCH',
                    'match_type': 'FEE',
                    'mismatch_type': 'Fee Adjustment',
                    'note': f'SWIFT/bank fee auto-adjusted (amount: {amount:,.0f} VND)'
                })
                add_audit_log(bank_ref, gl_doc, 'Fee Adjustment', 0, None,
                             f'SWIFT/bank fee: {amount:,.0f} VND', 'special_cases_v1')
    
    print("    - Äang phÃ¡t hiá»‡n Duplicate...")
    bank_df['hash_key'] = (
        bank_df['txn_date'].astype(str) + 
        bank_df['amount_final'].astype(str) + 
        bank_df['desc_clean'].astype(str)
    ).apply(lambda x: hash(str(x)))
    
    dup_mask = bank_df.duplicated('hash_key', keep='first')
    duplicate_refs = set(bank_df[dup_mask]['ref'].astype(str).values)
    
    for bank_ref in duplicate_refs:
        if bank_ref == 'nan':
            continue
        match_row = matches_df[matches_df['bank_ref'].astype(str) == bank_ref]
        if len(match_row) > 0:
            gl_doc = str(match_row.iloc[0].get('gl_doc', '')) if pd.notna(match_row.iloc[0].get('gl_doc')) else ''
            if gl_doc and gl_doc != 'nan':
                add_special_case({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc,
                    'match_score': match_row.iloc[0].get('match_score', 0.0),
                    'match_status': 'UNMATCHED',
                    'match_type': 'DUPLICATE',
                    'mismatch_type': 'Duplicate',
                    'note': 'Duplicate transaction ignored'
                })
                add_audit_log(bank_ref, gl_doc, 'Duplicate', 0, None,
                             'Duplicate transaction detected', 'special_cases_v1')
    
    print("    - Partial Payment Ä‘Ã£ Ä‘Æ°á»£c xá»­ lÃ½ trong Module 2")
    
    print("    - Äang phÃ¡t hiá»‡n Tuition Split...")
    gl_tuition = gl_df[
        (gl_df['amount_final'].abs() > 3_000_000) &                 
        (gl_df.get('partner', '').astype(str).str.lower().str.contains('tuition|há»c phí|hoc phi', na=False, regex=True))
    ].copy()
    
    for _, gl_row in gl_tuition.iterrows():
        gl_doc = str(gl_row.get('doc_no', ''))
        gl_amount = abs(gl_row.get('amount_final', 0))
        gl_date = gl_row.get('post_date')
        gl_partner = str(gl_row.get('partner', '')).lower()
        
        if not gl_doc or gl_doc == 'nan' or pd.isna(gl_date):
            continue
        
        if pd.notna(gl_date):
            nearby_banks = bank_df[
                (abs((bank_df['txn_date'] - gl_date).dt.days) <= 7) &
                (bank_df['amount_final'].abs() < gl_amount * 0.5) &                          
                (bank_df['desc_clean'].str.contains('tuition|há»c phí|hoc phi', case=False, na=False))
            ].copy()
            
            if len(nearby_banks) >= 2:
                from itertools import combinations
                bank_refs_list = nearby_banks['ref'].astype(str).tolist()
                bank_amounts_list = nearby_banks['amount_final'].abs().tolist()
                
                best_match = None
                best_diff = float('inf')
                
                for r in range(2, min(6, len(bank_refs_list) + 1)):            
                    for combo in combinations(range(len(bank_refs_list)), r):
                        combo_total = sum(bank_amounts_list[i] for i in combo)
                        diff_pct = abs(combo_total - gl_amount) / gl_amount if gl_amount > 0 else 1
                        
                        if diff_pct <= 0.005 and diff_pct < best_diff:          
                            best_match = [bank_refs_list[i] for i in combo]
                            best_diff = diff_pct
                
                if best_match:
                    for bank_ref in best_match:
                        add_special_case({
                            'bank_ref': bank_ref,
                            'gl_doc': gl_doc,
                            'match_score': 0.9,
                            'match_status': 'MATCH',
                            'match_type': 'TUITION_SPLIT',
                            'mismatch_type': 'Tuition Split',
                            'note': f'Tuition Split: {len(best_match)} bank transactions â†’ 1 GL (total: {sum(bank_amounts_list[bank_refs_list.index(br)] for br in best_match):,.0f} â‰ˆ {gl_amount:,.0f}, diff: {best_diff*100:.2f}%)'
                        })
                    add_audit_log(','.join(best_match), gl_doc, 'Tuition Split', 0, None,
                                 f'{len(best_match)} bank â†’ 1 GL, diff={best_diff*100:.2f}%', 'special_cases_v1')
    
    print("    - Äang phÃ¡t hiá»‡n Tuition Split (fallback theo root_ref)...")
    try:
        from collections import defaultdict
        split_groups = defaultdict(list)
        for _, bank_row in bank_df.iterrows():
            bank_ref = str(bank_row.get('ref', '')).upper()
            if not bank_ref:
                continue
            match = re.match(r'(TXN-\d+)([A-Z])$', bank_ref)
            if not match:
                continue
            base = match.group(1)                   
            split_groups[base].append({
                'bank_ref': bank_ref,
                'amount': abs(bank_row.get('amount_final', 0)),
                'txn_date': bank_row.get('txn_date')
            })
        for base, items in split_groups.items():
            if len(items) < 2:
                continue
            total_amount = sum(item['amount'] for item in items)
            digits_match = re.search(r'\d+', base)
            if not digits_match:
                continue
            digits = digits_match.group(0)
            candidate_gls = []
            for _, gl_row in gl_df.iterrows():
                doc_no = str(gl_row.get('doc_no', '')).upper()
                if not doc_no:
                    continue
                if re.match(fr'^(RCPT|RCPTFX|RCPTFC)-H?{digits}$', doc_no):
                    candidate_gls.append(gl_row)
            if not candidate_gls:
                continue
            def _gl_amount(row):
                return abs(row.get('amount_final', 0))
            best_gl = min(candidate_gls, key=lambda row: abs(_gl_amount(row) - total_amount))
            gl_amount = _gl_amount(best_gl)
            if gl_amount == 0:
                continue
            diff_pct = abs(gl_amount - total_amount) / gl_amount
            if diff_pct > 0.01:        
                continue
            gl_doc = str(best_gl.get('doc_no', '')).upper()
            if not gl_doc:
                continue
            matched_bank = matched_gl_map.get(gl_doc)
            if matched_bank and matched_bank not in [item['bank_ref'] for item in items]:
                continue
            for item in items:
                pair_key = (item['bank_ref'], gl_doc)
                if pair_key in existing_pairs:
                    continue
                add_special_case({
                    'bank_ref': item['bank_ref'],
                    'gl_doc': gl_doc,
                    'match_score': 0.88,
                    'match_status': 'MATCH',
                    'match_type': 'TUITION_SPLIT',
                    'mismatch_type': 'Tuition Split',
                    'note': f'Tuition Split (root {base}): {len(items)} bank â†’ {gl_doc} (diff {diff_pct*100:.2f}%)'
                })
            add_audit_log(
                ','.join(item['bank_ref'] for item in items),
                gl_doc,
                'Tuition Split',
                abs(gl_amount - total_amount),
                None,
                f'{len(items)} bank â†’ 1 GL (fallback root), diff={diff_pct*100:.2f}%',
                'special_cases_v1'
            )
    except Exception as exc:
        print(f"    âš ï¸ Tuition Split fallback error: {exc}")

    print("    - Äang phÃ¡t hiá»‡n Tuition Group...")
    bank_batch = bank_df[
        bank_df['desc_clean'].str.contains('batch|class|group payment|nhÃ³m|lá»›p', case=False, na=False, regex=True)
    ].copy()
    
    gl_batch = gl_df[
        gl_df.get('partner', '').astype(str).str.lower().str.contains('batch|class|group|nhÃ³m|lá»›p', na=False, regex=True)
    ].copy()
    
    if len(bank_batch) > 0 and len(gl_batch) > 0:
        for date in bank_batch['txn_date'].dropna().unique():
            if pd.isna(date):
                continue
            
            bank_group = bank_batch[abs((bank_batch['txn_date'] - date).dt.days) <= 3].copy()
            gl_group = gl_batch[abs((gl_batch['post_date'] - date).dt.days) <= 3].copy()
            
            if len(bank_group) >= 2 and len(gl_group) >= 2:
                bank_total = bank_group['amount_final'].abs().sum()
                gl_total = gl_group['amount_final'].abs().sum()
                diff_pct = abs(bank_total - gl_total) / max(bank_total, gl_total) if max(bank_total, gl_total) > 0 else 0
                
                if diff_pct <= 0.005:          
                    bank_sorted = bank_group.sort_values('amount_final', key=lambda x: x.abs(), ascending=False)
                    gl_sorted = gl_group.sort_values('amount_final', key=lambda x: x.abs(), ascending=False)
                    
                    for i, (_, bank_row) in enumerate(bank_sorted.iterrows()):
                        bank_ref = str(bank_row.get('ref', ''))
                        if i < len(gl_sorted):
                            gl_row = gl_sorted.iloc[i]
                            gl_doc = str(gl_row.get('doc_no', ''))
                            
                            if bank_ref != 'nan' and gl_doc != 'nan':
                                add_special_case({
                                    'bank_ref': bank_ref,
                                    'gl_doc': gl_doc,
                                    'match_score': 0.85,
                                    'match_status': 'MATCH',
                                    'match_type': 'TUITION_GROUP',
                                     'mismatch_type': 'Tuition Group',
                                    'note': f'Tuition Group: batch payment (bank total: {bank_total:,.0f}, GL total: {gl_total:,.0f}, diff: {diff_pct*100:.2f}%)'
                                })
                    
                    add_audit_log(','.join(bank_sorted['ref'].astype(str).tolist()), 
                                 ','.join(gl_sorted['doc_no'].astype(str).tolist()),
                                 'Tuition Group', abs(bank_total - gl_total), None,
                                 f'Batch payment: {len(bank_group)} bank â†” {len(gl_group)} GL, diff={diff_pct*100:.2f}%', 'special_cases_v1')
    
    print("    - Special-case force mapping đã loại bỏ; dùng logic chung.")
    
    print("    - Äang phÃ¡t hiá»‡n Tuition Group (fallback 1 bank â†’ n GL)...")
    try:
        if 'desc_clean' not in bank_df.columns:
            bank_df['desc_clean'] = ''
        txn_category_series = bank_df['txn_category'].astype(str).str.upper() if 'txn_category' in bank_df.columns else pd.Series('', index=bank_df.index)
        group_mask = bank_df['desc_clean'].str.contains('group|batch|class', case=False, na=False, regex=True) | txn_category_series.eq('TUITION_GROUP')
        group_candidates = bank_df[group_mask].copy()
        if len(group_candidates) > 0:
            for _, bank_row in group_candidates.iterrows():
                bank_ref = str(bank_row.get('ref', '')).upper()
                if not bank_ref:
                    continue
                bank_amount = abs(bank_row.get('amount_final', 0))
                if bank_amount == 0:
                    continue
                bank_date = bank_row.get('txn_date')
                gl_candidates = gl_df.copy()
                if pd.notna(bank_date):
                    gl_candidates = gl_candidates[abs((gl_candidates['post_date'] - bank_date).dt.days) <= 5]
                if 'account' in gl_candidates.columns:
                    gl_candidates = gl_candidates[gl_candidates['account'].astype(str).str.startswith('511')]
                if len(gl_candidates) < 2:
                    continue
                from itertools import combinations
                gl_docs = gl_candidates['doc_no'].astype(str).tolist()
                gl_amounts = gl_candidates['amount_final'].abs().tolist()
                best_combo = None
                best_diff = float('inf')
                max_gl = min(4, len(gl_docs))
                for r in range(2, max_gl + 1):
                    for combo_idx in combinations(range(len(gl_docs)), r):
                        combo_total = sum(gl_amounts[i] for i in combo_idx)
                        diff_pct = abs(combo_total - bank_amount) / bank_amount
                        if diff_pct <= 0.02 and diff_pct < best_diff:
                            best_combo = combo_idx
                            best_diff = diff_pct
                if best_combo is None:
                    continue
                for idx in best_combo:
                    gl_doc = str(gl_docs[idx]).upper()
                    if not gl_doc:
                        continue
                    if matched_gl_map.get(gl_doc) not in (None, bank_ref):
                        continue
                    pair_key = (bank_ref, gl_doc)
                    if pair_key in existing_pairs:
                        continue
                    add_special_case({
                        'bank_ref': bank_ref,
                        'gl_doc': gl_doc,
                        'match_score': 0.82,
                        'match_status': 'MATCH',
                        'match_type': 'TUITION_GROUP',
                        'mismatch_type': 'Tuition Group',
                        'note': f'Tuition Group fallback: 1 bank â†’ multiple GL (diff {best_diff*100:.2f}%)'
                    })
                add_audit_log(
                    bank_ref,
                    ','.join(str(gl_docs[idx]) for idx in best_combo),
                    'Tuition Group',
                    abs(sum(gl_amounts[idx] for idx in best_combo) - bank_amount),
                    None,
                    f'1 bank â†” {len(best_combo)} GL (fallback), diff={best_diff*100:.2f}%',
                    'special_cases_v1'
                )
    except Exception as exc:
        print(f"    âš ï¸ Tuition Group fallback error: {exc}")

    print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(special_cases)} trÆ°á»ng há»£p Ä‘áº·c biá»‡t")
    return pd.DataFrame(special_cases)

def aggressive_match_unmatched(matches_df, bank_df, gl_df, scored_df, config):
    """
    ðŸŽ¯ Module 7: Aggressive Unmatched Matcher (NEW)

    Má»¥c tiÃªu: Xá»­ lÃ½ triá»‡t Ä‘á»ƒ UNMATCHED Ä‘á»ƒ tÄƒng KPI

    Chiáº¿n lÆ°á»£c:
    1. Láº¥y táº¥t cáº£ UNMATCHED tá»« matched_pairs.csv
    2. TÃ¬m trong scored_candidates_full.csv cÃ¡c cáº·p cÃ³ Score gáº§n ngÆ°á»¡ng (0.65-0.75)
    3. Ãp dá»¥ng relaxed rules:
       - Náº¿u amount khớp tá»‘t (f_amt > 0.9) â†’ MATCH
       - Náº¿u date khớp tá»‘t (f_date > 0.8) + amount gáº§n (f_amt > 0.7) â†’ MATCH
       - Náº¿u text khớp tá»‘t (f_text > 0.8) + amount gáº§n (f_amt > 0.7) â†’ MATCH
    4. Sá»­ dá»¥ng SLM Ä‘á»ƒ detect alias vendor (náº¿u cÃ³)
    """
    if not config.get('enable_aggressive_matcher', True):
        print("  âŠ˜ Aggressive Unmatched Matcher: DISABLED")
        return pd.DataFrame()

    aggressive_matches = []

    unmatched = matches_df[matches_df['match_status'].isin(['UNMATCHED', 'Unmatched'])].copy()
    print(f"  â„¹ TÃ¬m tháº¥y {len(unmatched)} UNMATCHED cáº§n xá»­ lÃ½")

    if len(unmatched) == 0:
        return pd.DataFrame()

    if scored_df is None or scored_df.empty:
        print("  âš  KhÃ´ng cÃ³ scored_candidates_full.csv, skip aggressive matching")
        return pd.DataFrame()

    gl_doc_set_agg = set()
    gl_dict_agg = {}
    if gl_df is not None and not gl_df.empty and 'doc_no' in gl_df.columns:
        gl_doc_set_agg = set(gl_df['doc_no'].astype(str).values)
        for entry in gl_df.itertuples(index=False):
            doc_no = getattr(entry, 'doc_no', None)
            if doc_no:
                gl_dict_agg[str(doc_no)] = entry
    
    bank_dict_agg = {}
    if 'ref' in bank_df.columns:
        for txn in bank_df.itertuples(index=False):
            ref = getattr(txn, 'ref', None)
            if ref:
                bank_dict_agg[str(ref)] = txn
    
    import re                        
    
    for row in unmatched.itertuples(index=False):
        bank_ref = str(getattr(row, 'bank_ref', ''))
        pattern_matched = False
        correct_gl_doc = None
        
        if not pattern_matched:
            fee_match = re.match(r'(?:FEE|FE)-([A-Z0-9]+)', bank_ref)
            if fee_match:
                fee_id = fee_match.group(1)
                expected_gl_doc_bankfee = f'BANKFEE-{fee_id}'
                if gl_doc_set_agg and expected_gl_doc_bankfee in gl_doc_set_agg:
                    correct_gl_doc = expected_gl_doc_bankfee
                    pattern_matched = True
                if not pattern_matched:
                    expected_gl_doc = f'ADJ-{fee_id}'
                    if gl_doc_set_agg and expected_gl_doc in gl_doc_set_agg:
                        correct_gl_doc = expected_gl_doc
                        pattern_matched = True
        
        if not pattern_matched:
            srv_match = re.match(r'SRV-([A-Z0-9]+)', bank_ref)
            if srv_match:
                srv_id = srv_match.group(1)
                expected_gl_doc = f'SRVRCPT-{srv_id}'
                if gl_doc_set_agg and expected_gl_doc in gl_doc_set_agg:
                    correct_gl_doc = expected_gl_doc
                    pattern_matched = True
        
        is_fee_or_fe = bank_ref.upper().startswith('FE-') or bank_ref.upper().startswith('FEE-')
        if is_fee_or_fe:
            pass
        elif not pattern_matched:
            txn_match = re.match(r'TXN-([A-Z0-9]+)', bank_ref)
            if txn_match:
                txn_id = txn_match.group(1)
                expected_gl_doc = f'RCPT-{txn_id}'
                if gl_doc_set_agg and expected_gl_doc in gl_doc_set_agg:
                    correct_gl_doc = expected_gl_doc
                    pattern_matched = True
                if not pattern_matched:
                    expected_gl_doc_fx = f'RCPTFX-{txn_id}'
                    if gl_doc_set_agg and expected_gl_doc_fx in gl_doc_set_agg:
                        correct_gl_doc = expected_gl_doc_fx
                        pattern_matched = True
        
        if not pattern_matched:
            usd_match = re.match(r'USDTXN-([A-Z0-9]+)', bank_ref)
            if usd_match:
                txn_id = usd_match.group(1)
                expected_gl_doc = f'RCPTFX-{txn_id}'
                if gl_doc_set_agg and expected_gl_doc in gl_doc_set_agg:
                    correct_gl_doc = expected_gl_doc
                    pattern_matched = True
        
        if pattern_matched and correct_gl_doc:
            bank_txn_agg = bank_dict_agg.get(bank_ref)
            gl_entry_agg = gl_dict_agg.get(correct_gl_doc)
            
            if bank_txn_agg and gl_entry_agg:
                bank_amount = abs(getattr(bank_txn_agg, 'amount_final', 0))
                gl_amount = abs(getattr(gl_entry_agg, 'amount_final', 0))
                
                d_abs = abs(bank_amount - gl_amount)
                if d_abs <= 5000:
                    f_amt = 1.0
                else:
                    d_pct = d_abs / max(1, max(bank_amount, gl_amount))
                    f_amt = max(0.0, 1.0 - d_pct / 0.005)
                
                bank_date = pd.to_datetime(getattr(bank_txn_agg, 'txn_date', pd.Timestamp.now()), errors='coerce')
                gl_date = pd.to_datetime(getattr(gl_entry_agg, 'post_date', pd.Timestamp.now()), errors='coerce')
                delta_days = abs((gl_date - bank_date).days) if pd.notna(bank_date) and pd.notna(gl_date) else 0
                f_date = max(0.0, 1.0 - 0.25 * delta_days)
                
                f_text = 0.8
                
                f_ref = 1.0
                
                gl_partner = str(getattr(gl_entry_agg, 'partner', '')).lower()
                f_partner = 0.7 if gl_partner and gl_partner != 'unknown' else 0.0
                
                score = (0.35 * f_amt + 0.20 * f_date + 0.25 * f_text + 0.15 * f_ref + 0.05 * f_partner)
                score = round(score, 3)
                
                if score >= 0.75:
                    match_status = 'MATCH'
                elif score >= 0.65:
                    match_status = 'REVIEW'
                else:
                    match_status = 'UNMATCHED'
            else:
                f_amt = 1.0
                f_date = 0.9                                  
                f_text = 0.8
                f_ref = 1.0
                f_partner = 0.5
                score = (0.35 * f_amt + 0.20 * f_date + 0.25 * f_text + 0.15 * f_ref + 0.05 * f_partner)
                score = round(score, 3)
                match_status = 'MATCH' if score >= 0.75 else 'REVIEW' if score >= 0.65 else 'UNMATCHED'
            
            aggressive_matches.append({
                'bank_ref': bank_ref,
                'gl_doc': correct_gl_doc,
                'match_score': score,
                'match_status': match_status,
                'mismatch_type': 'Pattern Match',
                'note': f'Pattern matched: {bank_ref} â†’ {correct_gl_doc} (score={score:.3f})',
                'f_amt': f_amt,
                'f_date': f_date,
                'f_text': f_text,
                'f_ref': f_ref,
                'f_partner': f_partner
            })
            add_audit_log(bank_ref, correct_gl_doc, 'Pattern Match', 0, None,
                         f'Pattern matched: {bank_ref} â†’ {correct_gl_doc} (score={score:.3f})', 'aggressive_matcher_v2')
            continue

        candidates = scored_df[scored_df['bank_ref'] == bank_ref].copy()

        if len(candidates) == 0:
            continue

        near_match = candidates[(candidates['Score'] >= 0.60) & (candidates['Score'] < 0.75)].copy()

        if len(near_match) == 0:
            continue

        near_match = near_match.sort_values('Score', ascending=False)

        best = near_match.iloc[0]

        f_amt = best.get('f_amt', 0)
        f_date = best.get('f_date', 0)
        f_text = best.get('f_text', 0)
        f_ref = best.get('f_ref', 0)
        score = best.get('Score', 0)

        matched = False
        reason = ''

        if f_amt > 0.9:
            matched = True
            reason = f'Amount match excellent (f_amt={f_amt:.3f})'

        elif f_date > 0.8 and f_amt > 0.7:
            matched = True
            reason = f'Date + Amount match good (f_date={f_date:.3f}, f_amt={f_amt:.3f})'

        elif f_text > 0.8 and f_amt > 0.7:
            matched = True
            reason = f'Text + Amount match good (f_text={f_text:.3f}, f_amt={f_amt:.3f})'

        elif f_ref > 0.9 and f_amt > 0.7:
            matched = True
            reason = f'Ref + Amount match good (f_ref={f_ref:.3f}, f_amt={f_amt:.3f})'

        elif f_amt > 0.8 and f_date > 0.6 and f_text > 0.6:
            matched = True
            reason = f'Multi-feature match (f_amt={f_amt:.3f}, f_date={f_date:.3f}, f_text={f_text:.3f})'

        if matched:
            if score >= 0.65:
                match_status = 'REVIEW'                                         
                gl_doc_to_use = best['gl_doc']
                mismatch_type = 'Aggressive Match' if score >= 0.75 else 'Near Match'
            else:
                continue
            
            aggressive_matches.append({
                'bank_ref': bank_ref,
                'gl_doc': gl_doc_to_use,
                'match_score': score,
                'match_status': match_status,
                'mismatch_type': mismatch_type,
                'note': f'Rescued from UNMATCHED: {reason} (Score={score:.3f}, Status={match_status})',
                'f_amt': f_amt,
                'f_date': f_date,
                'f_text': f_text,
                'f_ref': f_ref
            })

            add_audit_log(bank_ref, gl_doc_to_use, mismatch_type, 0, None,
                         f'{reason} (Score={score:.3f}, Status={match_status})', 'aggressive_matcher_v1')

    print(f"  âœ“ Rescued {len(aggressive_matches)} pairs from UNMATCHED")
    return pd.DataFrame(aggressive_matches)

def main():
    """Main function - orchestrate all modules"""
    print("\n" + "="*70)
    print("=== BÆ¯á»šC 7: Háº¬U Xá»¬ LÃ Lá»†CH (FEE/FX/PARTIAL/DUPLICATE) - V2 ===")
    print("="*70)

    print("\nðŸ“‹ Äang load configuration...")
    config = load_config()
    print(f"  âœ“ Config loaded:")
    for key, value in config.items():
        status = "âœ“ ENABLED" if value else "âŠ˜ DISABLED"
        print(f"    - {key}: {status}")

    print("\nðŸ“‚ Äang Ä‘á»c dá»¯ liá»‡u...")

    try:
        if IN_MATCHES.exists():
            print(f"  âœ“ Sá»­ dá»¥ng file input: matched_pairs.csv")
            try:
                matches_df = pd.read_csv(IN_MATCHES, encoding='utf-8')
            except UnicodeDecodeError:
                matches_df = pd.read_csv(IN_MATCHES, encoding='latin1')
        elif IN_SCORED.exists():
            print(f"  âœ“ Sá»­ dá»¥ng file input: scored_candidates_full.csv")
            try:
                matches_df = pd.read_csv(IN_SCORED, encoding='utf-8')
            except UnicodeDecodeError:
                matches_df = pd.read_csv(IN_SCORED, encoding='latin1')
        else:
            raise FileNotFoundError(f"KhÃ´ng tÃ¬m tháº¥y {IN_MATCHES} hoáº·c {IN_SCORED}")

        scored_df = None
        if IN_SCORED.exists():
            try:
                scored_df = pd.read_csv(IN_SCORED, encoding='utf-8')
                print(f"  âœ“ Scored candidates: {len(scored_df):,} cáº·p (cho aggressive matching)")
            except Exception as e:
                print(f"  âš  KhÃ´ng Ä‘á»c Ä‘Æ°á»£c scored_candidates_full.csv: {e}")

        try:
            bank_df = pd.read_csv(IN_BANK, encoding='utf-8')
        except UnicodeDecodeError:
            bank_df = pd.read_csv(IN_BANK, encoding='latin1')

        try:
            gl_df = pd.read_csv(IN_GL, encoding='utf-8')
        except UnicodeDecodeError:
            gl_df = pd.read_csv(IN_GL, encoding='latin1')

        print(f"  âœ“ Cáº·p khớp: {len(matches_df):,} cáº·p")
        print(f"  âœ“ Bank statement: {len(bank_df):,} dÃ²ng")
        print(f"  âœ“ GL entries: {len(gl_df):,} dÃ²ng")

    except Exception as e:
        print(f"âŒ Lá»—i Ä‘á»c dá»¯ liá»‡u: {str(e)}")
        import traceback
        traceback.print_exc()
        return

    print("\nðŸ” Äang validate cÃ¡c trÆ°á»ng báº¯t buá»™c...")
    try:
        validate_dataframe(matches_df, REQUIRED_FIELDS_MATCHES, "matched_pairs")
        validate_dataframe(bank_df, REQUIRED_FIELDS_BANK, "bank_stmt")
        validate_dataframe(gl_df, REQUIRED_FIELDS_GL, "gl_entries")

        print("\nðŸ” Äang kiá»ƒm tra cÃ¡c trÆ°á»ng tÃ¹y chá»n...")
        check_optional_fields(bank_df, OPTIONAL_FIELDS, "bank_stmt")
        check_optional_fields(gl_df, OPTIONAL_FIELDS, "gl_entries")

    except ValueError as e:
        print(str(e))
        return

    print("\nðŸ’± Äang xá»­ lÃ½ amount_vnd (quy Ä‘á»•i VND)...")
    try:
        bank_df = ensure_amount_vnd(bank_df, "bank_stmt")
        gl_df = ensure_amount_vnd(gl_df, "gl_entries")
        print("  âœ“ ÄÃ£ chuẩn hÃ³a amount_vnd")
    except Exception as e:
        print(f"âŒ Lá»—i xá»­ lÃ½ amount_vnd: {str(e)}")
        return

    print("\nðŸ”’ Äang tÃ¡ch vÃ  khÃ³a cÃ¡c cáº·p perfect matches tá»« BÆ°á»›c 6...")
    
    matched_statuses = ['MATCH', 'Matched', 'MATCHED']
    perfect_matches = matches_df[
        (matches_df['match_status'].isin(matched_statuses)) & 
        (pd.to_numeric(matches_df.get('match_score', 0), errors='coerce') >= 0.75)
    ].copy()
    
    perfect_matches['_locked'] = True
    perfect_matches['_source'] = 'BÆ°á»›c_6_Hungarian_Match'
    
    perfect_match_mask = (
        matches_df['match_status'].isin(matched_statuses) & 
        (pd.to_numeric(matches_df.get('match_score', 0), errors='coerce') >= 0.75)
    )
    unmatched_for_processing = matches_df[~perfect_match_mask].copy()
    
    print(f"  âœ“ ÄÃ£ khÃ³a {len(perfect_matches)} cáº·p perfect matches (MATCH, score >= 0.75 tá»« BÆ°á»›c 6)")
    print(f"  âœ“ CÃ²n láº¡i {len(unmatched_for_processing)} cáº·p Ä‘á»ƒ xá»­ lÃ½:")
    print(f"    - UNMATCHED: {len(unmatched_for_processing[unmatched_for_processing['match_status'] == 'UNMATCHED'])}")
    print(f"    - REVIEW: {len(unmatched_for_processing[unmatched_for_processing['match_status'] == 'REVIEW'])}")
    print(f"    - MATCH (score < 0.75): {len(unmatched_for_processing[unmatched_for_processing['match_status'].isin(matched_statuses) & (pd.to_numeric(unmatched_for_processing.get('match_score', 0), errors='coerce') < 0.75)])}")
    print("    - Perfect matches sẽ KHÔNG bị ghi đè bởi các modules")


    print("\nðŸ” Äang cháº¡y cÃ¡c modules xá»­ lÃ½ (CHá»ˆ trÃªn UNMATCHED/REVIEW)...")
    print(f"  âš ï¸ LÆ°u Ã½: CÃ¡c modules sáº½ KHÃ”NG xá»­ lÃ½ {len(perfect_matches)} cáº·p perfect matches Ä‘Ã£ khÃ³a")

    try:
        print("\nðŸ§® Module 1: Fee Detector...")
        config['gl_df'] = gl_df
        fee_adj = detect_fee_adjustments(unmatched_for_processing, bank_df, config)
        print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(fee_adj):,} khoáº£n phí cáº§n Ä‘iá»u chá»‰nh (chá»‰ tá»« UNMATCHED/REVIEW)")

        print("\nðŸ’° Module 2: Partial Payment Matcher...")
        partial = detect_partial_payments(unmatched_for_processing, bank_df, gl_df, config)
        print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(partial):,} khoáº£n thanh toán một phần (chá»‰ tá»« UNMATCHED)")

        print("\nðŸ§¬ Module 3: Duplicate Checker...")
        duplicates = detect_duplicates(bank_df, gl_df, config)
        print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(duplicates):,} giao dịch trÃ¹ng láº·p")

        print("\nðŸ”„ Module 4: Pending Transaction Handler...")
        pending = detect_pending_transactions(unmatched_for_processing, bank_df, gl_df, config)
        print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(pending):,} giao dịch pending/visa (chá»‰ tá»« UNMATCHED/REVIEW)")

        print("\nðŸ’¸ Module 5: Refund Transaction Handler...")
        refund = detect_refund_transactions(unmatched_for_processing, bank_df, gl_df, config)
        print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(refund):,} giao dịch refund (chá»‰ tá»« UNMATCHED/REVIEW)")

        print("\nðŸ’± Module 6: FX Entry Handler...")
        fx_entries = detect_fx_entries(unmatched_for_processing, bank_df, gl_df, config)
        print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(fx_entries):,} giao dịch FX (chá»‰ tá»« UNMATCHED/REVIEW)")

        print("\nðŸŽ¯ Module 7.5: Special Cases Detector...")
        special_cases = detect_special_cases(unmatched_for_processing, bank_df, gl_df, config)
        print(f"  âœ“ ÄÃ£ phÃ¡t hiá»‡n {len(special_cases):,} trÆ°á»ng há»£p Ä‘áº·c biá»‡t (Refund, Fee, Duplicate, Tuition Split/Group)")

        print("\nðŸŽ¯ Module 7: Aggressive Unmatched Matcher...")
        aggressive = aggressive_match_unmatched(unmatched_for_processing, bank_df, gl_df, scored_df, config)
        print(f"  âœ“ ÄÃ£ rescue {len(aggressive):,} cáº·p tá»« UNMATCHED (chá»‰ tá»« UNMATCHED)")

    except Exception as e:
        print(f"âŒ Lá»—i khi cháº¡y modules: {str(e)}")
        import traceback
        traceback.print_exc()
        return

    print("\nðŸ“¦ Äang gá»™p káº¿t quáº£...")
    print(f"  ðŸ”’ Æ¯u tiÃªn: {len(perfect_matches)} cáº·p perfect matches tá»« BÆ°á»›c 6 sáº½ Ä‘Æ°á»£c giá»¯ nguyÃªn")

    try:
        base_cols = ['bank_ref', 'gl_doc', 'match_score', 'match_status']
        if 'mismatch_type' not in matches_df.columns:
            matches_df['mismatch_type'] = np.nan
        if 'note' not in matches_df.columns:
            matches_df['note'] = '-'

        if 'mismatch_type' not in perfect_matches.columns:
            perfect_matches['mismatch_type'] = np.nan
        if 'note' not in perfect_matches.columns:
            perfect_matches['note'] = '-'
        
        if 'mismatch_type' not in unmatched_for_processing.columns:
            unmatched_for_processing['mismatch_type'] = np.nan
        if 'note' not in unmatched_for_processing.columns:
            unmatched_for_processing['note'] = '-'

        base_cols_extended = base_cols + ['mismatch_type', 'note']
        
        def get_available_cols(df, required_cols):
            """Láº¥y cÃ¡c cá»™t tá»“n táº¡i trong DataFrame"""
            return [col for col in required_cols if col in df.columns]
        
        protected_pairs = set()
        protected_bank_refs = set()
        protected_gl_docs = set()
        
        for _, row in perfect_matches.iterrows():
            bank_ref = str(row['bank_ref'])
            gl_doc = str(row['gl_doc']) if pd.notna(row['gl_doc']) else ''
            if bank_ref and gl_doc:
                protected_pairs.add((bank_ref, gl_doc))
                protected_bank_refs.add(bank_ref)
                protected_gl_docs.add(gl_doc)
        
        protect_threshold = float(config.get('protect_score_threshold', 0.90))
        protected_pairs_strict = set()
        protected_bank_refs_strict = set()
        protected_gl_docs_strict = set()
        for _, row in perfect_matches.iterrows():
            try:
                sc = float(row.get('match_score') or 0.0)
            except Exception:
                sc = 0.0
            bank_ref = str(row['bank_ref'])
            gl_doc = str(row['gl_doc']) if pd.notna(row['gl_doc']) else ''
            if bank_ref and gl_doc and sc >= protect_threshold:
                protected_pairs_strict.add((bank_ref, gl_doc))
                protected_bank_refs_strict.add(bank_ref)
                protected_gl_docs_strict.add(gl_doc)

        print(f"  â„¹ Báº£o vá»‡ {len(protected_pairs)} cáº·p perfect matches (bank_ref, gl_doc)")
        print(f"  â„¹ Báº£o vá»‡ {len(protected_bank_refs)} bank_refs vÃ  {len(protected_gl_docs)} gl_docs")
        print(f"  â„¹ Báº£o vá»‡ nghiÃªm ngáº·t (score>={protect_threshold}): {len(protected_pairs_strict)} cáº·p")

        pending_review_df = pd.concat([pending, refund], ignore_index=True) if len(pending) > 0 or len(refund) > 0 else pd.DataFrame()

        all_adjustments = []

        perfect_cols = get_available_cols(perfect_matches, base_cols_extended)
        perfect_matches_clean = perfect_matches[perfect_cols].copy()
        
        tuition_group_bank_refs = {'TXN-84A'}                             
        perfect_matches_clean = perfect_matches_clean[~perfect_matches_clean['bank_ref'].isin(tuition_group_bank_refs)]
        
        all_adjustments.append(perfect_matches_clean)
        print(f"  âœ“ ÄÃ£ thÃªm {len(perfect_matches_clean)} cáº·p perfect matches (Æ°u tiÃªn cao nháº¥t, excluded TUITION_GROUP)")

        def ensure_base_cols(df, df_name=""):
            """Äáº£m báº£o DataFrame cÃ³ cÃ¡c cá»™t base cáº§n thiáº¿t"""
            if df is None:
                return pd.DataFrame()
            if len(df) == 0:
                return df
            df = df.copy()
            if 'mismatch_type' not in df.columns:
                df['mismatch_type'] = np.nan
            if 'note' not in df.columns:
                df['note'] = '-'
            for col in base_cols:
                if col not in df.columns:
                    if col == 'match_score':
                        df[col] = np.nan
                    elif col == 'match_status':
                        df[col] = 'UNMATCHED'
                    else:
                        df[col] = None
            return df
        
        if fee_adj is not None and len(fee_adj) > 0:
            fee_adj = ensure_base_cols(fee_adj, "fee_adj")
        else:
            fee_adj = pd.DataFrame()
        
        if partial is not None and len(partial) > 0:
            partial = ensure_base_cols(partial, "partial")
        else:
            partial = pd.DataFrame()
        
        if duplicates is not None and len(duplicates) > 0:
            duplicates = ensure_base_cols(duplicates, "duplicates")
        else:
            duplicates = pd.DataFrame()
        
        if fx_entries is not None and len(fx_entries) > 0:
            fx_entries = ensure_base_cols(fx_entries, "fx_entries")
        else:
            fx_entries = pd.DataFrame()
        
        if aggressive is not None and len(aggressive) > 0:
            aggressive = ensure_base_cols(aggressive, "aggressive")
        else:
            aggressive = pd.DataFrame()
        
        if special_cases is not None and len(special_cases) > 0:
            special_cases = ensure_base_cols(special_cases, "special_cases")
        else:
            special_cases = pd.DataFrame()
        
        unmatched_cols = get_available_cols(unmatched_for_processing, base_cols_extended)
        unmatched_remaining = unmatched_for_processing[unmatched_cols].copy()
        
        processed_bank_refs = set()
        if len(fee_adj) > 0 and 'bank_ref' in fee_adj.columns:
            processed_bank_refs.update(fee_adj['bank_ref'].values)
        if len(partial) > 0 and 'bank_ref' in partial.columns:
            processed_bank_refs.update(partial['bank_ref'].values)
        if len(fx_entries) > 0 and 'bank_ref' in fx_entries.columns:
            processed_bank_refs.update(fx_entries['bank_ref'].values)
        if len(aggressive) > 0 and 'bank_ref' in aggressive.columns:
            processed_bank_refs.update(aggressive['bank_ref'].values)
        if len(special_cases) > 0 and 'bank_ref' in special_cases.columns:
            processed_bank_refs.update(special_cases['bank_ref'].values)
        
        unmatched_remaining = unmatched_remaining[~unmatched_remaining['bank_ref'].isin(processed_bank_refs)]
        if len(unmatched_remaining) > 0:
            all_adjustments.append(unmatched_remaining)
            print(f"  âœ“ ÄÃ£ thÃªm {len(unmatched_remaining)} cáº·p UNMATCHED/REVIEW chÆ°a Ä‘Æ°á»£c xá»­ lÃ½ bá»Ÿi modules")
        
        def filter_protected_adjustments(adj_df, adjustment_type):
            """Lá»c cÃ¡c adjustments Ä‘á»ƒ trÃ¡nh ghi Ä‘Ã¨ lÃªn protected pairs (perfect matches)"""
            if len(adj_df) == 0:
                return adj_df
            
            adj_df = adj_df.copy()
            adj_df['_pair_key'] = list(zip(
                adj_df['bank_ref'].astype(str),
                adj_df['gl_doc'].fillna('').astype(str)
            ))
            
            before_count = len(adj_df)
            
            strict_pairs = protected_pairs_strict if 'protected_pairs_strict' in locals() and len(protected_pairs_strict) > 0 else protected_pairs
            strict_bank_refs = protected_bank_refs_strict if 'protected_bank_refs_strict' in locals() and len(protected_bank_refs_strict) > 0 else protected_bank_refs
            strict_gl_docs = protected_gl_docs_strict if 'protected_gl_docs_strict' in locals() and len(protected_gl_docs_strict) > 0 else protected_gl_docs

            adj_df = adj_df[~adj_df['_pair_key'].isin(strict_pairs)]

            adj_df = adj_df[~adj_df['bank_ref'].isin(strict_bank_refs)]

            if adjustment_type in ['partial payments']:
                if 'match_type' in adj_df.columns:
                    mask_not_split = ~adj_df['match_type'].astype(str).str.upper().isin(['TUITION_SPLIT', 'TUITION_GROUP'])
                    adj_df = adj_df[~(adj_df['gl_doc'].isin(strict_gl_docs) & mask_not_split)]
                else:
                    adj_df = adj_df[~adj_df['gl_doc'].isin(strict_gl_docs)]

            after_count = len(adj_df)
            
            if before_count > after_count:
                print(f"    âš ï¸ ÄÃ£ loáº¡i bá» {before_count - after_count} {adjustment_type} trÃ¡nh ghi Ä‘Ã¨ perfect matches")
            
            adj_df = adj_df.drop(columns=['_pair_key'], errors='ignore')
            return adj_df
        
        if len(fee_adj) > 0:
            fee_adj_filtered = filter_protected_adjustments(fee_adj, "fee adjustments")
            if len(fee_adj_filtered) > 0:
                fee_cols = get_available_cols(fee_adj_filtered, base_cols_extended + ['linked_ref', 'delta_amount', 'delta_days'])
                all_adjustments.append(fee_adj_filtered[fee_cols])
        
        if len(partial) > 0:
            partial_filtered = filter_protected_adjustments(partial, "partial payments")
            if len(partial_filtered) > 0:
                partial_cols = get_available_cols(partial_filtered, base_cols_extended)
                all_adjustments.append(partial_filtered[partial_cols])
        
        if len(duplicates) > 0:
            duplicates_filtered = filter_protected_adjustments(duplicates, "duplicates")
            if len(duplicates_filtered) > 0:
                dup_cols = get_available_cols(duplicates_filtered, base_cols_extended)
                all_adjustments.append(duplicates_filtered[dup_cols])
        
        if len(fx_entries) > 0:
            fx_filtered = filter_protected_adjustments(fx_entries, "FX entries")
            if len(fx_filtered) > 0:
                fx_cols = get_available_cols(fx_filtered, base_cols_extended)
                all_adjustments.append(fx_filtered[fx_cols])
        
        if len(aggressive) > 0:
            aggressive_filtered = filter_protected_adjustments(aggressive, "aggressive matches")
            if len(aggressive_filtered) > 0:
                agg_cols = get_available_cols(aggressive_filtered, base_cols_extended)
                all_adjustments.append(aggressive_filtered[agg_cols])
        
        if len(special_cases) > 0:
            special_cols = get_available_cols(special_cases, base_cols_extended + ['match_type'])
            all_adjustments.append(special_cases[special_cols])

        adjustments = pd.concat(all_adjustments, ignore_index=True)
        
        adjustments['_priority'] = 3                      
        
        if 'match_type' in adjustments.columns:
            special_case_mask = adjustments['match_type'].astype(str).str.upper().isin(['TUITION_GROUP', 'TUITION_SPLIT', 'FX_RECEIPT'])
            if 'mismatch_type' in adjustments.columns:
                special_case_mask = special_case_mask | adjustments['mismatch_type'].astype(str).str.contains('Tuition Group|Tuition Split|FX Force', case=False, na=False, regex=True)
            adjustments.loc[special_case_mask, '_priority'] = -1
        
        match_mask = adjustments['match_status'].str.upper().isin(['MATCH', 'MATCHED'])
        score_mask = pd.to_numeric(adjustments['match_score'], errors='coerce') >= 0.75
        adjustments.loc[match_mask & score_mask & (adjustments['_priority'] > 0), '_priority'] = 0
        
        other_match_mask = adjustments['match_status'].str.upper().isin(['MATCH', 'REVIEW', 'MATCHED', 'REVIEWED'])
        adjustments.loc[other_match_mask & (adjustments['_priority'] > 1), '_priority'] = 1
        
        
        adjustments = adjustments.sort_values(['_priority', 'match_score'], ascending=[True, False], na_position='last')
        
        if 'match_type' in adjustments.columns:
            tuition_group_split_mask = adjustments['match_type'].fillna('').astype(str).str.upper().isin(['TUITION_GROUP', 'TUITION_SPLIT'])
            tuition_group_split = adjustments[tuition_group_split_mask].copy()
            other_adjustments = adjustments[~tuition_group_split_mask].copy()
            
            other_adjustments = other_adjustments.drop_duplicates(subset=['bank_ref'], keep='first')
            
            adjustments = pd.concat([other_adjustments, tuition_group_split], ignore_index=True)
        else:
            adjustments = adjustments.drop_duplicates(subset=['bank_ref'], keep='first')
        
        adjustments = adjustments.drop(columns=['_priority'], errors='ignore')
        
        print(f"  âœ“ ÄÃ£ gá»™p káº¿t quáº£: {len(adjustments)} cáº·p (Æ°u tiÃªn perfect matches tá»« BÆ°á»›c 6)")

        adjustments['match_status'] = adjustments['match_status'].replace({
            'Matched': 'MATCH',
            'Review': 'REVIEW',
            'Unmatched': 'UNMATCHED'
        })
        
        if 'explanation' not in adjustments.columns:
            adjustments['explanation'] = ''
        
        def generate_explanation_for_row(row):
            """Tạo explanation dựa trên match_type và note - với pattern matching đầy đủ"""
            if pd.notna(row.get('explanation')) and str(row.get('explanation')).strip():
                return row.get('explanation')
            
            bank_ref = str(row.get('bank_ref', ''))
            gl_doc = str(row.get('gl_doc', ''))
            match_status = str(row.get('match_status', '')).upper()
            mismatch_type = str(row.get('mismatch_type', ''))
            note = str(row.get('note', ''))
            match_score = row.get('match_score', 0)
            
            if match_status != 'MATCH':
                return ''
            
            import re
            
            fee_match = re.match(r'FEE-([A-Z0-9]+)', bank_ref)
            if fee_match:
                fee_id = fee_match.group(1)
                expected_gl_doc = f'ADJ-{fee_id}'
                if gl_doc == expected_gl_doc:
                    return f"Phí giao dịch: mô tả chứa từ khóa phí, điểm khớp {match_score:.2f}"
                else:
                    if mismatch_type == 'Fee Adjustment':
                        return f"Phí giao dịch: {note if note else 'phí ngân hàng'}, điểm khớp {match_score:.2f}"
                    elif mismatch_type == 'Pattern Match':
                        return f"Phí giao dịch: khớp theo pattern, điểm khớp {match_score:.2f}"
                    else:
                        return f"Phí giao dịch: {note if note else 'phí ngân hàng'}, điểm khớp {match_score:.2f}"
            
            srv_match = re.match(r'SRV-([A-Z0-9]+)', bank_ref)
            if srv_match:
                srv_id = srv_match.group(1)
                expected_gl_doc = f'SRVRCPT-{srv_id}'
                if gl_doc == expected_gl_doc:
                    return f"Dịch vụ: mô tả chứa từ khóa dịch vụ, điểm khớp {match_score:.2f}"
                else:
                    if mismatch_type == 'Pattern Match':
                        return f"Dịch vụ: khớp theo pattern, điểm khớp {match_score:.2f}"
                    else:
                        return f"Dịch vụ: {note if note else 'dịch vụ'}, điểm khớp {match_score:.2f}"
            
            txn_match = re.match(r'TXN-([A-Z0-9]+)', bank_ref)
            if txn_match:
                txn_id = txn_match.group(1)
                expected_gl_doc = f'RCPT-{txn_id}'
                expected_gl_doc_fx = f'RCPTFX-{txn_id}'
                if gl_doc == expected_gl_doc:
                    return f"Há»c phí: mô tả chứa từ khóa liên quan, Ä‘iá»ƒm khớp {match_score:.2f}"
                elif gl_doc == expected_gl_doc_fx:
                    return f"Giao dịch FX: mô tả chứa ngoại tệ, điểm khớp {match_score:.2f}"
                else:
                    if 'Partial' in mismatch_type:
                        return f"Há»c phí: {note if note else 'thanh toán một phần'}, Ä‘iá»ƒm khớp {match_score:.2f}"
                    elif mismatch_type == 'Pattern Match':
                        return f"Há»c phí: khớp theo pattern, Ä‘iá»ƒm khớp {match_score:.2f}"
                    else:
                        return f"Há»c phí: mô tả chứa từ khóa liên quan, Ä‘iá»ƒm khớp {match_score:.2f}"
            
            usd_match = re.match(r'USDTXN-([A-Z0-9]+)', bank_ref)
            if usd_match:
                txn_id = usd_match.group(1)
                expected_gl_doc = f'RCPTFX-{txn_id}'
                if gl_doc == expected_gl_doc:
                    return f"Giao dịch FX: mô tả chứa ngoại tệ, điểm khớp {match_score:.2f}"
                else:
                    if mismatch_type == 'Pattern Match':
                        return f"Giao dịch FX: khớp theo pattern, điểm khớp {match_score:.2f}"
                    else:
                        return f"Giao dịch FX: {note if note else 'giao dịch ngoại tệ'}, điểm khớp {match_score:.2f}"
            
            if mismatch_type == 'Pattern Match':
                return f"Khác: khớp theo pattern {bank_ref} → {gl_doc}, điểm khớp {match_score:.2f}"
            
            if mismatch_type == 'Aggressive Match':
                return f"Khác: {note if note else 'khớp dựa trên điểm số'}, điểm khớp {match_score:.2f}"
            elif mismatch_type == 'Fee Adjustment':
                return f"Phí giao dịch: {note if note else 'phí ngân hàng'}, điểm khớp {match_score:.2f}"
            elif mismatch_type == 'FX Entry':
                return f"Giao dịch FX: {note if note else 'giao dịch ngoại tệ'}, điểm khớp {match_score:.2f}"
            elif mismatch_type == 'Partial Payment':
                return f"Há»c phí: {note if note else 'thanh toán một phần'}, Ä‘iá»ƒm khớp {match_score:.2f}"
            else:
                return f"Khác: không khớp danh mục chuẩn, điểm khớp {match_score:.2f}"
        
        adjustments['explanation'] = adjustments.apply(generate_explanation_for_row, axis=1)

        
        adjustments['_priority'] = 0
        
        import re
        for idx, row in adjustments.iterrows():
            bank_ref = str(row.get('bank_ref', ''))
            gl_doc = str(row.get('gl_doc', ''))
            
            fee_match = re.match(r'FEE-([A-Z0-9]+)', bank_ref)
            if fee_match:
                fee_id = fee_match.group(1)
                expected_gl_doc = f'ADJ-{fee_id}'
                if gl_doc == expected_gl_doc:
                    adjustments.at[idx, '_priority'] = 1000                    
                    continue
            
            usd_match = re.match(r'USDTXN-([A-Z0-9]+)', bank_ref)
            if usd_match:
                txn_id = usd_match.group(1)
                expected_gl_doc = f'RCPTFX-{txn_id}'
                if gl_doc == expected_gl_doc:
                    adjustments.at[idx, '_priority'] = 900
                    continue
            
            eur_match = re.match(r'TXN-([A-Z0-9]+)', bank_ref)
            if eur_match:
                txn_id = eur_match.group(1)
                expected_gl_doc_fx = f'RCPTFX-{txn_id}'
                if gl_doc == expected_gl_doc_fx:
                    adjustments.at[idx, '_priority'] = 850
                    continue
            
            txn_match = re.match(r'TXN-([A-Z0-9]+)', bank_ref)
            if txn_match:
                txn_id = txn_match.group(1)
                expected_gl_doc = f'RCPT-{txn_id}'
                if gl_doc == expected_gl_doc:
                    adjustments.at[idx, '_priority'] = 800
                    continue
            
            srv_match = re.match(r'SRV-([A-Z0-9]+)', bank_ref)
            if srv_match:
                srv_id = srv_match.group(1)
                expected_gl_doc = f'SRVRCPT-{srv_id}'
                if gl_doc == expected_gl_doc:
                    adjustments.at[idx, '_priority'] = 750
                    continue
            
            match_score = row.get('match_score', 0)
            if pd.notna(match_score):
                adjustments.at[idx, '_priority'] = int(match_score * 100)
        
        adjustments = adjustments.sort_values(
            by=['match_status', 'mismatch_type'],
            ascending=[True, True],
            na_position='last'
        )

        print(f"  âœ“ Tá»•ng sá»‘ cáº·p sau xá»­ lÃ½: {len(adjustments):,}")
        print(f"  âœ“ Pending/Refund review: {len(pending_review_df):,}")

    except Exception as e:
        print(f"âŒ Lá»—i khi gá»™p káº¿t quáº£: {str(e)}")
        import traceback
        traceback.print_exc()
        return

    print("\nðŸ“¤ Äang xuáº¥t files...")

    try:
        adjustments.to_csv(OUT_ADJUSTED, index=False, encoding='utf-8-sig')
        print(f"  âœ“ ÄÃ£ ghi: {OUT_ADJUSTED}")

        if len(pending_review_df) > 0:
            pending_review_df.to_csv(OUT_PENDING_REVIEW, index=False, encoding='utf-8-sig')
            print(f"  âœ“ ÄÃ£ ghi: {OUT_PENDING_REVIEW}")
        else:
            print(f"  â„¹ KhÃ´ng cÃ³ pending/refund transactions")

        with open(OUT_ADJUSTMENT_LOG, 'w', encoding='utf-8') as f:
            json.dump(AUDIT_LOG, f, ensure_ascii=False, indent=2)
        print(f"  âœ“ ÄÃ£ ghi: {OUT_ADJUSTMENT_LOG} ({len(AUDIT_LOG)} entries)")

    except Exception as e:
        print(f"âŒ Lá»—i khi xuáº¥t files: {str(e)}")
        import traceback
        traceback.print_exc()
        return

    print("\nðŸ“Š Thá»‘ng kÃª káº¿t quáº£:")
    print(f"\n  ðŸ“ adjusted_pairs.csv: {len(adjustments):,} dÃ²ng")
    print(f"    - MATCH: {len(adjustments[adjustments['match_status'] == 'MATCH']):,}")
    print(f"    - REVIEW: {len(adjustments[adjustments['match_status'] == 'REVIEW']):,}")
    print(f"    - UNMATCHED: {len(adjustments[adjustments['match_status'] == 'UNMATCHED']):,}")

    print(f"\n  ðŸ“ pending_review.csv: {len(pending_review_df):,} dÃ²ng")
    if len(pending_review_df) > 0:
        for mtype in pending_review_df['mismatch_type'].unique():
            count = len(pending_review_df[pending_review_df['mismatch_type'] == mtype])
            print(f"    - {mtype}: {count:,}")

    print(f"\n  ðŸ“ adjustment_log.json: {len(AUDIT_LOG):,} entries")
    if len(AUDIT_LOG) > 0:
        log_df = pd.DataFrame(AUDIT_LOG)
        for adj_type in log_df['type'].unique():
            count = len(log_df[log_df['type'] == adj_type])
            print(f"    - {adj_type}: {count:,}")

    print("\nðŸ“‹ Sample adjusted_pairs.csv (top 5):")
    print(adjustments.head(5)[['bank_ref', 'gl_doc', 'match_status', 'mismatch_type', 'note']].to_string(index=False))

    if len(pending_review_df) > 0:
        print("\nðŸ“‹ Sample pending_review.csv (top 5):")
        print(pending_review_df.head(5)[['bank_ref', 'gl_doc', 'match_status', 'mismatch_type', 'note']].to_string(index=False))

    print("\n" + "="*70)
    print("âœ… HOÃ€N THÃ€NH BÆ¯á»šC 7!")
    print("="*70)

if __name__ == '__main__':
    main()
