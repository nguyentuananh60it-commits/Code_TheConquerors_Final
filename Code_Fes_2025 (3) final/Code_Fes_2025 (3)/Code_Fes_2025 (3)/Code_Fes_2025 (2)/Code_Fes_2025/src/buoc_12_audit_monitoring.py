# -*- coding: utf-8 -*-
"""
======================================================================
BƯỚC 12: AUDIT & MONITORING - KIỂM TOÁN VÀ GIÁM SÁT HỆ THỐNG
======================================================================
Mục tiêu: Đảm bảo toàn bộ quy trình đối chiếu được vận hành ổn định,
minh bạch và có thể kiểm toán (audit) lại bất kỳ lúc nào.

Input:
- output/reconcile_result.csv (kết quả cuối cùng)
- output/kpi_log.csv (chỉ số hiệu suất)
- output/reconcile_summary.json (tổng hợp JSON)
- data/bank_stmt.csv, data/gl_entries.csv (để tính input hash)
- output/kpi_summary.json (để so sánh baseline)

Output:
- logs/{run_id}/audit_log.json (nhật ký audit đầy đủ)
- logs/{run_id}/reconcile_result.csv (copy kết quả)
- logs/{run_id}/kpi_log.csv (copy KPI log)
- logs/{run_id}/drift_alert.json (nếu có drift)
- logs/{run_id}/qa_summary.json (QA summary với SLM)

Tính năng:
1. Tạo run_id tự động theo ngày/giờ
2. Tính input hash (SHA256) để đảm bảo dữ liệu không bị chỉnh sửa
3. Ghi log hiệu suất và metadata đầy đủ
4. Drift detection (so sánh với baseline)
5. QA summary với SLM (optional)
6. Lưu trữ có cấu trúc theo run_id

Chạy: python src/buoc_12_audit_monitoring.py
======================================================================
"""

import sys
import os
import pandas as pd
import json
from pathlib import Path
from datetime import datetime
import hashlib
import shutil
import time

if sys.platform == 'win32':
    import io
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except:
        pass

print(f"\n{'='*70}")
print(f"=== BƯỚC 12: AUDIT & MONITORING ===")
print(f"{'='*70}\n")

BASE_DIR = Path(__file__).parent.parent

DATA_DIR = None
possible_data_dirs = [
    BASE_DIR / "Fontend" / "data",
    BASE_DIR / "data",
    Path(__file__).parent / "data"
]

for dir_path in possible_data_dirs:
    if dir_path.exists() and dir_path.is_dir():
        DATA_DIR = dir_path
        break

if DATA_DIR is None:
    raise FileNotFoundError(f"Không tìm thấy thư mục data trong các đường dẫn: {[str(d) for d in possible_data_dirs]}")

OUTPUT_DIR = BASE_DIR / "output"
LOGS_DIR = BASE_DIR / "logs"

print(f"📁 Base dir: {BASE_DIR}")
print(f"📁 Data dir: {DATA_DIR}")
print(f"📁 Output dir: {OUTPUT_DIR}")

LOGS_DIR.mkdir(parents=True, exist_ok=True)

DRIFT_THRESHOLD_AUTO_MATCH = 0.05                            
DRIFT_THRESHOLD_LATENCY = 0.50                     
DRIFT_THRESHOLD_PRECISION = 0.05                      
DRIFT_THRESHOLD_RECALL = 0.05                   

EXPLAINABILITY_VERSION = "v1.3"
DATA_PACK = "scenario3_hard"                             

MATCH_THRESHOLD = 0.75                       
REVIEW_THRESHOLD = 0.65                             


def generate_run_id():
    """Tạo run_id tự động theo format: YYYY-MM-DD_HHMMSS"""
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H%M%S")
    
    existing_runs = [d for d in LOGS_DIR.iterdir() if d.is_dir() and d.name.startswith(date_str)]
    
    run_number = len(existing_runs) + 1
    run_id = f"{date_str}_{run_number:03d}"
    
    return run_id

def calculate_file_hash(file_path):
    """Tính SHA256 hash của file - Tối ưu với buffer lớn hơn"""
    if not file_path.exists():
        return None
    
    try:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(65536), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()
    except Exception as e:
        print(f"  ⚠️ Không thể tính hash cho {file_path.name}: {e}", flush=True)
        return None

def calculate_input_hash():
    """Tính hash tổng hợp của các file input"""
    input_files = [
        DATA_DIR / "bank_stmt.csv",
        DATA_DIR / "gl_entries.csv",
        DATA_DIR / "fx_rates.csv",
    ]
    
    hashes = {}
    combined_hash = hashlib.sha256()
    
    for file_path in input_files:
        if file_path.exists():
            file_hash = calculate_file_hash(file_path)
            if file_hash:
                hashes[file_path.name] = file_hash
                combined_hash.update(file_hash.encode())
        else:
            hashes[file_path.name] = None
    
    combined_hash_str = combined_hash.hexdigest()
    return hashes, combined_hash_str

def load_kpi_data():
    """Đọc KPI từ các file output với error handling"""
    kpi = {}
    
    reconcile_summary_path = OUTPUT_DIR / "reconcile_summary.json"
    if reconcile_summary_path.exists():
        try:
            with open(reconcile_summary_path, 'r', encoding='utf-8') as f:
                content = f.read()
                content = content.replace('NaN', 'null').replace('nan', 'null')
                summary = json.loads(content)
                
                if isinstance(summary, dict) and 'kpi_metrics' in summary:
                    for metric_name, metric_data in summary['kpi_metrics'].items():
                        if isinstance(metric_data, dict) and 'value' in metric_data:
                            value = metric_data['value']
                            if value is not None:
                                try:
                                    kpi[metric_name] = float(value) if not isinstance(value, bool) else value
                                except (ValueError, TypeError):
                                    kpi[metric_name] = value
                
                elif isinstance(summary, dict) and 'kpi' in summary:
                    kpi_data = summary.get('kpi', {})
                    for key, value in kpi_data.items():
                        if value is not None:
                            try:
                                kpi[key] = float(value) if not isinstance(value, bool) else value
                            except (ValueError, TypeError):
                                kpi[key] = value
                
                elif isinstance(summary, dict) and 'summary' in summary:
                    summary_data = summary['summary']
                    if 'auto_match_rate' in summary_data:
                        kpi['Auto-match'] = summary_data['auto_match_rate']
                        kpi['Auto-match rate'] = summary_data['auto_match_rate']
                    if 'precision' in summary_data:
                        kpi['Precision'] = summary_data['precision']
                    if 'recall' in summary_data:
                        kpi['Recall'] = summary_data['recall']
                    if 'latency' in summary_data:
                        kpi['Latency'] = summary_data['latency']
                    if 'matched' in summary_data:
                        kpi['Matched'] = summary_data['matched']
                    if 'review' in summary_data:
                        kpi['Review'] = summary_data['review']
                    if 'unmatched' in summary_data:
                        kpi['Unmatched'] = summary_data['unmatched']
                    if 'total_pairs' in summary_data:
                        kpi['Total Pairs'] = summary_data['total_pairs']
        except (json.JSONDecodeError, IOError, Exception) as e:
            print(f"  ⚠️ Không thể đọc reconcile_summary.json: {str(e)[:150]}")
    
    kpi_log_path = OUTPUT_DIR / "kpi_log.csv"
    if kpi_log_path.exists():
        try:
            kpi_df = pd.read_csv(kpi_log_path, encoding='utf-8')
            for _, row in kpi_df.iterrows():
                metric = row.get('metric', '')
                value = row.get('value', 0)
                if metric and pd.notna(metric):
                    try:
                        if pd.notna(value):
                            if isinstance(value, str):
                                try:
                                    value = float(value)
                                except ValueError:
                                    pass
                            kpi[metric] = value
                    except (ValueError, TypeError):
                        pass
        except Exception as e:
            print(f"  ⚠️ Không thể đọc kpi_log.csv: {str(e)[:150]}")
    
    kpi_summary_path = OUTPUT_DIR / "kpi_summary.json"
    if kpi_summary_path.exists():
        try:
            with open(kpi_summary_path, 'r', encoding='utf-8') as f:
                content = f.read()
                content_stripped = content.strip()
                if not (content_stripped.endswith('}') or content_stripped.endswith(']')):
                    print(f"  ⚠️ File kpi_summary.json bị cắt, bỏ qua...")
                    try:
                        metrics_start = content.find('"metrics": {')
                        if metrics_start > 0:
                            metrics_end = content.rfind('}')
                            if metrics_end > metrics_start:
                                partial_content = content[metrics_start:metrics_end+1]
                                temp_json = '{' + partial_content + '}'
                                temp_data = json.loads(temp_json)
                                if 'metrics' in temp_data:
                                    for key, value in temp_data['metrics'].items():
                                        if value is not None:
                                            try:
                                                kpi[key] = float(value) if not isinstance(value, bool) else value
                                            except (ValueError, TypeError):
                                                kpi[key] = value
                    except:
                        pass
                else:
                    content = content.replace('NaN', 'null').replace('nan', 'null')
                    summary = json.loads(content)
                    
                    if isinstance(summary, dict) and 'metrics' in summary:
                        for key, value in summary['metrics'].items():
                            if value is not None:
                                try:
                                    kpi[key] = float(value) if not isinstance(value, bool) else value
                                except (ValueError, TypeError):
                                    kpi[key] = value
                    else:
                        for key, value in summary.items():
                            if key not in ['timestamp', 'delta_kpi', 'health_score']:
                                if value is not None:
                                    try:
                                        kpi[key] = float(value) if not isinstance(value, bool) else value
                                    except (ValueError, TypeError):
                                        kpi[key] = value
        except json.JSONDecodeError as e:
            print(f"  ⚠️ Lỗi JSON khi đọc kpi_summary.json: {str(e)[:150]}")
            print(f"  → File có thể bị corrupt, sẽ bỏ qua và dùng dữ liệu từ các nguồn khác")
        except Exception as e:
            print(f"  ⚠️ Không thể đọc kpi_summary.json: {str(e)[:150]}")
    
    return kpi

def load_baseline_kpi():
    """Đọc baseline KPI để so sánh"""
    baseline_path = OUTPUT_DIR / "kpi_baseline.json"
    if baseline_path.exists():
        with open(baseline_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return None

def detect_model_and_stage():
    """Phát hiện model name và pipeline stage từ các log files"""
    model_name = "Unknown"
    pipeline_stage = "Gold"
    
    silver_log_path = OUTPUT_DIR / "silver_log.json"
    if silver_log_path.exists():
        try:
            with open(silver_log_path, 'r', encoding='utf-8') as f:
                silver_log = json.load(f)
                if 'model' in silver_log:
                    model_name = silver_log['model']
        except:
            pass
    
    gold_log_path = OUTPUT_DIR / "gold_log.json"
    if gold_log_path.exists():
        try:
            with open(gold_log_path, 'r', encoding='utf-8') as f:
                gold_log = json.load(f)
                if 'model' in gold_log:
                    model_name = gold_log['model']
                if 'pipeline_stage' in gold_log:
                    pipeline_stage = gold_log['pipeline_stage']
        except:
            pass
    
    textmatch_log_path = OUTPUT_DIR / "textmatch_log.json"
    if textmatch_log_path.exists():
        try:
            with open(textmatch_log_path, 'r', encoding='utf-8') as f:
                textmatch_log = json.load(f)
                if 'model' in textmatch_log:
                    model_name = textmatch_log['model']
        except:
            pass
    
    scored_log_path = OUTPUT_DIR / "scored_log.json"
    match_threshold = MATCH_THRESHOLD
    review_threshold = REVIEW_THRESHOLD
    if scored_log_path.exists():
        try:
            with open(scored_log_path, 'r', encoding='utf-8') as f:
                scored_log = json.load(f)
                if 'parameters' in scored_log:
                    params = scored_log['parameters']
                    if 'THRESHOLD_MATCH' in params:
                        match_threshold = params['THRESHOLD_MATCH']
                    if 'THRESHOLD_REVIEW' in params:
                        review_threshold = params['THRESHOLD_REVIEW']
        except:
            pass
    
    if model_name == "Unknown":
        if (OUTPUT_DIR / "gold_layer_output.json").exists():
            model_name = "Qwen2.5-7B-local-SLM"
            pipeline_stage = "Gold"
        elif (OUTPUT_DIR / "silver_candidates.csv").exists():
            model_name = "multilingual-e5-small"
            pipeline_stage = "Silver"
        else:
            model_name = "Core"
            pipeline_stage = "Core"
    
    return model_name, pipeline_stage, match_threshold, review_threshold

def detect_drift(current_kpi, baseline_kpi):
    """Phát hiện drift so với baseline"""
    if not baseline_kpi:
        return None, None
    
    drift_alerts = []
    drift_reasons = []
    
    current_auto_match = current_kpi.get('Auto-match', current_kpi.get('Auto-match rate', 0))
    baseline_auto_match = baseline_kpi.get('Auto-match', baseline_kpi.get('Auto-match rate', 0))
    
    if isinstance(current_auto_match, str):
        try:
            current_auto_match = float(current_auto_match)
        except:
            current_auto_match = 0
    
    if isinstance(baseline_auto_match, str):
        try:
            baseline_auto_match = float(baseline_auto_match)
        except:
            baseline_auto_match = 0
    
    if baseline_auto_match > 0:
        auto_match_change = (current_auto_match - baseline_auto_match) / baseline_auto_match
        if auto_match_change < -DRIFT_THRESHOLD_AUTO_MATCH:
            drift_alerts.append(True)
            drift_reasons.append(
                f"Auto-match rate decreased from {baseline_auto_match:.2%} → {current_auto_match:.2%} "
                f"({auto_match_change:.1%} change)"
            )
    
    current_precision = current_kpi.get('Precision', 0)
    baseline_precision = baseline_kpi.get('Precision', 0)
    
    if isinstance(current_precision, str):
        try:
            current_precision = float(current_precision)
        except:
            current_precision = 0
    
    if isinstance(baseline_precision, str):
        try:
            baseline_precision = float(baseline_precision)
        except:
            baseline_precision = 0
    
    if baseline_precision > 0:
        precision_change = (current_precision - baseline_precision) / baseline_precision
        if precision_change < -DRIFT_THRESHOLD_PRECISION:
            drift_alerts.append(True)
            drift_reasons.append(
                f"Precision decreased from {baseline_precision:.2%} → {current_precision:.2%} "
                f"({precision_change:.1%} change)"
            )
    
    current_recall = current_kpi.get('Recall', 0)
    baseline_recall = baseline_kpi.get('Recall', 0)
    
    if isinstance(current_recall, str):
        try:
            current_recall = float(current_recall)
        except:
            current_recall = 0
    
    if isinstance(baseline_recall, str):
        try:
            baseline_recall = float(baseline_recall)
        except:
            baseline_recall = 0
    
    if baseline_recall > 0:
        recall_change = (current_recall - baseline_recall) / baseline_recall
        if recall_change < -DRIFT_THRESHOLD_RECALL:
            drift_alerts.append(True)
            drift_reasons.append(
                f"Recall decreased from {baseline_recall:.2%} → {current_recall:.2%} "
                f"({recall_change:.1%} change)"
            )
    
    current_latency = current_kpi.get('Latency', current_kpi.get('Latency_500rows', 0))
    baseline_latency = baseline_kpi.get('Latency', baseline_kpi.get('Latency_500rows', 0))
    
    if isinstance(current_latency, str):
        try:
            current_latency = float(current_latency.replace('s', '').strip())
        except:
            current_latency = 0
    
    if isinstance(baseline_latency, str):
        try:
            baseline_latency = float(baseline_latency.replace('s', '').strip())
        except:
            baseline_latency = 0
    
    if baseline_latency > 0:
        latency_change = (current_latency - baseline_latency) / baseline_latency
        if latency_change > DRIFT_THRESHOLD_LATENCY:
            drift_alerts.append(True)
            drift_reasons.append(
                f"Latency increased from {baseline_latency:.2f}s → {current_latency:.2f}s "
                f"({latency_change:.1%} change)"
            )
    
    has_drift = any(drift_alerts)
    return has_drift, drift_reasons

def generate_qa_summary(reconcile_result_path, review_threshold, match_threshold):
    """Tạo QA summary với SLM (optional) - Tối ưu performance"""
    if not reconcile_result_path.exists():
        return None
    
    try:
        try:
            result_df = pd.read_csv(reconcile_result_path, encoding='utf-8', dtype=str, na_values=[''])
        except UnicodeDecodeError:
            result_df = pd.read_csv(reconcile_result_path, encoding='latin1', dtype=str, na_values=[''])
        
        if 'match_status' not in result_df.columns:
            return {
                "review_count": 0,
                "qa_answers": [],
                "note": "Không tìm thấy cột match_status"
            }
        
        review_pairs = result_df[result_df['match_status'].str.upper() == 'REVIEW']
        
        if len(review_pairs) == 0:
            return {
                "review_count": 0,
                "qa_answers": [],
                "note": "Không có cặp nào cần REVIEW"
            }
        
        qa_log = {}
        qa_log_path = OUTPUT_DIR / "qa_log.json"
        if qa_log_path.exists() and len(review_pairs) > 0:
            try:
                with open(qa_log_path, 'r', encoding='utf-8') as f:
                    qa_log_data = json.load(f)
                    if isinstance(qa_log_data, list):
                        qa_log = {f"{qa.get('bank_ref', '')}_{qa.get('gl_doc', '')}": qa for qa in qa_log_data}
            except Exception as e:
                print(f"  ⚠️ Không thể đọc qa_log.json: {e}", flush=True)
        
        qa_answers = []
        max_review_pairs = min(10, len(review_pairs))                           
        
        for idx, row in review_pairs.head(max_review_pairs).iterrows():
            bank_ref = str(row.get('bank_ref', 'N/A'))
            gl_doc = str(row.get('gl_doc', 'N/A'))
            
            match_score = row.get('f_text', '')
            if not match_score or match_score == '' or pd.isna(match_score):
                match_score = row.get('match_score', 0)
            
            try:
                match_score = float(match_score) if pd.notna(match_score) and match_score != '' else 0.0
            except:
                match_score = 0.0
            
            qa_entry = qa_log.get(f"{bank_ref}_{gl_doc}") if qa_log else None
            
            explanation = (
                f"Cặp {bank_ref} - {gl_doc} có điểm {match_score:.2f}, "
                f"trong vùng review (threshold: {review_threshold:.2f}-{match_threshold:.2f}). "
                f"Cần xác nhận chứng từ và kiểm tra lại."
            )
            
            if qa_entry and isinstance(qa_entry, dict) and 'analysis' in qa_entry:
                qa_explanation = qa_entry['analysis'].get('explanation', '')
                if qa_explanation:
                    explanation = qa_explanation
            
            qa_answers.append({
                "bank_ref": bank_ref,
                "gl_doc": gl_doc,
                "match_score": match_score,
                "explanation": explanation,
                "qa_status": qa_entry.get('status', 'REVIEW') if qa_entry else 'REVIEW'
            })
        
        return {
            "review_count": len(review_pairs),
            "qa_answers": qa_answers,
            "note": f"Tổng {len(review_pairs)} cặp cần REVIEW, hiển thị top {max_review_pairs}"
        }
    except Exception as e:
        import traceback
        error_msg = f"{str(e)}\n{traceback.format_exc()}"
        print(f"  ⚠️ Lỗi khi tạo QA summary: {error_msg}", flush=True)
        return {
            "error": str(e),
            "note": "Không thể tạo QA summary",
            "review_count": 0,
            "qa_answers": []
        }

def create_audit_log(run_id, kpi, input_hashes, combined_hash, has_drift, drift_reasons, latency, 
                     model_name, pipeline_stage, match_threshold, review_threshold):
    """Tạo audit log đầy đủ"""
    
    auto_match_rate = kpi.get('Auto-match', kpi.get('Auto-match rate', 0))
    precision = kpi.get('Precision', 0)
    recall = kpi.get('Recall', 0)
    
    if isinstance(auto_match_rate, str):
        try:
            auto_match_rate = float(auto_match_rate)
        except:
            auto_match_rate = 0.0
    
    if isinstance(precision, str):
        try:
            precision = float(precision)
        except:
            precision = 0.0
    
    if isinstance(recall, str):
        try:
            recall = float(recall)
        except:
            recall = 0.0
    
    audit_log = {
        "run_id": run_id,
        "model": model_name,
        "pipeline_stage": pipeline_stage,
        "input_hash": combined_hash,
        "input_files_hash": input_hashes,
        "data_pack": DATA_PACK,
        "latency": f"{latency:.2f}s" if latency else "N/A",
        "auto_match_rate": float(auto_match_rate) if auto_match_rate else 0.0,
        "precision": float(precision) if precision else 0.0,
        "recall": float(recall) if recall else 0.0,
        "thresholds": {
            "match": float(match_threshold),
            "review": float(review_threshold)
        },
        "drift_alert": has_drift if has_drift else False,
        "drift_reasons": drift_reasons if drift_reasons else [],
        "explainability_version": EXPLAINABILITY_VERSION,
        "created_at": datetime.now().isoformat() + "Z",
        "kpi": kpi                                
    }
    
    return audit_log

def main():
    """Hàm chính"""
    try:
        try:
            sys.stdout.reconfigure(line_buffering=True)
            sys.stderr.reconfigure(line_buffering=True)
        except AttributeError:
            pass
        
        print("✓ Đang khởi tạo Audit & Monitoring...", flush=True)
        sys.stdout.flush()
        
        run_id = generate_run_id()
        run_dir = LOGS_DIR / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        print(f"  → Run ID: {run_id}", flush=True)
        print(f"  → Thư mục: {run_dir}", flush=True)
        sys.stdout.flush()
        
        print("\n✓ Đang tính input hash...", flush=True)
        sys.stdout.flush()
        input_hashes, combined_hash = calculate_input_hash()
        print(f"  → Combined hash: {combined_hash[:16]}...", flush=True)
        for file_name, file_hash in input_hashes.items():
            if file_hash:
                print(f"  → {file_name}: {file_hash[:16]}...", flush=True)
            else:
                print(f"  → {file_name}: Không tìm thấy", flush=True)
        sys.stdout.flush()
        
        print("\n✓ Đang đọc KPI...", flush=True)
        sys.stdout.flush()
        kpi = load_kpi_data()
        if not kpi:
            print(f"  ⚠️ Không đọc được KPI từ bất kỳ nguồn nào", flush=True)
            print(f"  → Sẽ sử dụng giá trị mặc định (0)", flush=True)
            kpi = {
                'Auto-match': 0.0,
                'Auto-match rate': 0.0,
                'Precision': 0.0,
                'Recall': 0.0,
                'Latency': 0.0,
                'Total Pairs': 0,
                'Matched': 0,
                'Review': 0,
                'Unmatched': 0
            }
        else:
            print(f"  → Đã đọc {len(kpi)} chỉ số KPI", flush=True)
            if 'Auto-match' in kpi or 'Auto-match rate' in kpi:
                auto_match = kpi.get('Auto-match', kpi.get('Auto-match rate', 0))
                print(f"  → Auto-match rate: {auto_match:.1%}", flush=True)
            if 'Precision' in kpi:
                print(f"  → Precision: {kpi['Precision']:.1%}", flush=True)
            if 'Recall' in kpi:
                print(f"  → Recall: {kpi['Recall']:.1%}", flush=True)
        sys.stdout.flush()
        
        print("\n✓ Đang phát hiện model và pipeline stage...", flush=True)
        sys.stdout.flush()
        model_name, pipeline_stage, match_threshold, review_threshold = detect_model_and_stage()
        print(f"  → Model: {model_name}", flush=True)
        print(f"  → Pipeline Stage: {pipeline_stage}", flush=True)
        print(f"  → Thresholds: Match={match_threshold}, Review={review_threshold}", flush=True)
        sys.stdout.flush()
        
        print("\n✓ Đang kiểm tra drift...", flush=True)
        sys.stdout.flush()
        baseline_kpi = load_baseline_kpi()
        if baseline_kpi:
            print(f"  → Đã tìm thấy baseline KPI", flush=True)
            has_drift, drift_reasons = detect_drift(kpi, baseline_kpi)
            if has_drift:
                print(f"  ⚠️ PHÁT HIỆN DRIFT!", flush=True)
                for reason in drift_reasons:
                    print(f"     - {reason}", flush=True)
            else:
                print(f"  ✓ Không có drift so với baseline", flush=True)
        else:
            print(f"  ⚠️ Không tìm thấy baseline KPI (kpi_baseline.json)", flush=True)
            has_drift = False
            drift_reasons = []
        sys.stdout.flush()
        
        latency = kpi.get('Latency', kpi.get('Latency_500rows', 0))
        if isinstance(latency, str):
            try:
                latency = float(latency.replace('s', '').strip())
            except:
                latency = 0.0
        elif not isinstance(latency, (int, float)):
            latency = 0.0
        
        print("\n✓ Đang tạo audit log...", flush=True)
        sys.stdout.flush()
        audit_log = create_audit_log(
            run_id, kpi, input_hashes, combined_hash,
            has_drift, drift_reasons, latency,
            model_name, pipeline_stage, match_threshold, review_threshold
        )
        
        audit_log_path = run_dir / "audit_log.json"
        with open(audit_log_path, 'w', encoding='utf-8') as f:
            json.dump(audit_log, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())                       
        print(f"  → Đã lưu: {audit_log_path}", flush=True)
        sys.stdout.flush()
        
        print("\n✓ Đang copy các file kết quả...", flush=True)
        sys.stdout.flush()
        
        # Copy các file kết quả chính
        reconcile_result_path = OUTPUT_DIR / "reconcile_result.csv"
        if reconcile_result_path.exists():
            try:
                shutil.copy2(reconcile_result_path, run_dir / "reconcile_result.csv")
                print(f"  → Đã copy: reconcile_result.csv", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể copy reconcile_result.csv: {e}", flush=True)
        
        kpi_log_path = OUTPUT_DIR / "kpi_log.csv"
        if kpi_log_path.exists():
            try:
                shutil.copy2(kpi_log_path, run_dir / "kpi_log.csv")
                print(f"  → Đã copy: kpi_log.csv", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể copy kpi_log.csv: {e}", flush=True)
        
        reconcile_summary_path = OUTPUT_DIR / "reconcile_summary.json"
        if reconcile_summary_path.exists():
            try:
                shutil.copy2(reconcile_summary_path, run_dir / "reconcile_summary.json")
                print(f"  → Đã copy: reconcile_summary.json", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể copy reconcile_summary.json: {e}", flush=True)
        
        # Copy các file của Bước 9 (Gold Layer)
        print("\n✓ Đang copy các file của Bước 9 (Gold Layer)...", flush=True)
        sys.stdout.flush()
        
        gold_layer_json_path = OUTPUT_DIR / "gold_layer_output.json"
        if gold_layer_json_path.exists():
            try:
                shutil.copy2(gold_layer_json_path, run_dir / "gold_layer_output.json")
                print(f"  → Đã copy: gold_layer_output.json", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể copy gold_layer_output.json: {e}", flush=True)
        else:
            print(f"  ⚠️ Không tìm thấy: gold_layer_output.json", flush=True)
        
        gold_layer_csv_path = OUTPUT_DIR / "gold_layer_output.csv"
        if gold_layer_csv_path.exists():
            try:
                shutil.copy2(gold_layer_csv_path, run_dir / "gold_layer_output.csv")
                print(f"  → Đã copy: gold_layer_output.csv", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể copy gold_layer_output.csv: {e}", flush=True)
        else:
            print(f"  ⚠️ Không tìm thấy: gold_layer_output.csv", flush=True)
        
        gold_log_path = OUTPUT_DIR / "gold_log.json"
        if gold_log_path.exists():
            try:
                shutil.copy2(gold_log_path, run_dir / "gold_log.json")
                print(f"  → Đã copy: gold_log.json", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể copy gold_log.json: {e}", flush=True)
        else:
            print(f"  ⚠️ Không tìm thấy: gold_log.json", flush=True)
        
        # Copy QA log nếu có
        qa_log_path = OUTPUT_DIR / "qa_log.json"
        if qa_log_path.exists():
            try:
                shutil.copy2(qa_log_path, run_dir / "qa_log.json")
                print(f"  → Đã copy: qa_log.json", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể copy qa_log.json: {e}", flush=True)
        
        sys.stdout.flush()
        
        if has_drift:
            print("\n✓ Đang lưu drift alert...", flush=True)
            sys.stdout.flush()
            drift_alert = {
                "run_id": run_id,
                "alert_time": datetime.now().isoformat() + "Z",
                "drift_detected": True,
                "reasons": drift_reasons,
                "current_kpi": kpi,
                "baseline_kpi": baseline_kpi
            }
            drift_alert_path = run_dir / "drift_alert.json"
            try:
                with open(drift_alert_path, 'w', encoding='utf-8') as f:
                    json.dump(drift_alert, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                print(f"  → Đã lưu: {drift_alert_path}", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể lưu drift_alert.json: {e}", flush=True)
        
        print("\n✓ Đang tạo QA summary...", flush=True)
        sys.stdout.flush()
        try:
            qa_summary = generate_qa_summary(reconcile_result_path, review_threshold, match_threshold)
            if qa_summary:
                qa_summary_path = run_dir / "qa_summary.json"
                with open(qa_summary_path, 'w', encoding='utf-8') as f:
                    json.dump(qa_summary, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                print(f"  → Đã lưu: {qa_summary_path}", flush=True)
                print(f"  → Review pairs: {qa_summary.get('review_count', 0)}", flush=True)
        except Exception as e:
            print(f"  ⚠️ Không thể tạo QA summary: {e}", flush=True)
            qa_summary = None
        sys.stdout.flush()
        
        if not baseline_kpi:
            print("\n✓ Đang tạo baseline KPI...", flush=True)
            sys.stdout.flush()
            baseline_path = OUTPUT_DIR / "kpi_baseline.json"
            try:
                with open(baseline_path, 'w', encoding='utf-8') as f:
                    json.dump(kpi, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                print(f"  → Đã tạo baseline: {baseline_path}", flush=True)
            except Exception as e:
                print(f"  ⚠️ Không thể tạo baseline: {e}", flush=True)
        sys.stdout.flush()
        
        print("\n" + "="*70, flush=True)
        print("=== TỔNG KẾT AUDIT & MONITORING ===", flush=True)
        print("="*70, flush=True)
        print(f"\n✅ Run ID: {run_id}", flush=True)
        print(f"✅ Thư mục: {run_dir}", flush=True)
        print(f"✅ Model: {model_name}", flush=True)
        print(f"✅ Pipeline Stage: {pipeline_stage}", flush=True)
        print(f"✅ Auto-match rate: {audit_log['auto_match_rate']:.1%}", flush=True)
        print(f"✅ Precision: {audit_log['precision']:.1%}", flush=True)
        print(f"✅ Recall: {audit_log['recall']:.1%}", flush=True)
        print(f"✅ Latency: {audit_log['latency']}", flush=True)
        print(f"✅ Drift alert: {'CÓ' if has_drift else 'KHÔNG'}", flush=True)
        print(f"\n📁 Files đã tạo:", flush=True)
        print(f"  - {run_dir}/audit_log.json", flush=True)
        print(f"  - {run_dir}/reconcile_result.csv", flush=True)
        print(f"  - {run_dir}/kpi_log.csv", flush=True)
        if (run_dir / "gold_layer_output.json").exists():
            print(f"  - {run_dir}/gold_layer_output.json", flush=True)
        if (run_dir / "gold_layer_output.csv").exists():
            print(f"  - {run_dir}/gold_layer_output.csv", flush=True)
        if (run_dir / "gold_log.json").exists():
            print(f"  - {run_dir}/gold_log.json", flush=True)
        if (run_dir / "qa_log.json").exists():
            print(f"  - {run_dir}/qa_log.json", flush=True)
        if has_drift:
            print(f"  - {run_dir}/drift_alert.json", flush=True)
        if qa_summary:
            print(f"  - {run_dir}/qa_summary.json", flush=True)
        print("\n" + "="*70, flush=True)
        print("✅ HOÀN THÀNH BƯỚC 12: AUDIT & MONITORING!", flush=True)
        print("="*70 + "\n", flush=True)
        sys.stdout.flush()
        
    except Exception as e:
        print(f"\n❌ LỖI trong bước 12: {e}", flush=True)
        import traceback
        traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()
        sys.exit(1)

if __name__ == "__main__":
    main()
