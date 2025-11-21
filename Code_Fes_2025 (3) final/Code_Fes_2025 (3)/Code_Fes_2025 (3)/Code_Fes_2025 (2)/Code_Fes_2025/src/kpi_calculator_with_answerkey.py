# -*- coding: utf-8 -*-
"""
KPI Calculator với Answer Key
==============================
Tính KPI bằng cách so sánh kết quả của hệ thống với answer_key (ground truth).
Logic matching KHÔNG phụ thuộc vào answer_key, chỉ dùng để đo lường hiệu suất.

Usage:
    from kpi_calculator_with_answerkey import calculate_kpi_with_answer_key
    
    kpi = calculate_kpi_with_answer_key(
        result_df=reconcile_result,
        answer_key_path='data/answer_key_sample.csv'
    )
"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, Tuple, List
import warnings
warnings.filterwarnings('ignore')


def load_answer_key(answer_key_path: str) -> pd.DataFrame:
    """
    Load answer key từ CSV
    
    Args:
        answer_key_path: Đường dẫn tới file answer_key
        
    Returns:
        DataFrame với cột bank_ref, gl_doc, expected_status
    """
    if not Path(answer_key_path).exists():
        print(f"⚠️ Answer key không tồn tại: {answer_key_path}")
        return pd.DataFrame()
    
    try:
        df = pd.read_csv(answer_key_path, encoding='utf-8-sig')
    except UnicodeDecodeError:
        df = pd.read_csv(answer_key_path, encoding='latin1')
    
    df.columns = [c.strip().lower() for c in df.columns]
    
    required_cols = ['bank_ref', 'gl_doc']
    for col in required_cols:
        if col not in df.columns:
            print(f"⚠️ Answer key thiếu cột: {col}")
            return pd.DataFrame()
    
    df['bank_ref'] = df['bank_ref'].astype(str).str.strip().str.upper()
    df['gl_doc'] = df['gl_doc'].astype(str).str.strip().str.upper()
    
    if 'expected_status' not in df.columns:
        df['expected_status'] = 'MATCH'  # Default assumption
    
    return df


def calculate_kpi_with_answer_key(
    result_df: pd.DataFrame,
    answer_key_path: str = None,
    answer_key_df: pd.DataFrame = None
) -> Dict[str, float]:
    """
    Tính KPI bằng cách so sánh result với answer_key
    
    Args:
        result_df: DataFrame kết quả từ pipeline (reconcile_result.csv)
        answer_key_path: Đường dẫn tới answer_key (optional)
        answer_key_df: DataFrame answer_key đã load sẵn (optional)
        
    Returns:
        Dict chứa các KPI metrics:
        - total_pairs: Tổng số cặp
        - matched: Số cặp MATCH
        - review: Số cặp REVIEW
        - unmatched: Số cặp UNMATCHED
        - auto_match_rate: Tỷ lệ tự động match
        - precision: Độ chính xác (so với answer_key)
        - recall: Độ phủ (so với answer_key)
        - f1_score: F1 score
        - accuracy: Độ chính xác tổng thể
        - false_positives: Số cặp match sai
        - false_negatives: Số cặp bỏ sót
        - true_positives: Số cặp match đúng
        - true_negatives: Số cặp không match đúng
    """
    
    result = result_df.copy()
    
    result['bank_ref'] = result['bank_ref'].astype(str).str.strip().str.upper()
    result['gl_doc'] = result['gl_doc'].astype(str).str.strip().str.upper()
    result['match_status'] = result['match_status'].astype(str).str.strip().str.upper()
    
    total_pairs = len(result)
    matched = len(result[result['match_status'] == 'MATCH'])
    review = len(result[result['match_status'] == 'REVIEW'])
    unmatched = len(result[result['match_status'] == 'UNMATCHED'])
    
    auto_match_rate = matched / total_pairs if total_pairs > 0 else 0
    acceptance_rate = (matched + review) / total_pairs if total_pairs > 0 else 0
    
    kpi = {
        'total_pairs': total_pairs,
        'matched': matched,
        'review': review,
        'unmatched': unmatched,
        'auto_match_rate': round(auto_match_rate, 4),
        'acceptance_rate': round(acceptance_rate, 4),
    }
    
    if answer_key_df is None:
        if answer_key_path is None:
            print("⚠️ Không có answer_key, chỉ tính basic KPI")
            return kpi
        answer_key_df = load_answer_key(answer_key_path)
    
    if answer_key_df.empty:
        print("⚠️ Answer key rỗng, chỉ tính basic KPI")
        return kpi
    
    answer_key = answer_key_df.copy()
    answer_key['pair_key'] = answer_key['bank_ref'] + '|' + answer_key['gl_doc']
    answer_key_dict = dict(zip(answer_key['pair_key'], answer_key['expected_status']))
    
    result['pair_key'] = result['bank_ref'] + '|' + result['gl_doc']
    
    true_positives = 0   # Match đúng (predicted MATCH, actual MATCH)
    false_positives = 0  # Match sai (predicted MATCH, actual không MATCH)
    false_negatives = 0  # Bỏ sót (predicted không MATCH, actual MATCH)
    true_negatives = 0   # Không match đúng (predicted không MATCH, actual không MATCH)
    
    differences = []
    
    for _, row in result.iterrows():
        pair_key = row['pair_key']
        predicted_status = row['match_status']
        actual_status = answer_key_dict.get(pair_key, None)
        
        if actual_status is None:
            if predicted_status == 'UNMATCHED':
                true_negatives += 1
            continue
        
        actual_status = str(actual_status).upper()
        
        if predicted_status == 'MATCH' and actual_status == 'MATCH':
            true_positives += 1
        elif predicted_status == 'MATCH' and actual_status != 'MATCH':
            false_positives += 1
            differences.append({
                'bank_ref': row['bank_ref'],
                'gl_doc': row['gl_doc'],
                'predicted': predicted_status,
                'actual': actual_status,
                'type': 'FALSE_POSITIVE'
            })
        elif predicted_status != 'MATCH' and actual_status == 'MATCH':
            false_negatives += 1
            differences.append({
                'bank_ref': row['bank_ref'],
                'gl_doc': row['gl_doc'],
                'predicted': predicted_status,
                'actual': actual_status,
                'type': 'FALSE_NEGATIVE'
            })
        else:
            true_negatives += 1
    
    precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) > 0 else 0
    recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) > 0 else 0
    f1_score = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0
    accuracy = (true_positives + true_negatives) / (true_positives + false_positives + false_negatives + true_negatives) if (true_positives + false_positives + false_negatives + true_negatives) > 0 else 0
    
    kpi.update({
        'precision': round(precision, 4),
        'recall': round(recall, 4),
        'f1_score': round(f1_score, 4),
        'accuracy': round(accuracy, 4),
        'true_positives': true_positives,
        'false_positives': false_positives,
        'false_negatives': false_negatives,
        'true_negatives': true_negatives,
        'differences_count': len(differences),
    })
    
    print("\n" + "="*70)
    print("📊 KPI METRICS (với Answer Key)")
    print("="*70)
    print(f"Total Pairs: {total_pairs}")
    print(f"  - Matched: {matched} ({auto_match_rate*100:.1f}%)")
    print(f"  - Review: {review}")
    print(f"  - Unmatched: {unmatched}")
    print(f"\nPerformance (vs Answer Key):")
    print(f"  - Precision: {precision*100:.1f}% ({true_positives}/{true_positives + false_positives})")
    print(f"  - Recall: {recall*100:.1f}% ({true_positives}/{true_positives + false_negatives})")
    print(f"  - F1 Score: {f1_score*100:.1f}%")
    print(f"  - Accuracy: {accuracy*100:.1f}%")
    print(f"\nConfusion Matrix:")
    print(f"  - True Positives: {true_positives}")
    print(f"  - False Positives: {false_positives}")
    print(f"  - False Negatives: {false_negatives}")
    print(f"  - True Negatives: {true_negatives}")
    
    if len(differences) > 0:
        print(f"\n⚠️ Differences with Answer Key: {len(differences)}")
        print("\nTop 10 differences:")
        for i, diff in enumerate(differences[:10], 1):
            print(f"  {i}. {diff['bank_ref']} → {diff['gl_doc']}")
            print(f"     Predicted: {diff['predicted']}, Actual: {diff['actual']} ({diff['type']})")
    
    print("="*70)
    
    return kpi, differences if len(differences) > 0 else None


def export_kpi_report(
    kpi: Dict[str, float],
    differences: List[Dict] = None,
    output_path: str = 'output/kpi_report_with_answerkey.json'
):
    """
    Xuất KPI report ra file JSON
    
    Args:
        kpi: Dict KPI metrics
        differences: List các differences với answer_key
        output_path: Đường dẫn output file
    """
    import json
    from datetime import datetime
    
    report = {
        'generated_at': datetime.now().isoformat(),
        'kpi_metrics': kpi,
        'differences': differences if differences else []
    }
    
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ KPI report đã được xuất: {output_path}")


def export_differences_csv(
    differences: List[Dict],
    output_path: str = 'output/kpi_differences.csv'
):
    """
    Xuất danh sách differences ra CSV để review
    
    Args:
        differences: List các differences
        output_path: Đường dẫn output CSV
    """
    if not differences:
        print("✅ Không có differences với answer_key")
        return
    
    df = pd.DataFrame(differences)
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    df.to_csv(output_file, index=False, encoding='utf-8-sig')
    print(f"✅ Differences đã được xuất: {output_path} ({len(differences)} dòng)")


if __name__ == '__main__':
    result_df = pd.read_csv('output/reconcile_result.csv')
    
    kpi, differences = calculate_kpi_with_answer_key(
        result_df=result_df,
        answer_key_path='data/answer_key_sample.csv'  # Hoặc Fontend/data/answer_key_sample.csv
    )
    
    export_kpi_report(kpi, differences)
    
    if differences:
        export_differences_csv(differences)
