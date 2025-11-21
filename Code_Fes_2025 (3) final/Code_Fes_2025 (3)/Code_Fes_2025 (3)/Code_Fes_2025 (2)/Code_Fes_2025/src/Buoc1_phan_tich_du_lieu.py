# -*- coding: utf-8 -*-
"""
PHÂN TÍCH DỮ LIỆU & KIỂM TRA CHẤT LƯỢNG DỮ LIỆU (DQ_v3_AutoCurrency)
Tác giả: Data Analysis Team
Năm: 2025
Cải tiến:
 - Tự động nhận diện các loại tiền từ fx_rates.csv
 - Màu biểu đồ tự động, tránh trùng lặp
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
import os, json, hashlib, warnings
from pathlib import Path

warnings.filterwarnings('ignore')

plt.rcParams['font.sans-serif'] = ['DejaVu Sans']
sns.set_style("whitegrid")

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
import os
force = os.environ.get('FORCE_DATA_DIR')
if force:
    forced_path = Path(force)
    if forced_path.exists() and forced_path.is_dir():
        data_dir = forced_path

if data_dir is None:
    raise FileNotFoundError(f"Không tìm thấy thư mục data trong các đường dẫn: {[str(d) for d in possible_data_dirs]}")

thư_mục_output = root_dir / 'output'
thư_mục_output.mkdir(parents=True, exist_ok=True)

print("=" * 80)
print("BƯỚC 1: TẢI DỮ LIỆU & CHUẨN HOÁ")
print("=" * 80)
print(f"📁 Script dir: {script_dir}")
print(f"📁 Root dir: {root_dir}")
print(f"📁 Data dir: {data_dir}")
print(f"📁 Output dir: {thư_mục_output}")

def read_csv_safe(filepath):
    """Đọc CSV với xử lý encoding tự động"""
    if isinstance(filepath, Path):
        filepath = str(filepath)
    
    encodings = ['utf-8', 'latin1', 'cp1252', 'iso-8859-1']
    for enc in encodings:
        try:
            df = pd.read_csv(filepath, dtype=str, encoding=enc, na_values=['-', 'N/A', 'NA', ''])
            df.dropna(how='all', inplace=True)
            df = df.dropna(axis=1, how='all')
            return df
        except (UnicodeDecodeError, Exception) as e:
            continue
    raise ValueError(f"Không thể đọc file {filepath} với các encoding: {encodings}")

bank = read_csv_safe(data_dir / 'bank_stmt.csv')
gl = read_csv_safe(data_dir / 'gl_entries.csv')
fx = read_csv_safe(data_dir / 'fx_rates.csv')

print(f"✓ bank_stmt.csv: {len(bank)} dòng")
print(f"✓ gl_entries.csv: {len(gl)} dòng")
print(f"✓ fx_rates.csv: {len(fx)} dòng")

def normalize_amount(df):
    for col in df.columns:
        if 'amount' in col.lower():
            df['amount'] = (
                df[col].astype(str)
                .str.replace(r'[,"\' ]', '', regex=True)
                .str.strip()
            )
            df['amount'] = pd.to_numeric(df['amount'], errors='coerce')
            if col != 'amount':
                df.drop(columns=[col], inplace=True, errors='ignore')
            return df
    df['amount'] = np.nan
    return df

bank = normalize_amount(bank)
gl = normalize_amount(gl)

def create_input_hash(df1, df2, df3):
    content = f"{len(df1)}_{len(df2)}_{len(df3)}_{df1['amount'].sum()}_{df2['amount'].sum()}"
    return hashlib.md5(content.encode()).hexdigest()[:8]

input_hash = create_input_hash(bank, gl, fx)
print(f"✓ Input Hash: {input_hash}")

valid_currencies = []
for col in fx.columns:
    if col != 'date' and '_VND' in col:
        cur = col.split('_')[0]
        valid_currencies.append(cur)

if not valid_currencies:
    valid_currencies = ['VND']            

valid_currencies = list(sorted(set(valid_currencies + ['VND'])))

print(f"✓ Nhận diện tiền tệ từ fx_rates.csv: {valid_currencies}")

dq_list = []

def dq_report(df, filename):
    for col in df.columns:
        nulls = df[col].isnull().sum()
        pct = (nulls / len(df)) * 100

        if 'date' in col.lower():
            s = pd.to_datetime(df[col], errors='coerce')
            min_v, max_v = s.min(), s.max()
        elif 'amount' in col.lower():
            s = pd.to_numeric(df[col], errors='coerce')
            min_v, max_v = s.min(), s.max()
        else:
            min_v = max_v = "-"

        dq_list.append({
            'File': filename,
            'Column': col,
            'Null%': f"{pct:.1f}%",
            'Min': min_v,
            'Max': max_v,
            'Notes': "OK" if pct == 0 else f"Thiếu {pct:.1f}%"
        })

dq_report(bank, 'bank_stmt.csv')
dq_report(gl, 'gl_entries.csv')
dq_report(fx, 'fx_rates.csv')

dq_df = pd.DataFrame(dq_list)
dq_df.to_csv(str(thư_mục_output / 'DQ_report.csv'), index=False)
print(f"✓ Báo cáo DQ đã lưu: {thư_mục_output / 'DQ_report.csv'}")

nulls_bank = bank.isnull().mean().mean() * 100
nulls_gl = gl.isnull().mean().mean() * 100
data_completeness = 100 - np.mean([nulls_bank, nulls_gl])

cur_valid_bank = bank['currency'].isin(valid_currencies).sum()
cur_valid_gl = gl['currency'].isin(valid_currencies).sum()
cur_consistency = ((cur_valid_bank + cur_valid_gl) / (len(bank) + len(gl))) * 100

neg_bank = (bank['amount'] < 0).sum()
neg_gl = (gl['amount'] < 0).sum()
neg_rate = ((neg_bank + neg_gl) / (len(bank) + len(gl))) * 100

pending_flag = bank['desc'].str.contains('PENDING', case=False, na=False).sum()
pending_rate = (pending_flag / len(bank)) * 100

print("\nBẢNG KPI:")
print("-" * 60)
print(f"{'Data Completeness (%)':<35}: {data_completeness:>7.2f}%")
print(f"{'Currency Consistency (%)':<35}: {cur_consistency:>7.2f}%")
print(f"{'Negative Rate (%)':<35}: {neg_rate:>7.2f}%")
print(f"{'Pending Flag (%)':<35}: {pending_rate:>7.2f}%")

run_id = datetime.now().strftime("%Y-%m-%d_%H")
audit_data = {
    "run_id": run_id,
    "input_hash": input_hash,
    "records_bank": len(bank),
    "records_gl": len(gl),
    "records_fx": len(fx),
    "detected_currencies": valid_currencies,
    "kpi": {
        "data_completeness_pct": round(data_completeness, 2),
        "currency_consistency_pct": round(cur_consistency, 2),
        "negative_rate_pct": round(neg_rate, 2),
        "pending_flag_pct": round(pending_rate, 2)
    },
    "timestamp": datetime.now().isoformat()
}

with open(str(thư_mục_output / 'DQ_audit.json'), 'w', encoding='utf-8') as f:
    json.dump(audit_data, f, indent=2, ensure_ascii=False)

print(f"✓ File audit đã lưu: {thư_mục_output / 'DQ_audit.json'}")

print("\nVẽ biểu đồ...")

bank['txn_date'] = pd.to_datetime(bank['txn_date'], errors='coerce')

plt.figure(figsize=(12,6))
sns.histplot(bank[bank['amount']>0]['amount'], bins=30, color='#007ACC', kde=True)
plt.title('Phân bố số tiền giao dịch', fontsize=14, fontweight='bold')
plt.xlabel('Số tiền', fontsize=12)
plt.ylabel('Tần suất', fontsize=12)
plt.tight_layout()
plt.savefig(str(thư_mục_output / 'amount_histogram.png'), dpi=300)
plt.close()

plt.figure(figsize=(14,6))
daily = bank.groupby('txn_date')['amount'].sum().sort_index()
plt.plot(daily.index, daily.values, marker='o', color='#E74C3C', linewidth=2)
plt.fill_between(daily.index, daily.values, color='#FADBD8', alpha=0.4)
plt.title('Tổng số tiền theo ngày (Zigzag)', fontsize=14, fontweight='bold')
plt.xlabel('Ngày giao dịch')
plt.ylabel('Số tiền')
plt.tight_layout()
plt.savefig(str(thư_mục_output / 'txn_timeline.png'), dpi=300)
plt.close()

def classify_transaction(desc, amount):
    """Phân loại giao dịch dựa trên mô tả và số tiền"""
    desc_upper = str(desc).upper()

    if amount < 0:
        if 'ADJUSTMENT' in desc_upper:
            return 'Điều chỉnh'
        elif 'FEE' in desc_upper or 'CHARGE' in desc_upper:
            return 'Phí ngân hàng'
        else:
            return 'Hoàn tiền'

    if 'TUITION' in desc_upper or 'COURSE' in desc_upper:
        return 'Học phí'
    elif 'SEMINAR' in desc_upper:
        return 'Hội thảo'
    elif 'CONSULTING' in desc_upper or 'CONSULTANT' in desc_upper:
        return 'Tư vấn'
    elif 'REMITTANCE' in desc_upper:
        return 'Chuyển tiền quốc tế'
    elif 'PAYMENT' in desc_upper:
        return 'Thanh toán khác'
    else:
        return 'Khác'

bank['txn_type'] = bank.apply(lambda row: classify_transaction(row['desc'], row['amount']), axis=1)

plt.figure(figsize=(10, 8))
txn_counts = bank['txn_type'].value_counts()

color_map = {
    'Học phí': '#3498DB',                           
    'Phí ngân hàng': '#E74C3C',         
    'Hội thảo': '#F39C12',               
    'Tư vấn': '#2ECC71',                     
    'Chuyển tiền quốc tế': '#9B59B6',      
    'Thanh toán khác': '#1ABC9C',              
    'Điều chỉnh': '#E67E22',                 
    'Hoàn tiền': '#95A5A6',              
    'Khác': '#BDC3C7'                         
}
colors = [color_map.get(cat, '#95A5A6') for cat in txn_counts.index]

plt.pie(txn_counts.values, labels=txn_counts.index, autopct='%1.1f%%',
        colors=colors, startangle=90,
        textprops={'fontsize': 11, 'fontweight': 'bold'},
        explode=[0.05 if i == 0 else 0 for i in range(len(txn_counts))])                         
plt.title('Phân bố loại giao dịch', fontsize=16, fontweight='bold', pad=20)
plt.tight_layout()
plt.savefig(str(thư_mục_output / 'txn_type_pie_chart.png'), dpi=300, bbox_inches='tight')
plt.close()
print(f"✓ Biểu đồ tròn loại giao dịch: {txn_counts.to_dict()}")

plt.figure(figsize=(10, 8))
curr_counts = bank['currency'].value_counts()
currency_colors = {
    'VND': '#45B7D1',              
    'USD': '#2ECC71',           
    'EUR': '#F39C12',            
    'JPY': '#E74C3C',      
    'GBP': '#9B59B6'        
}
colors = [currency_colors.get(curr, '#95A5A6') for curr in curr_counts.index]

plt.pie(curr_counts.values, labels=curr_counts.index, autopct='%1.1f%%',
        colors=colors, startangle=90,
        textprops={'fontsize': 12, 'fontweight': 'bold'})
plt.title('Phân bố tiền tệ', fontsize=14, fontweight='bold', pad=20)
plt.tight_layout()
plt.savefig(str(thư_mục_output / 'currency_pie_chart.png'), dpi=300, bbox_inches='tight')
plt.close()
print(f"✓ Biểu đồ tròn tiền tệ: {curr_counts.to_dict()}")

plt.figure(figsize=(14,6))
bank_sorted = bank.sort_values('txn_date')
cum = bank_sorted['amount'].cumsum()
plt.plot(bank_sorted['txn_date'], cum, color='#27AE60', marker='o', linewidth=2)
plt.fill_between(bank_sorted['txn_date'], cum, color='#A9DFBF', alpha=0.3)
plt.title('Tổng tích luỹ theo thời gian', fontsize=14, fontweight='bold')
plt.xlabel('Ngày')
plt.ylabel('Tổng tích luỹ')
plt.tight_layout()
plt.savefig(str(thư_mục_output / 'cumulative_zigzag.png'), dpi=300)
plt.close()

print("✓ Biểu đồ đã được tạo thành công.")

print("\n" + "="*80)
print("PHÂN TÍCH HOÀN TẤT")
print("="*80)
print(f"Hash đầu vào: {input_hash}")
print(f"Các file output được lưu tại thư mục: {thư_mục_output}")
print(" - DQ_report.csv")
print(" - DQ_audit.json")
print(" - amount_histogram.png")
print(" - txn_timeline.png")
print(" - txn_type_pie_chart.png")
print(" - currency_pie_chart.png")
print(" - cumulative_zigzag.png")
