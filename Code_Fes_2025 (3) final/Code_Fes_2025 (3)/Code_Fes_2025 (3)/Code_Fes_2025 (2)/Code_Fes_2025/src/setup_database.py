# -*- coding: utf-8 -*-
"""
Thiết lập SQLite Database từ các file CSV output
Tạo database pipeline_results.db với các bảng từ CSV files
"""
import sqlite3
import pandas as pd
from pathlib import Path
import sys

# Setup encoding cho Windows
if sys.platform == 'win32':
    import io
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except:
        pass

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent
output_dir = root_dir / "output"
db_path = root_dir / "pipeline_results.db"

def read_csv_safe(file_path):
    """Đọc CSV với fallback encoding"""
    encodings = ['utf-8-sig', 'utf-8', 'cp1252', 'latin1']
    for enc in encodings:
        try:
            return pd.read_csv(file_path, encoding=enc, low_memory=False)
        except (UnicodeDecodeError, UnicodeError):
            continue
    # Nếu tất cả đều fail, thử với errors='replace'
    return pd.read_csv(file_path, encoding='utf-8', errors='replace', low_memory=False)

def setup_database():
    """Thiết lập SQLite database từ các file CSV"""
    print("\n" + "="*70)
    print("=== THIẾT LẬP DATABASE PIPELINE RESULTS ===")
    print("="*70)
    
    # Xóa database cũ nếu có
    if db_path.exists():
        print(f"⚠️ Database cũ tồn tại: {db_path}")
        response = input("Bạn có muốn xóa và tạo lại? (y/n): ").strip().lower()
        if response == 'y':
            db_path.unlink()
            print("✓ Đã xóa database cũ")
        else:
            print("ℹ️ Giữ nguyên database cũ, chỉ cập nhật dữ liệu")
    
    # Tạo kết nối database
    conn = sqlite3.connect(str(db_path))
    print(f"✓ Đã tạo/kết nối database: {db_path}")
    
    # Danh sách các file CSV cần import
    csv_files = {
        'reconcile_result': output_dir / 'reconcile_result.csv',
        'kpi_log': output_dir / 'kpi_log.csv',
        'kpi_delta': output_dir / 'kpi_delta.csv',
        'adjusted_pairs': output_dir / 'adjusted_pairs.csv',
        'silver_candidates': output_dir / 'silver_candidates.csv',
        'gold_layer_output': output_dir / 'gold_layer_output.csv',  # Nếu có CSV version
        'matched_pairs': output_dir / 'matched_pairs.csv',
        'scored_candidates': output_dir / 'scored_candidates_full.csv',
        'candidate_pairs': output_dir / 'candidate_pairs.csv',
        'bank_fx': output_dir / 'bank_fx.csv',
        'bank_clean': output_dir / 'bank_clean.csv',
        'gl_clean': output_dir / 'gl_clean.csv',
        'dq_report': output_dir / 'DQ_report.csv',
    }
    
    imported_count = 0
    skipped_count = 0
    
    for table_name, csv_file in csv_files.items():
        if csv_file.exists():
            try:
                print(f"\n→ Đang import {csv_file.name} → bảng '{table_name}'...")
                df = read_csv_safe(csv_file)
                
                if df.empty:
                    print(f"  ⚠️ File rỗng, bỏ qua")
                    skipped_count += 1
                    continue
                
                # Làm sạch tên cột (loại bỏ khoảng trắng, ký tự đặc biệt)
                df.columns = [col.strip().replace(' ', '_').replace('-', '_') for col in df.columns]
                
                # Import vào SQLite (replace mode: xóa bảng cũ và tạo mới)
                df.to_sql(table_name, conn, if_exists='replace', index=False)
                
                print(f"  ✓ Đã import {len(df):,} dòng vào bảng '{table_name}'")
                imported_count += 1
                
            except Exception as e:
                print(f"  ❌ Lỗi khi import {csv_file.name}: {e}")
                skipped_count += 1
        else:
            print(f"  ℹ️ Không tìm thấy {csv_file.name}, bỏ qua")
            skipped_count += 1
    
    # Tạo index để tăng tốc truy vấn
    print("\n→ Đang tạo indexes...")
    try:
        # Index cho reconcile_result
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reconcile_bank_ref ON reconcile_result(bank_ref)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reconcile_gl_doc ON reconcile_result(gl_doc)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reconcile_match_status ON reconcile_result(match_status)")
        
        # Index cho kpi_log
        conn.execute("CREATE INDEX IF NOT EXISTS idx_kpi_metric ON kpi_log(metric)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_kpi_layer ON kpi_log(layer)")
        
        # Index cho adjusted_pairs
        conn.execute("CREATE INDEX IF NOT EXISTS idx_adjusted_bank_ref ON adjusted_pairs(bank_ref)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_adjusted_gl_doc ON adjusted_pairs(gl_doc)")
        
        print("  ✓ Đã tạo indexes")
    except Exception as e:
        print(f"  ⚠️ Lỗi khi tạo indexes: {e}")
    
    # Lưu và đóng kết nối
    conn.commit()
    conn.close()
    
    print("\n" + "="*70)
    print("=== HOÀN THÀNH ===")
    print("="*70)
    print(f"✓ Import thành công: {imported_count} bảng")
    print(f"⚠️ Bỏ qua: {skipped_count} bảng")
    print(f"📁 Database: {db_path}")
    print("\nBạn có thể sử dụng database này với SQL tool trong LangChain Agent.")
    print("="*70)

if __name__ == '__main__':
    setup_database()

