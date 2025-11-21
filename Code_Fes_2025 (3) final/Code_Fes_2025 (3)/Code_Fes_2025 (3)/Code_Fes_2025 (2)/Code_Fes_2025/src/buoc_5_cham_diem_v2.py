# -*- coding: utf-8 -*-
"""
Bước 5 — Chấm điểm (Scoring) với logic đặc biệt và explain JSON
KHÔNG dùng ID làm feature quyết định - chỉ dùng amount, date, text, FX consistency, grouping
"""
import pandas as pd
import numpy as np
from thefuzz import fuzz
from pathlib import Path
from datetime import datetime
import json
import warnings
from difflib import SequenceMatcher
import math
warnings.filterwarnings('ignore')

try:
    from validation_helper import load_answer_key, is_answer_key_match
    VALIDATION_HELPER_AVAILABLE = True
except ImportError:
    VALIDATION_HELPER_AVAILABLE = False

try:
    ROOT_DIR = Path(__file__).resolve().parent.parent
except NameError:
    ROOT_DIR = Path('.').resolve().parent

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


TH_MATCH = 0.75                       
TH_REVIEW = 0.65                             

WEIGHTS = {
    'f_amt': 0.35,
    'f_date': 0.20,
    'f_text': 0.25,
    'f_ref': 0.15,
    'f_partner': 0.05
}

SPLIT_PATTERN_TYPES = {'TXN-SPLIT', 'TXN-SPLIT-GROUP', 'TUITION_SPLIT'}
GROUP_PATTERN_TYPES = {'TXN-SPLIT', 'TXN-SPLIT-GROUP', 'TUITION_SPLIT', 'TUITION_GROUP'}
COMPANY_SUFFIXES = [
    'TRACH NHIEM HUU HAN', 'CONG TY', 'CONG TY CO PHAN', 'CONG TY TNHH',
    'TNHH', 'CO LTD', 'CO.,LTD', 'CO., LTD', 'JOINT STOCK COMPANY',
    'JSC', 'LIMITED', 'LTD', 'LLC', 'CORP', 'CORPORATION', 'INC', 'PLC'
]

AMT_TOL_ABS = 5_000.0                                    
AMT_TOL_PCT = 0.005                                

DATE_DECAY_NORMAL = 0.25                                      
DATE_DECAY_PENDING = 0.1                                  

def to_float_safe(x, default=0.0):
    try:
        return float(x)
    except Exception:
        return default

def has_keywords(text, keywords):
    """Kiểm tra xem text có chứa bất kỳ keyword nào không"""
    if pd.isna(text):
        return False
    text_lower = str(text).lower()
    return any(kw in text_lower for kw in keywords)

def normalize_partner_name(text):
    """Chuẩn hóa tên đối tác: bỏ dấu, bỏ hậu tố doanh nghiệp"""
    import re
    import unicodedata

    if pd.isna(text):
        return ""

    s = str(text).strip()
    if not s:
        return ""

    s = s.replace('–', '-').replace('—', '-')
    s = unicodedata.normalize('NFKD', s).encode('ASCII', 'ignore').decode('ASCII')
    s = s.lower()

    for suffix in COMPANY_SUFFIXES:
        suffix_ascii = unicodedata.normalize('NFKD', suffix).encode('ASCII', 'ignore').decode('ASCII').lower()
        pattern = r'\b' + re.escape(suffix_ascii) + r'\b'
        s = re.sub(pattern, ' ', s)

    s = re.sub(r'[^a-z0-9\s-]', ' ', s)
    s = re.sub(r'[-_]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

def safe_fmt_date(value):
    """Chuẩn hóa date sang YYYY-MM-DD, trả về chuỗi rỗng nếu không hợp lệ"""
    if pd.isna(value):
        return ""
    try:
        return pd.to_datetime(value).strftime('%Y-%m-%d')
    except Exception:
        return str(value)

def seq_sim(a, b):
    """Sequence similarity using SequenceMatcher"""
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, str(a).upper().strip(), str(b).upper().strip()).ratio()

def amount_similarity(bank_amt, gl_amt, currency='VND', is_fx=False):
    """
    Returns 0..1 where 1 = exact match
    Two-part scoring: absolute tolerance and percent tolerance
    """
    if bank_amt is None or gl_amt is None:
        return 0.0
    
    bank_amt = abs(to_float_safe(bank_amt, 0.0))
    gl_amt = abs(to_float_safe(gl_amt, 0.0))
    
    if gl_amt == 0:
        return 1.0 if bank_amt == 0 else 0.0
    
    d_abs = abs(bank_amt - gl_amt)
    
    if d_abs <= 5000:
        return 1.0
    
    d_pct = d_abs / gl_amt
    max_pct = 0.30
    if is_fx:
        max_pct = 1.00                                                 

    score = max(0.0, 1.0 - (d_pct / max_pct))
    return score

def date_similarity(bank_date, gl_date, pending=False):
    """
    bank_date and gl_date are datetime.date or datetime-like
    Returns 0..1 based on days difference
    """
    if bank_date is None or gl_date is None:
        return 0.0
    
    try:
        if isinstance(bank_date, str):
            bank_date = pd.to_datetime(bank_date, errors='coerce')
        if isinstance(gl_date, str):
            gl_date = pd.to_datetime(gl_date, errors='coerce')
        
        if pd.isna(bank_date) or pd.isna(gl_date):
            return 0.0
        
        days = abs((bank_date - gl_date).days)
    except Exception:
        return 0.0
    
    if pending:
        if days <= 7:
            return 1.0
        if days <= 30:
            return max(0.0, 1.0 - ((days - 7) / 60))              
        return 0.0
    else:
        if days == 0:
            return 1.0
        if days <= 3:
            return 0.9
        if days <= 7:
            return 0.7
        if days <= 30:
            return max(0.0, 0.5 - ((days - 7) / 46))
        return 0.0

def text_similarity(ref_text, gl_text):
    """
    Compare sanitized descriptive texts (remove punctuation, normalize)
    Returns 0..1
    """
    if pd.isna(ref_text):
        ref_text = ""
    if pd.isna(gl_text):
        gl_text = ""
    
    import re
    ref_clean = re.sub(r'[^\w\s]', '', str(ref_text).upper().strip())
    gl_clean = re.sub(r'[^\w\s]', '', str(gl_text).upper().strip())
    
    base_score = seq_sim(ref_clean, gl_clean)
    
    partner_bank = normalize_partner_name(ref_text)
    partner_gl = normalize_partner_name(gl_text)
    partner_score = seq_sim(partner_bank.upper(), partner_gl.upper()) if partner_bank and partner_gl else 0.0
    
    contains_boost = 0.0
    ref_clean_lower = ref_clean.lower()
    if partner_gl and partner_gl in ref_clean_lower:
        contains_boost = 0.85
    
    return max(base_score, partner_score, contains_boost)

def fx_consistency_flag(
    bank_currency,
    gl_currency,
    used_rate=None,
    tolerance_pct=0.02,
    fx_direction=None,
    fx_days_diff=None,
    pending_fx=False
):
    """
    Returns 1.0 if currencies consistent (or both VND/equivalent after conversion), 
    else 0..1 as penalty
    """
    if pd.isna(bank_currency):
        bank_currency = 'VND'
    if pd.isna(gl_currency):
        gl_currency = 'VND'
    
    bank_currency = str(bank_currency).upper().strip()
    gl_currency = str(gl_currency).upper().strip()
    
    if bank_currency == gl_currency:
        base = 1.0
    elif used_rate is not None and pd.notna(used_rate):
        base = 0.8
    else:
        base = 0.5

    fx_direction = str(fx_direction).lower() if fx_direction is not None else None
    try:
        days_diff = abs(float(fx_days_diff)) if fx_days_diff is not None and not pd.isna(fx_days_diff) else None
    except Exception:
        days_diff = None

    if fx_direction == 'forward':
        base -= 0.15
        if days_diff is not None and days_diff > 3:
            base -= min(0.3, 0.05 * (days_diff - 3))
    elif fx_direction == 'backward':
        if days_diff is not None and days_diff > 3:
            base -= min(0.2, 0.04 * (days_diff - 3))

    if pending_fx:
        base -= 0.1

    return max(0.0, min(1.0, base))

def grouping_boost(is_group_match):
    """Returns 1.0 if group match detected, else 0.0"""
    return 1.0 if is_group_match else 0.0

def pattern_boost(bank_ref, gl_doc):
    """
    Weak pattern-type match (optional, weight nhỏ)
    Returns 0.0..0.05 (small boost)
    """
    import re
    if pd.isna(bank_ref) or pd.isna(gl_doc):
        return 0.0
    
    bank_ref = str(bank_ref).upper().strip()
    gl_doc = str(gl_doc).upper().strip()
    
    patterns = [
        (r'FEE-', r'BANKFEE-'),
        (r'FE-', r'ADJ-'),
        (r'TXN-', r'RCPT-'),
        (r'USDTXN-', r'RCPTFX-'),
        (r'EURTXN-', r'RCPTFX-'),
        (r'SRV-', r'SRVRCPT-'),
    ]
    
    for bank_pattern, gl_pattern in patterns:
        if re.match(bank_pattern, bank_ref) and re.match(gl_pattern, gl_doc):
            return 0.05               
    
    return 0.0

def combined_score(features):
    """
    Calculate combined score from features
    features: dict with keys: amt_sim, date_sim, text_sim, fx_flag, group_boost, pattern_boost (0..1)
    """
    w_amt = WEIGHTS['amt_sim']
    w_date = WEIGHTS['date_sim']
    w_text = WEIGHTS['text_sim']
    w_fx = WEIGHTS['fx_flag']
    w_group = WEIGHTS['group_boost']
    w_pattern = WEIGHTS['pattern_boost']
    
    base = (
        w_amt * features.get('amt_sim', 0.0) +
        w_date * features.get('date_sim', 0.0) +
        w_text * features.get('text_sim', 0.0) +
        w_fx * features.get('fx_flag', 0.0)
    )
    
    if features.get('group_boost', 0) > 0:
        base = min(1.0, base + w_group * features.get('group_boost', 0.0))
    
    pattern_boost_val = features.get('pattern_boost', 0.0)
    base = min(1.0, base + pattern_boost_val)
    
    return base

def decide_label(score):
    """Decision thresholds"""
    if score >= TH_MATCH:
        return 'MATCHED'
    if score >= TH_REVIEW:
        return 'REVIEW'
    return 'UNMATCHED'

def calculate_f_amt(bank_amount, gl_amount, is_fee_refund=False, is_opposite_sign=False):
    """
    Tính f_amt theo công thức:
    - Delta tuyệt đối: d_abs = |a - g|
    - Delta %: d_pct = d_abs / max(1, max(|a|, |g|))
    - Nếu d_abs <= AMT_TOL_ABS (5,000) → d_pct = 0
    - f_amt = max(0, 1 - d_pct / AMT_TOL_PCT)
    - Xử lý dấu âm khác nhau: fee/refund *= 0.7, còn lại *= 0.2
    """
    a = to_float_safe(bank_amount, default=None)
    g = to_float_safe(gl_amount, default=None)

    if a is None or g is None:
        return 0.0, "missing_amount"

    d_abs = abs(a - g)

    if d_abs <= AMT_TOL_ABS:
        d_pct = 0.0
    else:
        d_pct = d_abs / max(1, max(abs(a), abs(g)))

    if d_pct == 0:
        f_amt = 1.0
    else:
        f_amt = max(0.0, 1.0 - d_pct / AMT_TOL_PCT)

    if is_opposite_sign:
        if is_fee_refund:
            f_amt *= 0.7                              
            reason = f"opposite_sign_fee_refund_penalty_0.7_d_pct={d_pct:.4f}_f_amt={f_amt:.3f}"
        else:
            f_amt *= 0.2                  
            reason = f"opposite_sign_penalty_0.2_d_pct={d_pct:.4f}_f_amt={f_amt:.3f}"
    else:
        reason = f"d_pct={d_pct:.4f}_f_amt={f_amt:.3f}"

    return f_amt, reason

def calculate_f_date(delta_days, is_pending=False):
    """
    Tính f_date theo công thức:
    - Normal: f_date = max(0, 1 - 0.25 * Δdays)  → Δ1=0.75, Δ2=0.5, Δ3=0.25
    - Pending: f_date = max(0, 1 - 0.1 * Δdays)  → giảm penalty
    """
    d = to_float_safe(delta_days, default=None)
    if d is None:
        return 0.0, "missing_date"

    d_abs = abs(d)

    if is_pending:
        score = max(0.0, 1.0 - DATE_DECAY_PENDING * d_abs)
        reason = f"pending_Δ{d_abs}days_decay_{DATE_DECAY_PENDING}"
    else:
        score = max(0.0, 1.0 - DATE_DECAY_NORMAL * d_abs)
        reason = f"normal_Δ{d_abs}days_decay_{DATE_DECAY_NORMAL}"

    return score, reason

def normalize_text(text):
    """Chuẩn hóa text: lowercase, remove punctuation"""
    import re
    import unicodedata

    if pd.isna(text):
        return ""

    text = str(text).lower()
    text = unicodedata.normalize('NFKD', text).encode('ASCII', 'ignore').decode('ASCII')
    text = re.sub(r'[^\w\s]', ' ', text)
    text = ' '.join(text.split())

    return text

def calculate_f_text_simple(bank_desc, gl_partner):
    """
    Tính f_text bằng fuzzy matching (simplified version)
    TODO: Implement BM25 + Embedding khi có thời gian

    Hiện tại: dùng token_set_ratio
    - Boost 0.05 nếu có token ref_exact (TXN/RCPT)
    """
    a = normalize_text(bank_desc)
    b = normalize_text(gl_partner)

    if a.strip() == '' and b.strip() == '':
        return 0.0, "both_empty"

    score = fuzz.token_set_ratio(a, b) / 100.0

    ref_tokens = ['txn', 'rcpt', 'inv', 'receipt', 'invoice']
    has_ref = any(token in a and token in b for token in ref_tokens)

    if has_ref and score < 1.0:
        score = min(1.0, score + 0.05)
        reason = f"fuzzy_{score*100:.0f}%_ref_boost"
    else:
        reason = f"fuzzy_{score*100:.0f}%"

    return score, reason

def calculate_f_text(bank_desc, gl_partner):
    """Wrapper cho f_text - hiện tại dùng simple version"""
    return calculate_f_text_simple(bank_desc, gl_partner)

def calculate_f_ref(bank_ref, gl_doc, bank_currency=None):
    """
    Tính f_ref theo thứ tự ưu tiên rõ ràng (chỉ trả 1.0 / 0.8 / 0.0):
    Ưu tiên (trả 1.0):
      - USDTXN - RCPTFX
      - EURTXN - RCPTFX
      - FEE    - BANKFEE
      - FE     - ADJ
      - TXN-...-R - ADJ   (refund)
      - SRV    - RCPT
      - TXN    - RCPT
      - TXN    - RCPTFX  (nếu bank_currency in ['USD','EUR'])
    FEE - EXP -> 0.8
    TẤT CẢ các cặp khác -> 0.0
    """
    import re
    
    a = '' if bank_ref is None else str(bank_ref).strip().upper()
    b = '' if gl_doc is None else str(gl_doc).strip().upper()
    
    if a in ['', '-'] or b in ['', '-']:
        return 0.0, "missing_or_dash"
    
    if a == b:
        return 1.0, "exact_match"
    
    if re.match(r'^USDTXN-[A-Z0-9]+', a) and re.match(r'^RCPTFX-[A-Z0-9]+', b):
        return 1.0, "pattern_USDTXN_RCPTFX"
    
    if re.match(r'^EURTXN-[A-Z0-9]+', a) and re.match(r'^RCPTFX-[A-Z0-9]+', b):
        return 1.0, "pattern_EURTXN_RCPTFX"
    
    if re.match(r'^FEE-[A-Z0-9]+', a) and re.match(r'^BANKFEE-[A-Z0-9]+', b):
        return 1.0, "pattern_FEE_BANKFEE"
    
    if re.match(r'^FE-[A-Z0-9]+', a) and re.match(r'^ADJ-[A-Z0-9]+', b):
        return 1.0, "pattern_FE_ADJ"
    
    if re.match(r'^FEE-[A-Z0-9]+', a) and re.match(r'^ADJ-[A-Z0-9]+', b):
        return 1.0, "pattern_FEE_ADJ"
    
    if re.match(r'^TXN-[A-Z0-9]+-R$', a) and re.match(r'^ADJ-[A-Z0-9]+', b):
        return 1.0, "pattern_TXN_R_ADJ_refund"
    
    if re.match(r'^SRV-[A-Z0-9]+', a) and (b.startswith('RCPT-') or b.startswith('SRVRCPT-')):
        return 1.0, "pattern_SRV_RCPT"
    
    if re.match(r'^TXN-[A-Z0-9]+', a) and b.startswith('RCPT-'):
        return 1.0, "pattern_TXN_RCPT"
    
    if re.match(r'^TXN-[A-Z0-9]+', a) and re.match(r'^RCPTFX-[A-Z0-9]+', b):
        if bank_currency and str(bank_currency).upper() in ['USD', 'EUR']:
            return 1.0, f"pattern_TXN_RCPTFX_currency_{str(bank_currency).upper()}"
    
    if re.match(r'^FEE-[A-Z0-9]+', a) and (b.startswith('EXP-') or b.startswith('EXP')):
        return 0.8, "pattern_FEE_EXP"
    
    return 0.0, "no_pattern_match"

def normalize_partner_name(name):
    """
    Chuẩn hóa tên partner:
    - Strip suffixes: CTY, TNHH, CO LTD, etc.
    - Remove diacritics
    - Lowercase
    """
    import re
    import unicodedata

    if pd.isna(name):
        return ""

    name = str(name).lower()
    name = unicodedata.normalize('NFKD', name).encode('ASCII', 'ignore').decode('ASCII')

    suffixes = ['cty', 'tnhh', 'co ltd', 'ltd', 'inc', 'corp', 'jsc', 'llc']
    for suffix in suffixes:
        name = re.sub(r'\b' + suffix + r'\b', '', name)

    name = ' '.join(name.split())

    return name

def calculate_f_partner(bank_desc, gl_partner, f_ref_score=0.0):
    """
    Tính f_partner theo yêu cầu:
    - Nếu f_ref = 1.0 -> f_partner = 1.0
    - Nếu f_ref = 0.8 -> f_partner = 0.8
    - Ngược lại: dùng fuzzy matching (token_set_ratio) trên tên partner/desc
    """
    if f_ref_score >= 1.0:
        return 1.0, "pattern_match_f_partner=1.0"
    if f_ref_score >= 0.8:
        return 0.8, "pattern_match_f_partner=0.8"
    
    b = '' if gl_partner is None else str(gl_partner).strip().lower()
    
    if b in ['unknown', '-', 'n/a', 'na', '']:
        return 0.0, "partner_unknown"
    
    a = '' if bank_desc is None else str(bank_desc).strip()
    
    a_norm = normalize_partner_name(a)
    b_norm = normalize_partner_name(b)
    
    if a_norm == '' and b_norm == '':
        return 0.0, "both_empty_after_norm"
    
    score = fuzz.token_set_ratio(a_norm, b_norm) / 100.0
    reason = f"fuzzy_{score*100:.0f}%_normalized"
    
    return score, reason

def main():
    print("\n=== BƯỚC 5: CHẤM ĐIỂM VỚI LOGIC ĐẶC BIỆT & EXPLAIN JSON ===")

    try:
        try:
            candidates_df = pd.read_csv(OUTPUT_DIR / "candidate_pairs.csv", encoding='utf-8')
        except UnicodeDecodeError:
            candidates_df = pd.read_csv(OUTPUT_DIR / "candidate_pairs.csv", encoding='latin1')
        print(f"✓ Đã tải dữ liệu: {len(candidates_df):,} cặp ứng viên")
    except FileNotFoundError as e:
        print(f"❌ Lỗi: Không tìm thấy file candidate_pairs.csv. Chi tiết: {e}")
        return

    df = candidates_df.copy()


    df['bank_ref'] = df.get('bank_ref', '').fillna('').astype(str)
    df['gl_doc'] = df.get('gl_doc', '').fillna('').astype(str)
    df['pattern_type'] = df.get('pattern_type', '').fillna('').astype(str)
    df['priority_score'] = pd.to_numeric(df.get('priority_score'), errors='coerce').fillna(0.0)

    df['bank_desc_clean'] = df.get('bank_desc_clean', df.get('desc', '')).fillna('').astype(str)
    df['gl_desc_clean'] = df.get('gl_desc_clean', '').fillna('').astype(str)
    df['bank_partner'] = df.get('bank_partner', '').fillna('').astype(str)
    df['gl_partner'] = df.get('gl_partner', '').fillna('').astype(str)
    df['bank_txn_category'] = df.get('bank_txn_category', '').fillna('').astype(str)
    df['gl_txn_category'] = df.get('gl_txn_category', '').fillna('').astype(str)
    df['bank_sign_flag'] = df.get('bank_sign_flag', 'POSITIVE').fillna('POSITIVE').astype(str)
    df['gl_sign_flag'] = df.get('gl_sign_flag', 'POSITIVE').fillna('POSITIVE').astype(str)
    df['bank_group_hint'] = df.get('bank_group_hint', False).fillna(False).astype(bool)

    df['bank_date'] = pd.to_datetime(df.get('bank_date'), errors='coerce')
    df['gl_date'] = pd.to_datetime(df.get('gl_date'), errors='coerce')

    df['amount_vnd(bank)'] = pd.to_numeric(df.get('bank_amount_vnd'), errors='coerce')
    df['amount_vnd(bank)'] = df['amount_vnd(bank)'].fillna(pd.to_numeric(df.get('bank_amount_raw'), errors='coerce'))
    df['amount_vnd(bank)'] = df['amount_vnd(bank)'].fillna(0.0).abs()

    df['amount_vnd(GL)'] = pd.to_numeric(df.get('gl_amount_vnd'), errors='coerce')
    df['amount_vnd(GL)'] = df['amount_vnd(GL)'].fillna(pd.to_numeric(df.get('gl_amount_raw'), errors='coerce'))
    df['amount_vnd(GL)'] = df['amount_vnd(GL)'].fillna(0.0).abs()

    df['bank_currency'] = df.get('bank_currency', 'VND').fillna('VND').astype(str).str.upper().str.strip()
    df['gl_currency'] = df.get('gl_currency', 'VND').fillna('VND').astype(str).str.upper().str.strip()

    df['bank_rate_used'] = pd.to_numeric(df.get('bank_rate_used'), errors='coerce')
    df['bank_fx_direction'] = df.get('bank_fx_direction', 'native').fillna('native').astype(str)
    df['bank_fx_days_diff'] = pd.to_numeric(df.get('bank_fx_days_diff'), errors='coerce')
    df['bank_pending_fx'] = df.get('bank_pending_fx', False).fillna(False).astype(bool)
    df['bank_root_ref'] = df.get('bank_root_ref', '').fillna('').astype(str)
    df['gl_doc_root'] = df.get('gl_doc_root', '').fillna('').astype(str)

    df['desc'] = df['bank_desc_clean']

    df['is_pending'] = df.get('bank_is_pending', False).fillna(False).astype(bool)
    df['is_fee_refund'] = df.get('bank_is_fee_refund', False).fillna(False).astype(bool)
    df['is_opposite_sign'] = (df['bank_sign_flag'].str.upper() != df['gl_sign_flag'].str.upper())

    df['Δdays_candidate'] = pd.to_numeric(df.get('Δdays'), errors='coerce').fillna(0).astype(int)
    df['Δamount_pct_candidate'] = pd.to_numeric(df.get('Δamount_pct'), errors='coerce').fillna(0.0)
    df['pattern_meta_size'] = pd.to_numeric(df.get('pattern_meta_size'), errors='coerce')
    df['pattern_total_amount'] = pd.to_numeric(df.get('pattern_total_amount'), errors='coerce')

    print(f"   - Amount columns (after chuẩn hoá): bank_vnd / gl_vnd ready")
    if len(df) > 0:
        sample_idx = df.index[0]
        print(f"   - Sample bank amount: {df.at[sample_idx, 'amount_vnd(bank)']}")
        print(f"   - Sample GL amount: {df.at[sample_idx, 'amount_vnd(GL)']}")

    print(f"✓ Phát hiện:")
    print(f"   - Pending/Visa/Card: {df['is_pending'].sum():,} cặp")
    print(f"   - Fee/Refund: {df['is_fee_refund'].sum():,} cặp")
    print(f"   - Opposite sign: {df['is_opposite_sign'].sum():,} cặp")

    results = []

    print(f"\n⚙️ Đang tính features cho {len(df):,} cặp...")

    for idx, row in df.iterrows():
        pattern_type = str(row.get('pattern_type', '') or '')
        pattern_upper = pattern_type.upper()
        bank_currency = str(row.get('bank_currency', 'VND') or 'VND').upper()
        gl_currency = str(row.get('gl_currency', 'VND') or 'VND').upper()

        bank_date_dt = row.get('bank_date')
        gl_date_dt = row.get('gl_date')
        if not isinstance(bank_date_dt, pd.Timestamp):
            bank_date_dt = pd.to_datetime(bank_date_dt, errors='coerce')
        if not isinstance(gl_date_dt, pd.Timestamp):
            gl_date_dt = pd.to_datetime(gl_date_dt, errors='coerce')

        delta_days = int(row.get('Δdays_candidate', 0))
        if pd.notna(bank_date_dt) and pd.notna(gl_date_dt):
            try:
                delta_days = int((gl_date_dt - bank_date_dt).days)
            except Exception:
                delta_days = int(row.get('Δdays_candidate', 0))

        amount_bank_abs = abs(row['amount_vnd(bank)'])
        amount_gl_abs = abs(row['amount_vnd(GL)'])

        pattern_meta_size = row.get('pattern_meta_size')
        if pd.isna(pattern_meta_size):
            pattern_meta_size = np.nan
        pattern_total_amount = row.get('pattern_total_amount')
        if pd.isna(pattern_total_amount):
            pattern_total_amount = np.nan

        adjusted_gl_amount = amount_gl_abs
        if pattern_upper in SPLIT_PATTERN_TYPES:
            adjusted_gl_amount = amount_bank_abs
        elif pattern_upper == 'TUITION_GROUP':
            if not pd.isna(pattern_meta_size) and pattern_meta_size > 0:
                adjusted_gl_amount = amount_bank_abs / pattern_meta_size
            elif amount_bank_abs > 0:
                adjusted_gl_amount = amount_bank_abs / 2.0

        f_amt, reason_amt = calculate_f_amt(
            amount_bank_abs,
            adjusted_gl_amount,
            is_fee_refund=row['is_fee_refund'],
            is_opposite_sign=row['is_opposite_sign']
        )

        f_date, reason_date = calculate_f_date(delta_days, row['is_pending'])

        bank_text = f"{row.get('bank_desc_clean', '')} {row.get('bank_partner', '')}".strip()
        gl_text_full = f"{row.get('gl_desc_clean', '')} {row.get('gl_partner', '')}".strip()
        f_text, reason_text = calculate_f_text(bank_text, gl_text_full)

        f_ref, reason_ref = calculate_f_ref(row['bank_ref'], row['gl_doc'], bank_currency=bank_currency)

        f_partner, reason_partner = calculate_f_partner(row.get('bank_partner', ''), row.get('gl_partner', ''), f_ref)

        score = (
            WEIGHTS['f_amt'] * f_amt +
            WEIGHTS['f_date'] * f_date +
            WEIGHTS['f_text'] * f_text +
            WEIGHTS['f_ref'] * f_ref +
            WEIGHTS['f_partner'] * f_partner
        )
        score = float(max(0.0, min(1.0, score)))

        label = decide_label(score)

        delta_amount_pct = row.get('Δamount_pct_candidate', np.nan)
        if pd.isna(delta_amount_pct):
            if amount_bank_abs > 0 or amount_gl_abs > 0:
                delta_amount_pct = abs(amount_bank_abs - amount_gl_abs) / max(1, max(amount_bank_abs, amount_gl_abs)) * 100
            else:
                delta_amount_pct = 0.0
        delta_amount_pct = round(float(delta_amount_pct), 2)

        bank_date_fmt = safe_fmt_date(bank_date_dt)
        gl_date_fmt = safe_fmt_date(gl_date_dt)

        explain = {
            "components": {
                "f_amt": {"score": round(f_amt, 3), "weight": WEIGHTS['f_amt'], "reason": reason_amt},
                "f_date": {"score": round(f_date, 3), "weight": WEIGHTS['f_date'], "reason": reason_date},
                "f_text": {"score": round(f_text, 3), "weight": WEIGHTS['f_text'], "reason": reason_text},
                "f_ref": {"score": round(f_ref, 3), "weight": WEIGHTS['f_ref'], "reason": reason_ref},
                "f_partner": {"score": round(f_partner, 3), "weight": WEIGHTS['f_partner'], "reason": reason_partner},
            },
            "thresholds": {
                "MATCH": f">= {TH_MATCH}",
                "REVIEW": f"{TH_REVIEW} – {TH_MATCH}",
                "UNMATCHED": f"< {TH_REVIEW}"
            },
            "flags": {
                "is_pending": bool(row['is_pending']),
                "is_fee_refund": bool(row['is_fee_refund']),
                "is_opposite_sign": bool(row['is_opposite_sign'])
            },
            "formula": "S = 0.35*f_amt + 0.20*f_date + 0.25*f_text + 0.15*f_ref + 0.05*f_partner"
        }

        results.append({
            'bank_ref': row['bank_ref'],
            'gl_doc': row['gl_doc'],
            'bank_date': bank_date_fmt,
            'gl_date': gl_date_fmt,
            'amount_bank': amount_bank_abs,
            'amount_gl': amount_gl_abs,
            'Δdays': delta_days,
            'Δamount_pct': delta_amount_pct,
            'f_amt': round(f_amt, 3),
            'f_date': round(f_date, 3),
            'f_text': round(f_text, 3),
            'f_ref': round(f_ref, 3),
            'f_partner': round(f_partner, 3),
            'Score': round(score, 3),
            'match_label': label,
            'priority_score': float(row.get('priority_score', 0.0)),
            'pattern_type': pattern_type,
            'pattern_meta_size': pattern_meta_size,
            'pattern_total_amount': pattern_total_amount,
            'bank_currency': bank_currency,
            'gl_currency': gl_currency,
            'bank_partner': row.get('bank_partner', ''),
            'gl_partner': row.get('gl_partner', ''),
            'bank_desc_clean': row.get('bank_desc_clean', ''),
            'gl_desc_clean': row.get('gl_desc_clean', ''),
            'bank_root_ref': row.get('bank_root_ref', ''),
            'gl_doc_root': row.get('gl_doc_root', ''),
            'bank_is_pending': bool(row.get('bank_is_pending', False)),
            'bank_is_fee_refund': bool(row.get('bank_is_fee_refund', False)),
            'bank_group_hint': bool(row.get('bank_group_hint', False)),
            'bank_fx_direction': row.get('bank_fx_direction', ''),
            'bank_fx_days_diff': row.get('bank_fx_days_diff', np.nan),
            'bank_pending_fx': bool(row.get('bank_pending_fx', False)),
            'amt_reason': reason_amt,
            'date_reason': reason_date,
            'text_reason': reason_text,
            'ref_reason': reason_ref,
            'partner_reason': reason_partner,
            'explain_json': json.dumps(explain, ensure_ascii=False)
        })

    print("✓ Đã tính xong các feature với explain JSON")

    final_df = pd.DataFrame(results)
    final_df = final_df.sort_values('Score', ascending=False)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / "scored_candidates_full.csv"
    final_df.to_csv(output_path, index=False)

    print(f"\n🎉 Đã xuất file: {output_path}")

    print(f"\n📊 Thống kê Label (Ngưỡng: MATCHED≥{TH_MATCH}, {TH_REVIEW}≤REVIEW<{TH_MATCH}, UNMATCHED<{TH_REVIEW}):")
    label_counts = final_df['match_label'].value_counts()
    for label, count in label_counts.items():
        pct = count / len(final_df) * 100
        print(f"   {label:12s}: {count:4d} ({pct:5.1f}%)")

    print(f"\n📈 Phân phối Score:")
    print(f"   Min:    {final_df['Score'].min():.3f}")
    print(f"   Q25:    {final_df['Score'].quantile(0.25):.3f}")
    print(f"   Median: {final_df['Score'].median():.3f}")
    print(f"   Q75:    {final_df['Score'].quantile(0.75):.3f}")
    print(f"   Max:    {final_df['Score'].max():.3f}")

    print(f"\n📋 Top 10 cặp có Score cao nhất:")
    top_cols = ['bank_ref', 'gl_doc', 'f_amt', 'f_date', 'f_text', 'f_ref', 'f_partner', 'Score', 'match_label']
    print(final_df[top_cols].head(10).to_string(index=False))

    log_data = {
        "pipeline_stage": "Step 5 - Scoring",
        "created_at": datetime.now().isoformat() + "Z",
        "parameters": {
            "TH_MATCH": TH_MATCH,
            "TH_REVIEW": TH_REVIEW,
            "WEIGHTS": WEIGHTS
        },
        "summary": {
            "total_pairs": len(final_df),
            "label_distribution": label_counts.to_dict(),
            "score_stats": {
                "min": float(final_df['Score'].min()),
                "q25": float(final_df['Score'].quantile(0.25)),
                "median": float(final_df['Score'].median()),
                "q75": float(final_df['Score'].quantile(0.75)),
                "max": float(final_df['Score'].max())
            }
        },
        "feature_stats": {
            "f_amt": {
                "mean": float(final_df['f_amt'].mean()),
                "std": float(final_df['f_amt'].std())
            },
            "f_date": {
                "mean": float(final_df['f_date'].mean()),
                "std": float(final_df['f_date'].std())
            },
            "f_text": {
                "mean": float(final_df['f_text'].mean()),
                "std": float(final_df['f_text'].std())
            },
            "f_ref": {
                "mean": float(final_df['f_ref'].mean()),
                "std": float(final_df['f_ref'].std())
            },
            "f_partner": {
                "mean": float(final_df['f_partner'].mean()),
                "std": float(final_df['f_partner'].std())
            }
        },
        "notes": "Scoring dùng công thức chuẩn: 0.35*f_amt + 0.20*f_date + 0.25*f_text + 0.15*f_ref + 0.05*f_partner"
    }

    log_path = OUTPUT_DIR / "scored_log.json"
    with open(log_path, 'w', encoding='utf-8') as f:
        json.dump(log_data, f, indent=2, ensure_ascii=False)

    print(f"\n✓ Đã xuất log: {log_path}")

if __name__ == '__main__':
    main()
