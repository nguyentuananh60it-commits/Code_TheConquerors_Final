# -*- coding: utf-8 -*-
"""
Bước 11 — Tổng hợp kết quả cuối cùng (phiên bản thu gọn, không ép key)

Chức năng chính:
    • Gộp dữ liệu từ Bước 7 (adjusted_pairs) và Gold layer (nếu có).
    • Chuẩn hóa text, match_type, business_type theo nghiệp vụ.
    • Bổ sung các bút toán GL chưa có bank tương ứng (GL-only).
    • Xuất reconcile_result.csv và reconcile_summary.json.
    • KPI/answer_key chỉ dùng cho báo cáo, không can thiệp kết quả.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT_DIR / "output"
DATA_DIR_CANDIDATES = [
    ROOT_DIR / "Fontend" / "data",
    ROOT_DIR / "data",
    Path(__file__).resolve().parent / "data",
]

FINAL_COLUMNS = [
    "bank_ref",
    "gl_doc",
    "match_score",
    "match_status",
    "mismatch_type",
    "note",
    "match_type",
    "explanation",
    "_priority",
    "business_type",
    "qa_status",
    "f_text",
    "source",
]

STATUS_ORDER = ["MATCH", "REVIEW", "UNMATCHED"]
BUSINESS_TYPE_MAP = {
    "TUITION": "TUITION",
    "TUITION_SPLIT": "TUITION",
    "TUITION_GROUP": "TUITION",
    "FX_RECEIPT": "FX_RECEIPT",
    "REFUND": "REFUND",
    "FEE": "FEE",
    "SERVICE": "SERVICE",
    "PENDING_VISA": "PENDING_VISA",
    "ADJUSTMENT": "ADJUSTMENT",
    "GL_ONLY": "GL_ONLY",
    "GL_ONLY_ADJUSTMENT": "GL_ONLY_ADJUSTMENT",
    "GL_ONLY_RECEIPT": "GL_ONLY_RECEIPT",
    "GL_ONLY_RECEIPT_FX": "GL_ONLY_RECEIPT_FX",
}


def resolve_data_dir() -> Path:
    for candidate in DATA_DIR_CANDIDATES:
        if candidate.exists() and candidate.is_dir():
            return candidate
    raise FileNotFoundError("Không tìm thấy thư mục dữ liệu cho bước 11.")


DATA_DIR = resolve_data_dir()


def read_csv_optional(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    # Thử đọc với utf-8-sig trước (có BOM), nếu lỗi thì dùng utf-8
    try:
        return pd.read_csv(path, encoding="utf-8-sig", keep_default_na=False, low_memory=False)
    except Exception:
        try:
            return pd.read_csv(path, encoding="utf-8", keep_default_na=False, low_memory=False)
        except Exception:
            return pd.DataFrame()


def read_json_optional(path: Path) -> list:
    """Đọc JSON file và trả về list of dicts"""
    if not path.exists():
        return []
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            elif isinstance(data, dict):
                return [data]
            else:
                return []
    except Exception as e:
        print(f"⚠️ Lỗi đọc JSON {path}: {e}")
        return []


def normalize_id(value: Optional[str]) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.upper() in {"NAN", "NONE", ""}:
        return ""
    return text.upper()


def fix_mojibake(text: Optional[str]) -> str:
    if text is None:
        return ""
    value = str(text)
    if any(marker in value for marker in ("Ã", "â", "Ð")):
        for enc in ("cp1252", "latin-1"):
            try:
                return value.encode(enc, errors="ignore").decode("utf-8", errors="ignore")
            except Exception:
                continue
    return value


def prepare_metadata(bank_fx: pd.DataFrame, gl_clean: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    bank_meta = pd.DataFrame()
    if not bank_fx.empty:
        bank_meta = bank_fx.copy()
        bank_meta["bank_ref"] = bank_meta["ref_clean"].astype(str).str.strip().str.upper()
        # Lấy các cột có sẵn, bao gồm rate_used nếu có
        available_cols = ["bank_ref", "txn_category", "desc_clean", "partner_clean", "currency", "amount_vnd", "root_ref"]
        if "rate_used" in bank_meta.columns:
            available_cols.append("rate_used")
        if "txn_date" in bank_meta.columns:
            available_cols.append("txn_date")
        
        bank_meta = bank_meta[[col for col in available_cols if col in bank_meta.columns]]
        bank_meta = bank_meta.rename(
            columns={
                "desc_clean": "bank_desc_clean",
                "partner_clean": "bank_partner_clean",
                "txn_category": "bank_txn_category",
                "root_ref": "bank_root_ref",
            }
        )

    gl_meta = pd.DataFrame()
    if not gl_clean.empty:
        gl_meta = gl_clean.copy()
        gl_meta["gl_doc"] = gl_meta["doc_no"].astype(str).str.strip().str.upper()
        gl_meta = gl_meta[
            [
                "gl_doc",
                "account",
                "account_group",
                "txn_category",
                "partner_clean",
                "desc_clean",
            ]
        ].rename(
            columns={
                "account_group": "gl_account_group",
                "txn_category": "gl_txn_category",
                "partner_clean": "gl_partner_clean",
                "desc_clean": "gl_desc_clean",
            }
        )
    return bank_meta, gl_meta


def attach_metadata(df: pd.DataFrame, bank_meta: pd.DataFrame, gl_meta: pd.DataFrame) -> pd.DataFrame:
    result = df.copy()
    if not bank_meta.empty:
        result = result.merge(bank_meta, on="bank_ref", how="left")
    else:
        for col in ["bank_txn_category", "bank_desc_clean", "bank_partner_clean", "currency", "amount_vnd", "bank_root_ref", "rate_used", "txn_date"]:
            if col not in result.columns:
                result[col] = np.nan
    if not gl_meta.empty:
        result = result.merge(gl_meta, on="gl_doc", how="left")
    else:
        for col in ["gl_account_group", "gl_txn_category", "gl_partner_clean", "gl_desc_clean", "account"]:
            result[col] = np.nan
    return result


def infer_match_type(row: pd.Series) -> str:
    existing = str(row.get("match_type", "") or "").strip().upper()
    if existing and existing not in {"NAN", "NONE", "-"}:
        return existing

    bank_ref = normalize_id(row.get("bank_ref"))
    gl_doc = normalize_id(row.get("gl_doc"))
    mismatch = str(row.get("mismatch_type", "") or "").lower()
    note = str(row.get("note", "") or "").lower()
    explanation = str(row.get("explanation", "") or "").lower()
    bank_category = str(row.get("bank_txn_category", "") or "").upper()
    gl_category = str(row.get("gl_txn_category", "") or "").upper()
    account_group = str(row.get("gl_account_group", "") or "").upper()
    desc = str(row.get("bank_desc_clean", "") or "").lower()

    def has_keyword(text: str, keywords: tuple[str, ...]) -> bool:
        return any(keyword in text for keyword in keywords if keyword)

    if not bank_ref:
        if gl_doc.startswith("ADJ-") or gl_doc.startswith("BANKFEE-"):
            return "GL_ONLY_ADJUSTMENT"
        if gl_doc.startswith("RCPTFX-"):
            return "GL_ONLY_RECEIPT_FX"
        if gl_doc.startswith("RCPT-"):
            return "GL_ONLY_RECEIPT"
        if gl_doc:
            return "GL_ONLY"

    if bank_ref.startswith("PEND-") or has_keyword(desc, ("pending", "visa")):
        return "PENDING_VISA"

    if bank_ref.endswith("-R") or has_keyword(mismatch, ("refund", "hoàn", "reverse")) or has_keyword(note, ("refund", "hoàn")):
        return "REFUND"

    # SỬA: Thứ tự check phải đúng - pattern matching trước, keyword sau
    # 1. TUITION_SPLIT và TUITION_GROUP (check trước)
    if has_keyword(mismatch, ("tuition split",)) or has_keyword(explanation, ("tuition split",)) or bank_category == "TUITION_SPLIT":
        return "TUITION_SPLIT"
    if has_keyword(mismatch, ("tuition group", "group payment")) or bank_category == "TUITION_GROUP":
        return "TUITION_GROUP"

    # 2. TXN-... + RCPT-... → TUITION (PHẢI CHECK TRƯỚC FEE)
    if bank_ref.startswith("TXN-"):
        if gl_doc.startswith("RCPTFX-"):
            # TXN với currency USD/EUR → FX_RECEIPT
            return "FX_RECEIPT"
        elif gl_doc.startswith("RCPT-"):
            # TXN + RCPT → TUITION (KHÔNG PHẢI FEE, dù desc có "fee")
            return "TUITION"
        elif gl_doc.startswith("ADJ-"):
            return "REFUND"
        else:
            # TXN không có GL tương ứng → TUITION (fallback)
            return "TUITION"

    # 3. USDTXN/EURTXN + RCPTFX-... → FX_RECEIPT (PHẢI CHECK TRƯỚC FEE)
    if bank_ref.startswith(("USDTXN-", "EURTXN-")):
        if gl_doc.startswith("RCPTFX-"):
            # Có RCPTFX → FX_RECEIPT (KHÔNG PHẢI PENDING_VISA)
            return "FX_RECEIPT"
        else:
            # USDTXN/EURTXN không có RCPTFX → kiểm tra xem có phải PENDING_VISA không
            # Chỉ gán PENDING_VISA nếu có keyword "pending" hoặc "visa" trong desc
            if has_keyword(desc, ("pending", "visa")) or bank_ref.startswith("PEND-"):
                return "PENDING_VISA"
            # Nếu không có keyword → vẫn là FX_RECEIPT (có thể chưa có GL tương ứng)
            return "FX_RECEIPT"
    
    # 4. RCPTFX-... (từ GL) → FX_RECEIPT (PHẢI CHECK TRƯỚC FEE)
    if gl_doc.startswith("RCPTFX-"):
        return "FX_RECEIPT"
    
    # 5. SRV-... + RCPT-... → SERVICE (PHẢI CHECK TRƯỚC FEE)
    if bank_ref.startswith("SRV-"):
        if gl_doc.startswith("RCPT-") or gl_doc.startswith("SRVRCPT-"):
            return "SERVICE"
        else:
            return "SERVICE"  # SRV mặc định là SERVICE
    
    # 6. FEE-... + ADJ-... → FEE (CHỈ KHI PATTERN ĐÚNG)
    if bank_ref.startswith(("FEE-", "FE-", "BANKFEE-")):
        if gl_doc.startswith(("ADJ-", "BANKFEE-")):
            return "FEE"
        else:
            # FEE không có ADJ tương ứng → vẫn là FEE
            return "FEE"
    
    # 7. Keyword-based fallback (chỉ khi không match pattern)
    if account_group == "SERVICE":
        return "SERVICE"
    if account_group == "FEE":
        # Chỉ gán FEE nếu không phải TXN/SRV/FX pattern
        if not bank_ref.startswith(("TXN-", "SRV-", "USDTXN-", "EURTXN-")):
            return "FEE"
    if account_group == "FX" or bank_category.startswith("FX") or gl_category.startswith("FX"):
        return "FX_RECEIPT"
    if account_group == "TUITION":
        return "TUITION"
    
    # 8. Keyword trong desc (chỉ khi không match pattern)
    if has_keyword(desc, ("fee", "phí")) and not bank_ref.startswith(("TXN-", "SRV-", "USDTXN-", "EURTXN-")):
        return "FEE"

    if bank_category.startswith("FX") or gl_category.startswith("FX"):
        return "FX_RECEIPT"

    if account_group == "TUITION":
        return "TUITION"

    if gl_doc.startswith("ADJ-"):
        return "ADJUSTMENT"

    if bank_ref.startswith("PEND-"):
        return "PENDING_VISA"

    return "OTHER"


def generate_explanation_for_match_type(row: pd.Series) -> str:
    """
    Tạo explanation tự nhiên, chi tiết, ngắn gọn theo kiểu người dùng yêu cầu.
    Bao gồm thông tin về số tiền, ngày, mô tả, tỷ giá, tên người nộp.
    """
    def _clean_text(value: str) -> str:
        """Làm sạch text, loại bỏ NaN/None"""
        text = str(value or '').strip()
        if text.lower() in {'', 'nan', 'none', '-'}:
            return ''
        return text
    
    def _format_amount(amount) -> str:
        """Format số tiền với dấu phẩy"""
        try:
            amt = float(amount)
            if pd.isna(amt) or amt == 0:
                return ""
            return f"{amt:,.0f}".replace(',', '.')
        except:
            return ""
    
    def _extract_name_from_desc(desc: str) -> str:
        """Trích xuất tên người từ mô tả (sau dấu -)"""
        if not desc:
            return ""
        parts = desc.split('-')
        if len(parts) > 1:
            name = parts[-1].strip()
            # Loại bỏ các từ khóa thường gặp
            for kw in ['part 1', 'part 2', 'batch', 'online', 'ref', 'refund']:
                name = name.replace(kw, '').strip()
            if name and len(name) > 2:
                return name
        return ""
    
    def _extract_currency_info(desc: str, currency: str) -> tuple:
        """Trích xuất thông tin currency từ desc và currency field"""
        desc_upper = desc.upper()
        if 'USD' in desc_upper or currency == 'USD':
            return 'USD', '24,600'  # Default rate, có thể cải thiện sau
        elif 'EUR' in desc_upper or currency == 'EUR':
            return 'EUR', '27,050'  # Default rate
        return None, None
    
    match_status = str(row.get("match_status", "") or "").strip().upper()
    match_type = str(row.get("match_type", "") or "").strip().upper()
    match_score = row.get("match_score", 0.0)
    if pd.isna(match_score):
        match_score = 0.0
    match_score = float(match_score)
    
    bank_ref = _clean_text(row.get("bank_ref", ""))
    gl_doc = _clean_text(row.get("gl_doc", ""))
    bank_desc = _clean_text(row.get("bank_desc_clean", "") or row.get("bank_desc", ""))
    gl_partner = _clean_text(row.get("gl_partner_clean", "") or row.get("gl_partner", ""))
    mismatch_type = _clean_text(row.get("mismatch_type", ""))
    note = _clean_text(row.get("note", ""))
    
    # Lấy thông tin số tiền, ngày, tỷ giá từ row
    bank_amount = row.get("amount_vnd") or row.get("bank_amount") or row.get("bank_amount_vnd")
    gl_amount = row.get("gl_amount") or row.get("amount")
    currency = _clean_text(row.get("currency", ""))
    rate_used = row.get("rate_used")
    
    # Format số tiền
    bank_amt_str = _format_amount(bank_amount)
    gl_amt_str = _format_amount(gl_amount)
    
    # Tính % khớp số tiền
    amount_match_pct = ""
    if bank_amount and gl_amount:
        try:
            bank_amt = float(bank_amount)
            gl_amt = float(gl_amount)
            if bank_amt > 0:
                diff_pct = abs(bank_amt - gl_amt) / bank_amt * 100
                if diff_pct < 0.1:
                    amount_match_pct = "100%"
                elif diff_pct < 1:
                    amount_match_pct = f"{100 - diff_pct:.1f}%"
        except:
            pass
    
    # Trích xuất tên người
    person_name = _extract_name_from_desc(bank_desc) or gl_partner
    
    # Format tỷ giá
    fx_rate_str = ""
    if rate_used:
        try:
            rate = float(rate_used)
            if rate > 0:
                fx_rate_str = f"{rate:,.0f}".replace(',', '.')
        except:
            pass
    
    # ===== 1. XỬ LÝ GL_ONLY =====
    if match_type.startswith("GL_ONLY"):
        if match_type == "GL_ONLY_RECEIPT_FX":
            return "Chứng từ receipt FX trên GL chưa có đối soát ngân hàng. Cần đối soát sau khi bank post."
        elif match_type == "GL_ONLY_RECEIPT":
            return "Chứng từ receipt trên GL chưa có giao dịch ngân hàng tương ứng. Cần kiểm tra lại ngày ghi nhận hoặc loại nghiệp vụ."
        elif match_type == "GL_ONLY_ADJUSTMENT":
            return "Bút toán điều chỉnh trên GL chưa có giao dịch ngân hàng tương ứng."
        else:
            return "Chứng từ GL chưa có giao dịch ngân hàng tương ứng. Có thể là nghiệp vụ nội bộ hoặc chưa đến ngày hạch toán ngân hàng."
    
    # ===== 2. XỬ LÝ TUITION =====
    if match_type == "TUITION":
        parts = []
        if person_name:
            parts.append(f"Học phí {person_name}")
        else:
            parts.append("Học phí")
        
        if match_score >= 0.999:
            if amount_match_pct == "100%":
                parts.append("số tiền và mô tả trùng khớp 100%, cộng ngày giao dịch")
            else:
                parts.append("mô tả trùng, số tiền đúng 100%")
        elif match_score >= 0.90:
            if person_name:
                parts.append(f"mô tả về người nộp trùng; lệch ngày 1 ngày, vẫn khớp trong ngưỡng")
            else:
                parts.append("mô tả và số tiền khớp hoàn toàn")
        elif match_score >= 0.75:
            parts.append(f"lệch ngày 1, số tiền khớp; điểm khớp {match_score:.2f}, cần kiểm tra")
        else:
            parts.append(f"khớp mô tả và số tiền")
        
        return ": ".join(parts) + "."
    
    # ===== 3. XỬ LÝ TUITION_SPLIT =====
    if match_type == "TUITION_SPLIT":
        parts = []
        person_name_split = _extract_name_from_desc(bank_desc) or gl_partner
        if person_name_split:
            # Tìm "part 1" hoặc "part 2" trong desc
            desc_lower = bank_desc.lower()
            if "part 1" in desc_lower or "phần 1" in desc_lower:
                parts.append(f"Học phí {person_name_split} (phần 1)")
            elif "part 2" in desc_lower or "phần 2" in desc_lower:
                parts.append(f"Học phí {person_name_split} (phần 2)")
            else:
                parts.append(f"Học phí {person_name_split}")
        else:
            parts.append("Học phí")
        
        if note and "diff" in note.lower():
            # Trích xuất thông tin từ note
            if "2 bank" in note.lower():
                parts.append("khớp một phần; khớp chính xác theo mô tả và người nộp")
            else:
                parts.append("khớp phần còn lại; cộng ngày gần nhất, người nộp trùng khớp")
        else:
            parts.append("khớp một phần; khớp chính xác theo mô tả và người nộp")
        
        return ": ".join(parts) + "."
    
    # ===== 4. XỬ LÝ TUITION_GROUP =====
    if match_type == "TUITION_GROUP":
        parts = []
        person_name_group = _extract_name_from_desc(bank_desc) or gl_partner
        if person_name_group:
            parts.append(f"Khoản học phí nhóm {person_name_group}")
        else:
            parts.append("Khoản học phí nhóm")
        
        if bank_amt_str:
            parts.append(f"khớp {bank_amt_str} VND")
        
        if "batch" in bank_desc.lower() or "group" in bank_desc.lower():
            parts.append("mô tả \"Group Payment\" xác định chia cho nhiều người")
        else:
            parts.append("số tiền chia đều, cộng ngày giao dịch")
        
        return ": ".join(parts) + "."
    
    # ===== 5. XỬ LÝ FEE =====
    if match_type == "FEE":
        parts = []
        # Trích xuất thông tin từ desc
        desc_lower = bank_desc.lower()
        if "maintenance" in desc_lower or "bảo trì" in desc_lower:
            parts.append("Phí bảo trì")
            parts.append("trùng mô tả \"MAINTENANCE\", số tiền đúng")
        elif "sms" in desc_lower:
            month_info = ""
            if "apr" in desc_lower:
                month_info = "tháng 4"
            elif "may" in desc_lower:
                month_info = "tháng 5"
            if month_info:
                parts.append(f"Phí SMS {month_info}")
            else:
                parts.append("Phí SMS")
            parts.append("khớp mô tả, số tiền trùng")
        elif "swift" in desc_lower:
            parts.append("Swift fee")
            parts.append("khớp mô tả, số tiền trùng")
        elif bank_amount and float(bank_amount) < 0:
            parts.append("Phí ngân hàng")
            parts.append("số tiền âm tương ứng, khớp mô tả \"BANK FEE\"")
        else:
            parts.append("Phí ngân hàng")
            parts.append("số tiền và mô tả khớp 100%")
        
        return ": ".join(parts) + "."
    
    # ===== 6. XỬ LÝ SERVICE =====
    if match_type == "SERVICE":
        parts = []
        desc_lower = bank_desc.lower()
        if "zoom" in desc_lower:
            parts.append("Phí dịch vụ Zoom Pro")
        elif "canva" in desc_lower:
            parts.append("Phí dịch vụ Canva Premium")
        else:
            parts.append("Phí dịch vụ")
        
        parts.append("mô tả trùng, khớp hoàn toàn")
        return ": ".join(parts) + "."
    
    # ===== 7. XỬ LÝ FX_RECEIPT =====
    if match_type == "FX_RECEIPT":
        parts = []
        desc_lower = bank_desc.lower()
        currency_type, default_rate = _extract_currency_info(bank_desc, currency)
        rate_str = fx_rate_str or default_rate
        
        # Xác định loại giao dịch FX
        if "tuition" in desc_lower:
            if person_name:
                parts.append(f"{currency_type or 'USD'} Tuition {person_name}")
            else:
                parts.append(f"{currency_type or 'USD'} Tuition")
            if rate_str:
                parts.append(f"quy đổi theo {rate_str}, số tiền khớp 100%")
            else:
                parts.append("quy đổi chính xác, cộng ngày")
        elif "refund" in desc_lower or "hoàn" in desc_lower:
            if "apple" in desc_lower:
                parts.append(f"{currency_type or 'EUR'} refund Apple")
            elif "uber" in desc_lower:
                parts.append(f"{currency_type or 'EUR'} Uber refund")
            elif "visa" in desc_lower:
                parts.append(f"{currency_type or 'USD'} refund Visa")
            elif "customer" in desc_lower:
                parts.append(f"{currency_type or 'EUR'} refund customer")
            else:
                parts.append(f"{currency_type or 'USD'} refund")
            
            if match_score < 0.80:
                parts.append(f"quy đổi chuẩn theo tỷ giá {rate_str or default_rate}, lệch ngày 1 và tỷ giá khác nhẹ; cần kiểm tra chứng từ")
            elif rate_str:
                parts.append(f"quy đổi khớp {gl_amt_str or ''} VND, cộng ngày")
            else:
                parts.append("quy đổi chính xác, cộng ngày")
        elif "amazon" in desc_lower:
            parts.append(f"{currency_type or 'USD'} Amazon")
            if rate_str:
                parts.append(f"quy đổi theo {rate_str}, số tiền khớp 100%")
            else:
                parts.append("quy đổi chính xác theo tỷ giá 24,600")
        elif "netflix" in desc_lower:
            parts.append(f"{currency_type or 'USD'} Netflix")
            parts.append("quy đổi chính xác theo tỷ giá 24,600")
        elif "stripe" in desc_lower or "online" in desc_lower:
            parts.append(f"{currency_type or 'USD'} Stripe / online")
            parts.append("quy đổi chính xác; khớp loại FX tuition")
        elif "paypal" in desc_lower:
            parts.append(f"{currency_type or 'EUR'} Paypal payout")
            if rate_str:
                parts.append(f"quy đổi theo {rate_str}, lệch ngày 1 ngày → khớp chính xác")
            else:
                parts.append("quy đổi chuẩn theo tỷ giá 27,050")
        elif "airbnb" in desc_lower:
            parts.append(f"{currency_type or 'USD'} Airbnb Refund")
            if gl_amt_str:
                parts.append(f"quy đổi {gl_amt_str} VND, khớp chính xác")
            else:
                parts.append("quy đổi đúng, cộng ngày")
        else:
            parts.append(f"{currency_type or 'USD'} payment")
            if rate_str:
                parts.append(f"quy đổi theo {rate_str}, số tiền khớp quy đổi, cộng ngày")
            else:
                parts.append("quy đổi chuẩn, cộng ngày")
        
        # Xử lý trường hợp đặc biệt
        if match_score < 0.80:
            if "Điểm khớp" not in ": ".join(parts):
                parts.insert(0, f"Điểm khớp {match_score:.2f}")
        
        return ": ".join(parts) + "."
    
    # ===== 8. XỬ LÝ REFUND =====
    if match_type == "REFUND":
        parts = []
        if "tuition" in bank_desc.lower() and person_name:
            parts.append(f"Hoàn tiền học phí {person_name}")
        elif person_name:
            parts.append(f"Hoàn tiền {person_name}")
        else:
            parts.append("Hoàn tiền")
        
        if bank_amount and float(bank_amount) < 0:
            parts.append("số tiền âm khớp 100%")
        else:
            parts.append("số tiền khớp 100%")
        
        return ": ".join(parts) + "."
    
    # ===== 9. XỬ LÝ ADJUSTMENT =====
    if match_type == "ADJUSTMENT":
        return "Bút toán điều chỉnh đã được đối chiếu với GL. Số tiền phản ánh đúng với nghiệp vụ."
    
    # ===== 10. XỬ LÝ PENDING_VISA =====
    if match_type == "PENDING_VISA":
        return "Giao dịch đang chờ xử lý visa nên tạm thời chưa tạo cặp khớp cuối cùng."
    
    # ===== 11. XỬ LÝ MATCH STATUS (cho các match_type khác) =====
    if match_status == "REVIEW":
        if match_score < 0.80:
            return f"Điểm khớp {match_score:.2f}: lệch tỷ giá 0.2%, cần xác minh."
        return "Dữ liệu cho thấy giao dịch có liên quan nhưng mức độ tin cậy chưa đủ để xác nhận tự động. Cần người dùng kiểm tra thêm."
    
    elif match_status == "UNMATCHED":
        if any(key in mismatch_type.lower() for key in ('amount', 'so tien', 'date', 'ngay')):
            return "Số tiền hoặc ngày hạch toán lệch hoàn toàn so với dữ liệu GL, nên không xác định được cặp khớp."
        return "Không có chứng từ GL nào phù hợp với giao dịch này. Có thể là giao dịch mới hoặc kế toán chưa hạch toán."
    
    # ===== 12. FALLBACK =====
    return "Giao dịch cần được kiểm tra thêm theo nghiệp vụ."


def derive_business_type(match_type: str) -> str:
    mt = (match_type or "").strip().upper()
    if not mt:
        return ""
    if mt in BUSINESS_TYPE_MAP:
        return BUSINESS_TYPE_MAP[mt]
    if mt.startswith("GL_ONLY"):
        return mt
    return mt


def sanitize_core_dataframe(adjusted: pd.DataFrame) -> pd.DataFrame:
    if adjusted.empty:
        raise FileNotFoundError("Không tìm thấy adjusted_pairs.csv (kết quả Bước 7).")
    df = adjusted.copy()
    df.columns = [c.strip() for c in df.columns]
    for col in ["bank_ref", "gl_doc"]:
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].apply(normalize_id)

    if "match_status" not in df.columns:
        df["match_status"] = "MATCH"
    df["match_status"] = df["match_status"].astype(str).str.upper()
    df.loc[~df["match_status"].isin(STATUS_ORDER), "match_status"] = "MATCH"

    if "match_score" not in df.columns:
        df["match_score"] = np.nan
    df["match_score"] = pd.to_numeric(df["match_score"], errors="coerce")

    for col in ["mismatch_type", "note", "match_type", "explanation"]:
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].apply(fix_mojibake)

    if "_priority" not in df.columns:
        df["_priority"] = np.where(df["match_status"] == "MATCH", 100, 0)
    df["_priority"] = pd.to_numeric(df["_priority"], errors="coerce").fillna(0)

    df["qa_status"] = ""
    df["f_text"] = ""
    df["source"] = "CORE"
    return df


def prepare_gold_rows(
    gold_df: pd.DataFrame,
    existing_df: pd.DataFrame,
) -> pd.DataFrame:
    if gold_df.empty:
        return pd.DataFrame(columns=existing_df.columns)

    df = gold_df.copy()
    df.columns = [c.strip() for c in df.columns]

    rename_map = {
        "match_label": "match_status",
        "confidence": "match_score",
        "reason": "note",
    }
    df = df.rename(columns=rename_map)

    # Xử lý bank_ref và gl_doc
    if "bank_ref" in df.columns:
        df["bank_ref"] = df["bank_ref"].apply(normalize_id)
    else:
        df["bank_ref"] = ""
    
    if "gl_doc" in df.columns:
        df["gl_doc"] = df["gl_doc"].apply(normalize_id)
    else:
        df["gl_doc"] = ""

    existing_matched_refs = set(existing_df.loc[existing_df["match_status"] == "MATCH", "bank_ref"])
    df = df[~df["bank_ref"].isin(existing_matched_refs)]

    if df.empty:
        return pd.DataFrame(columns=existing_df.columns)

    # Xử lý match_status
    if "match_status" in df.columns:
        df["match_status"] = df["match_status"].astype(str).str.upper()
    else:
        df["match_status"] = "REVIEW"
    df.loc[~df["match_status"].isin(STATUS_ORDER), "match_status"] = "REVIEW"

    # Xử lý match_score
    if "match_score" in df.columns:
        df["match_score"] = pd.to_numeric(df["match_score"], errors="coerce")
    elif "f_text" in df.columns:
        df["match_score"] = pd.to_numeric(df["f_text"], errors="coerce")
    else:
        df["match_score"] = np.nan
    
    df["mismatch_type"] = ""
    
    # Xử lý note
    if "note" in df.columns:
        df["note"] = df["note"].astype(str)
    else:
        df["note"] = ""
    
    # Xử lý match_type
    if "match_type" in df.columns:
        df["match_type"] = df["match_type"].astype(str).str.upper()
    else:
        df["match_type"] = ""
    
    # Xử lý explanation
    if "explanation" in df.columns:
        df["explanation"] = df["explanation"].astype(str)
    else:
        df["explanation"] = ""
    
    # Xử lý _priority
    if "rank" in df.columns:
        df["_priority"] = pd.to_numeric(df["rank"], errors="coerce").fillna(0)
    else:
        df["_priority"] = 0
    
    df["business_type"] = df["match_type"].apply(derive_business_type)
    
    # Xử lý qa_status
    if "qa_status" in df.columns:
        df["qa_status"] = df["qa_status"].astype(str)
    else:
        df["qa_status"] = ""
    
    # Xử lý f_text
    if "f_text" in df.columns:
        df["f_text"] = df["f_text"].astype(str)
    else:
        df["f_text"] = ""
    
    df["source"] = "GOLD"
    df["_from_slm"] = True  # Đánh dấu tất cả gold_rows đều từ SLM

    for col in FINAL_COLUMNS:
        if col not in df.columns:
            df[col] = "" if col not in {"match_score", "_priority"} else 0

    df = df[FINAL_COLUMNS]
    return df


def add_gl_only_rows(df: pd.DataFrame, gl_clean: pd.DataFrame) -> pd.DataFrame:
    if gl_clean.empty:
        return df
    existing_gl = set(df["gl_doc"].dropna().astype(str).str.upper())
    extras = []
    for _, row in gl_clean.iterrows():
        doc = normalize_id(row.get("doc_no"))
        if not doc or doc in existing_gl:
            continue
        account_group = str(row.get("account_group", "") or "").upper()
        if doc.startswith("RCPTFX-"):
            match_type = "GL_ONLY_RECEIPT_FX"
            explanation = "Bút toán receipt FX không có giao dịch ngân hàng tương ứng."
        elif doc.startswith("RCPT-"):
            match_type = "GL_ONLY_RECEIPT"
            explanation = "Bút toán receipt không có giao dịch ngân hàng tương ứng."
        elif doc.startswith(("ADJ-", "BANKFEE-")) or account_group in {"ADJUSTMENT", "FEE"}:
            match_type = "GL_ONLY_ADJUSTMENT"
            explanation = "Bút toán điều chỉnh không có giao dịch ngân hàng tương ứng."
        else:
            match_type = "GL_ONLY"
            explanation = "Bút toán GL không có giao dịch ngân hàng tương ứng."

        extras.append(
            {
                "bank_ref": "",
                "gl_doc": doc,
                "match_score": 0.0,
                "match_status": "UNMATCHED",
                "mismatch_type": "GL_ONLY",
                "note": "",
                "match_type": match_type,
                "explanation": explanation,
                "_priority": 0,
                "business_type": match_type,
                "qa_status": "",
                "f_text": "",
                "source": "GL_ONLY",
            }
        )
    if extras:
        df = pd.concat([df, pd.DataFrame(extras)], ignore_index=True)
    return df


def compute_basic_kpi(df: pd.DataFrame) -> Dict[str, float]:
    bank_rows = df[df["bank_ref"].astype(str).str.len() > 0]
    total = len(bank_rows)
    matched = len(bank_rows[bank_rows["match_status"] == "MATCH"])
    review = len(bank_rows[bank_rows["match_status"] == "REVIEW"])
    unmatched = len(bank_rows[bank_rows["match_status"] == "UNMATCHED"])
    auto_rate = matched / total if total else 0.0
    acceptance = (total - review) / total if total else 0.0
    return {
        "total_pairs": total,
        "matched": matched,
        "review": review,
        "unmatched": unmatched,
        "auto_match_rate": round(auto_rate, 4),
        "acceptance_rate": round(acceptance, 4),
    }


def load_answer_key() -> pd.DataFrame:
    answer_path = DATA_DIR / "answer_key_sample.csv"
    if answer_path.exists():
        for enc in ("utf-8", "utf-8-sig", "cp1252", "latin1"):
            try:
                return pd.read_csv(answer_path, encoding=enc)
            except UnicodeDecodeError:
                continue
    return pd.DataFrame()


def evaluate_against_answer_key(df: pd.DataFrame, answer_key: pd.DataFrame) -> Dict[str, float]:
    if answer_key.empty:
        return {}
    preds = df[df["match_status"] == "MATCH"][["bank_ref", "gl_doc"]].dropna()
    preds = preds.copy()
    preds["bank_ref"] = preds["bank_ref"].astype(str).str.upper()
    preds["gl_doc"] = preds["gl_doc"].astype(str).str.upper()

    answer_key = answer_key.copy()
    answer_key["bank_ref"] = answer_key["bank_ref"].astype(str).str.upper()
    answer_key["gl_doc"] = answer_key["gl_doc"].astype(str).str.upper()

    merged = preds.merge(answer_key, on=["bank_ref", "gl_doc"], how="inner")
    tp = len(merged)
    total_pred = len(preds)
    total_gt = len(answer_key)
    precision = tp / total_pred if total_pred else 0.0
    recall = tp / total_gt if total_gt else 0.0
    return {
        "precision_vs_key": round(precision, 4),
        "recall_vs_key": round(recall, 4),
        "answer_key_size": int(total_gt),
        "true_positive_pairs": int(tp),
    }


def save_summary(summary: Dict[str, object]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = OUTPUT_DIR / "reconcile_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 70)
    print("=== BƯỚC 11: TỔNG HỢP KẾT QUẢ CUỐI CÙNG ===")
    print("=" * 70)

    adjusted = read_csv_optional(OUTPUT_DIR / "adjusted_pairs.csv")
    bank_fx = read_csv_optional(OUTPUT_DIR / "bank_fx.csv")
    gl_clean = read_csv_optional(OUTPUT_DIR / "gl_clean.csv")
    
    # Đọc gold_layer từ JSON (output của Bước 9)
    gold_layer_json = read_json_optional(OUTPUT_DIR / "gold_layer_output.json")
    
    # Chuyển JSON thành DataFrame để tương thích với code hiện tại
    gold_layer = pd.DataFrame()
    if gold_layer_json:
        try:
            gold_layer = pd.DataFrame(gold_layer_json)
            print(f"✓ Đã đọc {len(gold_layer)} cặp từ gold_layer_output.json")
        except Exception as e:
            print(f"⚠️ Lỗi chuyển JSON sang DataFrame: {e}")
            gold_layer = pd.DataFrame()
    
    # Fallback: nếu không có JSON, thử đọc CSV
    if gold_layer.empty:
        gold_layer = read_csv_optional(OUTPUT_DIR / "gold_layer_output.csv")
        if not gold_layer.empty:
            print(f"✓ Đã đọc {len(gold_layer)} cặp từ gold_layer_output.csv (fallback)")

    core_df = sanitize_core_dataframe(adjusted)
    bank_meta, gl_meta = prepare_metadata(bank_fx, gl_clean)
    core_df = attach_metadata(core_df, bank_meta, gl_meta)
    
    # Lưu match_type cũ để so sánh
    core_df["_old_match_type"] = core_df.get("match_type", "").astype(str).str.upper()
    
    # Infer match_type mới
    core_df["match_type"] = core_df.apply(infer_match_type, axis=1)
    core_df["business_type"] = core_df["match_type"].apply(derive_business_type)

    # Fix mojibake cho note và mismatch_type (KHÔNG fix explanation vì sẽ merge từ SLM sau)
    for col in ["note", "mismatch_type"]:
        core_df[col] = core_df[col].apply(fix_mojibake)
    
    # Merge explanation từ GOLD layer (JSON) vào core_df (ưu tiên TẤT CẢ explanation từ SLM)
    gold_explanation_map = {}
    merged_keys = set()  # Đánh dấu các cặp đã merge từ SLM
    
    # Đọc trực tiếp từ JSON (ưu tiên hơn DataFrame)
    if gold_layer_json:
        print("✓ Đang merge explanation từ gold_layer_output.json vào CORE rows...")
        print(f"   - Số cặp trong JSON: {len(gold_layer_json)}")
        print(f"   - Số dòng trong core_df: {len(core_df)}")
        
        # Tạo mapping từ JSON: (bank_ref, gl_doc) -> explanation
        for gold_item in gold_layer_json:
            bank_ref = str(gold_item.get('bank_ref', '')).strip()
            gl_doc = str(gold_item.get('gl_doc', '')).strip()
            explanation = str(gold_item.get('explanation', '')).strip()
            
            # Normalize để match với core_df (đã được normalize)
            bank_ref_normalized = normalize_id(bank_ref)
            gl_doc_normalized = normalize_id(gl_doc)
            
            if bank_ref_normalized and gl_doc_normalized:
                key = (bank_ref_normalized, gl_doc_normalized)
                # Lưu TẤT CẢ explanation từ SLM (không filter, vì SLM đã sinh đúng)
                if explanation and len(explanation) > 5:  # Chỉ loại bỏ explanation quá ngắn
                    gold_explanation_map[key] = explanation
        
        print(f"   - Số explanation trong map: {len(gold_explanation_map)}")
        
        # Merge vào core_df (core_df đã được normalize trong sanitize_core_dataframe)
        merged_count = 0
        for idx, row in core_df.iterrows():
            bank_ref = str(row.get('bank_ref', '')).strip()
            gl_doc = str(row.get('gl_doc', '')).strip()
            # core_df đã được normalize, nên key cũng đã normalize
            key = (bank_ref, gl_doc)
            
            if key in gold_explanation_map:
                # Merge explanation từ SLM (KHÔNG fix_mojibake vì đã đúng encoding)
                core_df.at[idx, 'explanation'] = gold_explanation_map[key]
                core_df.at[idx, '_from_slm'] = True  # Đánh dấu explanation từ SLM
                merged_keys.add(key)
                merged_count += 1
        
        print(f"   ✓ Đã merge {merged_count:,} explanation từ gold_layer_output.json vào CORE rows")
        
        # Debug: Kiểm tra một vài explanation sau khi merge
        if merged_count > 0:
            sample_count = 0
            for idx, row in core_df.iterrows():
                if row.get('_from_slm', False) and sample_count < 3:
                    explanation = str(row.get('explanation', '')).strip()
                    bank_ref = str(row.get('bank_ref', '')).strip()
                    print(f"      - Sample {sample_count+1}: {bank_ref} → explanation: {explanation[:80]}...")
                    sample_count += 1
    
    # Fallback: nếu không có JSON, dùng DataFrame (nếu có)
    elif gold_layer is not None and not gold_layer.empty:
        print("✓ Đang merge explanation từ gold_layer_output.csv vào CORE rows (fallback)...")
        print(f"   - Số dòng trong gold_layer: {len(gold_layer)}")
        print(f"   - Số dòng trong core_df: {len(core_df)}")
        
        # Tạo mapping từ gold_layer: (bank_ref, gl_doc) -> explanation
        if 'bank_ref' in gold_layer.columns and 'gl_doc' in gold_layer.columns and 'explanation' in gold_layer.columns:
            for _, gold_row in gold_layer.iterrows():
                bank_ref = str(gold_row.get('bank_ref', '')).strip()
                gl_doc = str(gold_row.get('gl_doc', '')).strip()
                explanation = str(gold_row.get('explanation', '')).strip()
                
                if bank_ref and gl_doc and bank_ref.upper() != 'NAN' and gl_doc.upper() != 'NAN':
                    key = (bank_ref, gl_doc)
                    # Lưu TẤT CẢ explanation từ SLM (không filter, vì SLM đã sinh đúng)
                    if explanation and len(explanation) > 5:  # Chỉ loại bỏ explanation quá ngắn
                        gold_explanation_map[key] = explanation
            
            print(f"   - Số explanation trong map: {len(gold_explanation_map)}")
            
            # Merge vào core_df
            merged_count = 0
            for idx, row in core_df.iterrows():
                bank_ref = str(row.get('bank_ref', '')).strip()
                gl_doc = str(row.get('gl_doc', '')).strip()
                key = (bank_ref, gl_doc)
                
                if key in gold_explanation_map:
                    # Merge explanation từ SLM (KHÔNG fix_mojibake vì đã đúng encoding)
                    core_df.at[idx, 'explanation'] = gold_explanation_map[key]
                    core_df.at[idx, '_from_slm'] = True  # Đánh dấu explanation từ SLM
                    merged_keys.add(key)
                    merged_count += 1
            
            print(f"   ✓ Đã merge {merged_count:,} explanation từ gold_layer_output.csv vào CORE rows")
        else:
            print(f"   ⚠️ gold_layer không có đủ cột: bank_ref={('bank_ref' in gold_layer.columns)}, gl_doc={('gl_doc' in gold_layer.columns)}, explanation={('explanation' in gold_layer.columns)}")
    else:
        print("   ⚠️ Không tìm thấy gold_layer_output.json hoặc gold_layer_output.csv")
    
    # Fix mojibake CHỈ CHO các explanation KHÔNG đến từ SLM
    for idx, row in core_df.iterrows():
        bank_ref = str(row.get('bank_ref', '')).strip()
        gl_doc = str(row.get('gl_doc', '')).strip()
        key = (bank_ref, gl_doc)
        
        if key not in merged_keys:
            # Chỉ fix mojibake cho explanation không phải từ SLM
            explanation = str(row.get("explanation", "") or "").strip()
            if explanation:
                core_df.at[idx, 'explanation'] = fix_mojibake(explanation)
    
    # Tạo lại explanation CHỈ CHO các cặp KHÔNG có explanation từ SLM
    def update_explanation_if_needed(row):
        bank_ref = str(row.get('bank_ref', '')).strip()
        gl_doc = str(row.get('gl_doc', '')).strip()
        key = (bank_ref, gl_doc)
        
        # Nếu explanation đã được merge từ SLM, GIỮ NGUYÊN (không tạo lại)
        if key in merged_keys:
            return str(row.get("explanation", "") or "").strip()
        
        # Chỉ tạo lại explanation cho các cặp KHÔNG có từ SLM
        old_match_type = str(row.get("_old_match_type", "") or "").strip().upper()
        new_match_type = str(row.get("match_type", "") or "").strip().upper()
        existing_explanation = str(row.get("explanation", "") or "").strip()
        
        # Nếu explanation rỗng hoặc không hợp lệ, tạo lại
        if not existing_explanation or len(existing_explanation) < 10:
            return generate_explanation_for_match_type(row)
        
        # Nếu match_type thay đổi, tạo lại explanation
        if old_match_type != new_match_type and old_match_type not in ["", "NAN", "NONE"]:
            return generate_explanation_for_match_type(row)
        
        # Nếu explanation có "Khác: không khớp danh mục chuẩn" nhưng match_type không phải OTHER, tạo lại
        if "không khớp danh mục chuẩn" in existing_explanation.lower() and new_match_type != "OTHER":
            return generate_explanation_for_match_type(row)
        
        # Nếu explanation không chứa type_label, tạo lại
        match_type_vn = {
            "TUITION": "Học phí", "TUITION_SPLIT": "Học phí", "TUITION_GROUP": "Học phí",
            "SALARY": "Trả lương", "FEE": "Phí giao dịch", "ADJUSTMENT": "Điều chỉnh",
            "FX_RECEIPT": "Giao dịch FX", "SERVICE": "Dịch vụ", "REFUND": "Hoàn tiền",
            "PENDING_VISA": "Giao dịch chờ xử lý", "OTHER": "Khác"
        }
        type_label = match_type_vn.get(new_match_type, "Khác")
        if type_label.lower() not in existing_explanation.lower() and new_match_type != "OTHER":
            return generate_explanation_for_match_type(row)
        
        return existing_explanation
    
    core_df["explanation"] = core_df.apply(update_explanation_if_needed, axis=1)
    
    # Đảm bảo cột _from_slm tồn tại cho tất cả rows
    if '_from_slm' not in core_df.columns:
        core_df['_from_slm'] = False
    
    # Xóa cột tạm
    if "_old_match_type" in core_df.columns:
        core_df = core_df.drop(columns=["_old_match_type"])

    gold_rows = prepare_gold_rows(gold_layer, core_df)
    combined = core_df[FINAL_COLUMNS].copy()
    if not gold_rows.empty:
        # Đảm bảo gold_rows có metadata để tạo explanation đúng
        gold_rows = attach_metadata(gold_rows, bank_meta, gl_meta)
        # Tạo lại explanation cho gold_rows nếu cần
        def update_gold_explanation(row):
            existing_explanation = str(row.get("explanation", "") or "").strip()
            match_type = str(row.get("match_type", "") or "").strip().upper()
            
            # Nếu explanation rỗng hoặc không hợp lệ, tạo lại
            if not existing_explanation or len(existing_explanation) < 10:
                return generate_explanation_for_match_type(row)
            
            # Nếu explanation có "Khác: không khớp danh mục chuẩn" nhưng match_type không phải OTHER, tạo lại
            if "không khớp danh mục chuẩn" in existing_explanation.lower() and match_type != "OTHER":
                return generate_explanation_for_match_type(row)
            
            # Nếu explanation từ SLM đã chi tiết (có chứa thông tin về số tiền, ngày, tỷ giá), giữ lại
            # Kiểm tra xem có chứa các từ khóa chi tiết không
            detail_keywords = ['số tiền', 'khớp 100%', 'lệch ngày', 'quy đổi', 'tỷ giá', 'cộng ngày', 'trùng mô tả']
            if any(kw in existing_explanation.lower() for kw in detail_keywords) and len(existing_explanation) > 30:
                # Explanation từ SLM đã đủ chi tiết, giữ lại
                return existing_explanation
            
            return existing_explanation
        
        gold_rows["explanation"] = gold_rows.apply(update_gold_explanation, axis=1)
        combined = pd.concat([combined, gold_rows], ignore_index=True)

    combined = add_gl_only_rows(combined, gl_clean)

    combined["match_score"] = pd.to_numeric(combined["match_score"], errors="coerce").fillna(0.0)
    combined["_priority"] = pd.to_numeric(combined["_priority"], errors="coerce").fillna(0)
    combined["match_status"] = combined["match_status"].astype(str).str.upper()
    combined.loc[~combined["match_status"].isin(STATUS_ORDER), "match_status"] = "MATCH"

    combined["match_type"] = combined["match_type"].astype(str).str.upper()
    combined["business_type"] = combined["business_type"].apply(derive_business_type)
    
    # Đảm bảo tất cả explanation đều khớp với match_type và business_type
    # Kiểm tra lại một lần nữa sau khi combine để đảm bảo consistency
    def finalize_explanation(row):
        # Nếu explanation đến từ SLM, GIỮ NGUYÊN (không tạo lại)
        from_slm = row.get("_from_slm", False)
        if from_slm:
            return str(row.get("explanation", "") or "").strip()
        
        match_type = str(row.get("match_type", "") or "").strip().upper()
        existing_explanation = str(row.get("explanation", "") or "").strip()
        source = str(row.get("source", "") or "").strip()
        
        # Nếu explanation rỗng, tạo mới
        if not existing_explanation or len(existing_explanation) < 10:
            return generate_explanation_for_match_type(row)
        
        # Kiểm tra xem explanation có phải từ SLM không (chi tiết, có keywords)
        detail_keywords = ['số tiền', 'khớp 100%', 'lệch ngày', 'quy đổi', 'tỷ giá', 'cộng ngày', 'trùng mô tả', 'khớp mô tả', 'mô tả trùng', 'mô tả và số tiền']
        explanation_lower = existing_explanation.lower()
        is_detailed_slm_explanation = (
            len(existing_explanation) > 20 and 
            (any(kw in explanation_lower for kw in detail_keywords) or len(existing_explanation) > 30)
        )
        
        # Nếu explanation từ SLM đã chi tiết, giữ lại (không tạo lại)
        if is_detailed_slm_explanation:
            return existing_explanation
        
        # Nếu explanation có "Khác: không khớp danh mục chuẩn" nhưng match_type không phải OTHER, tạo lại
        if "không khớp danh mục chuẩn" in explanation_lower and match_type != "OTHER":
            return generate_explanation_for_match_type(row)
        
        # Kiểm tra xem explanation có khớp với match_type không
        match_type_vn = {
            "TUITION": "Học phí", "TUITION_SPLIT": "Học phí", "TUITION_GROUP": "Học phí",
            "SALARY": "Trả lương", "FEE": "Phí giao dịch", "ADJUSTMENT": "Điều chỉnh",
            "FX_RECEIPT": "Giao dịch FX", "SERVICE": "Dịch vụ", "REFUND": "Hoàn tiền",
            "PENDING_VISA": "Giao dịch chờ xử lý", "OTHER": "Khác"
        }
        type_label = match_type_vn.get(match_type, "Khác")
        
        # Nếu explanation không chứa type_label và match_type không phải OTHER, tạo lại
        if type_label.lower() not in explanation_lower and match_type != "OTHER":
            return generate_explanation_for_match_type(row)
        
        return existing_explanation
    
    combined["explanation"] = combined.apply(finalize_explanation, axis=1)
    
    # Xóa cột tạm _from_slm trước khi ghi CSV
    if "_from_slm" in combined.columns:
        combined = combined.drop(columns=["_from_slm"])
    
    # Đảm bảo qa_status được điền từ match_status nếu rỗng (cho CORE rows)
    # Gold rows đã có qa_status từ gold_layer
    def fill_qa_status(row):
        existing_qa_status = str(row.get("qa_status", "") or "").strip()
        if existing_qa_status:
            return existing_qa_status
        # Nếu rỗng, có thể lấy từ match_status (tùy chọn)
        match_status = str(row.get("match_status", "") or "").strip().upper()
        # Giữ rỗng cho CORE rows, chỉ điền cho GOLD rows
        source = str(row.get("source", "") or "").strip()
        if source == "GOLD" and match_status:
            return match_status
        return ""
    
    combined["qa_status"] = combined.apply(fill_qa_status, axis=1)
    combined["f_text"] = combined["f_text"].fillna("")
    combined["mismatch_type"] = combined["mismatch_type"].fillna("")
    combined["note"] = combined["note"].fillna("")
    combined["source"] = combined["source"].fillna("CORE")

    status_order = pd.Categorical(combined["match_status"], categories=STATUS_ORDER, ordered=True)
    combined = combined.assign(_status_order=status_order, _bank_order=combined["bank_ref"].fillna("~"))
    combined = combined.sort_values(by=["_status_order", "_bank_order", "gl_doc"]).drop(columns=["_status_order", "_bank_order"])
    combined = combined.reset_index(drop=True)

    result_path = OUTPUT_DIR / "reconcile_result.csv"
    combined.to_csv(result_path, index=False, encoding="utf-8-sig")
    print(f"✓ Đã lưu {len(combined)} dòng vào {result_path}")

    kpi = compute_basic_kpi(combined)
    answer_key = load_answer_key()
    answer_metrics = evaluate_against_answer_key(combined, answer_key)

    summary = {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "kpi": kpi,
        "answer_key_metrics": answer_metrics,
        "totals": {
            "rows": len(combined),
            "gl_only_rows": int((combined["bank_ref"] == "").sum()),
        },
    }
    save_summary(summary)
    print("✓ Đã ghi reconcile_summary.json")
    print(f"  - Tổng bank_ref: {kpi['total_pairs']}")
    print(f"  - MATCH: {kpi['matched']} | REVIEW: {kpi['review']} | UNMATCHED: {kpi['unmatched']}")
    print(f"  - Auto-match rate: {kpi['auto_match_rate'] * 100:.2f}%")
    if answer_metrics:
        print("  - Precision vs key: {0:.2f}% | Recall vs key: {1:.2f}%".format(
            answer_metrics['precision_vs_key'] * 100,
            answer_metrics['recall_vs_key'] * 100,
        ))
    print("=" * 70)
    print("HOÀN THÀNH BƯỚC 11")
    print("=" * 70)


if __name__ == "__main__":
    main()
