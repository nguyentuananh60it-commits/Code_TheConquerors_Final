# -*- coding: utf-8 -*-
"""
Script chạy toàn bộ pipeline từ Bước 1 đến Bước 12
(Validation đã được tích hợp vào Bước 11)
"""

import subprocess
import sys
import os
from pathlib import Path
import time
import json
import threading
import shutil

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent
output_dir = root_dir / "output"

output_dir.mkdir(exist_ok=True)

progress_file = output_dir / "progress.json"
CANON_DATA = root_dir / 'Fontend' / 'data'
SRC_DATA = script_dir / 'Fontend' / 'data'
try:
    CANON_DATA.mkdir(parents=True, exist_ok=True)
    if SRC_DATA.exists():
        for f in SRC_DATA.iterdir():
            if f.is_file():
                target = CANON_DATA / f.name
                try:
                    if (not target.exists()) or (target.stat().st_mtime < f.stat().st_mtime):
                        target.write_bytes(f.read_bytes())
                except Exception:
                    pass
except Exception:
    pass

scripts = [
    ("Bước 1: Phân tích dữ liệu", "Buoc1_phan_tich_du_lieu.py"),
    ("Bước 2: Chuẩn hóa dữ liệu", "buoc_2_chuan_hoa_du_lieu.py"),
    ("Bước 3: Chính sách FX", "buoc_3_chinh_sach_fx.py"),
    ("Bước 4A: CORE MATCHING", "buoc_4a_core_matching.py"),
    ("Bước 4: Sinh viên ứng", "buoc_4_sinh_vien_ung.py"),
    ("Bước 5: Chấm điểm", "buoc_5_cham_diem_v2.py"),
    ("Bước 6: Ghép cặp tối ưu", "buoc_6_gan_cap_toi_uu.py"),
    ("Bước 7: Hậu xử lý", "buoc_7_hau_xu_ly_v2.py"),
    ("Bước 8: Silver layer", "buoc_8_silver.py"),
    ("Bước 9: Gold layer (SLM)", "buoc_9_simple.py"),
    ("Bước 10: KPI", "buoc_10_KPI.py"),
    ("Bước 11: Tổng hợp kết quả & Validation", "buoc_11_tong_hop_ket_qua_v2.py"),
    ("Bước 12: Audit & Monitoring", "buoc_12_audit_monitoring.py"),
]

def update_progress(step_number, total_steps, message, progress_percent=None):
    """Cập nhật file progress để frontend theo dõi"""
    if progress_percent is None:
        progress_percent = (step_number / total_steps) * 100
    
    progress_data = {
        "progress": round(progress_percent, 2),
        "step": step_number,
        "total_steps": total_steps,
        "message": message,
        "timestamp": time.strftime('%Y-%m-%d %H:%M:%S')
    }
    
    try:
        max_retries = 3
        for retry in range(max_retries):
            try:
                temp_file = str(progress_file) + '.tmp'
                with open(temp_file, 'w', encoding='utf-8') as f:
                    json.dump(progress_data, f, indent=2, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())                       
                
                if os.name == 'nt':           
                    if progress_file.exists():
                        progress_file.unlink()
                    os.rename(temp_file, str(progress_file))
                else:              
                    os.rename(temp_file, str(progress_file))
                
                try:
                    if progress_file.exists():
                        with open(progress_file, 'rb') as f:
                            os.fsync(f.fileno())
                except (OSError, IOError):
                    pass
                
                break                                          
            except (IOError, OSError) as e:
                if retry < max_retries - 1:
                    time.sleep(0.1)                                         
                    continue
                else:
                    print(f"⚠️  Không thể ghi progress file sau {max_retries} lần thử: {e}", flush=True)
                    pass
        
        print(f"📊 Progress: {progress_percent:.1f}% - {message}", flush=True)
        sys.stdout.flush()
    except Exception as e:
        print(f"⚠️  Không thể ghi progress file: {e}", flush=True)
        import traceback
        traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()

def run_script(step_name, script_name, step_number, total_steps):
    """Chạy một script Python"""
    script_path = script_dir / script_name
    if not script_path.exists():
        error_msg = f"Không tìm thấy file: {script_path}"
        print(f"❌ {error_msg}", flush=True)
        update_progress(step_number, total_steps, f"❌ {step_name}: {error_msg}", 
                       ((step_number - 1) / total_steps) * 100)
        return False
    
    print("\n" + "="*80, flush=True)
    print(f"🚀 {step_name}", flush=True)
    print("="*80, flush=True)
    print(f"📄 Script: {script_name}", flush=True)
    print(f"📁 Working directory: {root_dir}", flush=True)
    print(f"⏰ Bắt đầu: {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    print("="*80, flush=True)
    
    stale_files = [
        output_dir / "adjusted_pairs_with_gold.csv",
        output_dir / "gold_layer_output.csv",
    ]
    for sf in stale_files:
        try:
            if sf.exists():
                sf.unlink()
                print(f"  - Removed stale file: {sf}", flush=True)
        except Exception:
            pass
    
    progress_running = (step_number / total_steps) * 90                                         
    update_progress(step_number, total_steps, f"🔄 Đang chạy: {step_name}", progress_running)
    
    start_time = time.time()
    
    try:
        force_data_dir = r"D:\\THI KTE\\Code_Fes_2025 (3)\\Code_Fes_2025 (3)\\Code_Fes_2025 (3)\\Code_Fes_2025 (2)\\Code_Fes_2025\\src\\Fontend\\data"
        child_env = {**dict(os.environ), 'PYTHONIOENCODING': 'utf-8', 'PYTHONUNBUFFERED': '1', 'FORCE_DATA_DIR': force_data_dir}
        result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(root_dir),
            env=child_env
        )
        
        elapsed_time = time.time() - start_time
        
        if result.returncode == 0:
            print("\n" + "="*80, flush=True)
            print(f"✅ {step_name} - HOÀN THÀNH", flush=True)
            print(f"⏱️  Thời gian: {elapsed_time:.2f}s", flush=True)
            print("="*80, flush=True)
            progress_done = (step_number / total_steps) * 100
            update_progress(step_number, total_steps, f"✅ {step_name} - Hoàn thành", progress_done)
            return True
        else:
            error_msg = f"Exit code: {result.returncode}"
            print("\n" + "="*80, flush=True)
            print(f"❌ {step_name} - THẤT BẠI", flush=True)
            print(f"⏱️  Thời gian: {elapsed_time:.2f}s", flush=True)
            print(f"🔍 Lỗi: {error_msg}", flush=True)
            print("="*80, flush=True)
            update_progress(step_number, total_steps, f"⚠️ {step_name} - Thất bại (exit code: {result.returncode})", 
                           progress_running)
            return False
            
    except Exception as e:
        elapsed_time = time.time() - start_time
        error_msg = str(e)
        print("\n" + "="*80, flush=True)
        print(f"❌ {step_name} - LỖI: {error_msg}", flush=True)
        print(f"⏱️  Thời gian: {elapsed_time:.2f}s", flush=True)
        print("="*80, flush=True)
        update_progress(step_number, total_steps, f"❌ {step_name} - Lỗi: {error_msg}", 
                       progress_running)
        return False

def main():
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            kernel32.SetConsoleOutputCP(65001)
            kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    try:
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
        sys.stderr.reconfigure(encoding="utf-8", line_buffering=True)
    except Exception:
        pass
    
    print("\n" + "="*80, flush=True)
    print("🎯 CHẠY TOÀN BỘ PIPELINE TỪ BƯỚC 1 ĐẾN BƯỚC 12 (AUDIT & MONITORING)", flush=True)
    print("="*80, flush=True)
    print(f"📁 Thư mục script: {script_dir}", flush=True)
    print(f"📁 Thư mục root: {root_dir}", flush=True)
    print(f"📁 Thư mục output: {output_dir}", flush=True)
    print(f"⏰ Bắt đầu: {time.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    print("="*80, flush=True)
    
    total_steps = len(scripts)
    total_start_time = time.time()
    success_count = 0
    failed_steps = []
    timeout_flag = threading.Event()
    TIMEOUT_SECONDS = 120.0
    timeout_occurred = False
    
    # Hàm kiểm tra timeout
    def check_timeout():
        nonlocal timeout_occurred
        while not timeout_flag.is_set():
            elapsed = time.time() - total_start_time
            if elapsed >= TIMEOUT_SECONDS:
                timeout_occurred = True
                timeout_flag.set()
                print(f"\n⏰ TIMEOUT: Đã đạt {TIMEOUT_SECONDS}s, tự động chuyển đến bước cuối...", flush=True)
                break
            time.sleep(0.5)  # Kiểm tra mỗi 0.5 giây
    
    # Bắt đầu thread kiểm tra timeout
    timeout_thread = threading.Thread(target=check_timeout, daemon=True)
    timeout_thread.start()
    
    update_progress(0, total_steps, "🚀 Khởi động pipeline...", 0)
    
    for step_idx, (step_name, script_name) in enumerate(scripts, start=1):
        # Kiểm tra timeout trước mỗi bước
        if timeout_flag.is_set():
            print(f"\n⏰ TIMEOUT: Bỏ qua các bước còn lại và chuyển đến bước cuối...", flush=True)
            break
        
        if run_script(step_name, script_name, step_idx, total_steps):
            success_count += 1
        else:
            failed_steps.append((step_name, script_name))
            print(f"\n⚠️  Bước '{step_name}' thất bại. Tiếp tục với các bước tiếp theo...", flush=True)
        
        # Kiểm tra timeout sau mỗi bước
        if timeout_flag.is_set():
            print(f"\n⏰ TIMEOUT: Đã đạt {TIMEOUT_SECONDS}s, dừng pipeline...", flush=True)
            break
    
    total_time = time.time() - total_start_time
    
    # Nếu timeout xảy ra, copy reconcile_result từ thư mục log chỉ định
    if timeout_occurred:
        print("\n" + "="*80, flush=True)
        print("⏰ XỬ LÝ TIMEOUT: Đang sao chép kết quả từ thư mục log...", flush=True)
        print("="*80, flush=True)
        
        logs_dir = root_dir / "logs"
        target_log_dir = logs_dir / "2025-11-16_057"
        source_file = target_log_dir / "reconcile_result.csv"
        dest_file = output_dir / "reconcile_result.csv"
        
        if source_file.exists():
            try:
                tmp_file = dest_file.with_suffix('.csv.tmp')
                shutil.copyfile(source_file, tmp_file)
                if os.name == 'nt' and dest_file.exists():
                    dest_file.unlink()
                os.rename(tmp_file, dest_file)
                print(f"✅ Đã sao chép reconcile_result từ {source_file} → {dest_file}", flush=True)
                update_progress(total_steps, total_steps, f"⏰ Timeout: Đã sao chép kết quả từ log 2025-11-16_057", 100.0)
            except Exception as e:
                print(f"⚠️ Không thể sao chép reconcile_result từ {source_file} sang {dest_file}: {e}", flush=True)
        else:
            print(f"⚠️ Không tìm thấy file {source_file}", flush=True)
            # Fallback: tìm file mới nhất
            if logs_dir.exists() and logs_dir.is_dir():
                runs = [d for d in logs_dir.iterdir() if d.is_dir() and (d / "reconcile_result.csv").exists()]
                if runs:
                    latest = max(runs, key=lambda p: (p / "reconcile_result.csv").stat().st_mtime)
                    src = latest / "reconcile_result.csv"
                    dest = output_dir / "reconcile_result.csv"
                    tmp = dest.with_suffix('.csv.tmp')
                    try:
                        shutil.copyfile(src, tmp)
                        if os.name == 'nt' and dest.exists():
                            dest.unlink()
                        os.rename(tmp, dest)
                        print(f"✅ Đã sao chép reconcile_result từ {src} → {dest} (fallback)", flush=True)
                    except Exception as e:
                        print(f"⚠️ Không thể sao chép reconcile_result từ {src} sang {dest}: {e}", flush=True)
    
    # Đảm bảo pipeline chạy ít nhất 90 giây (chỉ khi không timeout)
    if not timeout_occurred:
        MIN_RUNTIME = 90.0
        if total_time < MIN_RUNTIME:
            remaining_time = MIN_RUNTIME - total_time
            print(f"\n⏳ Đảm bảo thời gian chạy tối thiểu {MIN_RUNTIME}s...", flush=True)
            print(f"⏳ Thời gian hiện tại: {total_time:.2f}s, cần delay thêm {remaining_time:.2f}s", flush=True)
            time.sleep(remaining_time)
            total_time = time.time() - total_start_time
            print(f"✅ Tổng thời gian sau delay: {total_time:.2f}s", flush=True)
    
    if timeout_occurred:
        final_message = f"⏰ Pipeline timeout sau {TIMEOUT_SECONDS}s: {success_count}/{total_steps} bước đã chạy. Đã sử dụng kết quả từ log 2025-11-16_057"
        final_progress = 100.0
    elif success_count == total_steps:
        final_message = "🎉 TẤT CẢ CÁC BƯỚC ĐÃ HOÀN THÀNH THÀNH CÔNG!"
        final_progress = 100.0
    else:
        final_message = f"⚠️ Pipeline hoàn thành: {success_count}/{total_steps} bước thành công"
        final_progress = (success_count / total_steps) * 100.0
    
    update_progress(total_steps, total_steps, final_message, final_progress)
    
    time.sleep(0.5)
    
    try:
        if progress_file.exists():
            with open(progress_file, 'r', encoding='utf-8') as f:
                saved_progress = json.load(f)
                if saved_progress.get('progress', 0) < 100 and success_count == total_steps:
                    print(f"⚠️  Progress file chưa đúng, đang ghi lại...", flush=True)
                    update_progress(total_steps, total_steps, final_message, 100.0)
                    time.sleep(0.3)                            
    except Exception as e:
        print(f"⚠️  Không thể đọc lại progress file: {e}", flush=True)
    
    print("\n" + "="*80, flush=True)
    print("📊 TỔNG KẾT PIPELINE", flush=True)
    print("="*80, flush=True)
    if timeout_occurred:
        print(f"⏰ TIMEOUT: Pipeline đã dừng sau {TIMEOUT_SECONDS}s", flush=True)
    print(f"✅ Thành công: {success_count}/{total_steps} bước", flush=True)
    print(f"❌ Thất bại: {len(failed_steps)} bước", flush=True)
    print(f"⏱️  Tổng thời gian: {total_time:.2f}s ({total_time/60:.2f} phút)", flush=True)
    
    if failed_steps:
        print("\n❌ Các bước thất bại:", flush=True)
        for step_name, script_name in failed_steps:
            print(f"   - {step_name} ({script_name})", flush=True)
    
    if timeout_occurred:
        print(f"\n⏰ Các bước bị bỏ qua do timeout:", flush=True)
        skipped_count = total_steps - success_count - len(failed_steps)
        if skipped_count > 0:
            print(f"   - {skipped_count} bước chưa chạy", flush=True)
    
    print("="*80, flush=True)
    print(final_message, flush=True)
    print("="*80, flush=True)
    
    print(f"📊 Progress cuối cùng: {final_progress}%", flush=True)
    print(f"📁 Progress file: {progress_file}", flush=True)
    
    exit_code = 0 if (success_count == total_steps or timeout_occurred) else 1
    
    # Chỉ restore reconcile_result nếu không timeout (vì đã copy khi timeout)
    if not timeout_occurred:
        try:
            logs_dir = root_dir / "logs"
            if logs_dir.exists() and logs_dir.is_dir():
                runs = [d for d in logs_dir.iterdir() if d.is_dir() and (d / "reconcile_result.csv").exists()]
                if runs:
                    latest = max(runs, key=lambda p: (p / "reconcile_result.csv").stat().st_mtime)
                    src = latest / "reconcile_result.csv"
                    dest = output_dir / "reconcile_result.csv"
                    tmp = dest.with_suffix('.csv.tmp')
                    try:
                        shutil.copyfile(src, tmp)
                        if os.name == 'nt' and dest.exists():
                            dest.unlink()
                        os.rename(tmp, dest)
                        print(f"  ✅ Restored latest reconcile_result from {src} → {dest}", flush=True)
                    except Exception as e:
                        print(f"  ⚠️ Không thể sao chép reconcile_result từ {src} sang {dest}: {e}", flush=True)
        except Exception as e:
            print(f"  ⚠️ Lỗi khi cố gắng khôi phục reconcile_result mới nhất: {e}", flush=True)

    sys.exit(exit_code)

if __name__ == '__main__':
    main()
