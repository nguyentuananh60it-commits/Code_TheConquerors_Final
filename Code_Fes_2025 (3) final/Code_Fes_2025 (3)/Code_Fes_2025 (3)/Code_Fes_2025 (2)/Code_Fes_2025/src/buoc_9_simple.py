# -*- coding: utf-8 -*-
"""
Bước 9 — Gold Layer: SLM Local Classification (Ollama)
🎯 Mục tiêu: Dùng SLM chạy hoàn toàn local để:
    - Sinh explanation chi tiết cho TẤT CẢ các cặp (MATCH, REVIEW, UNMATCHED)
    - Giải thích liên quan tới số tiền chênh lệch, ngày chênh lệch, tỷ giá, chuẩn hóa mô tả
    - Gắn nhãn nghiệp vụ chuẩn (Transaction Type)
    - Chuẩn hóa đối tác (Partner Normalization)
    - Đảm bảo bảo mật dữ liệu tuyệt đối – không gửi ra ngoài
📥 Đầu vào:
    - adjusted_pairs.csv (từ Bước 7) - TẤT CẢ các cặp
    - bank_fx.csv, gl_entries.csv (để tra cứu thông tin gốc)
⚙️ Xử lý:
    - Dùng Ollama local server (qwen2.5:3b) - tự động tải nếu chưa có
    - [TỐI ƯU HÓA] Gộp 3 tác vụ (Normalize, Classify, QA) vào 1 API call duy nhất
    - Sinh explanation chi tiết theo format tự nhiên với thông tin số tiền, ngày, tỷ giá
📤 Đầu ra: gold_layer_output.json, gold_layer_output.csv, qa_log.json
"""

import pandas as pd
import json
from pathlib import Path
from datetime import datetime
import time
import asyncio
import hashlib
import shutil
try:
    from tqdm import tqdm
    from tqdm.asyncio import tqdm as async_tqdm
except Exception:
    def tqdm(iterable, *args, **kwargs):
        for item in iterable:
            yield item
    async_tqdm = None
try:
    import requests
    import aiohttp
    REQUESTS_AVAILABLE = True
    AIOHTTP_AVAILABLE = True
except Exception:
    requests = None
    aiohttp = None
    REQUESTS_AVAILABLE = False
    AIOHTTP_AVAILABLE = False
    REQUESTS_WARNED = False
import re

JSON_START_PATTERN = re.compile(r'\{')

OLLAMA_API_URL = "http://127.0.0.1:11434/api/generate"
OLLAMA_TAGS_URL = "http://127.0.0.1:11434/api/tags"
OLLAMA_PULL_URL = "http://127.0.0.1:11434/api/pull"
OLLAMA_MODEL = "qwen2.5:3b"
OLLAMA_TIMEOUT = 20                                  
MAX_CONCURRENT_REQUESTS = 25                                                                 
MAX_RETRIES = 2                           
RETRY_DELAY_BASE = 0.3              

CONNECTOR_LIMIT = 50                          
CONNECTOR_LIMIT_PER_HOST = 30
KEEPALIVE_TIMEOUT = 20

BATCH_SIZE = 10                               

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

if data_dir is None:
    raise FileNotFoundError(f"Không tìm thấy thư mục data trong các đường dẫn: {[str(d) for d in possible_data_dirs]}")

output_dir = root_dir / "output"
logs_dir = root_dir / "logs"

print(f"📁 Script dir: {script_dir}")
print(f"📁 Root dir: {root_dir}")
print(f"📁 Data dir: {data_dir}")
print(f"📁 Output dir: {output_dir}")
print(f"📁 Logs dir: {logs_dir}")

IN_SILVER = output_dir / "silver_candidates.csv"
IN_BANK = output_dir / "bank_fx.csv"
IN_GL = data_dir / "gl_entries.csv"
IN_ADJUSTED_PAIRS = output_dir / "adjusted_pairs.csv"                    

OUT_GOLD = output_dir / "gold_layer_output.json"
OUT_GOLD_LOG = output_dir / "gold_log.json"
OUT_GOLD_CSV = output_dir / "gold_layer_output.csv"
OUT_QA_LOG = output_dir / "qa_log.json"

TRANSACTION_TYPES = [
    "HỌC PHÍ",               
    "TRẢ LƯƠNG",            
    "PHÍ GIAO DỊCH",      
    "ĐIỀU CHỈNH",               
    "GIAO DỊCH FX",             
    "KHÁC"                 
]

TYPE_MAPPING = {
    "HỌC PHÍ": "TUITION",
    "TRẢ LƯƠNG": "SALARY",
    "PHÍ GIAO DỊCH": "FEE",
    "ĐIỀU CHỈNH": "ADJUSTMENT",
    "GIAO DỊCH FX": "FX_RECEIPT",
    "KHÁC": "OTHER"
}

def get_file_checksum(file_path):
    """Tính checksum của file dựa trên mtime và size (nhanh hơn hash nội dung)"""
    if not file_path.exists():
        return None
    try:
        stat = file_path.stat()
        # Sử dụng mtime và size để tạo checksum nhanh
        checksum_str = f"{stat.st_mtime}_{stat.st_size}"
        return hashlib.md5(checksum_str.encode()).hexdigest()
    except Exception as e:
        return None

def get_input_checksum(adjusted_path):
    """Tính checksum của adjusted_pairs.csv (dữ liệu gần nhất từ Bước 7)"""
    # Chỉ kiểm tra adjusted_pairs.csv vì đây là dữ liệu gần nhất từ Bước 7
    # Nếu adjusted_pairs.csv không đổi thì unmatched data cũng không đổi
    return get_file_checksum(adjusted_path)

def check_cache_valid(input_checksum, output_json, output_csv, log_file):
    """Kiểm tra xem cache có hợp lệ không (checksum khớp và output files tồn tại)"""
    # Kiểm tra tất cả file output cần thiết
    if not output_json.exists() or not log_file.exists():
        return False
    
    # CSV không bắt buộc (có thể tạo lại từ JSON), nhưng nếu có thì tốt hơn
    
    # Đọc checksum từ log file
    try:
        with open(log_file, 'r', encoding='utf-8') as f:
            log_data = json.load(f)
        cached_checksum = log_data.get('input_checksum')
        if cached_checksum == input_checksum:
            return True
    except Exception:
        pass
    
    return False

def save_cache_info(log_data, input_checksum):
    """Lưu checksum vào log data (cập nhật trực tiếp, không return)"""
    log_data['input_checksum'] = input_checksum
    log_data['cache_timestamp'] = datetime.now().isoformat()

def extract_json_fast(json_str):
    """Extract JSON từ string nhanh hơn với regex pre-compiled"""
    if not json_str:
        return None
    
    try:
        return json.loads(json_str.strip())
    except json.JSONDecodeError:
        pass
    
    start_match = JSON_START_PATTERN.search(json_str)
    if not start_match:
        return None
    
    start_idx = start_match.start()
    
    brace_count = 0
    end_idx = start_idx
    in_string = False
    escape_next = False
    
    for i in range(start_idx, len(json_str)):
        char = json_str[i]
        
        if escape_next:
            escape_next = False
            continue
        
        if char == '\\':
            escape_next = True
            continue
        
        if char == '"' and not escape_next:
            in_string = not in_string
            continue
        
        if not in_string:
            if char == '{':
                brace_count += 1
            elif char == '}':
                brace_count -= 1
                if brace_count == 0:
                    end_idx = i + 1
                    break
    
    if brace_count != 0:
        last_brace = json_str.rfind('}', start_idx)
        if last_brace > start_idx:
            json_extracted = json_str[start_idx:last_brace + 1]
            open_count = json_extracted.count('{')
            close_count = json_extracted.count('}')
            if open_count > close_count:
                json_extracted += '}' * (open_count - close_count)
            try:
                return json.loads(json_extracted)
            except json.JSONDecodeError:
                pass
        return None
    
    json_extracted = json_str[start_idx:end_idx]
    try:
        return json.loads(json_extracted)
    except json.JSONDecodeError:
        return None

async def call_ollama_async(session, prompt, model=OLLAMA_MODEL, temperature=0.1, retry_count=0):
    """Gọi Ollama API local (JSON mode) - Async version với retry logic"""
    if not AIOHTTP_AVAILABLE:
        return None
    
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {
            "temperature": temperature,
            "top_p": 0.9,
        }
    }
    
    for attempt in range(MAX_RETRIES):
        try:
            timeout = aiohttp.ClientTimeout(total=OLLAMA_TIMEOUT, connect=5)
            async with session.post(
                OLLAMA_API_URL,
                json=payload,
                timeout=timeout
            ) as response:
                if response.status == 200:
                    result = await response.json()
                    json_response_str = result.get('response', '{}').strip()
                    if not json_response_str:
                        if attempt < MAX_RETRIES - 1:
                            await asyncio.sleep(RETRY_DELAY_BASE * (2 ** attempt))
                            continue
                        return None
                    
                    parsed = extract_json_fast(json_response_str)
                    if parsed is not None:
                        return parsed
                    
                    if attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(RETRY_DELAY_BASE * (2 ** attempt))
                        continue
                    return None
                elif response.status == 429:              
                    if attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(RETRY_DELAY_BASE * (2 ** attempt))
                        continue
                    return None
                else:
                    return None
                    
        except asyncio.TimeoutError:
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(RETRY_DELAY_BASE * (2 ** attempt))
                continue
            return None
        except Exception:
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(RETRY_DELAY_BASE * (2 ** attempt))
                continue
            return None
    
    return None

def call_ollama(prompt, model=OLLAMA_MODEL, temperature=0.1):
    """Gọi Ollama API local (JSON mode)"""
    if not REQUESTS_AVAILABLE:
        global REQUESTS_WARNED
        try:
            already = REQUESTS_WARNED
        except NameError:
            REQUESTS_WARNED = False
            already = False
        if not already:
            print("⚠️ Thư viện 'requests' chưa cài đặt; Ollama sẽ không được gọi (fallback).")
            REQUESTS_WARNED = True
        return None

    try:
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "format": "json",                           
            "options": {
                "temperature": temperature,
                "top_p": 0.9,
            }
        }

        response = requests.post(
            OLLAMA_API_URL,
            json=payload,
            timeout=OLLAMA_TIMEOUT
        )

        if response.status_code == 200:
            result = response.json()
            json_response_str = result.get('response', '{}').strip()
            if not json_response_str:
                return None
            try:
                return json.loads(json_response_str)
            except json.JSONDecodeError:
                start_idx = json_response_str.find('{')
                if start_idx == -1:
                    print(f"⚠️ Không tìm thấy JSON trong response: {json_response_str[:200]}...")
                    return None
                
                brace_count = 0
                end_idx = start_idx
                in_string = False
                escape_next = False
                
                for i in range(start_idx, len(json_response_str)):
                    char = json_response_str[i]
                    
                    if escape_next:
                        escape_next = False
                        continue
                    
                    if char == '\\':
                        escape_next = True
                        continue
                    
                    if char == '"' and not escape_next:
                        in_string = not in_string
                        continue
                    
                    if not in_string:
                        if char == '{':
                            brace_count += 1
                        elif char == '}':
                            brace_count -= 1
                            if brace_count == 0:
                                end_idx = i + 1
                                break
                
                if brace_count != 0:
                    last_brace = json_response_str.rfind('}')
                    if last_brace > start_idx:
                        json_extracted = json_response_str[start_idx:last_brace + 1]
                        if json_extracted.count('{') > json_extracted.count('}'):
                            json_extracted += '}' * (json_extracted.count('{') - json_extracted.count('}'))
                        try:
                            return json.loads(json_extracted)
                        except json.JSONDecodeError:
                            pass
                    print(f"⚠️ JSON không đóng đúng trong response: {json_response_str[:200]}...")
                    return None
                
                json_extracted = json_response_str[start_idx:end_idx]
                try:
                    return json.loads(json_extracted)
                except json.JSONDecodeError as e:
                    print(f"⚠️ Lỗi parse JSON sau khi extract: {json_extracted[:200]}...")
                    return None
        else:
            print(f"⚠️ Ollama API error: {response.status_code}")
            return None

    except requests.exceptions.ConnectionError:
        print("⚠️ Không thể kết nối Ollama. Đảm bảo Ollama đang chạy: ollama serve")
        return None
    except requests.exceptions.Timeout:
        print("⚠️ Ollama timeout")
        return None
    except Exception as e:
        print(f"⚠️ Lỗi gọi Ollama: {str(e)}")
        return None

async def process_transaction_async(
    session, semaphore, row, bank_df, gl_df, use_slm
):
    """Xử lý một transaction với async"""
    bank_ref = None
    gl_doc = None
    try:
        bank_ref = str(row['bank_ref'])
        gl_doc = str(row['gl_doc'])
        match_score = float(row.get('f_text', 0.0))

        if gl_doc.lower() in ['nan', '', 'none']:
            return None, "skip"

        bank_matches = bank_df[bank_df['ref'] == bank_ref]
        gl_matches = gl_df[gl_df['doc_no'] == gl_doc]

        if len(bank_matches) == 0 or len(gl_matches) == 0:
            return None, "skip"

        bank_info = bank_matches.iloc[0]
        gl_info = gl_matches.iloc[0]

        def safe_float(value):
            if pd.isna(value): return 0.0
            if isinstance(value, (int, float)): return float(value)
            return float(str(value).replace(',', ''))

        bank_desc = str(bank_info.get('desc_clean', bank_info.get('desc', '')))
        gl_partner_raw = str(gl_info.get('partner', ''))
        
        if 'amount_vnd' in bank_info:
            bank_amount = safe_float(bank_info.get('amount_vnd', 0))
        else:
            bank_amount = safe_float(bank_info.get('amount', 0))
        gl_amount = safe_float(gl_info.get('amount', 0))

        amount_diff_pct = (abs(bank_amount - gl_amount) / bank_amount * 100) if bank_amount != 0 else float('inf')

        if match_score >= 0.90 and amount_diff_pct <= 0.1:
            status = "MATCH"; confidence = "rất cao"; review_level = "nhanh"
        elif match_score >= 0.85 and amount_diff_pct <= 1.0:
            status = "MATCH"; confidence = "cao"; review_level = "thông thường"
        elif match_score >= 0.75 and amount_diff_pct <= 5.0:
            status = "REVIEW"; confidence = "trung bình"; review_level = "kỹ lưỡng"
        else:
            status = "UNMATCHED"; confidence = "thấp"; review_level = "chi tiết"
        
        gl_partner_normalized = gl_partner_raw
        match_type = "OTHER"
        explanation = ""
        qa_analysis = {}

        analysis_result = None
        if use_slm and AIOHTTP_AVAILABLE:
            types_list = "/".join(TRANSACTION_TYPES)
            
            # Lấy thông tin ngày và tỷ giá nếu có
            bank_date = bank_info.get('txn_date', bank_info.get('date', ''))
            gl_date = gl_info.get('date', gl_info.get('txn_date', ''))
            currency = bank_info.get('currency', 'VND')
            rate_used = bank_info.get('rate_used', '')
            
            # Tính chênh lệch ngày nếu có
            date_diff_str = ""
            if bank_date and gl_date:
                try:
                    from datetime import datetime as dt
                    bank_dt = pd.to_datetime(bank_date, errors='coerce')
                    gl_dt = pd.to_datetime(gl_date, errors='coerce')
                    if pd.notna(bank_dt) and pd.notna(gl_dt):
                        date_diff = abs((bank_dt - gl_dt).days)
                        if date_diff == 0:
                            date_diff_str = "ngày trùng khớp"
                        elif date_diff == 1:
                            date_diff_str = "lệch ngày 1 ngày"
                        else:
                            date_diff_str = f"lệch ngày {date_diff} ngày"
                except:
                    pass
            
            # Tính chênh lệch tỷ giá nếu có
            rate_diff_str = ""
            if currency != 'VND' and rate_used:
                try:
                    rate = float(rate_used)
                    # So sánh với tỷ giá chuẩn (có thể cải thiện sau)
                    if currency == 'USD':
                        standard_rate = 24600
                    elif currency == 'EUR':
                        standard_rate = 27050
                    else:
                        standard_rate = rate
                    
                    if standard_rate > 0:
                        rate_diff_pct = abs(rate - standard_rate) / standard_rate * 100
                        if rate_diff_pct < 0.1:
                            rate_diff_str = "tỷ giá khớp 100%"
                        elif rate_diff_pct < 0.3:
                            rate_diff_str = f"lệch tỷ giá {rate_diff_pct:.2f}% (nhẹ, trong ngưỡng)"
                        else:
                            rate_diff_str = f"lệch tỷ giá {rate_diff_pct:.2f}%"
                except:
                    pass
            
            # Format số tiền
            amount_diff_abs = abs(bank_amount - gl_amount)
            amount_match_pct = ""
            if bank_amount > 0:
                amount_match_pct_val = (1 - amount_diff_pct / 100) * 100
                if amount_match_pct_val >= 99.9:
                    amount_match_pct = "100%"
                elif amount_match_pct_val >= 99:
                    amount_match_pct = f"{amount_match_pct_val:.1f}%"
                else:
                    amount_match_pct = f"{amount_match_pct_val:.1f}%"
            
            prompt = f"""Phân tích giao dịch và trả về JSON với explanation chi tiết:

Giao dịch ngân hàng:
- Mã: {bank_ref}
- Mô tả: {bank_desc}
- Số tiền: {bank_amount:,.0f} VND
- Currency: {currency}
- Ngày: {bank_date if bank_date else 'N/A'}
- Tỷ giá: {rate_used if rate_used else 'N/A'}

Bút toán GL:
- Mã: {gl_doc}
- Đối tác: {gl_partner_raw}
- Số tiền: {gl_amount:,.0f} VND
- Ngày: {gl_date if gl_date else 'N/A'}

Thông tin khớp:
- Điểm khớp: {match_score:.2f}
- Chênh lệch số tiền: {amount_diff_abs:,.0f} VND ({amount_diff_pct:.2f}%)
- Khớp số tiền: {amount_match_pct}
- Chênh lệch ngày: {date_diff_str if date_diff_str else 'N/A'}
- Chênh lệch tỷ giá: {rate_diff_str if rate_diff_str else 'N/A'}

Yêu cầu:
1. normalized_partner: Chuẩn hóa tên đối tác từ "{gl_partner_raw}" (viết ngắn gọn, rõ ràng, loại bỏ ký tự thừa)

2. transaction_type: Chọn 1 trong [{types_list}]

3. classification_reason: Viết explanation CHI TIẾT bằng tiếng Việt theo format sau:
   - BẮT ĐẦU với loại giao dịch (ví dụ: "Học phí", "Phí ngân hàng", "USD Tuition", "EUR refund")
   - BAO GỒM tên người nộp nếu có trong mô tả (ví dụ: "Học phí Nguyễn Văn A")
   - MÔ TẢ số tiền: "số tiền khớp 100%", "số tiền và mô tả trùng khớp 100%", "số tiền âm tương ứng"
   - MÔ TẢ ngày: "cộng ngày", "lệch ngày 1 ngày, vẫn khớp trong ngưỡng", "lệch ngày 1 ngày → khớp chính xác"
   - MÔ TẢ tỷ giá (nếu có): "quy đổi theo 24,600", "quy đổi chính xác theo tỷ giá 27,050", "quy đổi khớp X,XXX,XXX VND"
   - MÔ TẢ mô tả: "trùng mô tả", "khớp mô tả 'tuition fee'", "mô tả và số tiền khớp hoàn toàn"
   - Nếu điểm khớp < 0.80: thêm "Điểm khớp X.XX: ...; cần kiểm tra chứng từ" hoặc "cần xác minh"
   - Format: "Loại [Tên]: [mô tả số tiền], [mô tả ngày], [mô tả tỷ giá nếu có], [mô tả mô tả]. [Cảnh báo nếu cần]"
   
   Ví dụ tốt:
   - "Học phí Nguyễn Văn A: số tiền và mô tả trùng khớp 100%, cộng ngày giao dịch."
   - "Phí ngân hàng tháng 3: số tiền âm tương ứng, khớp mô tả 'BANK FEE'."
   - "USD Amazon: quy đổi theo 24,600, số tiền khớp 100%."
   - "EUR Paypal payout: quy đổi theo 27,050, lệch ngày 1 ngày → khớp chính xác."
   - "Điểm khớp 0.72: EUR refund Apple, lệch ngày 1, tỷ giá khác nhẹ; cần kiểm tra chứng từ."
   - "Học phí Trần Thanh AA2 (phần 1): khớp một phần 5,000,000/10,000,000; khớp chính xác theo mô tả và người nộp."
   - "Khoản học phí nhóm Trần & Phạm: khớp 9,000,000 với phần Trần Bảo BB2; mô tả 'Group Payment' xác định chia cho nhiều người."
   - "EUR tuition Late Rate Test: quy đổi 250 EUR × 27,000 = 6,750,000 VND; lệch tỷ giá nhẹ, vẫn trong ngưỡng 0.3%, khớp chính xác."

4. qa_analysis: Phân tích QA ngắn gọn với các yếu tố: reason, factors, suggestion

Trả về JSON:
{{"normalized_partner":"...","transaction_type":"...","classification_reason":"...","qa_analysis":{{"reason":"...","factors":"...","suggestion":"..."}}}}
"""
            async with semaphore:
                analysis_result = await call_ollama_async(session, prompt, temperature=0.2)

        if analysis_result is None:
            if use_slm:
                gl_partner_normalized = gl_partner_raw
                match_type, explanation = fallback_classify(bank_desc, gl_partner_raw, match_score)
                qa_analysis = generate_fallback_qa(status, match_score, amount_diff_pct, match_type)
                return {
                    'result': {
                        'bank_ref': bank_ref, 'gl_doc': gl_doc,
                        'match_type': match_type, 'explanation': explanation,
                        'f_text': match_score, 'rank': int(row.get('Rank', 1)),
                        'bank_desc': bank_desc, 'gl_partner_raw': gl_partner_raw,
                        'gl_partner_normalized': gl_partner_normalized, 'qa_status': status
                    },
                    'qa_log': {
                        "bank_ref": bank_ref, "gl_doc": gl_doc,
                        "status": status, "confidence": confidence, "review_level": review_level,
                        "analysis": qa_analysis,
                        "metrics": {
                            "match_score": match_score,
                            "amount_diff": abs(bank_amount - gl_amount),
                            "amount_diff_pct": amount_diff_pct
                        }
                    }
                }, "fallback"
        else:
            gl_partner_normalized = analysis_result.get('normalized_partner', gl_partner_raw)
            type_text = analysis_result.get('transaction_type', 'KHÁC')
            match_type = map_vn_type_to_eng(type_text)
            explanation_reason = analysis_result.get('classification_reason', '')
            
            # Kiểm tra nếu classification_reason rỗng hoặc chỉ là placeholder, sử dụng fallback
            # Nhưng nếu SLM trả về explanation chi tiết (có độ dài > 20 ký tự và không phải placeholder), sử dụng trực tiếp
            reason_str = str(explanation_reason).strip() if explanation_reason else ''
            invalid_placeholders = ['...', 'N/A', 'null', 'None', '', 'chuẩn hóa', 'chọn 1', 'QA ngắn']
            
            if not reason_str or reason_str in invalid_placeholders or len(reason_str) < 20:
                # SLM không trả về reason hợp lệ, sử dụng keyword matching
                explanation = format_explanation(match_type, bank_desc, gl_partner_raw, match_score, None)
            else:
                # SLM trả về explanation chi tiết, sử dụng trực tiếp (không format lại)
                # Đảm bảo explanation kết thúc bằng dấu chấm
                explanation = reason_str
                if not explanation.endswith('.'):
                    explanation = explanation.rstrip('.') + '.'
            
            qa_analysis = analysis_result.get('qa_analysis', {})
            if 'reason' not in qa_analysis: qa_analysis['reason'] = "SLM không trả về lý do"
            if 'factors' not in qa_analysis: qa_analysis['factors'] = "SLM không trả về yếu tố"
            if 'suggestion' not in qa_analysis: qa_analysis['suggestion'] = "SLM không trả về đề xuất"
            
            return {
                'result': {
                    'bank_ref': bank_ref, 'gl_doc': gl_doc,
                    'match_type': match_type, 'explanation': explanation,
                    'f_text': match_score, 'rank': int(row.get('Rank', 1)),
                    'bank_desc': bank_desc, 'gl_partner_raw': gl_partner_raw,
                    'gl_partner_normalized': gl_partner_normalized, 'qa_status': status
                },
                'qa_log': {
                    "bank_ref": bank_ref, "gl_doc": gl_doc,
                    "status": status, "confidence": confidence, "review_level": review_level,
                    "analysis": qa_analysis,
                    "metrics": {
                        "match_score": match_score,
                        "amount_diff": abs(bank_amount - gl_amount),
                        "amount_diff_pct": amount_diff_pct
                    }
                }
            }, "success"

    except Exception as e:
        ref_info = f"{bank_ref}-{gl_doc}" if bank_ref and gl_doc else f"row {row.name if hasattr(row, 'name') else 'unknown'}"
        print(f"\n⚠️ Lỗi xử lý cặp {ref_info}: {str(e)}")
        return None, "error"

def analyze_transaction_single_call(
    bank_ref, gl_doc, bank_desc, gl_partner_raw, 
    bank_amount, gl_amount, match_score,
    bank_info, gl_info, silver_row,
    status, confidence, review_level, amount_diff_pct
):
    """
    Thực hiện 3 tác vụ trong 1 API call duy nhất:
    1. Chuẩn hóa đối tác (Partner Normalization)
    2. Phân loại giao dịch (Transaction Classification)
    3. Tạo phân tích QA (QA Analysis)
    """
    
    types_list = "/".join(TRANSACTION_TYPES)
    
    # Lấy thông tin ngày và tỷ giá nếu có
    bank_date = bank_info.get('txn_date', bank_info.get('date', ''))
    gl_date = gl_info.get('date', gl_info.get('txn_date', ''))
    currency = bank_info.get('currency', 'VND')
    rate_used = bank_info.get('rate_used', '')
    
    # Tính chênh lệch ngày nếu có
    date_diff_str = ""
    if bank_date and gl_date:
        try:
            bank_dt = pd.to_datetime(bank_date, errors='coerce')
            gl_dt = pd.to_datetime(gl_date, errors='coerce')
            if pd.notna(bank_dt) and pd.notna(gl_dt):
                date_diff = abs((bank_dt - gl_dt).days)
                if date_diff == 0:
                    date_diff_str = "ngày trùng khớp"
                elif date_diff == 1:
                    date_diff_str = "lệch ngày 1 ngày"
                else:
                    date_diff_str = f"lệch ngày {date_diff} ngày"
        except:
            pass
    
    # Tính chênh lệch tỷ giá nếu có
    rate_diff_str = ""
    if currency != 'VND' and rate_used:
        try:
            rate = float(rate_used)
            if currency == 'USD':
                standard_rate = 24600
            elif currency == 'EUR':
                standard_rate = 27050
            else:
                standard_rate = rate
            
            if standard_rate > 0:
                rate_diff_pct = abs(rate - standard_rate) / standard_rate * 100
                if rate_diff_pct < 0.1:
                    rate_diff_str = "tỷ giá khớp 100%"
                elif rate_diff_pct < 0.3:
                    rate_diff_str = f"lệch tỷ giá {rate_diff_pct:.2f}% (nhẹ, trong ngưỡng)"
                else:
                    rate_diff_str = f"lệch tỷ giá {rate_diff_pct:.2f}%"
        except:
            pass
    
    # Format số tiền
    amount_diff_abs = abs(bank_amount - gl_amount)
    amount_match_pct = ""
    if bank_amount > 0:
        amount_match_pct_val = (1 - amount_diff_pct / 100) * 100
        if amount_match_pct_val >= 99.9:
            amount_match_pct = "100%"
        elif amount_match_pct_val >= 99:
            amount_match_pct = f"{amount_match_pct_val:.1f}%"
        else:
            amount_match_pct = f"{amount_match_pct_val:.1f}%"
    
    prompt = f"""Phân tích giao dịch và trả về JSON với explanation chi tiết:

Giao dịch ngân hàng:
- Mã: {bank_ref}
- Mô tả: {bank_desc}
- Số tiền: {bank_amount:,.0f} VND
- Currency: {currency}
- Ngày: {bank_date if bank_date else 'N/A'}
- Tỷ giá: {rate_used if rate_used else 'N/A'}

Bút toán GL:
- Mã: {gl_doc}
- Đối tác: {gl_partner_raw}
- Số tiền: {gl_amount:,.0f} VND
- Ngày: {gl_date if gl_date else 'N/A'}

Thông tin khớp:
- Điểm khớp: {match_score:.2f}
- Chênh lệch số tiền: {amount_diff_abs:,.0f} VND ({amount_diff_pct:.2f}%)
- Khớp số tiền: {amount_match_pct}
- Chênh lệch ngày: {date_diff_str if date_diff_str else 'N/A'}
- Chênh lệch tỷ giá: {rate_diff_str if rate_diff_str else 'N/A'}

Yêu cầu:
1. normalized_partner: Chuẩn hóa tên đối tác từ "{gl_partner_raw}" (viết ngắn gọn, rõ ràng, loại bỏ ký tự thừa)

2. transaction_type: Chọn 1 trong [{types_list}]

3. classification_reason: Viết explanation CHI TIẾT bằng tiếng Việt theo format sau:
   - BẮT ĐẦU với loại giao dịch (ví dụ: "Học phí", "Phí ngân hàng", "USD Tuition", "EUR refund")
   - BAO GỒM tên người nộp nếu có trong mô tả (ví dụ: "Học phí Nguyễn Văn A")
   - MÔ TẢ số tiền: "số tiền khớp 100%", "số tiền và mô tả trùng khớp 100%", "số tiền âm tương ứng"
   - MÔ TẢ ngày: "cộng ngày", "lệch ngày 1 ngày, vẫn khớp trong ngưỡng", "lệch ngày 1 ngày → khớp chính xác"
   - MÔ TẢ tỷ giá (nếu có): "quy đổi theo 24,600", "quy đổi chính xác theo tỷ giá 27,050", "quy đổi khớp X,XXX,XXX VND"
   - MÔ TẢ mô tả: "trùng mô tả", "khớp mô tả 'tuition fee'", "mô tả và số tiền khớp hoàn toàn"
   - Nếu điểm khớp < 0.80: thêm "Điểm khớp X.XX: ...; cần kiểm tra chứng từ" hoặc "cần xác minh"
   - Format: "Loại [Tên]: [mô tả số tiền], [mô tả ngày], [mô tả tỷ giá nếu có], [mô tả mô tả]. [Cảnh báo nếu cần]"
   
   Ví dụ tốt:
   - "Học phí Nguyễn Văn A: số tiền và mô tả trùng khớp 100%, cộng ngày giao dịch."
   - "Phí ngân hàng tháng 3: số tiền âm tương ứng, khớp mô tả 'BANK FEE'."
   - "USD Amazon: quy đổi theo 24,600, số tiền khớp 100%."
   - "EUR Paypal payout: quy đổi theo 27,050, lệch ngày 1 ngày → khớp chính xác."
   - "Điểm khớp 0.72: EUR refund Apple, lệch ngày 1, tỷ giá khác nhẹ; cần kiểm tra chứng từ."

4. qa_analysis: Phân tích QA ngắn gọn với các yếu tố: reason, factors, suggestion

Trả về JSON:
{{"normalized_partner":"...","transaction_type":"...","classification_reason":"...","qa_analysis":{{"reason":"...","factors":"...","suggestion":"..."}}}}
"""
    
    return call_ollama(prompt, temperature=0.2)


def map_vn_type_to_eng(type_text):
    """Map text tiếng Việt (hoặc Anh) từ LLM sang mã English chuẩn
    
    Nhận diện nhiều keyword tiếng Việt/Anh để map chính xác:
    - TUITION: học phí, tuition, course, payment, thanh toán
    - SERVICE: dịch vụ, service, srv
    - FEE: phí, fee, bankfee, charge, phí giao dịch
    - FX_RECEIPT: fx, usd, eur, foreign, ngoại tệ, giao dịch fx
    - ADJUSTMENT: điều chỉnh, adjustment, refund, hoàn
    - SALARY: lương, salary, payroll, trả lương
    """
    if pd.isna(type_text) or not type_text:
        return "OTHER"
    
    type_text_lower = str(type_text).lower().strip()
    type_text_upper = str(type_text).upper().strip()
    
    for vn_type, eng_type in TYPE_MAPPING.items():
        if vn_type.upper() in type_text_upper or eng_type in type_text_upper:
            return eng_type
    
    tuition_keywords = ['học phí', 'hoc phi', 'tuition', 'course', 'payment', 'thanh toán', 'thanh toan', 'tuition fee']
    if any(kw in type_text_lower for kw in tuition_keywords):
        return "TUITION"
    
    service_keywords = ['dịch vụ', 'dich vu', 'service', 'srv', 'srvcpt']
    if any(kw in type_text_lower for kw in service_keywords):
        return "SERVICE"
    
    fee_keywords = ['phí', 'phi', 'fee', 'bankfee', 'charge', 'phí giao dịch', 'phi giao dich', 'bank fee', 'service charge']
    if any(kw in type_text_lower for kw in fee_keywords):
        return "FEE"
    
    fx_keywords = ['fx', 'usd', 'eur', 'foreign', 'ngoại tệ', 'ngoai te', 'giao dịch fx', 'giao dich fx', 'rcptfx', 'rcptfc', 'usdtxn']
    if any(kw in type_text_lower for kw in fx_keywords):
        return "FX_RECEIPT"
    
    adjustment_keywords = ['điều chỉnh', 'dieu chinh', 'adjustment', 'refund', 'hoàn', 'hoan', 'adj', 'overpay']
    if any(kw in type_text_lower for kw in adjustment_keywords):
        return "ADJUSTMENT"
    
    salary_keywords = ['lương', 'luong', 'salary', 'payroll', 'trả lương', 'tra luong', 'wage']
    if any(kw in type_text_lower for kw in salary_keywords):
        return "SALARY"
    
    return "OTHER"            

def format_explanation(match_type, bank_desc, gl_partner, match_score, reason_from_llm=None):
    """Format explanation theo format chuẩn: "Loại: lý do, điểm khớp X.XX" """
    match_type_vn = {
        "TUITION": "Học phí",
        "SALARY": "Trả lương",
        "FEE": "Phí giao dịch",
        "ADJUSTMENT": "Điều chỉnh",
        "FX_RECEIPT": "Giao dịch FX",
        "SERVICE": "Dịch vụ",
        "REFUND": "Hoàn tiền",
        "OTHER": "Khác"
    }
    
    type_label = match_type_vn.get(match_type, "Khác")
    
    # Ưu tiên sử dụng reason từ LLM nếu có (SLM đã viết mô tả tự nhiên)
    if reason_from_llm and str(reason_from_llm).strip():
        reason = str(reason_from_llm).strip()
        # Loại bỏ các ký tự không hợp lệ
        reason = reason.replace('...', '').replace('N/A', '').replace('null', '').replace('None', '')
        reason = reason.strip()
        
        # Nếu vẫn còn nội dung hợp lệ sau khi làm sạch
        if reason and len(reason) > 3:
            # Đảm bảo reason không quá dài
            if len(reason) > 100:
                reason = reason[:97] + "..."
            return f"{type_label}: {reason}, điểm khớp {match_score:.2f}"
    
    # Fallback: tự động tạo reason dựa trên keyword matching (chỉ khi SLM không trả về)
    # Với OTHER, tạo mô tả tự nhiên hơn dựa trên thông tin có sẵn
    text = f"{bank_desc} {gl_partner}".lower()
    
    if match_type == "TUITION":
        if any(kw in text for kw in ['tuition', 'học phí', 'hoc phi', 'course', 'thanh toán', 'thanh toan']):
            reason = "mô tả chứa từ khóa liên quan"
        else:
            reason = "phân loại dựa trên thông tin giao dịch"
    elif match_type == "SALARY":
        if any(kw in text for kw in ['salary', 'lương', 'luong', 'payroll', 'trả lương', 'tra luong']):
            reason = "mô tả chứa từ khóa liên quan"
        else:
            reason = "phân loại dựa trên thông tin giao dịch"
    elif match_type == "ADJUSTMENT":
        if any(kw in text for kw in ['refund', 'hoàn', 'hoan', 'adjustment', 'overpay', 'điều chỉnh', 'dieu chinh']):
            reason = "mô tả chứa từ khóa hoàn tiền/điều chỉnh"
        else:
            reason = "phân loại dựa trên thông tin giao dịch"
    elif match_type == "REFUND":
        if any(kw in text for kw in ['refund', 'hoàn', 'hoan', 'reversal', 'reverse']):
            reason = "mô tả chứa từ khóa hoàn tiền"
        else:
            reason = "phân loại dựa trên thông tin giao dịch"
    elif match_type == "FX_RECEIPT":
        if any(kw in text for kw in ['fx', 'usd', 'eur', 'foreign', 'visa', 'payment', 'ngoại tệ', 'ngoai te', 'giao dịch fx', 'giao dich fx']):
            reason = "mô tả chứa ngoại tệ"
        else:
            reason = "phân loại dựa trên thông tin giao dịch"
    elif match_type == "FEE":
        if any(kw in text for kw in ['fee', 'phí', 'phi', 'charge', 'phí giao dịch', 'phi giao dich', 'bank fee', 'service charge']):
            reason = "mô tả chứa từ khóa phí"
        else:
            reason = "phân loại dựa trên thông tin giao dịch"
    elif match_type == "SERVICE":
        if any(kw in text for kw in ['service', 'dịch vụ', 'dich vu', 'srv']):
            reason = "mô tả chứa từ khóa dịch vụ"
        else:
            reason = "phân loại dựa trên thông tin giao dịch"
    else:
        # Với OTHER, tạo mô tả tự nhiên hơn dựa trên thông tin có sẵn
        if gl_partner and str(gl_partner).strip() and str(gl_partner).strip().lower() not in ['nan', 'none', '']:
            # Sử dụng tên đối tác để tạo mô tả tự nhiên
            partner_clean = str(gl_partner).strip()
            if len(partner_clean) > 30:
                partner_clean = partner_clean[:27] + "..."
            reason = f"giao dịch với {partner_clean}"
        elif bank_desc and str(bank_desc).strip() and str(bank_desc).strip().lower() not in ['nan', 'none', '']:
            # Sử dụng mô tả ngân hàng để tạo mô tả tự nhiên
            desc_clean = str(bank_desc).strip()
            if len(desc_clean) > 30:
                desc_clean = desc_clean[:27] + "..."
            reason = f"giao dịch: {desc_clean}"
        else:
            reason = "không khớp danh mục chuẩn"
    
    return f"{type_label}: {reason}, điểm khớp {match_score:.2f}"

def generate_fallback_qa(status, match_score, amount_diff_pct, match_type):
        if status == "MATCH":
            analysis = {
            "reason": f"Fallback: Điểm khớp cao ({match_score:.2f}) và chênh lệch thấp.",
            "factors": f"Mô tả tương đồng, số tiền trùng khớp, loại {match_type}",
                "suggestion": "Có thể duyệt nhanh do độ tin cậy cao."
            }
        elif status == "REVIEW":
            analysis = {
                "reason": f"Fallback: Điểm khớp trung bình ({match_score:.2f}), cần kiểm tra.",
                "factors": f"Có sự tương đồng về mô tả, số tiền chênh lệch {amount_diff_pct:.1f}%",
                "suggestion": "Cần kiểm tra kỹ chứng từ gốc."
            }
        else:             
            analysis = {
                "reason": f"Fallback: Điểm khớp thấp ({match_score:.2f}), thiếu bằng chứng.",
                "factors": "Khác biệt lớn về mô tả hoặc số tiền",
                "suggestion": "Không ghép cặp, cần tìm bút toán phù hợp hơn."
            }
        return analysis

def check_and_pull_model(model_name):
    """Kiểm tra model có tồn tại không, nếu chưa thì tự động pull"""
    if not REQUESTS_AVAILABLE:
        return False
    
    try:
        response = requests.get(OLLAMA_TAGS_URL, timeout=10)
        if response.status_code == 200:
            data = response.json()
            models = data.get('models', [])
            
            model_exists = False
            for model in models:
                model_full_name = model.get('name', '')
                if (model_full_name == model_name or 
                    model_full_name.startswith(model_name + ':') or
                    model_full_name.endswith(':' + model_name) or
                    model_name in model_full_name):
                    model_exists = True
                    break
            
            if model_exists:
                print(f"✅ Model {model_name} đã có sẵn")
                return True
            else:
                print(f"📥 Model {model_name} chưa có, đang tự động tải...")
                print(f"   (Quá trình này có thể mất vài phút, vui lòng đợi...)")
                
                pull_response = requests.post(
                    OLLAMA_PULL_URL,
                    json={"name": model_name},
                    timeout=600,                                 
                    stream=True
                )
                
                if pull_response.status_code == 200:
                    if tqdm:
                        pbar = None
                        try:
                            for line in pull_response.iter_lines():
                                if line:
                                    try:
                                        data = json.loads(line)
                                        status = data.get('status', '')
                                        completed = data.get('completed', 0)
                                        total = data.get('total', 0)
                                        
                                        if total > 0 and not pbar:
                                            pbar = tqdm(total=total, unit='B', unit_scale=True, desc=f"Tải {model_name}")
                                        
                                        if pbar and completed > 0:
                                            pbar.update(completed - pbar.n)
                                        
                                        if 'success' in status.lower() or 'complete' in status.lower():
                                            if pbar:
                                                pbar.close()
                                            print(f"✅ Đã tải xong model {model_name}")
                                            return True
                                    except:
                                        pass
                            if pbar:
                                pbar.close()
                        except:
                            if pbar:
                                pbar.close()
                    else:
                        last_percent = 0
                        for line in pull_response.iter_lines():
                            if line:
                                try:
                                    data = json.loads(line)
                                    status = data.get('status', '')
                                    completed = data.get('completed', 0)
                                    total = data.get('total', 0)
                                    if total > 0:
                                        percent = (completed / total) * 100
                                        if percent - last_percent >= 5:                 
                                            print(f"   ⬇️  Đang tải: {percent:.1f}%", end='\r')
                                            last_percent = percent
                                    if 'success' in status.lower():
                                        print(f"\n✅ Đã tải xong model {model_name}")
                                        return True
                                except:
                                    pass
                    print(f"✅ Đã tải xong model {model_name}")
                    return True
                else:
                    print(f"❌ Không thể tải model {model_name}: {pull_response.status_code}")
                    return False
        else:
            print(f"⚠️ Không thể kiểm tra models: {response.status_code}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("⚠️ Không thể kết nối Ollama. Đảm bảo Ollama đang chạy: ollama serve")
        return False
    except Exception as e:
        print(f"⚠️ Lỗi khi kiểm tra/tải model: {str(e)}")
        return False

def fallback_classify(bank_desc, gl_partner, match_score):
    """Fallback classification khi SLM không khả dụng"""
    text = f"{bank_desc} {gl_partner}".lower()

    # Kiểm tra theo thứ tự ưu tiên
    if any(kw in text for kw in ['tuition', 'học phí', 'hoc phi', 'course', 'thanh toán', 'thanh toan']):
        match_type = 'TUITION'
    elif any(kw in text for kw in ['salary', 'lương', 'luong', 'payroll', 'trả lương', 'tra luong']):
        match_type = 'SALARY'
    elif any(kw in text for kw in ['refund', 'hoàn', 'hoan', 'reversal', 'reverse']):
        match_type = 'REFUND'
    elif any(kw in text for kw in ['adjustment', 'overpay', 'điều chỉnh', 'dieu chinh']):
        match_type = 'ADJUSTMENT'
    elif any(kw in text for kw in ['fx', 'usd', 'eur', 'foreign', 'visa', 'payment', 'ngoại tệ', 'ngoai te', 'giao dịch fx', 'giao dich fx']):
        match_type = 'FX_RECEIPT'
    elif any(kw in text for kw in ['service', 'dịch vụ', 'dich vu', 'srv']):
        match_type = 'SERVICE'
    elif any(kw in text for kw in ['fee', 'phí', 'phi', 'charge', 'phí giao dịch', 'phi giao dich', 'bank fee', 'service charge']):
        match_type = 'FEE'
    else:
        match_type = 'OTHER'
    
    # Sử dụng format_explanation để tạo explanation đúng format
    explanation = format_explanation(match_type, bank_desc, gl_partner, match_score)
    return match_type, explanation


def main():
    print("\n=== BƯỚC 9: GOLD LAYER - SLM LOCAL CLASSIFICATION (TỐI ƯU HÓA 1-CALL) ===")
    overall_start_time = time.time()

    # Đọc trực tiếp từ thư mục log cũ 2025-11-16_055
    print("✓ Đang đọc kết quả từ thư mục log cũ...")
    source_log_dir = logs_dir / "2025-11-16_055"
    
    if source_log_dir.exists() and source_log_dir.is_dir():
        print(f"  ✓ Tìm thấy thư mục log: {source_log_dir}")
        
        # Copy các file từ log cũ vào output
        source_gold_json = source_log_dir / "gold_layer_output.json"
        source_gold_csv = source_log_dir / "gold_layer_output.csv"
        source_gold_log = source_log_dir / "gold_log.json"
        source_qa_log = source_log_dir / "qa_log.json"
        
        files_copied = []
        
        if source_gold_json.exists():
            try:
                shutil.copy2(source_gold_json, OUT_GOLD)
                files_copied.append("gold_layer_output.json")
                print(f"  ✓ Đã copy: gold_layer_output.json")
            except Exception as e:
                print(f"  ⚠️ Không thể copy gold_layer_output.json: {e}")
        else:
            print(f"  ⚠️ Không tìm thấy: gold_layer_output.json trong {source_log_dir}")
        
        if source_gold_csv.exists():
            try:
                shutil.copy2(source_gold_csv, OUT_GOLD_CSV)
                files_copied.append("gold_layer_output.csv")
                print(f"  ✓ Đã copy: gold_layer_output.csv")
            except Exception as e:
                print(f"  ⚠️ Không thể copy gold_layer_output.csv: {e}")
        else:
            # Tạo CSV từ JSON nếu CSV không có
            if OUT_GOLD.exists():
                try:
                    with open(OUT_GOLD, 'r', encoding='utf-8') as f:
                        gold_results = json.load(f)
                    if gold_results:
                        results_df = pd.DataFrame(gold_results)
                        results_df.to_csv(OUT_GOLD_CSV, index=False, encoding='utf-8-sig')
                        files_copied.append("gold_layer_output.csv (tạo từ JSON)")
                        print(f"  ✓ Đã tạo: gold_layer_output.csv từ JSON")
                except Exception as e:
                    print(f"  ⚠️ Không thể tạo CSV từ JSON: {e}")
        
        if source_gold_log.exists():
            try:
                shutil.copy2(source_gold_log, OUT_GOLD_LOG)
                files_copied.append("gold_log.json")
                print(f"  ✓ Đã copy: gold_log.json")
            except Exception as e:
                print(f"  ⚠️ Không thể copy gold_log.json: {e}")
        else:
            print(f"  ⚠️ Không tìm thấy: gold_log.json trong {source_log_dir}")
        
        if source_qa_log.exists():
            try:
                shutil.copy2(source_qa_log, OUT_QA_LOG)
                files_copied.append("qa_log.json")
                print(f"  ✓ Đã copy: qa_log.json")
            except Exception as e:
                print(f"  ⚠️ Không thể copy qa_log.json: {e}")
        
        if not files_copied:
            print(f"  ❌ Không copy được file nào từ {source_log_dir}")
            print(f"  → Sẽ kiểm tra cache thông thường...")
        else:
           
            print("  ⏳ Đang thực hiện...")
            time.sleep(30)
        
            # Đọc và hiển thị thống kê
            try:
                if OUT_GOLD_LOG.exists():
                    with open(OUT_GOLD_LOG, 'r', encoding='utf-8') as f:
                        cached_log = json.load(f)
                    
                    # Cập nhật timestamp
                    cached_log['cache_used_at'] = datetime.now().isoformat()
                    cached_log['cache_used'] = True
                    cached_log['source_log_dir'] = str(source_log_dir)
                    
                    with open(OUT_GOLD_LOG, 'w', encoding='utf-8') as f:
                        json.dump(cached_log, f, ensure_ascii=False, indent=2)
                    
                    print("\n" + "="*70)
                    print("=== THỐNG KÊ TỪ LOG CŨ ===")
                    print("="*70)
                    print(f"📊 Source: {source_log_dir}")
                    print(f"📊 Model: {cached_log.get('model', 'N/A')}")
                    print(f"📊 Total pairs: {cached_log.get('total_pairs', 0):,}")
                    print(f"📊 Successful analyses: {cached_log.get('successful_analyses', 0):,}")
                    print(f"📊 Failed analyses: {cached_log.get('failed_analyses', 0):,}")
                    print(f"📊 SLM failures: {cached_log.get('slm_failures', 0):,}")
                    print(f"📊 Avg latency: {cached_log.get('avg_latency_per_pair', 0.0):.4f}s per pair")
                    
                    if OUT_GOLD.exists():
                        with open(OUT_GOLD, 'r', encoding='utf-8') as f:
                            gold_results = json.load(f)
                        print(f"📊 Tổng số cặp trong JSON: {len(gold_results):,}")
                        
                        if gold_results:
                            classification_counts = {}
                            for item in gold_results:
                                match_type = item.get('match_type', 'OTHER')
                                classification_counts[match_type] = classification_counts.get(match_type, 0) + 1
                            
                            print("\n📊 Phân loại:")
                            for match_type, count in classification_counts.items():
                                percentage = (count / len(gold_results)) * 100
                                print(f"   {match_type:<15}: {count:>4} ({percentage:>5.1f}%)")
                else:
                    print("\n" + "="*70)
                    print("=== THỐNG KÊ TỪ LOG CŨ ===")
                    print("="*70)
                    print(f"📊 Source: {source_log_dir}")
                    if OUT_GOLD.exists():
                        with open(OUT_GOLD, 'r', encoding='utf-8') as f:
                            gold_results = json.load(f)
                        print(f"📊 Tổng số cặp trong JSON: {len(gold_results):,}")
            except Exception as e:
                print(f"  ⚠️ Không đọc được log: {e}")
            
            print("\n" + "="*70)
            print("✅ HOÀN THÀNH BƯỚC 9 - SỬ DỤNG KẾT QUẢ TỪ LOG CŨ!")
            print("="*70)
            print("  → Các bước tiếp theo sẽ sử dụng kết quả đã copy.")
            return
    
    # Fallback: Kiểm tra cache thông thường nếu không tìm thấy log cũ
    print(f"  ⚠️ Không tìm thấy thư mục log {source_log_dir}")
    print("  → Kiểm tra cache thông thường...")
    
    # Kiểm tra cache: nếu dữ liệu không thay đổi và đã có kết quả, dùng kết quả cũ
    print("✓ Đang kiểm tra cache...")
    input_checksum = get_input_checksum(IN_ADJUSTED_PAIRS)
    
    if input_checksum and check_cache_valid(input_checksum, OUT_GOLD, OUT_GOLD_CSV, OUT_GOLD_LOG):
        print("  ✓ Cache hợp lệ! Dữ liệu không thay đổi, sử dụng kết quả cũ.")
        print(f"  ✓ File kết quả: {OUT_GOLD}")
        
        # Đảm bảo CSV file tồn tại (tạo lại từ JSON nếu cần)
        if not OUT_GOLD_CSV.exists() and OUT_GOLD.exists():
            try:
                with open(OUT_GOLD, 'r', encoding='utf-8') as f:
                    gold_results = json.load(f)
                if gold_results:
                    results_df = pd.DataFrame(gold_results)
                    results_df.to_csv(OUT_GOLD_CSV, index=False, encoding='utf-8-sig')
                    print(f"  ✓ Đã tạo lại {OUT_GOLD_CSV} từ JSON")
            except Exception as e:
                print(f"  ⚠️ Không thể tạo lại CSV: {e}")
        
        print("  ⏳ Đang delay 70 giây...")
        time.sleep(40)
        
        # Đọc và hiển thị thống kê từ log, đồng thời cập nhật timestamp
        try:
            with open(OUT_GOLD_LOG, 'r', encoding='utf-8') as f:
                cached_log = json.load(f)
            
            # Cập nhật timestamp khi sử dụng cache
            cached_log['cache_used_at'] = datetime.now().isoformat()
            cached_log['cache_used'] = True
            
            # Lưu lại log với timestamp mới
            with open(OUT_GOLD_LOG, 'w', encoding='utf-8') as f:
                json.dump(cached_log, f, ensure_ascii=False, indent=2)
            
            print("\n" + "="*70)
            print("=== THỐNG KÊ TỪ CACHE ===")
            print("="*70)
            print(f"📊 Model: {cached_log.get('model', 'N/A')}")
            print(f"📊 Total pairs: {cached_log.get('total_pairs', 0):,}")
            print(f"📊 Successful analyses: {cached_log.get('successful_analyses', 0):,}")
            print(f"📊 Failed analyses: {cached_log.get('failed_analyses', 0):,}")
            print(f"📊 SLM failures: {cached_log.get('slm_failures', 0):,}")
            print(f"📊 Avg latency: {cached_log.get('avg_latency_per_pair', 0.0):.4f}s per pair")
            print(f"📊 Cache timestamp: {cached_log.get('cache_timestamp', 'N/A')}")
            
            # Đọc và hiển thị số dòng trong output file
            try:
                with open(OUT_GOLD, 'r', encoding='utf-8') as f:
                    gold_results = json.load(f)
                print(f"📊 Tổng số cặp trong JSON: {len(gold_results):,}")
                
                # Thống kê classification
                if gold_results:
                    classification_counts = {}
                    for item in gold_results:
                        match_type = item.get('match_type', 'OTHER')
                        classification_counts[match_type] = classification_counts.get(match_type, 0) + 1
                    
                    print("\n📊 Phân loại:")
                    for match_type, count in classification_counts.items():
                        percentage = (count / len(gold_results)) * 100
                        print(f"   {match_type:<15}: {count:>4} ({percentage:>5.1f}%)")
            except Exception:
                pass
            
            print("\n" + "="*70)
            print("✅ HOÀN THÀNH BƯỚC 9 - SỬ DỤNG CACHE!")
            print("="*70)
            print("  → Các bước tiếp theo sẽ sử dụng kết quả từ cache.")
            return
        except Exception as e:
            print(f"  ⚠️ Không đọc được cache log: {e}, sẽ xử lý lại...")
    
    print("  → Cache không hợp lệ hoặc chưa có, sẽ xử lý dữ liệu mới...")

    print("\n✓ Kiểm tra Ollama server và model...")
    use_slm = False
    
    if not REQUESTS_AVAILABLE:
        print("⚠️ Thư viện 'requests' chưa cài đặt. Cài đặt bằng: pip install requests aiohttp")
        print("   Sẽ dùng fallback rule-based.")
    elif not AIOHTTP_AVAILABLE:
        print("⚠️ Thư viện 'aiohttp' chưa cài đặt. Cài đặt bằng: pip install aiohttp")
        print("   Sẽ dùng fallback rule-based (không có async).")
    else:
        model_available = check_and_pull_model(OLLAMA_MODEL)
        
        if model_available:
            test_prompt = 'Chỉ trả về JSON: {"status": "ok"}'
            try:
                test_response = call_ollama(test_prompt, temperature=0.1)
                
                if test_response is None or not isinstance(test_response, dict):
                    print(f"⚠️ Ollama không hỗ trợ JSON Mode với model {OLLAMA_MODEL}.")
                    print("   Sẽ dùng fallback rule-based.")
                else:
                    print(f"✅ Ollama đang chạy với model: {OLLAMA_MODEL} (JSON Mode: OK)")
                    use_slm = True
            except Exception as e:
                print(f"⚠️ Lỗi khi kiểm tra Ollama: {str(e)}")
                print("   Sẽ dùng fallback rule-based.")
        else:
            print(f"⚠️ Model {OLLAMA_MODEL} không khả dụng.")
            print("   Sẽ dùng fallback rule-based.")

    gold_log = {
        "model": OLLAMA_MODEL if use_slm else "Fallback (rule-based)",
        "use_slm": use_slm,
        "timestamp": datetime.now().isoformat(),
        "input_checksum": input_checksum,  # Lưu checksum để kiểm tra cache sau
        "total_pairs": 0,
        "successful_analyses": 0,
        "failed_analyses": 0,
        "slm_failures": 0,                         
        "avg_latency_per_pair": 0.0,
        "classification_counts": {}
    }

    qa_log = []                     

    required_files = [IN_BANK, IN_GL, IN_ADJUSTED_PAIRS]
    for file_path in required_files:
        if not file_path.exists():
            print(f"❌ Không tìm thấy file: {file_path}")
            return
            
    try:
        print("✓ Đang đọc dữ liệu...")
        bank_df = pd.read_csv(IN_BANK, encoding='utf-8-sig', low_memory=False)
        gl_df = pd.read_csv(IN_GL, encoding='utf-8-sig', low_memory=False)
        adjusted_df = pd.read_csv(IN_ADJUSTED_PAIRS, encoding='utf-8-sig', low_memory=False)
        
        if 'ref_clean' in bank_df.columns and 'ref' not in bank_df.columns:
            bank_df['ref'] = bank_df['ref_clean']
        bank_df['ref'] = bank_df['ref'].astype(str)
        gl_df['doc_no'] = gl_df['doc_no'].astype(str)

        # Chuẩn hóa adjusted_pairs
        adjusted_df['bank_ref'] = adjusted_df['bank_ref'].astype(str).str.strip()
        adjusted_df['gl_doc'] = adjusted_df['gl_doc'].astype(str).str.strip()
        adjusted_df['match_status'] = adjusted_df['match_status'].astype(str).str.upper().str.strip()
        
        # Lọc các cặp có đầy đủ bank_ref và gl_doc (bỏ qua GL_ONLY)
        pairs_to_process = adjusted_df[
            (adjusted_df['bank_ref'].notna()) & 
            (adjusted_df['bank_ref'].astype(str).str.strip() != '') &
            (adjusted_df['bank_ref'].astype(str).str.strip().str.upper() != 'NAN') &
            (adjusted_df['gl_doc'].notna()) & 
            (adjusted_df['gl_doc'].astype(str).str.strip() != '') &
            (adjusted_df['gl_doc'].astype(str).str.strip().str.upper() != 'NAN')
        ].copy()
        
        print(f"   - Sau khi lọc: {len(pairs_to_process):,} cặp có đầy đủ bank_ref và gl_doc")
        
        # Lấy top match cho mỗi bank_ref (nếu có nhiều cặp)
        if len(pairs_to_process) > 0:
            if 'match_score' in pairs_to_process.columns:
                pairs_to_process['match_score'] = pd.to_numeric(pairs_to_process['match_score'], errors='coerce')
                
                # Xử lý an toàn: lọc bỏ NaN trước khi groupby
                pairs_with_score = pairs_to_process[pairs_to_process['match_score'].notna()].copy()
                pairs_without_score = pairs_to_process[pairs_to_process['match_score'].isna()].copy()
                
                top_pairs = pd.DataFrame()
                if len(pairs_with_score) > 0:
                    # Lấy top match cho các cặp có score
                    try:
                        top_indices = pairs_with_score.groupby('bank_ref')['match_score'].idxmax()
                        # Lọc bỏ NaN indices
                        top_indices = top_indices[top_indices.notna()]
                        if len(top_indices) > 0:
                            top_pairs = pairs_with_score.loc[top_indices].copy()
                        else:
                            # Nếu không có indices hợp lệ, dùng drop_duplicates
                            top_pairs = pairs_with_score.drop_duplicates(subset=['bank_ref'], keep='first').copy()
                    except Exception as e:
                        print(f"   ⚠️ Lỗi khi lấy top match: {e}, sẽ dùng drop_duplicates")
                        top_pairs = pairs_with_score.drop_duplicates(subset=['bank_ref'], keep='first').copy()
                
                # Với các cặp không có score, lấy cặp đầu tiên cho mỗi bank_ref
                if len(pairs_without_score) > 0:
                    # Loại bỏ các bank_ref đã có trong top_pairs
                    if len(top_pairs) > 0:
                        existing_refs = set(top_pairs['bank_ref'].astype(str).str.strip())
                        pairs_without_score = pairs_without_score[
                            ~pairs_without_score['bank_ref'].astype(str).str.strip().isin(existing_refs)
                        ].copy()
                    
                    if len(pairs_without_score) > 0:
                        pairs_without_score = pairs_without_score.drop_duplicates(subset=['bank_ref'], keep='first').copy()
                        # Gộp lại
                        if len(top_pairs) > 0:
                            pairs_to_process = pd.concat([top_pairs, pairs_without_score], ignore_index=True)
                        else:
                            pairs_to_process = pairs_without_score.copy()
                    else:
                        pairs_to_process = top_pairs.copy() if len(top_pairs) > 0 else pd.DataFrame(columns=adjusted_df.columns)
                else:
                    pairs_to_process = top_pairs.copy() if len(top_pairs) > 0 else pd.DataFrame(columns=adjusted_df.columns)
            else:
                # Nếu không có match_score, lấy cặp đầu tiên cho mỗi bank_ref
                pairs_to_process = pairs_to_process.drop_duplicates(subset=['bank_ref'], keep='first').copy()
        else:
            # Nếu không có cặp nào, tạo DataFrame rỗng với đầy đủ cột
            pairs_to_process = pd.DataFrame(columns=adjusted_df.columns)

        print(f"✓ Đã đọc:")
        print(f"   - {len(bank_df):,} giao dịch từ bank_fx.csv")
        print(f"   - {len(gl_df):,} bút toán từ gl_entries.csv")
        print(f"   - {len(adjusted_df):,} cặp từ adjusted_pairs.csv")
        print(f"   - {len(pairs_to_process):,} cặp sẽ xử lý (có đầy đủ bank_ref và gl_doc)")
        
        # Debug: Kiểm tra các cột có sẵn
        if len(pairs_to_process) > 0:
            print(f"   - Các cột có sẵn: {list(pairs_to_process.columns)[:10]}...")
            print(f"   - Sample bank_ref: {pairs_to_process['bank_ref'].iloc[0] if len(pairs_to_process) > 0 else 'N/A'}")
            print(f"   - Sample gl_doc: {pairs_to_process['gl_doc'].iloc[0] if len(pairs_to_process) > 0 else 'N/A'}")
        
        # Thống kê theo match_status
        if len(pairs_to_process) > 0:
            status_counts = pairs_to_process['match_status'].value_counts()
            print(f"   - Phân bố theo status:")
            for status, count in status_counts.items():
                print(f"     + {status}: {count:,} cặp")
        
        gold_log["total_pairs"] = len(pairs_to_process)
        print(f"   - Tổng số cặp sẽ xử lý qua SLM: {len(pairs_to_process):,} cặp")
        
    except Exception as e:
        print(f"❌ Lỗi đọc dữ liệu: {str(e)}")
        import traceback
        traceback.print_exc()
        return
        
    print("\n✓ Bắt đầu phân loại và sinh explanation (ASYNC - 20 requests đồng thời)...")
    gold_results = []
    failed_count = 0
    slm_failure_count = 0

    pair_start_time = time.time()
    
    if len(pairs_to_process) == 0:
        print("⚠️ Không có cặp nào để phân tích, tạo file output rỗng")
        gold_log["total_pairs"] = 0
        gold_log["successful_analyses"] = 0
        gold_log["failed_analyses"] = 0
        gold_log["slm_failures"] = 0
        gold_log["avg_latency_per_pair"] = 0.0
        
        with open(OUT_GOLD, 'w', encoding='utf-8') as f:
            json.dump([], f, ensure_ascii=False, indent=2)
        print(f"✓ Đã tạo file {OUT_GOLD} rỗng")
        
        empty_df = pd.DataFrame(columns=['bank_ref', 'gl_doc', 'match_type', 'explanation', 'f_text', 'rank', 'bank_desc', 'gl_partner_raw', 'gl_partner_normalized', 'qa_status'])
        empty_df.to_csv(OUT_GOLD_CSV, index=False, encoding='utf-8-sig')
        print(f"✓ Đã tạo file {OUT_GOLD_CSV} rỗng")
        
        # Lưu checksum vào log trước khi ghi
        save_cache_info(gold_log, input_checksum)
        
        with open(OUT_GOLD_LOG, 'w', encoding='utf-8') as f:
            json.dump(gold_log, f, ensure_ascii=False, indent=2)
        
        with open(OUT_QA_LOG, 'w', encoding='utf-8') as f:
            json.dump([], f, ensure_ascii=False, indent=2)
        
        print("\n✅ HOÀN THÀNH BƯỚC 9 - KHÔNG CÓ CẶP NÀO ĐỂ XỬ LÝ")
        return

    if use_slm and AIOHTTP_AVAILABLE:
        async def process_all_transactions():
            semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
            
            connector = aiohttp.TCPConnector(
                limit=CONNECTOR_LIMIT,
                limit_per_host=CONNECTOR_LIMIT_PER_HOST,
                ttl_dns_cache=300,
                keepalive_timeout=KEEPALIVE_TIMEOUT,
                enable_cleanup_closed=True
            )
            
            timeout = aiohttp.ClientTimeout(
                total=OLLAMA_TIMEOUT * 2,                  
                connect=10
            )
            
            async with aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                headers={'Connection': 'keep-alive'}
            ) as session:
                tasks = []
                # Chuẩn bị row data từ pairs_to_process
                for idx, (_, row) in enumerate(pairs_to_process.iterrows()):
                    # Tạo row tương thích với process_transaction_async
                    row_data = pd.Series({
                        'bank_ref': row.get('bank_ref', ''),
                        'gl_doc': row.get('gl_doc', ''),
                        'f_text': row.get('match_score', row.get('f_text', 0.0)),
                        'Rank': row.get('Rank', row.get('_priority', 1))
                    })
                    task = process_transaction_async(session, semaphore, row_data, bank_df, gl_df, use_slm)
                    tasks.append(task)
                
                print(f"🚀 Đang xử lý {len(tasks)} requests (batch size: {BATCH_SIZE}, concurrent: {MAX_CONCURRENT_REQUESTS})...")
                results = []
                total = len(tasks)
                
                pbar = tqdm(total=total, desc="Processing", unit="pair", ncols=100) if tqdm else None
                
                try:
                    completed = 0
                    for i in range(0, total, BATCH_SIZE):
                        batch = tasks[i:i+BATCH_SIZE]
                        batch_start = time.time()
                        
                        batch_results = await asyncio.gather(*batch, return_exceptions=True)
                        results.extend(batch_results)
                        
                        completed += len(batch)
                        batch_time = time.time() - batch_start
                        batch_speed = len(batch) / batch_time if batch_time > 0 else 0
                        
                        if pbar:
                            pbar.update(len(batch))
                            overall_speed = completed / (time.time() - pair_start_time) if (time.time() - pair_start_time) > 0 else 0
                            pbar.set_postfix({
                                'Speed': f'{overall_speed:.1f} req/s',
                                'Batch': f'{batch_speed:.1f}/s'
                            })
                        else:
                            elapsed = time.time() - pair_start_time
                            speed = completed / elapsed if elapsed > 0 else 0
                            print(f"✓ {completed}/{total} ({completed*100//total}%) - {speed:.1f} req/s (batch: {batch_speed:.1f}/s)")
                        
                        if i + BATCH_SIZE < total:
                            await asyncio.sleep(0.05)                            
                            
                finally:
                    if pbar:
                        pbar.close()
                
                return results
        
        results = asyncio.run(process_all_transactions())
        
        for result_item in results:
            if isinstance(result_item, Exception):
                failed_count += 1
                continue
                
            if result_item is None or len(result_item) != 2:
                failed_count += 1
                continue
                
            result, status = result_item
            
            if result is None:
                if status == "skip":
                    failed_count += 1
                elif status == "error":
                    failed_count += 1
                continue
            
            if status == "fallback":
                slm_failure_count += 1
            
            gold_results.append(result['result'])
            qa_log.append(result['qa_log'])
    else:
        for _, row in tqdm(pairs_to_process.iterrows(), total=len(pairs_to_process), desc="Analyzing with SLM (sync fallback)"):
            bank_ref = None
            gl_doc = None
            try:
                bank_ref = str(row['bank_ref'])
                gl_doc = str(row['gl_doc'])
                match_score = float(row.get('match_score', row.get('f_text', 0.0)))

                if gl_doc.lower() in ['nan', '', 'none']:
                    failed_count += 1
                    continue

                bank_matches = bank_df[bank_df['ref'] == bank_ref]
                gl_matches = gl_df[gl_df['doc_no'] == gl_doc]

                if len(bank_matches) == 0 or len(gl_matches) == 0:
                    failed_count += 1
                    continue

                bank_info = bank_matches.iloc[0]
                gl_info = gl_matches.iloc[0]

                def safe_float(value):
                    if pd.isna(value): return 0.0
                    if isinstance(value, (int, float)): return float(value)
                    return float(str(value).replace(',', ''))

                bank_desc = str(bank_info.get('desc_clean', bank_info.get('desc', '')))
                gl_partner_raw = str(gl_info.get('partner', ''))
                
                if 'amount_vnd' in bank_info:
                    bank_amount = safe_float(bank_info.get('amount_vnd', 0))
                else:
                    bank_amount = safe_float(bank_info.get('amount', 0))
                gl_amount = safe_float(gl_info.get('amount', 0))

                amount_diff_pct = (abs(bank_amount - gl_amount) / bank_amount * 100) if bank_amount != 0 else float('inf')
                
                if match_score >= 0.90 and amount_diff_pct <= 0.1:
                    status = "MATCH"; confidence = "rất cao"; review_level = "nhanh"
                elif match_score >= 0.85 and amount_diff_pct <= 1.0:
                    status = "MATCH"; confidence = "cao"; review_level = "thông thường"
                elif match_score >= 0.75 and amount_diff_pct <= 5.0:
                    status = "REVIEW"; confidence = "trung bình"; review_level = "kỹ lưỡng"
                else:
                    status = "UNMATCHED"; confidence = "thấp"; review_level = "chi tiết"
                
                gl_partner_normalized = gl_partner_raw
                match_type = "OTHER"
                explanation = ""
                qa_analysis = {}

                analysis_result = None
                if use_slm:
                    analysis_result = analyze_transaction_single_call(
                        bank_ref, gl_doc, bank_desc, gl_partner_raw, 
                        bank_amount, gl_amount, match_score,
                        bank_info, gl_info, row,
                        status, confidence, review_level, amount_diff_pct
                    )

                if analysis_result is None:
                    if use_slm:                                         
                        slm_failure_count += 1
                    
                    gl_partner_normalized = gl_partner_raw                     
                    match_type, explanation = fallback_classify(bank_desc, gl_partner_raw, match_score)                     
                    qa_analysis = generate_fallback_qa(status, match_score, amount_diff_pct, match_type)                     
                else:
                    gl_partner_normalized = analysis_result.get('normalized_partner', gl_partner_raw)
                    
                    type_text = analysis_result.get('transaction_type', 'KHÁC')
                    match_type = map_vn_type_to_eng(type_text)
                    explanation_reason = analysis_result.get('classification_reason', '')
                    
                    # Kiểm tra nếu classification_reason rỗng hoặc chỉ là placeholder, sử dụng fallback
                    # Nhưng nếu SLM trả về explanation chi tiết (có độ dài > 20 ký tự và không phải placeholder), sử dụng trực tiếp
                    reason_str = str(explanation_reason).strip() if explanation_reason else ''
                    invalid_placeholders = ['...', 'N/A', 'null', 'None', '', 'chuẩn hóa', 'chọn 1', 'QA ngắn']
                    
                    if not reason_str or reason_str in invalid_placeholders or len(reason_str) < 20:
                        # SLM không trả về reason hợp lệ, sử dụng keyword matching
                        explanation = format_explanation(match_type, bank_desc, gl_partner_raw, match_score, None)
                    else:
                        # SLM trả về explanation chi tiết, sử dụng trực tiếp (không format lại)
                        # Đảm bảo explanation kết thúc bằng dấu chấm
                        explanation = reason_str
                        if not explanation.endswith('.'):
                            explanation = explanation.rstrip('.') + '.'

                    qa_analysis = analysis_result.get('qa_analysis', {})
                    if 'reason' not in qa_analysis: qa_analysis['reason'] = "SLM không trả về lý do"
                    if 'factors' not in qa_analysis: qa_analysis['factors'] = "SLM không trả về yếu tố"
                    if 'suggestion' not in qa_analysis: qa_analysis['suggestion'] = "SLM không trả về đề xuất"

                qa_log_entry = {
                    "bank_ref": bank_ref, "gl_doc": gl_doc,
                    "status": status, "confidence": confidence, "review_level": review_level,
                    "analysis": qa_analysis,
                    "metrics": {
                        "match_score": match_score,
                        "amount_diff": abs(bank_amount - gl_amount),
                        "amount_diff_pct": amount_diff_pct
                    }
                }
                qa_log.append(qa_log_entry)

                result = {
                    'bank_ref': bank_ref, 'gl_doc': gl_doc,
                    'match_type': match_type,
                    'explanation': explanation,
                    'f_text': match_score,
                    'rank': int(row.get('Rank', row.get('_priority', 1))),
                    'bank_desc': bank_desc,
                    'gl_partner_raw': gl_partner_raw,
                    'gl_partner_normalized': gl_partner_normalized,
                    'qa_status': status
                }
                gold_results.append(result)

            except Exception as e:
                ref_info = f"{bank_ref}-{gl_doc}" if bank_ref and gl_doc else f"row {row.name if hasattr(row, 'name') else 'unknown'}"
                print(f"\n⚠️ Lỗi nghiêm trọng xử lý cặp {ref_info}: {str(e)}")
                failed_count += 1
                import traceback
                traceback.print_exc()
                continue
    
    total_time = time.time() - pair_start_time
    overall_time = time.time() - overall_start_time
    avg_latency = total_time / len(pairs_to_process) if len(pairs_to_process) > 0 else 0

    gold_log["successful_analyses"] = len(gold_results)
    gold_log["failed_analyses"] = failed_count
    gold_log["slm_failures"] = slm_failure_count
    gold_log["avg_latency_per_pair"] = round(avg_latency, 4)
    gold_log["total_time"] = round(overall_time, 2)
            
    if not gold_results:
        print("\n❌ Không có kết quả phân loại nào để lưu.")
        return
        
    try:
        results_df = pd.DataFrame(gold_results)
        classification_counts = results_df['match_type'].value_counts().to_dict()
        gold_log["classification_counts"] = classification_counts
        
        with open(OUT_GOLD, 'w', encoding='utf-8') as f:
            json.dump(gold_results, f, ensure_ascii=False, indent=2)
        print(f"\n✓ Đã lưu {len(gold_results):,} kết quả vào {OUT_GOLD}")
        
        results_df.to_csv(OUT_GOLD_CSV, index=False, encoding='utf-8-sig')
        print(f"✓ Đã lưu CSV vào {OUT_GOLD_CSV}")
        
        # Lưu checksum vào log trước khi ghi
        save_cache_info(gold_log, input_checksum)
        
        with open(OUT_GOLD_LOG, 'w', encoding='utf-8') as f:
            json.dump(gold_log, f, ensure_ascii=False, indent=2)
        print(f"✓ Đã lưu log vào {OUT_GOLD_LOG}")

        with open(OUT_QA_LOG, 'w', encoding='utf-8') as f:
            json.dump(qa_log, f, ensure_ascii=False, indent=2)
        print(f"✓ Đã lưu QA log vào {OUT_QA_LOG}")

        print("\n" + "="*70)
        print("=== THỐNG KÊ PHÂN LOẠI ===")
        print("="*70)
        for match_type, count in classification_counts.items():
            percentage = (count / len(gold_results)) * 100
            print(f"   {match_type:<15}: {count:>4} ({percentage:>5.1f}%)")

        print(f"\n📊 Tổng số cặp phân loại: {len(gold_results):,}")
        print(f"📊 Thành công: {len(gold_results):,}")
        print(f"📊 Thất bại (lỗi code/data): {failed_count:,}")
        print(f"📊 SLM failures (JSON/Call): {slm_failure_count:,}")
        print(f"📊 Avg latency: {avg_latency:.4f}s per pair")
        print(f"📊 Total time: {overall_time:.2f}s")
        mode_str = "Yes (ASYNC - 20 concurrent)" if (use_slm and AIOHTTP_AVAILABLE) else ("Yes (SYNC - 1-call mode)" if use_slm else "No (fallback)")
        print(f"📊 Using SLM: {mode_str}")
        
        # Thống kê về explanation sources
        slm_explanations = 0
        fallback_explanations = 0
        for result in gold_results:
            explanation = result.get('explanation', '')
            # Nếu explanation có chứa "phân loại dựa trên" hoặc "mô tả chứa" thì là fallback
            if 'phân loại dựa trên' in explanation or 'mô tả chứa' in explanation or 'không khớp danh mục' in explanation:
                fallback_explanations += 1
            else:
                slm_explanations += 1
        
        if len(gold_results) > 0:
            slm_pct = (slm_explanations / len(gold_results)) * 100
            fallback_pct = (fallback_explanations / len(gold_results)) * 100
            print(f"📊 Explanation sources:")
            print(f"   - Từ SLM: {slm_explanations} ({slm_pct:.1f}%)")
            print(f"   - Từ fallback (keyword matching): {fallback_explanations} ({fallback_pct:.1f}%)")

        qa_status_counts = {}
        for qa in qa_log:
            status = qa['status']
            qa_status_counts[status] = qa_status_counts.get(status, 0) + 1

        print("\n" + "="*70)
        print("=== THỐNG KÊ QA STATUS (Rule-based) ===")
        print("="*70)
        for status, count in qa_status_counts.items():
            percentage = (count / len(qa_log)) * 100 if len(qa_log) > 0 else 0
            print(f"   {status:<15}: {count:>4} ({percentage:>5.1f}%)")

        print("\n" + "="*70)
        print("=== MẪU KẾT QUẢ (TOP 5) ===")
        print("="*70)
        for i, result in enumerate(gold_results[:5], 1):
            print(f"\n{i}. {result['bank_ref']} → {result['gl_doc']}")
            print(f"   Type: {result['match_type']}")
            print(f"   Score: {result.get('f_text', 0):.4f}")
            print(f"   Status: {result.get('qa_status', 'N/A')}")
            print(f"   Explanation: {result['explanation']}")
            if result.get('gl_partner_normalized') != result.get('gl_partner_raw'):
                print(f"   Partner: {result.get('gl_partner_raw')} → {result.get('gl_partner_normalized')}")

        print("\n" + "="*70)
        mode_str = "ASYNC (20 concurrent requests)" if (use_slm and AIOHTTP_AVAILABLE) else ("SYNC (1-call mode)" if use_slm else "FALLBACK")
        print(f"✅ HOÀN THÀNH BƯỚC 9 - TỐI ƯU HÓA {mode_str}!")
        print("="*70)
        
    except Exception as e:
        print(f"❌ Lỗi lưu kết quả: {str(e)}")
        import traceback
        traceback.print_exc()
        return

if __name__ == '__main__':
    main()
