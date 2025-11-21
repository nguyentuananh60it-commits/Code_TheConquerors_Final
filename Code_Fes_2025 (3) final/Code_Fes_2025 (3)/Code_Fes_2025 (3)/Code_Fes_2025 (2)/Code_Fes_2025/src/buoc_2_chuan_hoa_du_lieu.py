# -*- coding: utf-8 -*-
"""
BƯỚC 2: CHUẨN HÓA MÔ TẢ & TRÍCH "REF"
(Đã sửa: loại bỏ format='mixed', transliteration trước khi lọc ký tự,
 sửa normalize_text để không vô tình loại bỏ chữ có dấu trước khi translit)
"""

import pandas as pd
import re
import os
import warnings
import json
import hashlib
from datetime import datetime
import unicodedata

warnings.filterwarnings('ignore')

output_folder = 'output'
os.makedirs(output_folder, exist_ok=True)

audit_stats = {
    'null_partner_filled': 0,
    'ref_extracted': 0,
    'chars_removed': 0,
    'transliteration_applied': 0,
    'ner_classified': 0
}

print("=" * 90)
print("BƯỚC 2: CHUẨN HÓA MÔ TẢ & TRÍCH 'REF' (PHIÊN BẢN SỬA)")
print("=" * 90)

script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)               

from pathlib import Path
data_dir = None
possible_data_dirs = [
    Path(project_root) / "Fontend" / "data",
    Path(project_root) / "data",
    Path(script_dir) / "data"
]

for dir_path in possible_data_dirs:
    if dir_path.exists() and dir_path.is_dir():
        data_dir = str(dir_path)
        break

if data_dir is None:
    raise FileNotFoundError(f"Không tìm thấy thư mục data trong các đường dẫn: {[str(d) for d in possible_data_dirs]}")

print(f"📁 Data dir: {data_dir}")

def read_csv_safe(filepath):
    """Đọc CSV với xử lý encoding tự động"""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Không tìm thấy file: {filepath}\nThư mục hiện tại: {os.getcwd()}\nĐường dẫn script: {script_dir}")
    
    encodings = ['utf-8', 'latin1', 'cp1252', 'iso-8859-1']
    for enc in encodings:
        try:
            df = pd.read_csv(filepath, dtype=str, encoding=enc)
            df.dropna(how='all', inplace=True)
            df = df.dropna(axis=1, how='all')                 
            return df.reset_index(drop=True)
        except (UnicodeDecodeError, Exception):
            continue
    raise ValueError(f"Không thể đọc file {filepath}")

print("\n✓ Đang tải dữ liệu...")
bank_df = read_csv_safe(os.path.join(data_dir, 'bank_stmt.csv'))
gl_df = read_csv_safe(os.path.join(data_dir, 'gl_entries.csv'))
print(f"✓ Đã tải {len(bank_df)} dòng bank_stmt, {len(gl_df)} dòng gl_entries")


def remove_vietnamese_accents(text):
    """Bỏ dấu tiếng Việt bằng unicodedata (ổn định)"""
    if pd.isna(text) or text == "":
        return text
    
    try:
        nkfd_form = unicodedata.normalize('NFKD', str(text))
        only_ascii = nkfd_form.encode('ASCII', 'ignore').decode('ASCII')
        if only_ascii != str(text):
            audit_stats['transliteration_applied'] += 1
        return only_ascii
    except Exception:
        return str(text)

def normalize_text(text):
    """Chuẩn hóa mô tả:
    - transliterate (bỏ dấu) TRƯỚC
    - lowercase
    - giữ letters/numbers/space
    - collapse spaces
    """
    if pd.isna(text):
        return ""
    
    s = str(text)
    s = remove_vietnamese_accents(s)
    s = s.lower()
    s = re.sub(r'[^\w\s]', ' ', s)
    s = re.sub(r'[_]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    
    return s

def extract_suffix_type(text):
    """Trích loại hậu tố công ty"""
    if pd.isna(text): return "-"
    textu = str(text).upper()
    for suffix in ['CTY', 'TNHH', 'LTD', 'JSC', 'CO', 'INC']:
        if suffix in textu:
            return suffix
    return "-"

def extract_ref(text):
    """Trích mã REF, giữ suffix -R nếu có"""
    if pd.isna(text): return "-"
    textu = str(text).upper().strip()
    patterns = [
        r'USDTXN-[A-Z0-9]+(?:-R)?',
        r'EURTXN-[A-Z0-9]+(?:-R)?',
        r'TXN-[A-Z0-9]+(?:-R)?',
        r'FEE-[A-Z0-9]+(?:-R)?',
        r'FE-[A-Z0-9]+(?:-R)?',
        r'SRV-[A-Z0-9]+(?:-R)?',
        r'PEND-[A-Z0-9]+(?:-R)?'
    ]
    for pattern in patterns:
        match = re.search(pattern, textu)
        if match:
            audit_stats['ref_extracted'] += 1
            return match.group(0)
    return "-"

def normalize_currency(text):
    """Tự động nhận diện loại tiền (nhận cả ký hiệu)"""
    if pd.isna(text): return "VND"
    textu = str(text).upper()
    mapping = {
        '₫': 'VND', 'VND': 'VND', 'VNĐ': 'VND',
        '$': 'USD', 'USD': 'USD',
        '€': 'EUR', 'EUR': 'EUR',
        '£': 'GBP', 'GBP': 'GBP',
        '¥': 'JPY', 'JPY': 'JPY',
        'AUD': 'AUD', 'CAD': 'CAD', 'SGD': 'SGD'
    }
    for k, v in mapping.items():
        if k in textu:
            return v
    return "VND"

def classify_txn(desc):
    """Mini-NER rule-based"""
    if pd.isna(desc): return 'unknown'
    d = str(desc).lower()
    if any(w in d for w in ['tuition', 'course', 'payment', 'thanh toan', 'hoc phi', 'học phí']):
        audit_stats['ner_classified'] += 1
        return 'payment'
    elif any(w in d for w in ['refund', 'hoan', 'hoàn']):
        audit_stats['ner_classified'] += 1
        return 'refund'
    elif any(w in d for w in ['dieu chinh', 'adjustment', 'adj', 'adjust']):
        audit_stats['ner_classified'] += 1
        return 'adjustment'
    elif any(w in d for w in ['fee', 'phi', 'phí ngân hàng', 'bank fee', 'charge']):
        audit_stats['ner_classified'] += 1
        return 'fee'
    return 'other'


ACCOUNT_MAP = {
    '511001': 'TUITION',
    '642002': 'FEE',
    '642001': 'SERVICE',
    '711001': 'REFUND',
    '131002': 'FX_RECEIPT',
    '131003': 'FX_RECEIPT',
    '338001': 'ADJUSTMENT'
}

COMPANY_SUFFIXES = [
    'TRACH NHIEM HUU HAN', 'CONG TY', 'CONG TY CO PHAN', 'CONG TY TNHH',
    'TNHH', 'CO LTD', 'CO.,LTD', 'CO., LTD', 'JOINT STOCK COMPANY',
    'JSC', 'LIMITED', 'LTD', 'LLC', 'CORP', 'CORPORATION', 'INC', 'PLC'
]

def ensure_partner_column(df, fallback_name='partner'):
    candidates = [
        'partner', 'partner_name', 'partner_full', 'counterparty',
        'beneficiary', 'customer', 'supplier'
    ]
    for col in candidates:
        if col in df.columns:
            return col
    df[fallback_name] = ''
    return fallback_name

def normalize_partner_name(name):
    if pd.isna(name):
        return ''
    s = str(name).strip()
    if not s:
        return ''
    s = s.replace('–', '-').replace('—', '-')
    s_ascii = remove_vietnamese_accents(s).lower()
    s_ascii = re.sub(r'[^a-z0-9\s-]', ' ', s_ascii)
    for suffix in COMPANY_SUFFIXES:
        pattern = r'\b' + re.escape(remove_vietnamese_accents(suffix).lower()) + r'\b'
        s_ascii = re.sub(pattern, ' ', s_ascii)
    s_ascii = re.sub(r'[-_]', ' ', s_ascii)
    s_ascii = re.sub(r'\s+', ' ', s_ascii).strip()
    return s_ascii

def prettify_partner_display(clean_name):
    if not clean_name:
        return 'UNKNOWN'
    words = [w for w in clean_name.split(' ') if w]
    return ' '.join(w.capitalize() for w in words) if words else 'UNKNOWN'

def extract_root_ref(ref_value):
    if pd.isna(ref_value):
        return '-'
    ref = str(ref_value).strip()
    if ref in ['', '-']:
        return '-'
    ref_upper = ref.upper()
    if ref_upper.endswith('-R'):
        return ref_upper[:-2]
    return ref_upper

def extract_gl_root(doc_no):
    if pd.isna(doc_no):
        return '-'
    doc = str(doc_no).strip().upper()
    m = re.match(r'^[A-Z]+-H?([A-Z0-9]+)$', doc)
    if m:
        return m.group(1)
    parts = doc.split('-')
    return parts[-1] if len(parts) > 1 else doc

def detect_bank_category(row):
    ref = str(row.get('ref_clean', '') or '').upper()
    desc = str(row.get('desc_clean', '') or '').lower()
    currency = str(row.get('currency_std', '') or '').upper()
    sign_flag = row.get('sign_flag', 'POSITIVE')
    root_ref = str(row.get('root_ref', '') or '').upper()

    if not ref or ref == '-':
        if 'refund' in desc or 'hoan' in desc or (sign_flag == 'NEGATIVE'):
            return 'REFUND'
        if 'fee' in desc or 'phi' in desc:
            return 'FEE'
        if 'service' in desc or 'subscription' in desc:
            return 'SERVICE'
        if 'group' in desc or 'batch' in desc:
            return 'TUITION_GROUP'
        if 'part' in desc:
            return 'TUITION_SPLIT'
        return 'OTHER'

    if ref.startswith('USDTXN-') or ref.startswith('EURTXN-'):
        return 'FX_RECEIPT'
    if ref.startswith('TXN-'):
        if ref.endswith('-R') or root_ref.endswith('-R') or sign_flag == 'NEGATIVE' and ('refund' in desc or 'hoan' in desc):
            return 'REFUND'
        if 'group' in desc or 'batch' in desc:
            return 'TUITION_GROUP'
        if 'part' in desc:
            return 'TUITION_SPLIT'
        if currency in ('USD', 'EUR') and ('fx' in desc or 'usd' in desc or 'eur' in desc):
            return 'FX_RECEIPT'
        return 'TUITION'
    if ref.startswith('FEE-') or ref.startswith('FE-'):
        return 'FEE'
    if ref.startswith('SRV-') or 'service' in desc:
        return 'SERVICE'
    if ref.startswith('PEND-'):
        return 'PENDING'
    if ref.endswith('-R') or sign_flag == 'NEGATIVE' and ('refund' in desc or 'hoan' in desc):
        return 'REFUND'
    if currency in ('USD', 'EUR') and ('fx' in desc or 'usd' in desc or 'eur' in desc):
        return 'FX_RECEIPT'
    if 'tuition' in desc or 'hoc phi' in desc or 'học phí' in desc:
        return 'TUITION'
    return 'OTHER'

def detect_gl_category(row):
    doc_no = str(row.get('doc_no', '') or '').upper()
    account_group = row.get('account_group', 'OTHER')
    desc = str(row.get('desc_clean', '') or '').lower()
    sign_flag = row.get('sign_flag', 'POSITIVE')

    if doc_no.startswith('RCPTFX-') or account_group == 'FX_RECEIPT':
        return 'FX_RECEIPT'
    if doc_no.startswith('RCPT-') or account_group == 'TUITION':
        return 'TUITION'
    if doc_no.startswith('ADJ-'):
        if sign_flag == 'NEGATIVE':
            return 'REFUND'
        return 'ADJUSTMENT'
    if doc_no.startswith('BANKFEE-') or account_group == 'FEE' or 'fee' in desc or 'phi' in desc:
        return 'FEE'
    if doc_no.startswith('SRVRCPT-') or 'service' in desc or account_group == 'SERVICE':
        return 'SERVICE'
    if 'refund' in desc or 'hoan' in desc or sign_flag == 'NEGATIVE':
        return 'REFUND'
    if 'group' in desc or 'batch' in desc:
        return 'TUITION_GROUP'
    return account_group

print("\n✓ Đang chuẩn hóa dữ liệu...")

print("✓ Đang chuẩn hóa cột txn_date...")

if 'txn_date' in bank_df.columns:
    original_dates = bank_df['txn_date'].copy()
    bank_df['txn_date'] = pd.to_datetime(bank_df['txn_date'], errors='coerce', dayfirst=False, infer_datetime_format=True)
    bank_df['txn_date'] = bank_df['txn_date'].dt.normalize()
    bank_df['txn_date'] = bank_df['txn_date'].apply(lambda x: x.strftime('%Y-%m-%d') if pd.notna(x) else None)
    
    date_success = bank_df['txn_date'].notna().sum()
    date_total = len(bank_df)
    print(f"✓ Đã chuẩn hóa {date_success}/{date_total} ngày thành công")
    
    if date_success < date_total:
        failed_count = date_total - date_success
        print(f"⚠️ Cảnh báo: {failed_count} ngày không thể chuẩn hóa")
        failed_mask = bank_df['txn_date'].isna()
        if failed_mask.any():
            error_samples = original_dates[failed_mask].head(5)
            print("   Ví dụ ngày bị lỗi:")
            for orig_date in error_samples:
                print(f"     - '{orig_date}'")
    else:
        print("✓ Tất cả ngày đã được chuẩn hóa thành công")

bank_df['amount'] = bank_df['amount'].astype(str).str.replace(',', '')
bank_df['amount'] = pd.to_numeric(bank_df['amount'], errors='coerce').fillna(0.0)

bank_df['desc_clean'] = bank_df['desc'].apply(normalize_text)

bank_df['desc_original'] = bank_df['desc'].astype(str)

bank_df['ref_clean'] = bank_df['ref'].apply(extract_ref)
bank_df['suffix_type'] = bank_df['desc'].apply(extract_suffix_type)

partner_col = ensure_partner_column(bank_df, 'partner')
bank_df['partner_original'] = bank_df[partner_col].fillna('')
partner_blank_mask = bank_df[partner_col].isna() | (bank_df[partner_col].astype(str).str.strip() == '')
audit_stats['null_partner_filled'] += int(partner_blank_mask.sum())
bank_df.loc[partner_blank_mask, partner_col] = 'UNKNOWN'
bank_df['partner_clean'] = bank_df[partner_col].apply(normalize_partner_name)
bank_df['partner_normalized'] = bank_df['partner_clean'].apply(prettify_partner_display)
bank_df['partner_normalized'] = bank_df['partner_normalized'].replace('', 'UNKNOWN')
bank_df[partner_col] = bank_df['partner_normalized']

if 'currency' in bank_df.columns:
    bank_df['currency_std'] = bank_df['currency'].apply(normalize_currency)
else:
    bank_df['currency_std'] = 'VND'

bank_df.loc[bank_df['ref_clean'].str.startswith('USDTXN-', na=False), 'currency_std'] = 'USD'
bank_df.loc[bank_df['ref_clean'].str.startswith('EURTXN-', na=False), 'currency_std'] = 'EUR'

bank_df['txn_type_ner'] = bank_df['desc_clean'].apply(classify_txn)

bank_df['amount_abs'] = bank_df['amount'].abs()
bank_df['sign_flag'] = bank_df['amount'].apply(lambda x: 'NEGATIVE' if x < 0 else 'POSITIVE')
bank_df['root_ref'] = bank_df['ref_clean'].apply(extract_root_ref)
bank_df['txn_category'] = bank_df.apply(detect_bank_category, axis=1)

bank_df['explain_note'] = (
    "transliterated + lowercase + keep_ascii + ref_detect + ner_classify + date_normalized"
)

print("✓ Đang chuẩn hóa GL entries...")

gl_df_original_len = len(gl_df)

gl_df['post_date'] = pd.to_datetime(gl_df['post_date'], errors='coerce', dayfirst=False, infer_datetime_format=True)
if gl_df['post_date'].dt.tz is not None:
    gl_df['post_date'] = gl_df['post_date'].dt.tz_localize(None)
gl_df['post_date'] = gl_df['post_date'].dt.normalize()

gl_df['amount'] = gl_df['amount'].astype(str).str.replace(',', '')
gl_df['amount'] = pd.to_numeric(gl_df['amount'], errors='coerce').fillna(0.0)
gl_df['amount_abs'] = gl_df['amount'].abs()
gl_df['sign_flag'] = gl_df['amount'].apply(lambda x: 'NEGATIVE' if x < 0 else 'POSITIVE')

gl_currency_col = 'currency' if 'currency' in gl_df.columns else None
if gl_currency_col:
    gl_df['currency_clean'] = gl_df[gl_currency_col].apply(normalize_currency)
else:
    gl_df['currency_clean'] = 'VND'

gl_partner_col = ensure_partner_column(gl_df, 'partner')
gl_partner_blank = gl_df[gl_partner_col].isna() | (gl_df[gl_partner_col].astype(str).str.strip() == '')
audit_stats['null_partner_filled'] += int(gl_partner_blank.sum())
gl_df.loc[gl_partner_blank, gl_partner_col] = 'UNKNOWN'
gl_df['partner_clean'] = gl_df[gl_partner_col].apply(normalize_partner_name)
gl_df['partner_normalized'] = gl_df['partner_clean'].apply(prettify_partner_display)
gl_df[gl_partner_col] = gl_df['partner_normalized']

desc_candidates = ['description', 'memo', 'note', 'desc', 'details', 'narrative']
gl_desc_col = next((c for c in desc_candidates if c in gl_df.columns), None)
if gl_desc_col is None:
    gl_df['description'] = ''
    gl_desc_col = 'description'

gl_df['desc_clean'] = gl_df[gl_desc_col].apply(normalize_text)
gl_df['desc_no_accent'] = gl_df[gl_desc_col].apply(remove_vietnamese_accents)

gl_df['account'] = gl_df['account'] if 'account' in gl_df.columns else ''
gl_df['account'] = gl_df['account'].astype(str).str.strip()
gl_df['account_group'] = gl_df['account'].map(lambda acc: ACCOUNT_MAP.get(acc, 'OTHER'))

gl_df['doc_no'] = gl_df['doc_no'].astype(str).str.strip()
gl_df['doc_root'] = gl_df['doc_no'].apply(extract_gl_root)
gl_df['txn_category'] = gl_df.apply(detect_gl_category, axis=1)

gl_df['explain_note'] = (
    "normalized partner + account_map + txn_category"
)

output_cols = [
    'txn_date', 'amount', 'amount_abs', 'sign_flag',
    'currency_std', 'ref_clean', 'root_ref', 'txn_category',
    partner_col, 'partner_clean', 'desc_clean', 'desc_no_accent',
    'suffix_type', 'txn_type_ner', 'explain_note'
]

bank_df['desc_no_accent'] = bank_df['desc'].apply(remove_vietnamese_accents).fillna('')

bank_out = bank_df[output_cols].rename(columns={'currency_std': 'currency', partner_col: 'partner'})

output_file = f'{output_folder}/bank_clean.csv'
bank_out.to_csv(output_file, index=False)
print(f"✓ Đã lưu file chuẩn hóa: {output_file}")

gl_output_cols = [
    'doc_no', 'doc_root', 'post_date', 'amount', 'amount_abs', 'sign_flag',
    'currency_clean', 'account', 'account_group', gl_partner_col, 'partner_clean',
    'desc_clean', 'desc_no_accent', 'txn_category', 'explain_note'
]

gl_out = gl_df[gl_output_cols].rename(columns={'currency_clean': 'currency', gl_partner_col: 'partner'})
gl_output_file = f'{output_folder}/gl_clean.csv'
gl_out.to_csv(gl_output_file, index=False)
print(f"✓ Đã lưu file chuẩn hóa: {gl_output_file}")

print("\n✓ Ghi audit log...")

bank_stmt_path = os.path.join(data_dir, 'bank_stmt.csv')
with open(bank_stmt_path, 'rb') as f:
    input_hash = hashlib.sha256(f.read()).hexdigest()[:8]

run_id = datetime.now().strftime("%Y-%m-%d_clean%H")

clean_audit = {
    "run_id": run_id,
    "input_file": "bank_stmt.csv",
    "input_hash": input_hash,
    "total_rows": len(bank_df),
    "ref_extracted": audit_stats['ref_extracted'],
    "chars_removed": audit_stats['chars_removed'],
    "transliteration_applied": audit_stats['transliteration_applied'],
    "ner_classified": audit_stats['ner_classified'],
    "model_version": "SLM_v1.0_local",
    "pipeline_stage": "Gold_B2_Normalize",
    "created_at": datetime.now().isoformat()
}

audit_path = f'{output_folder}/clean_audit.json'
with open(audit_path, 'w', encoding='utf-8') as f:
    json.dump(clean_audit, f, indent=2, ensure_ascii=False)

print(f"✓ Audit log đã lưu: {audit_path}")
print(json.dumps(clean_audit, indent=2, ensure_ascii=False))

print("\n📊 Tổng giao dịch:", len(bank_out))
print("📊 Phân bố loại tiền:")
print(bank_out['currency'].value_counts().to_string())
print("📊 Phân loại giao dịch (NER):")
print(bank_out['txn_type_ner'].value_counts().to_string())

print("\n📋 Mẫu dữ liệu đầu tiên:")
print(bank_out.head(3).to_string(index=False))

print("\n✅ HOÀN THÀNH BƯỚC 2 – SỬA LỖI (transliteration trước khi strip, fix date parsing)")
