# -*- coding: utf-8 -*-
"""
BƯỚC 3: CHÍNH SÁCH FX (USD→VND)
Đảm bảo các giao dịch USD được quy đổi chính xác sang VND
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import warnings
import json
import hashlib

warnings.filterwarnings('ignore')

from pathlib import Path
script_dir = Path(__file__).resolve().parent
project_dir = script_dir.parent
thư_mục_output = project_dir / 'output'

thư_mục_data = None
possible_data_dirs = [
    project_dir / "Fontend" / "data",
    project_dir / "data",
    script_dir / "data"
]

for dir_path in possible_data_dirs:
    if dir_path.exists() and dir_path.is_dir():
        thư_mục_data = dir_path
        break

if thư_mục_data is None:
    raise FileNotFoundError(f"Không tìm thấy thư mục data trong các đường dẫn: {[str(d) for d in possible_data_dirs]}")

print(f"📁 Data dir: {thư_mục_data}")
print(f"📁 Output dir: {thư_mục_output}")

os.makedirs(thư_mục_output, exist_ok=True)

fx_audit_stats = {
    'total_rows': 0,
    'fx_rows': 0,
    'vnd_rows': 0,
    'pending_fx_count': 0,
    'usd_converted': 0,
    'eur_converted': 0,
    'forward_fallback_count': 0,
    'missing_rate_count': 0,
    'fx_dates_used': set()
}

print("=" * 80)
print("BƯỚC 3: CHÍNH SÁCH FX (USD/EUR→VND) — nearest-rate")
print("=" * 80)

print("\n✓ Đang tải dữ liệu...")
try:
    bank_clean_path = thư_mục_output / 'bank_clean.csv'
    if bank_clean_path.exists():
        bảng_clean = pd.read_csv(str(bank_clean_path))
    else:
        test_input_path = thư_mục_data / 'test_input.csv'
        if test_input_path.exists():
            bảng_clean = pd.read_csv(str(test_input_path))
        else:
            raise FileNotFoundError(f"Không tìm thấy bank_clean.csv hoặc test_input.csv")

    bảng_tỷ_giá = pd.read_csv(str(thư_mục_data / 'fx_rates.csv'), dtype=str)
    bảng_tỷ_giá = bảng_tỷ_giá.dropna(how='all').reset_index(drop=True)

    for col in ['USD_VND', 'EUR_VND']:
        if col in bảng_tỷ_giá.columns:
            bảng_tỷ_giá[col] = bảng_tỷ_giá[col].str.replace(',', '').astype(float)

except FileNotFoundError as e:
    print(f"❌ Lỗi: Không tìm thấy file dữ liệu. Vui lòng kiểm tra đường dẫn: {e}")
    print(f"Thư mục hiện tại: {os.getcwd()}")
    print(f"Đang tìm ở: {thư_mục_output}, {thư_mục_data}")
    import sys
    sys.exit(1)

required_columns = ['txn_date', 'amount', 'desc_clean', 'ref_clean']
missing_columns = [col for col in required_columns if col not in bảng_clean.columns]
if missing_columns:
    print(f"❌ Lỗi: Thiếu các cột sau trong dữ liệu giao dịch: {', '.join(missing_columns)}")
    exit()

print(f"✓ Đã đọc {len(bảng_clean)} dòng từ file giao dịch")
print(f"✓ Đã đọc {len(bảng_tỷ_giá)} dòng từ fx_rates.csv")


print("\n" + "=" * 80)
print("BƯỚC 1: CHUẨN BỊ DỮ LIỆU TỶ GIÁ")
print("=" * 80)

bảng_tỷ_giá['date'] = pd.to_datetime(bảng_tỷ_giá['date'], errors='coerce', dayfirst=False)
if bảng_tỷ_giá['date'].dt.tz is not None:
    bảng_tỷ_giá['date'] = bảng_tỷ_giá['date'].dt.tz_localize(None)
bảng_tỷ_giá['date'] = bảng_tỷ_giá['date'].dt.normalize()

bảng_clean['txn_date'] = pd.to_datetime(bảng_clean['txn_date'], format='%Y-%m-%d', errors='coerce')
if bảng_clean['txn_date'].dt.tz is not None:
    bảng_clean['txn_date'] = bảng_clean['txn_date'].dt.tz_localize(None)
bảng_clean['txn_date'] = bảng_clean['txn_date'].dt.normalize()

bảng_tỷ_giá.dropna(subset=['date'], inplace=True)
bảng_clean.dropna(subset=['txn_date'], inplace=True)

bảng_tỷ_giá = bảng_tỷ_giá.sort_values('date').reset_index(drop=True)

if len(bảng_tỷ_giá) > 0:
    print(f"✓ Khoảng tỷ giá: {bảng_tỷ_giá['date'].min().date()} → {bảng_tỷ_giá['date'].max().date()}")
    print(f"✓ USD_VND: {bảng_tỷ_giá['USD_VND'].min():,.0f} → {bảng_tỷ_giá['USD_VND'].max():,.0f}")
    if 'EUR_VND' in bảng_tỷ_giá.columns:
        print(f"✓ EUR_VND: {bảng_tỷ_giá['EUR_VND'].min():,.0f} → {bảng_tỷ_giá['EUR_VND'].max():,.0f}")
else:
    print("❌ Lỗi: Bảng tỷ giá rỗng sau khi làm sạch. Không thể thực hiện quy đổi FX.")
    exit()


def tìm_tỷ_giá_merge_nearest(bảng_giao_dịch, bảng_tỷ_giá, currency_col='USD_VND'):
    """
    Tìm tỷ giá "nearest" (gần nhất về ngày) cho từng txn bằng cách:
    - merge_asof backward và forward
    - so sánh khoảng cách ngày và chọn giá trị gần hơn

    Trả về merged DataFrame với các cột:
    - rate_used, fx_date_used
    - pending_fx (có trùng ngày hay không)
    - fx_fallback_forward (đã dùng forward hay chưa)
    - fx_direction (backward / forward / missing)
    - fx_days_diff (số ngày lệch giữa transaction và tỷ giá được chọn)
    """
    giao_sorted = bảng_giao_dịch.sort_values('txn_date').reset_index(drop=True)
    fx_sorted = bảng_tỷ_giá.sort_values('date').reset_index(drop=True)
    
    fx_temp = fx_sorted[['date', currency_col]].copy()
    fx_temp.columns = ['fx_date_temp', 'rate_temp']
    
    merged_b = pd.merge_asof(
        giao_sorted, fx_temp,
        left_on='txn_date', right_on='fx_date_temp', direction='backward'
    ).rename(columns={'fx_date_temp': 'fx_date_back', 'rate_temp': 'rate_back'})
    
    merged_f = pd.merge_asof(
        giao_sorted, fx_temp,
        left_on='txn_date', right_on='fx_date_temp', direction='forward'
    ).rename(columns={'fx_date_temp': 'fx_date_fwd', 'rate_temp': 'rate_fwd'})
    
    merged = merged_b.copy()
    merged['rate_fwd'] = merged_f['rate_fwd'].values
    merged['fx_date_fwd'] = merged_f['fx_date_fwd'].values
    
    merged['days_back'] = (merged['txn_date'] - pd.to_datetime(merged['fx_date_back'])).dt.days.abs()
    merged['days_fwd'] = (pd.to_datetime(merged['fx_date_fwd']) - merged['txn_date']).dt.days.abs()
    
    merged['days_back'] = merged['days_back'].fillna(10**6)
    merged['days_fwd'] = merged['days_fwd'].fillna(10**6)
    
    choose_back = merged['days_back'] <= merged['days_fwd']
    merged['rate_used'] = merged['rate_back']
    merged['fx_date_used'] = merged['fx_date_back']
    merged['fx_fallback_forward'] = False
    
    merged.loc[~choose_back, 'rate_used'] = merged.loc[~choose_back, 'rate_fwd']
    merged.loc[~choose_back, 'fx_date_used'] = merged.loc[~choose_back, 'fx_date_fwd']
    merged.loc[~choose_back, 'fx_fallback_forward'] = True
    
    fx_date_dt = pd.to_datetime(merged['fx_date_used'], errors='coerce')
    txn_dt = pd.to_datetime(merged['txn_date'], errors='coerce')
    merged['pending_fx'] = (fx_date_dt != txn_dt) | merged['rate_used'].isna()

    merged['fx_direction'] = 'backward'
    merged.loc[~choose_back, 'fx_direction'] = 'forward'
    merged.loc[merged['rate_back'].isna() & merged['rate_fwd'].notna(), 'fx_direction'] = 'forward'
    merged.loc[merged['rate_fwd'].isna() & merged['rate_back'].notna(), 'fx_direction'] = 'backward'
    merged.loc[merged['rate_used'].isna(), 'fx_direction'] = 'missing'

    merged['fx_days_diff'] = merged[['days_back', 'days_fwd']].min(axis=1)
    merged['fx_days_diff'] = merged['fx_days_diff'].replace({10**6: pd.NA})

    return merged


def tìm_tỷ_giá_gần_nhất_legacy(ngày_giao_dịch, bảng_tỷ_giá, currency_col='USD_VND'):
    """
    Hàm legacy: Tìm tỷ giá có ngày gần nhất tuyệt đối với ngày giao dịch.
    Giữ lại để tương thích ngược.
    """

    ngày_chính_xác = bảng_tỷ_giá[bảng_tỷ_giá['date'] == ngày_giao_dịch]
    if not ngày_chính_xác.empty:
        return ngày_chính_xác[currency_col].iloc[0], ngày_giao_dịch, False

    bảng_tỷ_giá_copy = bảng_tỷ_giá.copy()
    bảng_tỷ_giá_copy['delta'] = abs(bảng_tỷ_giá_copy['date'] - ngày_giao_dịch)

    gần_nhất = bảng_tỷ_giá_copy.loc[bảng_tỷ_giá_copy['delta'].idxmin()]

    if gần_nhất['delta'].days >= 0:
        return gần_nhất[currency_col], gần_nhất['date'], True                     

    print(f"⚠️ Cảnh báo: Không tìm thấy tỷ giá nào cho ngày {ngày_giao_dịch.date()}. Trả về 0.0.")
    return 0.0, None, True


print("\n" + "=" * 80)
print("BƯỚC 2: QUY ĐỔI USD/EUR → VND")
print("=" * 80)

bảng_fx = bảng_clean.copy()

if 'currency' not in bảng_fx.columns:
    bảng_fx['currency'] = 'VND'
    bảng_fx.loc[bảng_fx['ref_clean'].str.startswith('USDTXN-', na=False), 'currency'] = 'USD'
    bảng_fx.loc[bảng_fx['ref_clean'].str.startswith('EURTXN-', na=False), 'currency'] = 'EUR'
else:
    bảng_fx['currency'] = bảng_fx['currency'].astype(str).str.upper().fillna('VND')
    bảng_fx.loc[bảng_fx['ref_clean'].str.startswith('USDTXN-', na=False), 'currency'] = 'USD'
    bảng_fx.loc[bảng_fx['ref_clean'].str.startswith('EURTXN-', na=False), 'currency'] = 'EUR'

bảng_fx['amount_original'] = bảng_fx['amount']
bảng_fx['rate_used'] = 0.0
bảng_fx['amount_vnd'] = 0.0
bảng_fx['flag_FX'] = False
bảng_fx['pending_fx'] = False
bảng_fx['fx_fallback_forward'] = False                                              
bảng_fx['fx_date_used'] = None
bảng_fx['fx_explain'] = ''
bảng_fx['fx_direction'] = 'native'
bảng_fx['fx_days_diff'] = pd.NA

if 'amount_abs' not in bảng_fx.columns:
    bảng_fx['amount_abs'] = bảng_fx['amount'].abs()
if 'sign_flag' not in bảng_fx.columns:
    bảng_fx['sign_flag'] = bảng_fx['amount'].apply(lambda x: 'NEGATIVE' if x < 0 else 'POSITIVE')
if 'root_ref' not in bảng_fx.columns:
    def _fallback_root(ref):
        if pd.isna(ref):
            return '-'
        ref_str = str(ref).strip().upper()
        return ref_str[:-2] if ref_str.endswith('-R') else ref_str
    bảng_fx['root_ref'] = bảng_fx['ref_clean'].apply(_fallback_root)
if 'txn_category' not in bảng_fx.columns:
    bảng_fx['txn_category'] = 'OTHER'
if 'partner' not in bảng_fx.columns:
    bảng_fx['partner'] = 'UNKNOWN'
if 'partner_clean' not in bảng_fx.columns:
    bảng_fx['partner_clean'] = bảng_fx['partner'].astype(str).str.lower()

def safe_fmt_date(val):
    """Format date an toàn, xử lý NaN, string, Timestamp"""
    if pd.isna(val):
        return 'N/A'
    try:
        return pd.to_datetime(val).strftime('%Y-%m-%d')
    except Exception:
        return str(val)

currencies_to_process = bảng_fx['currency'].unique()
print(f"✓ Phát hiện các loại tiền tệ: {', '.join(currencies_to_process)}")

for currency in currencies_to_process:
    if currency == 'VND':
        mask_vnd = bảng_fx['currency'] == 'VND'
        bảng_fx.loc[mask_vnd, 'amount_vnd'] = bảng_fx.loc[mask_vnd, 'amount']
        bảng_fx.loc[mask_vnd, 'rate_used'] = 1.0
        bảng_fx.loc[mask_vnd, 'fx_explain'] = 'VND - no conversion needed'
        bảng_fx.loc[mask_vnd, 'fx_direction'] = 'native'
        bảng_fx.loc[mask_vnd, 'fx_days_diff'] = 0
        fx_audit_stats['vnd_rows'] += mask_vnd.sum()

    elif currency == 'USD':
        mask_usd = bảng_fx['currency'] == 'USD'
        bảng_usd = bảng_fx[mask_usd].copy()

        if len(bảng_usd) > 0:
            cols_to_drop = ['rate_used', 'fx_date_used', 'pending_fx', 'fx_fallback_forward', 'fx_direction', 'fx_days_diff']
            bảng_usd = bảng_usd.drop(columns=[c for c in cols_to_drop if c in bảng_usd.columns], errors='ignore')

            bảng_usd_merged = tìm_tỷ_giá_merge_nearest(bảng_usd, bảng_tỷ_giá, 'USD_VND')

            bảng_usd_merged['amount_vnd'] = (bảng_usd_merged['amount'] * bảng_usd_merged['rate_used']).round(0)

            def make_fx_explain_usd(row):
                if pd.isna(row.get('rate_used')):
                    return 'rate_missing'
                rate = row['rate_used']
                fxd = safe_fmt_date(row.get('fx_date_used'))
                txn_date_fmt = safe_fmt_date(row.get('txn_date'))
                pending_note = ''
                if row.get('pending_fx') is True:
                    pending_note = f" (pending: no official rate on {txn_date_fmt})"
                direction = str(row.get('fx_direction', '') or '')
                direction_note = f" [{direction}]" if direction in ['forward', 'backward'] else ''
                if row.get('fx_fallback_forward') is True and '[forward]' not in direction_note:
                    direction_note = ' [forward]'
                days_diff = row.get('fx_days_diff', pd.NA)
                diff_note = f" | Δdays={int(days_diff)}" if pd.notna(days_diff) else ""
                return f"USD→VND @ {int(round(rate)):,} on {fxd}{pending_note}{direction_note}{diff_note}"
            
            bảng_usd_merged['fx_explain'] = bảng_usd_merged.apply(make_fx_explain_usd, axis=1)

            bảng_fx.loc[mask_usd, 'amount_vnd'] = bảng_usd_merged['amount_vnd'].values
            bảng_fx.loc[mask_usd, 'rate_used'] = bảng_usd_merged['rate_used'].values
            bảng_fx.loc[mask_usd, 'pending_fx'] = bảng_usd_merged['pending_fx'].values
            if 'fx_fallback_forward' in bảng_usd_merged.columns:
                bảng_fx.loc[mask_usd, 'fx_fallback_forward'] = bảng_usd_merged['fx_fallback_forward'].values
            bảng_fx.loc[mask_usd, 'fx_date_used'] = bảng_usd_merged['fx_date_used'].values
            bảng_fx.loc[mask_usd, 'fx_explain'] = bảng_usd_merged['fx_explain'].values
            if 'fx_direction' in bảng_usd_merged.columns:
                bảng_fx.loc[mask_usd, 'fx_direction'] = bảng_usd_merged['fx_direction'].values
            if 'fx_days_diff' in bảng_usd_merged.columns:
                bảng_fx.loc[mask_usd, 'fx_days_diff'] = bảng_usd_merged['fx_days_diff'].values

            fx_audit_stats['usd_converted'] += len(bảng_usd)
            fx_audit_stats['fx_rows'] += len(bảng_usd)
            fx_audit_stats['pending_fx_count'] += bảng_usd_merged['pending_fx'].sum()

            fx_dates_valid = bảng_usd_merged['fx_date_used'].dropna()
            if len(fx_dates_valid) > 0:
                fx_dates_str = pd.to_datetime(fx_dates_valid).dt.strftime('%Y-%m-%d').unique()
                fx_audit_stats['fx_dates_used'].update(fx_dates_str)

            print(f"✓ Đã quy đổi {len(bảng_usd)} giao dịch USD → VND")
            print(f"  - Pending FX: {bảng_usd_merged['pending_fx'].sum()} giao dịch")

    elif currency == 'EUR':
        if 'EUR_VND' not in bảng_tỷ_giá.columns:
            print(f"⚠️ Cảnh báo: Không tìm thấy cột EUR_VND trong bảng tỷ giá. Bỏ qua giao dịch EUR.")
            continue

        mask_eur = bảng_fx['currency'] == 'EUR'
        bảng_eur = bảng_fx[mask_eur].copy()

        if len(bảng_eur) > 0:
            cols_to_drop = ['rate_used', 'fx_date_used', 'pending_fx', 'fx_fallback_forward', 'fx_direction', 'fx_days_diff']
            bảng_eur = bảng_eur.drop(columns=[c for c in cols_to_drop if c in bảng_eur.columns], errors='ignore')

            bảng_eur_merged = tìm_tỷ_giá_merge_nearest(bảng_eur, bảng_tỷ_giá, 'EUR_VND')

            bảng_eur_merged['amount_vnd'] = (bảng_eur_merged['amount'] * bảng_eur_merged['rate_used']).round(0)

            def make_fx_explain_eur(row):
                if pd.isna(row.get('rate_used')):
                    return 'rate_missing'
                rate = row['rate_used']
                fxd = safe_fmt_date(row.get('fx_date_used'))
                txn_date_fmt = safe_fmt_date(row.get('txn_date'))
                pending_note = ''
                if row.get('pending_fx') is True:
                    pending_note = f" (pending: no official rate on {txn_date_fmt})"
                direction = str(row.get('fx_direction', '') or '')
                direction_note = f" [{direction}]" if direction in ['forward', 'backward'] else ''
                if row.get('fx_fallback_forward') is True and '[forward]' not in direction_note:
                    direction_note = ' [forward]'
                days_diff = row.get('fx_days_diff', pd.NA)
                diff_note = f" | Δdays={int(days_diff)}" if pd.notna(days_diff) else ""
                return f"EUR→VND @ {int(round(rate)):,} on {fxd}{pending_note}{direction_note}{diff_note}"
            
            bảng_eur_merged['fx_explain'] = bảng_eur_merged.apply(make_fx_explain_eur, axis=1)

            bảng_fx.loc[mask_eur, 'amount_vnd'] = bảng_eur_merged['amount_vnd'].values
            bảng_fx.loc[mask_eur, 'rate_used'] = bảng_eur_merged['rate_used'].values
            bảng_fx.loc[mask_eur, 'pending_fx'] = bảng_eur_merged['pending_fx'].values
            if 'fx_fallback_forward' in bảng_eur_merged.columns:
                bảng_fx.loc[mask_eur, 'fx_fallback_forward'] = bảng_eur_merged['fx_fallback_forward'].values
            bảng_fx.loc[mask_eur, 'fx_date_used'] = bảng_eur_merged['fx_date_used'].values
            bảng_fx.loc[mask_eur, 'fx_explain'] = bảng_eur_merged['fx_explain'].values
            if 'fx_direction' in bảng_eur_merged.columns:
                bảng_fx.loc[mask_eur, 'fx_direction'] = bảng_eur_merged['fx_direction'].values
            if 'fx_days_diff' in bảng_eur_merged.columns:
                bảng_fx.loc[mask_eur, 'fx_days_diff'] = bảng_eur_merged['fx_days_diff'].values

            fx_audit_stats['eur_converted'] += len(bảng_eur)
            fx_audit_stats['fx_rows'] += len(bảng_eur)
            fx_audit_stats['pending_fx_count'] += bảng_eur_merged['pending_fx'].sum()

            fx_dates_valid = bảng_eur_merged['fx_date_used'].dropna()
            if len(fx_dates_valid) > 0:
                fx_dates_str = pd.to_datetime(fx_dates_valid).dt.strftime('%Y-%m-%d').unique()
                fx_audit_stats['fx_dates_used'].update(fx_dates_str)

            print(f"✓ Đã quy đổi {len(bảng_eur)} giao dịch EUR → VND")
            print(f"  - Pending FX: {bảng_eur_merged['pending_fx'].sum()} giao dịch")

avg_rates = {}
if 'USD_VND' in bảng_tỷ_giá.columns:
    try:
        avg_rates['USD'] = float(bảng_tỷ_giá['USD_VND'].mean())
    except Exception:
        pass
if 'EUR_VND' in bảng_tỷ_giá.columns:
    try:
        avg_rates['EUR'] = float(bảng_tỷ_giá['EUR_VND'].mean())
    except Exception:
        pass

THRESHOLD_PCT = 0.6                   

def is_flag_fx(rate_used, currency):
    """Kiểm tra xem rate_used có chênh lệch >0.6% so với avg rate của currency không"""
    if pd.isna(rate_used) or currency not in avg_rates:
        return False
    avg = avg_rates[currency]
    if avg == 0:
        return False
    return (abs(rate_used - avg) / avg * 100) > THRESHOLD_PCT

bảng_fx['flag_FX'] = False
for cur in ['USD', 'EUR']:
    mask_cur = bảng_fx['currency'] == cur
    if cur in avg_rates:
        bảng_fx.loc[mask_cur, 'flag_FX'] = bảng_fx.loc[mask_cur, 'rate_used'].apply(
            lambda r: is_flag_fx(r, cur)
        ).fillna(False)
    else:
        bảng_fx.loc[mask_cur, 'flag_FX'] = False

fx_audit_stats['total_rows'] = len(bảng_fx)
if 'fx_fallback_forward' in bảng_fx.columns:
    fx_audit_stats['forward_fallback_count'] = int(pd.to_numeric(bảng_fx['fx_fallback_forward'], errors='coerce').fillna(0).sum())
if 'rate_used' in bảng_fx.columns:
    fx_audit_stats['missing_rate_count'] = int(pd.to_numeric(bảng_fx['rate_used'], errors='coerce').isna().sum())

print(f"\n✓ Tổng kết:")
print(f"  - Tổng giao dịch: {fx_audit_stats['total_rows']}")
print(f"  - VND: {fx_audit_stats['vnd_rows']}")
print(f"  - USD: {fx_audit_stats['usd_converted']}")
print(f"  - EUR: {fx_audit_stats['eur_converted']}")
print(f"  - Pending FX: {fx_audit_stats['pending_fx_count']}")
print(f"  - Forward fallback: {fx_audit_stats.get('forward_fallback_count', 0)}")                                       
print(f"  - Missing FX rate: {fx_audit_stats.get('missing_rate_count', 0)}")


print("\n" + "=" * 80)
print("BƯỚC 3: TẠO FILE OUTPUT")
print("=" * 80)

cột_output = [
    'txn_date',
    'amount_original',
    'amount_abs',
    'sign_flag',
    'currency',
    'ref_clean',
    'root_ref',
    'txn_category',
    'partner',
    'partner_clean',
    'desc_clean',
    'rate_used',
    'fx_direction',
    'fx_days_diff',
    'amount_vnd',
    'flag_FX',
    'pending_fx',
    'fx_fallback_forward',
    'fx_explain'
]

cột_output_available = [col for col in cột_output if col in bảng_fx.columns]
bảng_output = bảng_fx[cột_output_available].copy()

bảng_output['txn_date'] = pd.to_datetime(bảng_output['txn_date']).dt.strftime('%Y-%m-%d')
if 'amount_original' in bảng_output.columns:
    bảng_output['amount_original'] = bảng_output['amount_original'].round(2)

if 'amount_vnd' in bảng_output.columns:
    bảng_output['amount_vnd'] = pd.to_numeric(bảng_output['amount_vnd'], errors='coerce').round(0)
    bảng_output['amount_vnd'] = bảng_output['amount_vnd'].astype('Int64')                    

output_path = thư_mục_output / 'bank_fx.csv'
bảng_output.to_csv(str(output_path), index=False)
print(f"✓ Đã lưu: {output_path}")

print("\n" + "=" * 80)
print("TẠO FILE FX_POLICY_LOG.JSON")
print("=" * 80)

run_id = datetime.now().strftime("%Y-%m-%d_fx%H")

input_hash = hashlib.md5(f"{len(bảng_fx)}_{bảng_fx['amount_vnd'].sum()}".encode()).hexdigest()[:7]

fx_policy_log = {
    "run_id": run_id,
    "input_hash": input_hash,
    "total_rows": int(fx_audit_stats['total_rows']),
    "fx_rows": int(fx_audit_stats['fx_rows']),
    "vnd_rows": int(fx_audit_stats['vnd_rows']),
    "usd_converted": int(fx_audit_stats['usd_converted']),
    "eur_converted": int(fx_audit_stats['eur_converted']),
    "pending_fx_count": int(fx_audit_stats['pending_fx_count']),
    "forward_fallback_count": int(fx_audit_stats.get('forward_fallback_count', 0)),                                    
    "missing_rate_count": int(fx_audit_stats.get('missing_rate_count', 0)),
    "fx_dates_used": sorted(list(fx_audit_stats['fx_dates_used'])),
    "fx_rate_range": {
        "USD_VND": {
            "min": float(bảng_tỷ_giá['USD_VND'].min()),
            "max": float(bảng_tỷ_giá['USD_VND'].max()),
            "avg": float(bảng_tỷ_giá['USD_VND'].mean())
        }
    },
    "pending_fx_reason": "use nearest available rate (either before or after txn_date)",
    "created_at": datetime.now().isoformat()
}

if 'EUR_VND' in bảng_tỷ_giá.columns:
    fx_policy_log['fx_rate_range']['EUR_VND'] = {
        "min": float(bảng_tỷ_giá['EUR_VND'].min()),
        "max": float(bảng_tỷ_giá['EUR_VND'].max()),
        "avg": float(bảng_tỷ_giá['EUR_VND'].mean())
    }

fx_log_path = thư_mục_output / 'fx_policy_log.json'
with open(str(fx_log_path), 'w', encoding='utf-8') as f:
    json.dump(fx_policy_log, f, indent=2, ensure_ascii=False)

print(f"✓ File FX policy log đã lưu: {fx_log_path}")
print(f"\nNội dung fx_policy_log.json:")
print(json.dumps(fx_policy_log, indent=2, ensure_ascii=False))

print("\n" + "=" * 80)
print("MẪU DỮ LIỆU ĐẦU RA")
print("=" * 80)
print(bảng_output.head(5).to_string(index=False))


print("\n" + "=" * 80)
print("BƯỚC 4: MẪU DỮ LIỆU FX")
print("=" * 80)

bảng_fx_only = bảng_output[bảng_output['currency'].isin(['USD', 'EUR'])].head(10)

if len(bảng_fx_only) > 0:
    print("\n📊 Giao dịch FX (10 dòng đầu):")
    cols_to_show = ['txn_date', 'amount_original', 'currency', 'rate_used', 'amount_vnd', 'pending_fx']
    cols_available = [col for col in cols_to_show if col in bảng_fx_only.columns]
    print(bảng_fx_only[cols_available].to_string(index=False))

    print("\n📊 FX Explain (3 dòng đầu):")
    for i, explain in enumerate(bảng_fx_only['fx_explain'].head(3), 1):
        print(f"  {i}. {explain}")
else:
    print("\n📊 Không có giao dịch FX trong dữ liệu.")


print("\n" + "=" * 80)
print("BƯỚC 5: THỐNG KÊ")
print("=" * 80)

print(f"\n📊 Phân bố theo loại tiền tệ:")
for currency in bảng_output['currency'].unique():
    count = (bảng_output['currency'] == currency).sum()
    pct = (count / len(bảng_output)) * 100
    print(f"  - {currency}: {count} ({pct:.1f}%)")

if 'USD' in bảng_output['currency'].values:
    giao_dịch_usd = bảng_output[bảng_output['currency'] == 'USD']
    print(f"\n📊 Giao dịch USD:")
    print(f"  - Tổng USD: {giao_dịch_usd['amount_original'].sum():,.2f}")
    print(f"  - Tổng VND: {giao_dịch_usd['amount_vnd'].sum():,.0f}")
    print(f"  - Tỷ giá trung bình: {giao_dịch_usd['rate_used'].mean():,.0f}")
    print(f"  - Tỷ giá min: {giao_dịch_usd['rate_used'].min():,.0f}")
    print(f"  - Tỷ giá max: {giao_dịch_usd['rate_used'].max():,.0f}")
    print(f"  - Pending FX: {giao_dịch_usd['pending_fx'].sum()}")

if 'EUR' in bảng_output['currency'].values:
    giao_dịch_eur = bảng_output[bảng_output['currency'] == 'EUR']
    print(f"\n📊 Giao dịch EUR:")
    print(f"  - Tổng EUR: {giao_dịch_eur['amount_original'].sum():,.2f}")
    print(f"  - Tổng VND: {giao_dịch_eur['amount_vnd'].sum():,.0f}")
    print(f"  - Tỷ giá trung bình: {giao_dịch_eur['rate_used'].mean():,.0f}")
    print(f"  - Tỷ giá min: {giao_dịch_eur['rate_used'].min():,.0f}")
    print(f"  - Tỷ giá max: {giao_dịch_eur['rate_used'].max():,.0f}")
    print(f"  - Pending FX: {giao_dịch_eur['pending_fx'].sum()}")

flag_count = bảng_output['flag_FX'].sum()
print(f"\n📊 Giao dịch có chênh lệch tỷ giá >0.6%: {flag_count}")

pending_count = bảng_output['pending_fx'].sum()
print(f"📊 Giao dịch pending FX (không có tỷ giá chính thức): {pending_count}")

if pending_count > 0:
    print("\n⚠️ Danh sách giao dịch pending FX:")
    cols_pending = ['txn_date', 'currency', 'amount_original', 'rate_used', 'fx_explain']
    cols_pending_available = [col for col in cols_pending if col in bảng_output.columns]
    bảng_pending = bảng_output[bảng_output['pending_fx'] == True][cols_pending_available].head(5)
    print(bảng_pending.to_string(index=False))

print("\n" + "=" * 80)
print("✓ BƯỚC 3 HOÀN TẤT!")
print("=" * 80)
print(f"\nFile output:")
print(f"  - {thư_mục_output}/bank_fx.csv")
print(f"  - {thư_mục_output}/fx_policy_log.json")
