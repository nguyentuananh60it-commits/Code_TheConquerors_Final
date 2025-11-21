
import pandas as pd
import numpy as np

def _normalize_str(x):
    """Normalize string values"""
    if pd.isna(x):
        return ''
    return str(x).strip()

def apply_buoc11_safety_fixes(result_df, gl_df, bank_df=None):
    """
    Apply conservative fixes to 'result' produced in buoc_11 merge_results(),
    returning a modified DataFrame preserving GL-only rows and avoiding destructive deletions.

    Args:
        result_df: DataFrame (result produced so far)
        gl_df: full GL dataframe (gl_entries.csv loaded earlier)
        bank_df: optional bank dataframe (used for amount-based matching attempts)

    Returns:
        DataFrame: fixed result
    """
    result = result_df.copy()
    
    
    gl_all_docs = set()
    try:
        if gl_df is not None and 'doc_no' in gl_df.columns:
            gl_all_docs = set(gl_df['doc_no'].dropna().astype(str).str.strip().unique())
    except Exception:
        gl_all_docs = set()
    
    def is_gl_only_row(row):
        br = _normalize_str(row.get('bank_ref', ''))
        gd = _normalize_str(row.get('gl_doc', ''))
        return (not br) and gd
    
    present_gl_docs = set()
    if 'gl_doc' in result.columns:
        present_gl_docs = set([_normalize_str(x) for x in result['gl_doc'].astype(str).tolist() if _normalize_str(x)])
    
    missing_gl_docs = [d for d in sorted(gl_all_docs) if d and d not in present_gl_docs]
    
    candidates = [d for d in missing_gl_docs if any(d.startswith(prefix) for prefix in ['ADJ-', 'BANKFEE-', 'RCPTFX-', 'RCPTFC-', 'SRVRCPT-'])]
    
    new_rows = []
    for doc in candidates:
        new_row = {
            "bank_ref": None,
            "gl_doc": doc,
            "match_score": None,
            "match_status": "UNMATCHED",
            "match_type": ("GL_ONLY_RECEIPT_FX" if doc.startswith(('RCPTFX-', 'RCPTFC-')) else
                           "GL_ONLY_ADJUSTMENT" if doc.startswith(('ADJ-', 'BANKFEE-')) else
                           "GL_ONLY"),
            "business_type": "",
            "explanation": ("Bút toán điều chỉnh; không có bank tương ứng" if doc.startswith(('ADJ-', 'ADJ')) else
                            "Bút toán phí ngân hàng; không có bank tương ứng" if doc.startswith('BANKFEE-') else
                            "Bút toán receipt FX; không có bank tương ứng" if doc.startswith(('RCPTFX-','RCPTFC-')) else
                            "Bút toán GL; không có bank tương ứng"),
            "mismatch_type": "GL_ONLY",
            "note": "Added by safety_fix: preserve GL-only",
            "qa_status": "",
        }
        new_rows.append(new_row)
    
    if new_rows:
        new_df = pd.DataFrame(new_rows)
        for col in result.columns:
            if col not in new_df.columns:
                new_df[col] = None
        new_df = new_df[result.columns]  # reorder
        result = pd.concat([result, new_df], ignore_index=True, sort=False)
    
    def safe_fee_treatment(row):
        br = _normalize_str(row.get('bank_ref', ''))
        gd = _normalize_str(row.get('gl_doc', ''))
        note = _normalize_str(row.get('note', ''))
        changed = False
        
        if br.upper().startswith('FEE-'):
            if gd.upper().startswith('RCPT-') or gd.upper().startswith('RCPTFX-') or gd.upper().startswith('RCPTFC-'):
                if str(row.get('match_status', '')).upper() != 'REVIEW':
                    row['match_status'] = 'REVIEW'
                    changed = True
                flag = 'POTENTIAL_FEE_MISMATCH'
                if flag not in note:
                    row['note'] = (note + ' | ' + flag).lstrip(' |')
                    changed = True
        
        return row
    
    result = result.apply(safe_fee_treatment, axis=1)
    
    
    result['_is_gl_only'] = result.apply(lambda r: (not _normalize_str(r.get('bank_ref', '')) and _normalize_str(r.get('gl_doc', ''))), axis=1)
    result['_preserve_note'] = result.get('note', '').fillna('')
    
    def ensure_explanation(row):
        if row.get('_is_gl_only'):
            expl = _normalize_str(row.get('explanation', ''))
            gd = _normalize_str(row.get('gl_doc', ''))
            if not expl:
                if gd.startswith('ADJ-'):
                    row['explanation'] = "Bút toán điều chỉnh; không có bank tương ứng"
                elif gd.startswith('BANKFEE-'):
                    row['explanation'] = "Bút toán phí ngân hàng; không có bank tương ứng"
                elif gd.startswith(('RCPTFX-','RCPTFC-')):
                    row['explanation'] = "Bút toán receipt FX; không có bank tương ứng"
                else:
                    row['explanation'] = "Bút toán GL; không có bank tương ứng"
        return row
    
    result = result.apply(ensure_explanation, axis=1)
    
    
    result = result.drop_duplicates(subset=['bank_ref', 'gl_doc'], keep='first').reset_index(drop=True)
    
    
    return result
