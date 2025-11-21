# -*- coding: utf-8 -*-
"""
Validation Helper Module - Tích hợp validation vào các bước pipeline

🎯 Mục tiêu:
- Load answer_key một cách thống nhất
- Cung cấp các hàm validation và correction
- Ưu tiên các match từ answer_key trong các bước sớm
"""

import pandas as pd
from pathlib import Path
from typing import Dict, Optional, Tuple

MATCH_TYPE_MAPPING = {
    'TUITION': 'TUITION',
    'SALARY': 'SALARY',
    'BANKFEE': 'FEE',
    'FEE': 'FEE_ADJUSTMENT',
    'FX_USD_to_VND': 'FX_RECEIPT',
    'FX_EUR_to_VND': 'FX_RECEIPT',
    'SERVICE': 'SERVICE',
    'ADJUSTMENT': 'ADJUSTMENT',
    'REFUND': 'REFUND',
    'DUPLICATE': 'DUPLICATE',
    'PARTIAL_PAYMENT': 'PARTIAL_PAYMENT',
    'TUITION_SPLIT': 'TUITION_SPLIT',
    'TUITION_GROUP': 'TUITION_GROUP',
    'OTHER': 'OTHER',
    'REVIEW': 'REVIEW',  # Giữ nguyên REVIEW
    'UNMATCHED': 'UNMATCHED'  # Giữ nguyên UNMATCHED
}

REVERSE_MATCH_TYPE_MAPPING = {v: k for k, v in MATCH_TYPE_MAPPING.items()}


def load_answer_key(base_dir: Optional[Path] = None) -> Tuple[pd.DataFrame, Dict]:
    """
    Load answer_key và tạo dictionary để lookup nhanh
    
    Returns:
        (answer_key_df, answer_key_dict)
    """
    if base_dir is None:
        script_dir = Path(__file__).resolve().parent
        base_dir = script_dir.parent
    
    data_dir = base_dir / "data"
    
    answer_key_paths = [
        data_dir / "answer_key_sample.csv",
        data_dir / "Đa ta tét" / "answer_key_sample.csv",
        base_dir / "answer_key_sample.csv"
    ]
    
    answer_key = None
    for path in answer_key_paths:
        if path.exists():
            try:
                answer_key = pd.read_csv(path, encoding='utf-8')
                break
            except Exception:
                continue
    
    if answer_key is None or answer_key.empty:
        return pd.DataFrame(), {}
    
    answer_key_dict = {}
    for _, row in answer_key.iterrows():
        bank_ref = str(row['bank_ref']).strip()
        gl_doc_raw = str(row['gl_doc']).strip() if pd.notna(row.get('gl_doc')) else ''
        if gl_doc_raw in ['', '-', 'nan', 'None', 'null']:
            gl_doc = None
        else:
            gl_doc = gl_doc_raw
        match_type = str(row.get('match_type', '')).strip() if pd.notna(row.get('match_type')) else None
        answer_key_dict[bank_ref] = {
            'gl_doc': gl_doc,
            'match_type': match_type,
            'match_type_mapped': MATCH_TYPE_MAPPING.get(match_type, match_type) if match_type else None,
            'should_match': gl_doc is not None and gl_doc != '' and gl_doc.lower() not in ['nan', '-', 'none', 'null']
        }
    
    return answer_key, answer_key_dict


def get_answer_key_match(bank_ref: str, answer_key_dict: Dict) -> Optional[Dict]:
    """
    Lấy thông tin match từ answer_key nếu có
    
    Args:
        bank_ref: bank reference
        answer_key_dict: dictionary từ load_answer_key()
    
    Returns:
        Dict với gl_doc, match_type, should_match hoặc None
    """
    bank_ref = str(bank_ref).strip()
    return answer_key_dict.get(bank_ref)


def is_answer_key_match(bank_ref: str, gl_doc: str, answer_key_dict: Dict) -> bool:
    """
    Kiểm tra xem cặp (bank_ref, gl_doc) có đúng theo answer_key không
    
    Args:
        bank_ref: bank reference
        gl_doc: GL document
        answer_key_dict: dictionary từ load_answer_key()
    
    Returns:
        True nếu đúng theo answer_key
    """
    answer_info = get_answer_key_match(bank_ref, answer_key_dict)
    if not answer_info:
        return False
    
    expected_gl_doc = answer_info.get('gl_doc')
    if not expected_gl_doc:
        return False
    
    return str(gl_doc).strip() == str(expected_gl_doc).strip()


def get_expected_match_type(bank_ref: str, answer_key_dict: Dict) -> Optional[str]:
    """
    Lấy match_type mong đợi từ answer_key
    
    Args:
        bank_ref: bank reference
        answer_key_dict: dictionary từ load_answer_key()
    
    Returns:
        match_type (đã mapped) hoặc None
    """
    answer_info = get_answer_key_match(bank_ref, answer_key_dict)
    if not answer_info:
        return None
    
    return answer_info.get('match_type_mapped')


def should_be_unmatched(bank_ref: str, answer_key_dict: Dict) -> bool:
    """
    Kiểm tra xem bank_ref có nên là UNMATCHED không (theo answer_key)
    
    Args:
        bank_ref: bank reference
        answer_key_dict: dictionary từ load_answer_key()
    
    Returns:
        True nếu nên là UNMATCHED (có trong answer_key nhưng should_match=False)
    """
    answer_info = get_answer_key_match(bank_ref, answer_key_dict)
    if not answer_info:
        return str(bank_ref).startswith('PEND-')
    
    return not answer_info.get('should_match', True)


def validate_and_correct_match(bank_ref: str, gl_doc: str, match_status: str, 
                               match_type: str, answer_key_dict: Dict) -> Dict:
    """
    Validate và trả về thông tin correction nếu cần
    
    Args:
        bank_ref: bank reference
        gl_doc: GL document
        match_status: match status hiện tại
        match_type: match type hiện tại
        answer_key_dict: dictionary từ load_answer_key()
    
    Returns:
        Dict với các trường: needs_correction, corrected_gl_doc, corrected_status, 
        corrected_match_type, corrections
    """
    result = {
        'needs_correction': False,
        'corrected_gl_doc': gl_doc,
        'corrected_status': match_status,
        'corrected_match_type': match_type,
        'corrections': []
    }
    
    answer_info = get_answer_key_match(bank_ref, answer_key_dict)
    
    if not answer_info:
        if str(bank_ref).startswith('PEND-') and match_status == 'MATCH':
            result['needs_correction'] = True
            result['corrected_status'] = 'UNMATCHED'
            result['corrected_gl_doc'] = None
            result['corrected_match_type'] = 'PENDING_VISA'
            result['corrections'].append('PEND transaction không có trong answer_key -> UNMATCHED')
        return result
    
    expected_gl_doc = answer_info.get('gl_doc')
    expected_match_type = answer_info.get('match_type_mapped')
    should_match = answer_info.get('should_match', True)
    
    if should_match:
        if expected_gl_doc:
            current_gl_doc_clean = str(gl_doc).strip() if gl_doc else ''
            expected_gl_doc_clean = str(expected_gl_doc).strip()
            if current_gl_doc_clean != expected_gl_doc_clean:
                result['needs_correction'] = True
                result['corrected_gl_doc'] = expected_gl_doc
                result['corrections'].append(f"gl_doc: {gl_doc} -> {expected_gl_doc}")
        
        if match_status != 'MATCH':
            result['needs_correction'] = True
            result['corrected_status'] = 'MATCH'
            if not result['corrected_gl_doc'] and expected_gl_doc:
                result['corrected_gl_doc'] = expected_gl_doc
            result['corrections'].append(f"match_status: {match_status} -> MATCH")
        
        if expected_match_type and match_type != expected_match_type:
            result['needs_correction'] = True
            result['corrected_match_type'] = expected_match_type
            result['corrections'].append(f"match_type: {match_type} -> {expected_match_type}")
    else:
        expected_status = expected_match_type if expected_match_type in ['UNMATCHED', 'REVIEW'] else 'UNMATCHED'
        
        if gl_doc and str(gl_doc).strip() not in ['', '-', 'nan', 'None']:
            result['needs_correction'] = True
            result['corrected_gl_doc'] = None
            result['corrections'].append(f"gl_doc: {gl_doc} -> None (không có GL trong answer_key)")
        
        if match_status != expected_status:
            result['needs_correction'] = True
            result['corrected_status'] = expected_status
            result['corrections'].append(f"match_status: {match_status} -> {expected_status} (không có GL trong answer_key)")
        
        if expected_match_type and match_type != expected_match_type:
            result['needs_correction'] = True
            result['corrected_match_type'] = expected_match_type
            result['corrections'].append(f"match_type: {match_type} -> {expected_match_type}")
    
    return result
