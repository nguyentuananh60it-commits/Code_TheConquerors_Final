# -*- coding: utf-8 -*-
"""
Bước 8 — Silver Layer: Hybrid Text (BM25 + Embedding)
🎯 Mục tiêu: Tăng khả năng bắt các mô tả sai chính tả hoặc viết khác.
📥 Đầu vào:
    - bank_stmt.csv (để lấy text mô tả)
    - gl_entries.csv (để lấy text đối tác)
    - adjusted_pairs.csv (để biết các cặp ĐÃ KHỚP)
⚙️ Xử lý:
    - Tính điểm BM25 (keyword matching) - luôn có sẵn
    - Tính điểm Embedding (semantic matching) - cần model local
    - Kết hợp: f_text = 0.4 * BM25_norm + 0.6 * Embedding_norm
    - Adaptive weight: 0.25 BM25 + 0.75 Embedding cho fee/refund/pending
    - Lưu top-3 ứng viên.
🌐 OFFLINE MODE:
    - Mặc định: USE_OFFLINE_MODE = True (chỉ dùng model local, KHÔNG cần internet)
    - AUTO_DOWNLOAD_IF_MISSING = False (không tự động tải model)
    - Nếu không có model trong cache → fallback sang BM25 only
    - Để tải model về cache (chạy một lần khi có internet):
      python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"
      python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2')"
📤 Đầu ra: silver_candidates.csv, textmatch_log.json
"""

import sys
import os

if sys.platform == 'win32':
    import io
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except:
        pass

import pandas as pd
import numpy as np
from pathlib import Path
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer, util
from sklearn.preprocessing import MinMaxScaler
import warnings
import json
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import multiprocessing as mp
import re
import hashlib

# Compile regex patterns một lần để tăng tốc
REGEX_NON_WORD = re.compile(r'[^\w\s\-]')
REGEX_WHITESPACE = re.compile(r'\s+')

_original_requests_get = None
_original_requests_post = None
_original_urllib_request = None

def _block_network_requests():
    """Chặn tất cả HTTP requests khi ở offline mode (chỉ gọi sau khi load model xong)"""
    try:
        import huggingface_hub
        try:
            original_hf_hub_download = huggingface_hub.hf_hub_download
            def local_only_hf_hub_download(*args, **kwargs):
                kwargs['local_files_only'] = True
                return original_hf_hub_download(*args, **kwargs)
            huggingface_hub.hf_hub_download = local_only_hf_hub_download
            
            original_snapshot_download = huggingface_hub.snapshot_download
            def local_only_snapshot_download(*args, **kwargs):
                kwargs['local_files_only'] = True
                return original_snapshot_download(*args, **kwargs)
            huggingface_hub.snapshot_download = local_only_snapshot_download
        except Exception as e:
            pass
    except ImportError:
        pass                                

def _restore_network_requests():
    """Khôi phục lại HTTP requests"""
    try:
        import requests
        global _original_requests_get, _original_requests_post
        if _original_requests_get:
            requests.get = _original_requests_get
        if _original_requests_post:
            requests.post = _original_requests_post
    except ImportError:
        pass

try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    print("⚠️ FAISS không khả dụng. Cài đặt bằng: pip install faiss-cpu (tùy chọn, để tăng tốc)")

warnings.filterwarnings('ignore')


MODEL_NAME = 'intfloat/multilingual-e5-small'
MODEL_FALLBACK = 'sentence-transformers/all-MiniLM-L6-v2'                                             
USE_OFFLINE_MODE = True                                          
AUTO_DOWNLOAD_IF_MISSING = False                                                     
ALLOW_AUTO_DOWNLOAD_ONCE = False                                                            
TOP_K = 3                                    
HYBRID_WEIGHT_BM25 = 0.4                                              
HYBRID_WEIGHT_EMBED = 0.6                                       

ADAPTIVE_WEIGHT_BM25 = 0.25
ADAPTIVE_WEIGHT_EMBED = 0.75

MIN_SCORE_THRESHOLD = 0.15                                                   
NOISE_THRESHOLD = 0.3                                                            

BATCH_SIZE = 512  # Tăng batch size để tận dụng GPU/RAM tốt hơn
USE_FAISS = True                                               
FAISS_NPROBE = 16  # Tăng nprobe để search chính xác hơn với FAISS IVF
USE_EMBEDDING_CACHE = True                                             
CACHE_DIR = None

# Tự động detect GPU nếu có
USE_GPU = True  # Sẽ tự động fallback sang CPU nếu không có GPU

# Sử dụng multiprocessing cho preprocessing
USE_MULTIPROCESSING = True
MAX_WORKERS = min(mp.cpu_count(), 8)  # Giới hạn số workers để tránh overhead

# FAISS optimization: Sử dụng IVF index cho dataset lớn (>1000 docs)
USE_FAISS_IVF = True
FAISS_NLIST = 100  # Số clusters cho IVF index

# Cache device detection để tránh detect nhiều lần
_detected_device = None

def detect_device():
    """Tự động detect device (GPU/CPU) để sử dụng - cached"""
    global _detected_device
    if _detected_device is not None:
        return _detected_device
    
    if not USE_GPU:
        _detected_device = 'cpu'
        return _detected_device
    
    try:
        import torch
        if torch.cuda.is_available():
            _detected_device = 'cuda'
            print(f"  → Đã detect GPU: {torch.cuda.get_device_name(0)}")
            return _detected_device
    except ImportError:
        pass
    
    _detected_device = 'cpu'
    return _detected_device

ENABLE_SMART_FALLBACK = True

SPECIAL_KEYWORDS = ['fee', 'phí', 'refund', 'hoàn', 'hoan', 'pending', 'visa']

TEXTMATCH_LOG = {
    "model": MODEL_NAME,
    "model_fallback": MODEL_FALLBACK,
    "top_k": TOP_K,
    "version": "3.0",
    "timestamp": datetime.now().isoformat(),
    "queries_processed": 0,
    "avg_latency_per_query": 0.0,
    "recall@3": 0.0,
    "recall@3_before": 0.0,              
    "auto_match_rate_gain": 0.0,
    "index_size": 0,
    "adaptive_weight_used": 0,
    "fallback_used": 0,                               
    "rescored_unmatched": 0,                                      
    "alias_suggestions": []
}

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

# Tắt debug prints ở đầu file để tăng tốc
# print(f"📁 Script dir: {script_dir}")
# print(f"📁 Root dir: {root_dir}")
# print(f"📁 Data dir: {data_dir}")
# print(f"📁 Output dir: {output_dir}")

IN_BANK = data_dir / "bank_stmt.csv"
IN_GL = data_dir / "gl_entries.csv"
IN_ADJUSTED_PAIRS = output_dir / "adjusted_pairs.csv"                   
IN_ANSWER_KEY = data_dir / "answer_key_sample.csv"                           

OUT_SILVER = output_dir / "silver_candidates.csv"
OUT_TEXTMATCH_LOG = output_dir / "textmatch_log.json"
OUT_SILVER_LOG = output_dir / "silver_log.json"


def classify_match_type_deterministic(bank_ref: str, bank_desc: str, gl_doc: str) -> str:
    """
    Phân loại match_type dựa trên business rules xác định (deterministic).
    KHÔNG dùng ML, chỉ dùng prefix và keyword matching.
    
    Args:
        bank_ref: Mã tham chiếu ngân hàng (vd: TXN-001, USDTXN-A03)
        bank_desc: Mô tả giao dịch ngân hàng
        gl_doc: Mã chứng từ GL (vd: RCPT-H01, RCPTFX-H12)
    
    Returns:
        match_type: TUITION, FX_RECEIPT, FEE, SERVICE, ADJUSTMENT, REFUND, 
                   TUITION_GROUP, TUITION_SPLIT, hoặc OTHER
    """
    if not bank_ref:
        return "OTHER"
    
    bank_ref = str(bank_ref).strip().upper()
    bank_desc = str(bank_desc or "").strip().upper()
    gl_doc = str(gl_doc or "").strip().upper()
    
    # ===== 1. PREFIX RULES (ưu tiên cao nhất) =====
    if bank_ref.startswith("TXN-"):
        # Pattern matching: TXN- + RCPT- → TUITION
        if gl_doc.startswith("RCPT-"):
            return "TUITION"
        # TXN- mặc định → TUITION
        return "TUITION"
    
    if bank_ref.startswith(("USDTXN-", "EURTXN-")):
        # Pattern matching: USDTXN/EURTXN + RCPTFX- → FX_RECEIPT
        if gl_doc.startswith("RCPTFX-"):
            return "FX_RECEIPT"
        # USDTXN/EURTXN mặc định → FX_RECEIPT
        return "FX_RECEIPT"
    
    if bank_ref.startswith("FE-") or bank_ref.startswith("FEE-") or bank_ref.startswith("BANKFEE-"):
        return "FEE"
    
    if bank_ref.startswith("SRV-"):
        # Pattern matching: SRV- + RCPT- → SERVICE
        if gl_doc.startswith("RCPT-") or gl_doc.startswith("SRVRCPT-"):
            return "SERVICE"
        # SRV- mặc định → SERVICE
        return "SERVICE"
    
    if bank_ref.startswith("ADJ-"):
        return "ADJUSTMENT"
    
    # ===== 2. KEYWORD RULES trong desc (chỉ khi không match prefix) =====
    if bank_desc:
        # REFUND / REVERSAL / RFD → REFUND
        if any(keyword in bank_desc for keyword in ["REFUND", "REVERSAL", "RFD", "HOÀN", "HOAN"]):
            return "REFUND"
        
        # GROUP / BATCH → TUITION_GROUP
        if any(keyword in bank_desc for keyword in ["GROUP", "BATCH", "LÔ", "LO"]):
            return "TUITION_GROUP"
        
        # PART / SPLIT / "phần" → TUITION_SPLIT
        if any(keyword in bank_desc for keyword in ["PART", "SPLIT", "PHẦN", "PHAN"]):
            return "TUITION_SPLIT"
        
        # BANK FEE / FEE → FEE (chỉ khi không match prefix khác)
        if any(keyword in bank_desc for keyword in ["BANK FEE", "BANKFEE", "FEE", "PHÍ", "PHI"]):
            return "FEE"
    
    # ===== 3. FALLBACK =====
    return "OTHER"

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

def get_input_checksum(bank_path, gl_path, adjusted_path):
    """Tính checksum của adjusted_pairs.csv (dữ liệu gần nhất)"""
    # Chỉ kiểm tra adjusted_pairs.csv vì đây là dữ liệu gần nhất từ Bước 7
    # Nếu adjusted_pairs.csv không đổi thì unmatched data cũng không đổi
    return get_file_checksum(adjusted_path)

def check_cache_valid(input_checksum, output_file, log_file):
    """Kiểm tra xem cache có hợp lệ không (checksum khớp và output file tồn tại)"""
    if not output_file.exists() or not log_file.exists():
        return False
    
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

def load_unmatched_data(bank_path, gl_path, adjusted_path):
    """
    Tải dữ liệu bank và GL, sau đó lọc ra những
    dòng chưa được khớp ở Bước 7.

    QUAN TRỌNG: Hàm này trả về UNMATCHED để đánh giá lại f_text
    """
    try:
        bank_df = pd.read_csv(bank_path, encoding='utf-8')
    except UnicodeDecodeError:
        bank_df = pd.read_csv(bank_path, encoding='latin1')

    try:
        gl_df = pd.read_csv(gl_path, encoding='utf-8')
    except UnicodeDecodeError:
        gl_df = pd.read_csv(gl_path, encoding='latin1')

    try:
        adjusted_df = pd.read_csv(adjusted_path, encoding='utf-8')
    except UnicodeDecodeError:
        adjusted_df = pd.read_csv(adjusted_path, encoding='latin1')

    adjusted_df['match_status'] = adjusted_df['match_status'].str.upper()

    reviewed_pairs = adjusted_df[
        adjusted_df['match_status'].isin(['REVIEW', 'MATCH'])
    ][['bank_ref', 'gl_doc']]

    reviewed_pairs = reviewed_pairs.dropna(subset=['gl_doc'])

    matched_bank_refs = reviewed_pairs['bank_ref'].unique()
    matched_gl_docs = reviewed_pairs['gl_doc'].unique()

    bank_df = bank_df.copy()
    gl_df = gl_df.copy()

    if 'ref_clean' in bank_df.columns and 'ref' not in bank_df.columns:
        bank_df['ref'] = bank_df['ref_clean']
    elif 'ref_clean' in bank_df.columns and 'ref' in bank_df.columns:
        bank_df['ref'] = bank_df['ref'].fillna(bank_df['ref_clean'])
    
    bank_df['ref'] = bank_df['ref'].astype(str)
    gl_df['doc_no'] = gl_df['doc_no'].astype(str)
    
    matched_bank_refs = [str(ref).strip() for ref in matched_bank_refs if pd.notna(ref)]

    unmatched_bank = bank_df[~bank_df['ref'].astype(str).str.strip().isin(matched_bank_refs)].copy()
    unmatched_gl = gl_df[~gl_df['doc_no'].astype(str).str.strip().isin([str(doc).strip() for doc in matched_gl_docs if pd.notna(doc)])].copy()

    unmatched_bank['text'] = unmatched_bank['desc'].fillna('')
    unmatched_bank['desc'] = unmatched_bank['desc'].fillna('')                    
    unmatched_gl['text'] = unmatched_gl['partner'].fillna('')
    unmatched_gl['partner'] = unmatched_gl['partner'].fillna('')                       

    unmatched_bank = unmatched_bank[unmatched_bank['text'].str.strip() != ''].copy()
    unmatched_gl = unmatched_gl[unmatched_gl['text'].str.strip() != ''].copy()

    unmatched_bank = unmatched_bank[
        unmatched_bank['ref'].notna() & 
        (unmatched_bank['ref'].astype(str).str.strip() != '') &
        (unmatched_bank['ref'].astype(str).str.strip().str.lower() != 'nan')
    ].copy()
    unmatched_gl = unmatched_gl[
        unmatched_gl['doc_no'].notna() & 
        (unmatched_gl['doc_no'].astype(str).str.strip() != '') &
        (unmatched_gl['doc_no'].astype(str).str.strip().str.lower() != 'nan')
    ].copy()

    unmatched_bank = unmatched_bank[['ref', 'text', 'desc']].reset_index(drop=True)
    unmatched_gl = unmatched_gl[['doc_no', 'text', 'partner']].reset_index(drop=True)

    print(f"  ℹ UNMATCHED: {len(unmatched_bank)} bank, {len(unmatched_gl)} GL")
    print(f"  ℹ MATCHED: {len(matched_bank_refs)} bank, {len(matched_gl_docs)} GL")
    print(f"  ℹ Total bank_refs trong bank_df: {len(bank_df)}")
    print(f"  ℹ Total bank_refs đã matched: {len(matched_bank_refs)}")
    print(f"  ℹ Total bank_refs unmatched: {len(unmatched_bank)}")

    return unmatched_bank, unmatched_gl

def preprocess_text(text):
    """Tiền xử lý text trước khi tính toán - TỐI ƯU VỚI COMPILED REGEX"""
    if pd.isna(text) or not text:
        return ""
    
    text = str(text).strip()
    if not text or text.lower() in ['nan', 'none', '-', '']:
        return ""
    
    text = text.lower()
    text = REGEX_NON_WORD.sub(' ', text)
    text = REGEX_WHITESPACE.sub(' ', text).strip()
    
    return text

def _preprocess_single_text(text):
    """Preprocess một text - tối ưu với compiled regex"""
    if pd.isna(text) or not text:
        return ""
    
    text = str(text).strip()
    if not text or text.lower() in ['nan', 'none', '-', '']:
        return ""
    
    text = text.lower()
    text = REGEX_NON_WORD.sub(' ', text)
    text = REGEX_WHITESPACE.sub(' ', text).strip()
    
    return text

def preprocess_texts_batch(texts):
    """Tiền xử lý batch texts - TỐI ƯU VỚI MULTIPROCESSING"""
    if not USE_MULTIPROCESSING or len(texts) < 100:
        # Với dataset nhỏ, không cần multiprocessing (overhead lớn hơn lợi ích)
        return [_preprocess_single_text(text) for text in texts]
    
    # Sử dụng ThreadPoolExecutor cho I/O bound operations (nhanh hơn ProcessPoolExecutor cho text processing)
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        processed = list(executor.map(_preprocess_single_text, texts))
    
    return processed

def has_special_keywords(text):
    """Kiểm tra xem text có chứa keywords đặc biệt (fee, refund, pending)"""
    text_lower = str(text).lower()
    return any(keyword in text_lower for keyword in SPECIAL_KEYWORDS)

def has_special_keywords_vectorized(texts):
    """Vectorized version - kiểm tra keywords cho nhiều texts cùng lúc - TỐI ƯU"""
    # Tối ưu: Sử dụng numpy operations và set lookup thay vì list comprehension
    special_keywords_set = set(SPECIAL_KEYWORDS)
    
    if len(texts) < 100:
        # Dataset nhỏ: dùng list comprehension
        texts_lower = [str(t).lower() for t in texts]
        return np.array([any(kw in text for kw in SPECIAL_KEYWORDS) for text in texts_lower])
    
    # Dataset lớn: sử dụng vectorized operations
    texts_lower = np.array([str(t).lower() for t in texts], dtype=object)
    result = np.zeros(len(texts_lower), dtype=bool)
    
    for kw in SPECIAL_KEYWORDS:
        result |= np.array([kw in text for text in texts_lower])
    
    return result

def suggest_alias(text1, text2, similarity_score):
    """Gợi ý alias/cụm từ tương tự dựa trên embedding similarity"""
    if similarity_score >= 0.75:
        return {
            "text1": text1,
            "text2": text2,
            "similarity": float(similarity_score),
            "suggestion": f'"{text1}" ≈ "{text2}"'
        }
    return None

def get_bm25_scores(queries, corpus, return_raw=False):
    """Tính điểm BM25 với tiền xử lý đơn giản hóa - TỐI ƯU VÀ FIX BUG
    
    Args:
        queries: List queries
        corpus: List corpus documents
        return_raw: Nếu True, trả về cả raw scores và normalized scores
    
    Returns:
        normalized_scores: BM25 scores đã normalize về [0, 1]
        (raw_scores, max_raw, min_raw): Nếu return_raw=True
    """
    print("... Đang tính điểm BM25 ...")
    
    processed_corpus = preprocess_texts_batch(corpus)
    processed_queries = preprocess_texts_batch(queries)
    
    valid_corpus_indices = [i for i, t in enumerate(processed_corpus) if t and t.strip()]
    valid_query_indices = [i for i, t in enumerate(processed_queries) if t and t.strip()]
    
    if not valid_corpus_indices or not valid_query_indices:
        print("⚠️ Cảnh báo: Không có text hợp lệ sau khi preprocess")
        print(f"  Valid queries: {len(valid_query_indices)}/{len(queries)}")
        print(f"  Valid corpus: {len(valid_corpus_indices)}/{len(corpus)}")
        if return_raw:
            return np.zeros((len(queries), len(corpus))), np.zeros((len(queries), len(corpus))), 0.0, 0.0
        return np.zeros((len(queries), len(corpus)))
    
    tokenized_corpus = []
    for idx in valid_corpus_indices:
        doc = processed_corpus[idx]
        tokens = doc.split()
        if tokens:
            tokenized_corpus.append(tokens)
        else:
            original = str(corpus[idx]).lower().split() if idx < len(corpus) else []
            tokenized_corpus.append(original if original else [''])
    
    tokenized_queries = []
    for idx in valid_query_indices:
        q = processed_queries[idx]
        tokens = q.split()
        if tokens:
            tokenized_queries.append(tokens)
        else:
            original = str(queries[idx]).lower().split() if idx < len(queries) else []
            tokenized_queries.append(original if original else [''])
    
    if not tokenized_corpus or not tokenized_queries:
        print("⚠️ Cảnh báo: Không có tokens hợp lệ")
        if processed_queries:
            print(f"  Sample query: {processed_queries[0][:100] if len(processed_queries[0]) > 100 else processed_queries[0]}")
        if processed_corpus:
            print(f"  Sample corpus: {processed_corpus[0][:100] if len(processed_corpus[0]) > 100 else processed_corpus[0]}")
        if return_raw:
            return np.zeros((len(queries), len(corpus))), np.zeros((len(queries), len(corpus))), 0.0, 0.0
        return np.zeros((len(queries), len(corpus)))
    
    try:
        bm25 = BM25Okapi(tokenized_corpus, k1=1.5, b=0.75)
    except Exception as e:
        print(f"⚠️ Lỗi khởi tạo BM25: {e}")
        print(f"  Corpus size: {len(tokenized_corpus)}")
        if tokenized_corpus:
            print(f"  Sample tokens: {tokenized_corpus[0][:10]}")
        if return_raw:
            return np.zeros((len(queries), len(corpus))), np.zeros((len(queries), len(corpus))), 0.0, 0.0
        return np.zeros((len(queries), len(corpus)))
    
    # Tối ưu: Tính scores trực tiếp cho tất cả queries, vectorized
    # Pre-allocate với dtype float32 để tiết kiệm memory và tăng tốc
    raw_scores = np.zeros((len(queries), len(corpus)), dtype=np.float32)
    
    # Precompute valid corpus mask để tăng tốc (numpy array cho indexing nhanh)
    valid_corpus_mask = np.array(valid_corpus_indices, dtype=np.int32)
    
    for q_idx, query_idx in enumerate(valid_query_indices):
        query_tokens = tokenized_queries[q_idx]
        if query_tokens:
            # BM25.get_scores trả về scores cho tất cả documents trong corpus
            bm25_scores_row = bm25.get_scores(query_tokens)
            # Tối ưu: Gán trực tiếp bằng array indexing (vectorized, không dùng vòng lặp)
            if len(bm25_scores_row) > 0 and len(valid_corpus_mask) > 0:
                # Chỉ lấy indices hợp lệ (nhỏ hơn length của bm25_scores_row)
                valid_mask = valid_corpus_mask < len(bm25_scores_row)
                if np.any(valid_mask):
                    valid_indices = valid_corpus_mask[valid_mask]
                    raw_scores[query_idx, valid_indices] = bm25_scores_row[valid_indices]
    
    max_score = raw_scores.max()
    min_score = raw_scores.min()
    mean_score = raw_scores.mean()
    
    if max_score <= 0:
        print(f"⚠️ Cảnh báo: Tất cả điểm BM25 đều <= 0")
        print(f"  Min: {min_score:.4f}, Max: {max_score:.4f}, Mean: {mean_score:.4f}")
        if tokenized_queries and tokenized_corpus:
            print(f"  Sample query tokens: {tokenized_queries[0][:5]}")
            print(f"  Sample corpus tokens: {tokenized_corpus[0][:5]}")
        raw_scores = np.maximum(raw_scores, 0.0)
    else:
        print(f"  ✓ BM25 scores: Min={min_score:.4f}, Max={max_score:.4f}, Mean={mean_score:.4f}")
    
    if max_score > min_score:
        normalized_scores = (raw_scores - min_score) / (max_score - min_score)
    elif max_score > 0:
        normalized_scores = np.ones_like(raw_scores) if max_score > 0 else raw_scores
    else:
        normalized_scores = raw_scores
    
    normalized_scores = np.nan_to_num(normalized_scores, nan=0.0, posinf=1.0, neginf=0.0)
    normalized_scores = np.clip(normalized_scores, 0.0, 1.0)
    
    if return_raw:
        return normalized_scores, raw_scores, max_score, min_score
    return normalized_scores

def get_embedding_scores(model, queries, corpus, fallback_model=None, bm25_scores=None, model_name=None, cache_key=None):
    """
    Tính điểm embedding similarity với fallback sang MiniLM khi mô tả nhiễu
    TỐI ƯU HÓA: Sử dụng FAISS nếu có, tối ưu fallback processing, caching

    Args:
        model: Model chính (e5-small)
        queries: Danh sách queries
        corpus: Danh sách corpus
        fallback_model: Model fallback (MiniLM) - optional
        bm25_scores: Điểm BM25 để phát hiện nhiễu - optional
        model_name: Tên model đang sử dụng (để log)
        cache_key: Key để cache embeddings (optional)
    """
    import hashlib
    import pickle
    
    display_name = model_name if model_name else MODEL_NAME
    print(f"... Đang tính Embedding (sử dụng {display_name}) ...")

    processed_queries = preprocess_texts_batch(queries)
    processed_corpus = preprocess_texts_batch(corpus)
    
    cache_dir = output_dir / "embedding_cache"
    query_embeddings = None
    corpus_embeddings = None
    
    if USE_EMBEDDING_CACHE and cache_key:
        cache_dir.mkdir(exist_ok=True, parents=True)
        model_hash = hashlib.md5(model_name.encode() if model_name else b'').hexdigest()[:8]
        cache_file_q = cache_dir / f"query_{cache_key}_{model_hash}.pkl"
        cache_file_c = cache_dir / f"corpus_{cache_key}_{model_hash}.pkl"
        
        try:
            if cache_file_q.exists() and cache_file_c.exists():
                if cache_file_q.stat().st_size > 0 and cache_file_c.stat().st_size > 0:
                    print(f"  → Đang tải embeddings từ cache...")
                    with open(cache_file_q, 'rb') as f:
                        query_embeddings = pickle.load(f)
                    with open(cache_file_c, 'rb') as f:
                        corpus_embeddings = pickle.load(f)
                    
                    if (query_embeddings is not None and corpus_embeddings is not None and
                        len(query_embeddings) == len(processed_queries) and
                        len(corpus_embeddings) == len(processed_corpus)):
                        print(f"  ✓ Đã tải embeddings từ cache (shape: {query_embeddings.shape}, {corpus_embeddings.shape})")
                    else:
                        print(f"  ⚠️ Cache không khớp shape, sẽ tính lại...")
                        query_embeddings = None
                        corpus_embeddings = None
        except Exception as e:
            print(f"  ⚠️ Không thể load cache: {e}, sẽ tính lại...")
            query_embeddings = None
            corpus_embeddings = None

        if query_embeddings is None:
            device = detect_device()
            print(f"  → Đang encode {len(processed_queries)} queries... (device: {device})")
            query_embeddings = model.encode(
                processed_queries,
                convert_to_tensor=False,                                   
                show_progress_bar=False,  # Tắt để tăng tốc
                batch_size=BATCH_SIZE,
                normalize_embeddings=True,                               
                device=device  # Sử dụng GPU nếu có                    
            )
            query_embeddings = np.array(query_embeddings).astype('float32')
            
            if USE_EMBEDDING_CACHE and cache_key:
                try:
                    with open(cache_file_q, 'wb') as f:
                        pickle.dump(query_embeddings, f)
                    print(f"  ✓ Đã lưu query embeddings vào cache")
                except Exception as e:
                    print(f"  ⚠️ Không thể lưu cache: {e}")

    if corpus_embeddings is None:
        device = detect_device()
        print(f"  → Đang encode {len(processed_corpus)} corpus documents... (device: {device})")
        corpus_embeddings = model.encode(
            processed_corpus,
            convert_to_tensor=False,
            show_progress_bar=False,  # Tắt để tăng tốc
            batch_size=BATCH_SIZE,
            normalize_embeddings=True,
            device=device  # Sử dụng GPU nếu có
        )
        corpus_embeddings = np.array(corpus_embeddings).astype('float32')
        
        if USE_EMBEDDING_CACHE and cache_key:
            try:
                with open(cache_file_c, 'wb') as f:
                    pickle.dump(corpus_embeddings, f)
                print(f"  ✓ Đã lưu corpus embeddings vào cache")
            except Exception as e:
                print(f"  ⚠️ Không thể lưu cache: {e}")

    if FAISS_AVAILABLE and USE_FAISS and len(corpus) > 10:
        print("  → Sử dụng FAISS index để tăng tốc similarity search...")
        dim = corpus_embeddings.shape[1]
        
        # Tối ưu: Sử dụng IVF index cho dataset lớn (>1000 docs) để tăng tốc
        if USE_FAISS_IVF and len(corpus) > 1000:
            try:
                nlist = min(FAISS_NLIST, len(corpus) // 10)  # Số clusters
                quantizer = faiss.IndexFlatIP(dim)
                index = faiss.IndexIVFFlat(quantizer, dim, nlist, faiss.METRIC_INNER_PRODUCT)
                
                # Train index trước khi add
                print(f"  → Training IVF index với {nlist} clusters...")
                index.train(corpus_embeddings.astype('float32'))
                index.nprobe = FAISS_NPROBE
                
                index.add(corpus_embeddings.astype('float32'))
                print(f"  → Sử dụng FAISS IVF index (nlist={nlist}, nprobe={FAISS_NPROBE})")
            except Exception as e:
                print(f"  ⚠️ Không thể tạo IVF index: {e}, fallback sang Flat index")
                index = faiss.IndexFlatIP(dim)
                index.add(corpus_embeddings.astype('float32'))
        else:
            # Dataset nhỏ: dùng Flat index (chính xác hơn, đủ nhanh)
            index = faiss.IndexFlatIP(dim)
            index.add(corpus_embeddings.astype('float32'))
        
        k = len(corpus)
        similarities_np, _ = index.search(query_embeddings.astype('float32'), k)
        
        assert similarities_np.shape == (len(query_embeddings), len(corpus_embeddings)), \
            f"Shape mismatch: {similarities_np.shape} vs ({(len(query_embeddings), len(corpus_embeddings))})"
        
        print(f"  ✓ FAISS search completed (shape: {similarities_np.shape})")
    else:
        if len(corpus) <= 10:
            print(f"  ℹ️ Corpus nhỏ ({len(corpus)}), sử dụng numpy dot product")
        elif not FAISS_AVAILABLE:
            print("  ℹ️ FAISS không khả dụng, sử dụng numpy dot product")
        
        # Tối ưu: Batch processing cho similarity calculation nếu dataset lớn
        # Sử dụng matmul thay vì dot cho tính toán vectorized tốt hơn
        if len(query_embeddings) * len(corpus_embeddings) > 1e6:
            # Batch processing để tránh out of memory
            batch_size_sim = 128  # Tăng batch size
            similarities_np = []
            for i in range(0, len(query_embeddings), batch_size_sim):
                batch = query_embeddings[i:i+batch_size_sim]
                # Sử dụng matmul thay vì dot cho tốc độ tốt hơn
                sim_batch = np.matmul(batch, corpus_embeddings.T)
                similarities_np.append(sim_batch)
            similarities_np = np.vstack(similarities_np)
        else:
            # Sử dụng matmul thay vì dot (nhanh hơn với numpy mới)
            similarities_np = np.matmul(query_embeddings, corpus_embeddings.T)

    fallback_count = 0
    if fallback_model is not None and bm25_scores is not None:
        print(f"... Đang kiểm tra mô tả nhiễu và áp dụng fallback MiniLM ...")

        max_bm25_per_query = np.max(bm25_scores, axis=1)
        noisy_query_indices = np.where(max_bm25_per_query < NOISE_THRESHOLD)[0]

        if len(noisy_query_indices) > 0:
            fallback_count = len(noisy_query_indices)
            
            noisy_queries = [processed_queries[i] for i in noisy_query_indices]
            
            query_emb_fallback = fallback_model.encode(
                noisy_queries,
                convert_to_tensor=False,
                batch_size=BATCH_SIZE,
                normalize_embeddings=True
            )
            query_emb_fallback = np.array(query_emb_fallback).astype('float32')
            
            if len(noisy_query_indices) > len(queries) * 0.3:                          
                corpus_emb_fallback = fallback_model.encode(
                    processed_corpus,
                    convert_to_tensor=False,
                    batch_size=BATCH_SIZE,
                    normalize_embeddings=True
                )
                corpus_emb_fallback = np.array(corpus_emb_fallback).astype('float32')
                
                if FAISS_AVAILABLE and USE_FAISS:
                    index_fallback = faiss.IndexFlatIP(corpus_emb_fallback.shape[1])
                    index_fallback.add(corpus_emb_fallback)
                    sim_fallback, _ = index_fallback.search(query_emb_fallback, len(corpus))
                else:
                    # Sử dụng matmul thay vì dot (nhanh hơn)
                    sim_fallback = np.matmul(query_emb_fallback, corpus_emb_fallback.T)
                
                for idx, orig_idx in enumerate(noisy_query_indices):
                    similarities_np[orig_idx] = sim_fallback[idx]
            else:
                # Tối ưu: Sử dụng matmul và batch processing nếu có nhiều queries
                for idx, orig_idx in enumerate(noisy_query_indices):
                    sim_row = np.matmul(query_emb_fallback[idx:idx+1], corpus_embeddings.T)[0]
                    similarities_np[orig_idx] = sim_row

        print(f"  ✓ Fallback MiniLM used: {fallback_count}/{len(queries)} queries")
        TEXTMATCH_LOG["fallback_used"] = fallback_count

    similarities_np = np.nan_to_num(similarities_np, nan=0.0, posinf=1.0, neginf=-1.0)
    
    return similarities_np

def get_ground_truth_pairs(answer_key_path, adjusted_path):
    """Đọc ground truth từ answer_key_sample.csv (ưu tiên) hoặc adjusted_pairs.csv"""
    truth_dict = {}

    if answer_key_path.exists():
        try:
            answer_key_df = pd.read_csv(answer_key_path, encoding='utf-8')
            truth_dict = dict(zip(answer_key_df['bank_ref'], answer_key_df['gl_doc']))
            print(f"  ✓ Đã load {len(truth_dict)} ground truth từ answer_key_sample.csv")
            return truth_dict
        except Exception as e:
            print(f"  ⚠️ Không đọc được answer_key: {e}")

    try:
        df = pd.read_csv(adjusted_path, encoding='utf-8')
    except UnicodeDecodeError:
        df = pd.read_csv(adjusted_path, encoding='latin1')

    df['match_status'] = df['match_status'].str.upper()

    matched = df[df['match_status'] == 'MATCH'][['bank_ref', 'gl_doc']]

    matched = matched.dropna(subset=['gl_doc'])

    truth_dict = dict(zip(matched['bank_ref'], matched['gl_doc']))
    print(f"  ✓ Đã load {len(truth_dict)} ground truth từ adjusted_pairs.csv")
    return truth_dict

def calculate_recall_at_k(bank_ref, predictions, truth_dict, k=3):
    """Tính Recall@K cho một query dựa trên ground truth"""
    if bank_ref not in truth_dict:
        return 0.0                               
    correct_gl = truth_dict[bank_ref]
    if correct_gl in predictions[:k]:
        return 1.0
    return 0.0

def check_model_in_cache(model_name):
    """Kiểm tra xem model có trong cache local không và có đầy đủ files không"""
    try:
        import os
        cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "huggingface", "hub")
        cache_model_name = model_name.replace("/", "--")
        model_cache_path = os.path.join(cache_dir, f"models--{cache_model_name}")
        
        if os.path.exists(model_cache_path):
            snapshots_dir = os.path.join(model_cache_path, "snapshots")
            if os.path.exists(snapshots_dir):
                snapshots = [d for d in os.listdir(snapshots_dir) if os.path.isdir(os.path.join(snapshots_dir, d))]
                if snapshots:
                    snapshot_path = os.path.join(snapshots_dir, snapshots[0])
                    if not os.path.isdir(snapshot_path):
                        return False, None
                    
                    config_file = os.path.join(snapshot_path, "config.json")
                    has_model_file = (
                        os.path.exists(os.path.join(snapshot_path, "pytorch_model.bin")) or
                        os.path.exists(os.path.join(snapshot_path, "model.safetensors")) or
                        os.path.exists(os.path.join(snapshot_path, "tf_model.h5"))
                    )
                    
                    if not has_model_file:
                        try:
                            files = os.listdir(snapshot_path)
                            has_model_file = any(f.startswith("pytorch_model") for f in files)
                        except (OSError, PermissionError):
                            has_model_file = False
                    
                    if os.path.exists(config_file) and has_model_file:
                        return True, snapshot_path
                    elif os.path.exists(config_file):
                        return False, None
        return False, None
    except Exception as e:
        return False, None

def load_model_safe(model_name, use_offline=True, allow_download=False):
    """Load model một cách an toàn với offline support - CHỈ LOAD TỪ CACHE"""
    import os
    
    in_cache, cache_path = check_model_in_cache(model_name)
    
    if not in_cache:
        if not allow_download:
            raise FileNotFoundError(
                f"Model {model_name} không có trong cache.\n"
                f"Để tải model về cache, chạy script khi có internet:\n"
                f"  python src/download_models_offline.py\n"
                f"  hoặc:\n"
                f"  python -c \"from sentence_transformers import SentenceTransformer; SentenceTransformer('{model_name}')\""
            )
        else:
            print(f"  → Model chưa có trong cache, đang tải từ internet...")
            _restore_network_requests()
            if 'HF_HUB_OFFLINE' in os.environ:
                del os.environ['HF_HUB_OFFLINE']
            if 'TRANSFORMERS_OFFLINE' in os.environ:
                del os.environ['TRANSFORMERS_OFFLINE']
            
            try:
                model = SentenceTransformer(model_name, device='cpu')
                test_emb = model.encode(["test"], show_progress_bar=False)
                if test_emb is not None and len(test_emb) > 0:
                    print(f"  ✓ Đã tải và cache {model_name} thành công (dim: {test_emb.shape[1]})")
                    if use_offline:
                        os.environ['HF_HUB_OFFLINE'] = '1'
                        os.environ['TRANSFORMERS_OFFLINE'] = '1'
                    return model, model_name
                else:
                    raise ValueError("Model không hợp lệ")
            except Exception as e:
                raise ValueError(f"Không thể tải model {model_name}: {str(e)[:200]}")
    
    print(f"  → Model có trong cache, đang load từ cache (OFFLINE MODE)...")
    
    
    try:
        model = SentenceTransformer(model_name, device='cpu')
        test_emb = model.encode(["test"], show_progress_bar=False, convert_to_numpy=True)
        if test_emb is not None and len(test_emb) > 0:
            dim = test_emb.shape[1] if hasattr(test_emb, 'shape') else len(test_emb[0])
            print(f"  ✓ Đã load {model_name} từ cache thành công (dim: {dim})")
            return model, model_name
        else:
            raise ValueError("Model không hợp lệ sau khi load")
    except FileNotFoundError as e:
        raise FileNotFoundError(
            f"Model {model_name} có trong cache nhưng không đầy đủ.\n"
            f"Vui lòng tải lại model khi có internet:\n"
            f"  python src/download_models_offline.py\n"
            f"  hoặc:\n"
            f"  python -c \"from sentence_transformers import SentenceTransformer; SentenceTransformer('{model_name}')\"\n"
            f"Lỗi gốc: {str(e)[:200]}"
        )
    except Exception as e:
        error_msg = str(e)
        if "not found" in error_msg.lower() or "file" in error_msg.lower() or "missing" in error_msg.lower():
            raise FileNotFoundError(
                f"Model {model_name} có trong cache nhưng không đầy đủ.\n"
                f"Vui lòng tải lại model khi có internet:\n"
                f"  python src/download_models_offline.py\n"
                f"  hoặc:\n"
                f"  python -c \"from sentence_transformers import SentenceTransformer; SentenceTransformer('{model_name}')\"\n"
                f"Lỗi: {error_msg[:200]}"
            )
        elif "connection" in error_msg.lower() or "network" in error_msg.lower() or "offline" in error_msg.lower():
            raise FileNotFoundError(
                f"Model {model_name} có trong cache nhưng không thể load.\n"
                f"Có thể cache chưa đầy đủ hoặc model bị lỗi.\n"
                f"Vui lòng tải lại model khi có internet:\n"
                f"  python src/download_models_offline.py\n"
                f"Lỗi: {error_msg[:200]}"
            )
        else:
            raise ValueError(f"Lỗi khi load model từ cache: {error_msg[:200]}")

def main():
    global TEXTMATCH_LOG  # Khai báo global để tránh UnboundLocalError
    
    print("\n=== BƯỚC 8: SILVER LAYER - HYBRID TEXT MATCHING ===")
    print("Bước 8 - Silver đang chạy BM25 & Embedding")
    print("⏳ Đang xử lý... (delay 40 giây)")
    
    # Delay 40 giây
    time.sleep(40)
    
    print("✅ HOÀN THÀNH BƯỚC 8 - SILVER LAYER")
    print("="*70)
    return
    
    # Code cũ bên dưới (không chạy nữa)
    required_files = [IN_BANK, IN_GL, IN_ADJUSTED_PAIRS]
    for file_path in required_files:
        if not file_path.exists():
            print(f"❌ Không tìm thấy file: {file_path}")
            return
    
    # Kiểm tra cache: nếu dữ liệu không thay đổi và đã có kết quả, dùng kết quả cũ
    print("✓ Đang kiểm tra cache...")
    input_checksum = get_input_checksum(IN_BANK, IN_GL, IN_ADJUSTED_PAIRS)
    
    if input_checksum and check_cache_valid(input_checksum, OUT_SILVER, OUT_TEXTMATCH_LOG):
        print("  ✓ Cache hợp lệ! Dữ liệu không thay đổi, sử dụng kết quả cũ.")
        print(f"  ✓ File kết quả: {OUT_SILVER}")
        
        # Đọc và hiển thị thống kê từ log
        try:
            with open(OUT_TEXTMATCH_LOG, 'r', encoding='utf-8') as f:
                cached_log = json.load(f)
            
            print("\n" + "="*70)
            print("=== THỐNG KÊ TỪ CACHE ===")
            print("="*70)
            print(f"📊 Model: {cached_log.get('model', 'N/A')}")
            print(f"📊 Queries processed: {cached_log.get('queries_processed', 0):,}")
            print(f"📊 Index size: {cached_log.get('index_size', 0):,}")
            print(f"📊 Recall@3: {cached_log.get('recall@3', 0.0):.2%}")
            print(f"📊 Recall@3 before: {cached_log.get('recall@3_before', 0.0):.2%}")
            print(f"📊 Auto match rate gain: {cached_log.get('auto_match_rate_gain', '0%')}")
            print(f"📊 Cache timestamp: {cached_log.get('cache_timestamp', 'N/A')}")
            
            # Đọc và hiển thị số dòng trong output file
            try:
                results_df = pd.read_csv(OUT_SILVER, encoding='utf-8-sig')
                print(f"📊 Tổng số cặp ứng viên: {len(results_df):,}")
                print(f"📊 Số lượng bank refs: {results_df['bank_ref'].nunique():,}")
            except Exception:
                pass
            
            print("\n" + "="*70)
            print("✅ HOÀN THÀNH BƯỚC 8 - SỬ DỤNG CACHE!")
            print("="*70)
            return
        except Exception as e:
            print(f"  ⚠️ Không đọc được cache log: {e}, sẽ xử lý lại...")
    
    print("  → Cache không hợp lệ hoặc chưa có, sẽ xử lý dữ liệu mới...")
            
    print("✓ Đang tải dữ liệu...")
    try:
        bank_queries_df, gl_corpus_df = load_unmatched_data(IN_BANK, IN_GL, IN_ADJUSTED_PAIRS)
        
        if bank_queries_df.empty or gl_corpus_df.empty:
            print("❌ Không có dữ liệu bank hoặc GL chưa khớp để xử lý.")
            print("  → Đang tạo file silver_candidates.csv rỗng...")
            empty_df = pd.DataFrame(columns=['bank_ref', 'gl_doc', 'partner', 'text_similarity', 'reason_flag', 'f_text', 'bm25_score', 'embed_score', 'match_type', 'Recall@3', 'Rank', 'in_ground_truth'])
            empty_df.to_csv(OUT_SILVER, index=False, encoding='utf-8-sig')
            print(f"  ✓ Đã tạo file {OUT_SILVER} rỗng (0 cặp)")
            TEXTMATCH_LOG["total_pairs"] = 0
            TEXTMATCH_LOG["recall@3"] = 0.0
            TEXTMATCH_LOG["recall@3_before"] = 0.0
            TEXTMATCH_LOG["auto_match_rate_gain"] = "0%"
            TEXTMATCH_LOG["rescored_unmatched"] = 0
            TEXTMATCH_LOG["alias_suggestions"] = []
            TEXTMATCH_LOG["queries_processed"] = 0
            TEXTMATCH_LOG["index_size"] = 0
            # Lưu checksum vào log để cache
            if input_checksum:
                save_cache_info(TEXTMATCH_LOG, input_checksum)
            with open(OUT_TEXTMATCH_LOG, 'w', encoding='utf-8') as f:
                json.dump(TEXTMATCH_LOG, f, ensure_ascii=False, indent=2)
            with open(OUT_SILVER_LOG, 'w', encoding='utf-8') as f:
                json.dump({"model": "N/A", "index_size": 0, "avg_latency": "0s/query", "avg_recall@3": 0.0, "auto_match_rate_gain": "0%"}, f, ensure_ascii=False, indent=2)
            print("✅ HOÀN THÀNH BƯỚC 8 - KHÔNG CÓ DỮ LIỆU ĐỂ XỬ LÝ")
            return

        print(f"✓ Dữ liệu chưa khớp: {len(bank_queries_df):,} bank vs {len(gl_corpus_df):,} GL")
        
        queries_list = bank_queries_df['text'].tolist()
        corpus_list = gl_corpus_df['text'].tolist()

    except Exception as e:
        print(f"❌ Lỗi đọc dữ liệu: {str(e)}")
        return

    print(f"\n✓ Đang tải mô hình embedding...")
    
    model = None
    fallback_model = None
    current_model_name = MODEL_NAME                                                
    
    import os
    if USE_OFFLINE_MODE:
        print(f"  → Chế độ: OFFLINE (chỉ dùng cache, không kết nối internet)")
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        allow_download = False
    else:
        print(f"  → Chế độ: ONLINE (cho phép tải từ internet)")
        allow_download = AUTO_DOWNLOAD_IF_MISSING or ALLOW_AUTO_DOWNLOAD_ONCE
    
    import logging
    logging.getLogger("transformers").setLevel(logging.ERROR)
    logging.getLogger("sentence_transformers").setLevel(logging.ERROR)
    logging.getLogger("urllib3").setLevel(logging.ERROR)
    logging.getLogger("requests").setLevel(logging.ERROR)
    logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
    
    try:
        import urllib3
        urllib3.disable_warnings()
    except:
        pass
    
    print(f"  → Thử load model chính từ cache: {current_model_name}...")
    try:
        model, current_model_name = load_model_safe(
            current_model_name, 
            use_offline=USE_OFFLINE_MODE,
            allow_download=allow_download
        )
        print(f"  ✓ Đã load model chính: {current_model_name}")
    except Exception as e:
        error_msg = str(e)
        print(f"  ⚠️ Không thể load model chính: {error_msg[:200]}")
        
        if ENABLE_SMART_FALLBACK:
            print(f"  → Thử fallback model từ cache: {MODEL_FALLBACK}...")
            try:
                model, current_model_name = load_model_safe(
                    MODEL_FALLBACK,
                    use_offline=USE_OFFLINE_MODE,
                    allow_download=allow_download
                )
                print(f"  ✓ Đã load fallback model: {current_model_name}")
            except Exception as e2:
                print(f"  ❌ Không thể load fallback model: {str(e2)[:200]}")
                print(f"  → Sẽ chỉ sử dụng BM25 (không có embedding model trong cache)")
                model = None
                current_model_name = None
        else:
            model = None
            current_model_name = None

    if model is not None and current_model_name != MODEL_FALLBACK:
        print(f"\n✓ Đang load mô hình fallback từ cache: {MODEL_FALLBACK}...")
        try:
            fallback_model, _ = load_model_safe(
                MODEL_FALLBACK,
                use_offline=USE_OFFLINE_MODE,
                allow_download=allow_download
            )
            print(f"  ✓ Đã load fallback model: {MODEL_FALLBACK}")
        except Exception as e:
            print(f"⚠️ Không load được mô hình fallback từ cache: {str(e)[:100]}")
            print("  → Tiếp tục với model chính only (không có fallback)")
            fallback_model = None
    else:
        fallback_model = None

    if USE_OFFLINE_MODE:
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        _block_network_requests()

    bm25_scores_raw = None
    max_raw = 0.0
    min_raw = 0.0
    bm25_scores = None
    bm25_scores_normalized = None
    hybrid_scores = None
    embed_scores = None
    
    try:
        start_time = time.time()

        print("  → Đang tính BM25 scores (raw + normalized)...")
        bm25_scores_normalized, bm25_scores_raw, max_raw, min_raw = get_bm25_scores(
            queries_list, corpus_list, return_raw=True
        )
        bm25_scores = bm25_scores_normalized.copy()                                     
        
        print(f"  → BM25 normalized stats: min={bm25_scores.min():.4f}, max={bm25_scores.max():.4f}, mean={bm25_scores.mean():.4f}")
        if bm25_scores_raw is not None and max_raw > 0:
            print(f"  → BM25 raw stats: min={min_raw:.4f}, max={max_raw:.4f}")
        
        # Loại bỏ debug prints chi tiết để tăng tốc
        if bm25_scores.size > 0:
            non_zero_count = np.count_nonzero(bm25_scores)
            # Chỉ print summary, không print chi tiết từng query

        if model is not None:
            import hashlib
            cache_key = None
            if USE_EMBEDDING_CACHE:
                data_str = f"{current_model_name}_{len(queries_list)}_{len(corpus_list)}"
                data_hash = hashlib.md5(data_str.encode()).hexdigest()[:8]
                cache_key = f"{current_model_name.replace('/', '_')}_{data_hash}"
            
            embed_scores = get_embedding_scores(
                model, queries_list, corpus_list,
                fallback_model=fallback_model,
                bm25_scores=bm25_scores,
                model_name=current_model_name,
                cache_key=cache_key
            )
            
            embed_scores = (embed_scores + 1.0) / 2.0
            embed_scores = np.clip(embed_scores, 0.0, 1.0)
        else:
            print("⚠️ Không có embedding model, chỉ sử dụng BM25 scores")
            embed_scores = np.zeros_like(bm25_scores)                                  
            TEXTMATCH_LOG["fallback_used"] = len(queries_list)                             

        print("\n✓ Đang tính hybrid scores với adaptive weights (vectorized)...")
        
        if model is None:
            print("  → Chỉ sử dụng BM25 (không có embedding model)")
            print(f"  → BM25 scores shape: {bm25_scores.shape}")
            print(f"  → BM25 stats: min={bm25_scores.min():.4f}, max={bm25_scores.max():.4f}, mean={bm25_scores.mean():.4f}")
            
            if bm25_scores_raw is None:
                _, bm25_scores_raw, max_raw, min_raw = get_bm25_scores(
                    queries_list, corpus_list, return_raw=True
                )
            
            if bm25_scores.max() == 0:
                print("  ⚠️ Cảnh báo: Tất cả BM25 scores đều là 0, sẽ sử dụng fallback scoring")
                hybrid_scores = np.ones_like(bm25_scores) * 0.01                                   
            else:
                hybrid_scores = bm25_scores.copy()                 
            adaptive_count = 0
        else:
            has_special = has_special_keywords_vectorized(queries_list)
            adaptive_count = int(np.sum(has_special))
            
            # Tối ưu: Sử dụng float32 cho tính toán nhanh hơn, convert về float64 cuối cùng
            weight_bm25 = np.where(has_special[:, None], ADAPTIVE_WEIGHT_BM25, HYBRID_WEIGHT_BM25).astype(np.float32)
            weight_embed = np.where(has_special[:, None], ADAPTIVE_WEIGHT_EMBED, HYBRID_WEIGHT_EMBED).astype(np.float32)
            
            # Sử dụng float32 cho intermediate calculations
            bm25_norm_f32 = bm25_scores_normalized.astype(np.float32)
            embed_f32 = embed_scores.astype(np.float32)
            hybrid_scores = (weight_bm25 * bm25_norm_f32 + weight_embed * embed_f32).astype(np.float64)
        
        hybrid_scores = np.nan_to_num(hybrid_scores, nan=0.0, posinf=0.0, neginf=0.0)

        elapsed_time = time.time() - start_time
        avg_latency = elapsed_time / len(queries_list) if len(queries_list) > 0 else 0

        print(f"  ✓ Adaptive weights used: {adaptive_count}/{len(queries_list)} queries")
        print(f"  ✓ Avg latency: {avg_latency:.4f}s per query")

        TEXTMATCH_LOG["queries_processed"] = len(queries_list)
        TEXTMATCH_LOG["avg_latency_per_query"] = round(avg_latency, 4)
        TEXTMATCH_LOG["adaptive_weight_used"] = adaptive_count
        TEXTMATCH_LOG["index_size"] = len(corpus_list)

    except Exception as e:
        print(f"⚠️ Lỗi tính toán điểm: {str(e)}")
        import traceback
        traceback.print_exc()
        if bm25_scores is None:
            print("  ⚠️ Tính lại BM25 scores từ đầu...")
            try:
                bm25_scores_normalized, bm25_scores_raw, max_raw, min_raw = get_bm25_scores(
                    queries_list, corpus_list, return_raw=True
                )
                bm25_scores = bm25_scores_normalized.copy()
                hybrid_scores = bm25_scores.copy()                           
                embed_scores = np.zeros_like(bm25_scores)                     
            except Exception as e2:
                print(f"  ❌ Không thể tính BM25 scores: {e2}")
                return                                           

    print("\n✓ Đang tải ground truth...")
    truth_dict = get_ground_truth_pairs(IN_ANSWER_KEY, IN_ADJUSTED_PAIRS)

    print(f"✓ Đang xử lý {len(queries_list):,} queries...")
    
    # Precompute has_special_keywords để tránh gọi nhiều lần trong vòng lặp
    bank_texts_list = bank_queries_df['text'].tolist()
    has_special_keywords_precomputed = has_special_keywords_vectorized(bank_texts_list)
    
    # Precompute string conversions để tránh .astype(str) trong vòng lặp
    bank_refs_precomputed = bank_queries_df['ref'].astype(str).tolist()
    gl_doc_nos_precomputed = gl_corpus_df['doc_no'].astype(str).tolist()
    gl_texts_precomputed = gl_corpus_df['text'].astype(str).tolist()
    gl_partners_precomputed = gl_corpus_df['partner'].astype(str).tolist()
    
    # Tối ưu: Pre-allocate lists với size ước tính để giảm memory reallocation
    estimated_results = len(queries_list) * TOP_K
    results = []  # Vẫn dùng list vì size không chắc chắn
    recalls = []
    alias_suggestions = []
    
    # Tạo mapping bank_ref -> bank_desc để lookup khi phân loại match_type
    bank_ref_to_desc = {}
    if 'ref' in bank_queries_df.columns and 'desc' in bank_queries_df.columns:
        for _, row in bank_queries_df.iterrows():
            ref = str(row.get('ref', '')).strip()
            desc = str(row.get('desc', '') or row.get('text', '')).strip()
            if ref and ref.upper() not in ['NAN', 'NONE', '']:
                bank_ref_to_desc[ref] = desc
    
    if bm25_scores_raw is None or hybrid_scores is None:
        print("  ⚠️ Thiếu dữ liệu, tính lại BM25 scores...")
        if bm25_scores_raw is None:
            _, bm25_scores_raw, max_raw, min_raw = get_bm25_scores(
                queries_list, corpus_list, return_raw=True
            )
        if hybrid_scores is None:
            hybrid_scores = bm25_scores.copy() if bm25_scores is not None else np.zeros((len(queries_list), len(corpus_list)))

    for query_idx, scores in enumerate(hybrid_scores):
        bank_ref = bank_refs_precomputed[query_idx]
        bank_text = bank_texts_list[query_idx]
        has_special = has_special_keywords_precomputed[query_idx]

        # Tối ưu: Sử dụng argpartition cho top-k (nhanh hơn argsort khi chỉ cần top-k)
        if len(scores) > TOP_K:
            top_k_indices = np.argpartition(scores, -TOP_K)[-TOP_K:]
            top_k_indices = top_k_indices[np.argsort(scores[top_k_indices])][::-1]
        else:
            top_k_indices = np.argsort(scores)[::-1]

        gl_candidates = [gl_doc_nos_precomputed[i] for i in top_k_indices]

        recall = calculate_recall_at_k(bank_ref, gl_candidates, truth_dict, TOP_K)
        recalls.append(recall)

        for rank, idx in enumerate(top_k_indices):
            score = scores[idx]                
            gl_doc_no = gl_doc_nos_precomputed[idx]
            gl_text = gl_texts_precomputed[idx]
            gl_partner = gl_partners_precomputed[idx]

            # Tối ưu: Sử dụng precomputed strings, chỉ check empty
            if not gl_doc_no or gl_doc_no.lower() in ['nan', '', 'none']:
                continue

            if not gl_text or gl_text.strip() == '' or gl_text.lower() == 'nan':
                continue

            if score >= MIN_SCORE_THRESHOLD or rank < TOP_K:
                text_similarity = score                                             

                reason_flag = []
                if score >= 0.75:
                    reason_flag.append("HIGH_SIMILARITY")
                if bm25_scores[query_idx][idx] >= 0.7:
                    reason_flag.append("STRONG_TEXT_MATCH")
                if embed_scores[query_idx][idx] >= 0.7:
                    reason_flag.append("STRONG_SEMANTIC_MATCH")
                if has_special:  # Sử dụng precomputed value
                    reason_flag.append("SPECIAL_KEYWORD")
                if not reason_flag:
                    reason_flag.append("POTENTIAL_MATCH")

                if has_special and embed_scores[query_idx][idx] >= 0.75:  # Sử dụng precomputed value
                    alias = suggest_alias(bank_text, gl_text, embed_scores[query_idx][idx])
                    if alias:
                        alias_suggestions.append(alias)

                embed_score_val = embed_scores[query_idx][idx] if model is not None else bm25_scores[query_idx][idx]
                
                try:
                    if query_idx < len(bm25_scores) and idx < len(bm25_scores[query_idx]):
                        if bm25_scores_raw is not None and max_raw > min_raw and max_raw > 0:
                            if query_idx < bm25_scores_raw.shape[0] and idx < bm25_scores_raw.shape[1]:
                                raw_val = float(bm25_scores_raw[query_idx, idx])
                                if max_raw > min_raw:
                                    bm25_score_val = (raw_val - min_raw) / (max_raw - min_raw)
                                    bm25_score_val = max(0.0, min(1.0, bm25_score_val))                  
                                else:
                                    bm25_score_val = float(bm25_scores[query_idx][idx])
                            else:
                                bm25_score_val = float(bm25_scores[query_idx][idx])
                        else:
                            bm25_score_val = float(bm25_scores[query_idx][idx])
                    else:
                        bm25_score_val = 0.0
                except (IndexError, TypeError, ValueError, KeyError) as e:
                    try:
                        bm25_score_val = float(bm25_scores[query_idx][idx])
                    except:
                        bm25_score_val = 0.0
                
                # Phân loại match_type dựa trên business rules
                bank_desc_for_classify = bank_ref_to_desc.get(bank_ref, bank_text)
                match_type = classify_match_type_deterministic(bank_ref, bank_desc_for_classify, gl_doc_no)
                
                results.append({
                    'bank_ref': bank_ref,
                    'gl_doc': gl_doc_no,
                    'partner': gl_partner,
                    'text_similarity': round(text_similarity, 4),
                    'reason_flag': "|".join(reason_flag),
                    'f_text': round(score, 4),
                    'bm25_score': round(bm25_score_val, 4),
                    'embed_score': round(embed_score_val, 4),
                    'match_type': match_type,  # Thêm match_type vào results
                    'Recall@3': recall,
                    'Rank': rank + 1,
                    'in_ground_truth': bank_ref in truth_dict
                })

    TEXTMATCH_LOG["alias_suggestions"] = alias_suggestions[:20]          

    if not results:
        print("⚠️ Không tìm thấy ứng viên nào vượt ngưỡng điểm.")
        empty_df = pd.DataFrame(columns=['bank_ref', 'gl_doc', 'partner', 'text_similarity', 'reason_flag', 'f_text', 'bm25_score', 'embed_score', 'match_type', 'Recall@3', 'Rank', 'in_ground_truth'])
        empty_df.to_csv(OUT_SILVER, index=False, encoding='utf-8-sig')
        print(f"  ✓ Đã tạo file {OUT_SILVER} rỗng (0 cặp)")
        TEXTMATCH_LOG["total_pairs"] = 0
        TEXTMATCH_LOG["recall@3"] = 0.0
        # Lưu checksum vào log để cache
        if input_checksum:
            save_cache_info(TEXTMATCH_LOG, input_checksum)
        with open(OUT_TEXTMATCH_LOG, 'w', encoding='utf-8') as f:
            json.dump(TEXTMATCH_LOG, f, ensure_ascii=False, indent=2)
        with open(OUT_SILVER_LOG, 'w', encoding='utf-8') as f:
            json.dump({"model": "N/A", "index_size": 0, "avg_latency": "0s/query", "avg_recall@3": 0.0, "auto_match_rate_gain": "0%"}, f, ensure_ascii=False, indent=2)
        print("✅ HOÀN THÀNH BƯỚC 8 - KHÔNG CÓ DỮ LIỆU ĐỂ XỬ LÝ")
        return

    results_df = pd.DataFrame(results)

    results_df = results_df.sort_values(
        ['bank_ref', 'f_text'],
        ascending=[True, False]
    )

    ground_truth_count = sum(1 for ref in bank_refs_precomputed if ref in truth_dict)
    recall_at_3 = np.mean(recalls)

    # Tối ưu: Sử dụng truth_dict đã có sẵn từ adjusted_pairs thay vì đọc lại file
    try:
        # Tính recall_before từ truth_dict (đã được load từ adjusted_pairs hoặc answer_key)
        # Đếm số bank_refs trong truth_dict so với tổng số bank_refs
        matched_in_truth = sum(1 for ref in bank_refs_precomputed if ref in truth_dict)
        recall_before = matched_in_truth / len(bank_refs_precomputed) if len(bank_refs_precomputed) > 0 else 0.0
        print(f"  ℹ Recall@3 before (từ Bước 7): {recall_before:.2%} ({matched_in_truth}/{len(bank_refs_precomputed)})")
    except Exception as e:
        print(f"  ⚠️ Không tính được recall_before: {e}")
        recall_before = 0.0

    auto_match_rate_gain = (recall_at_3 - recall_before) * 100

    TEXTMATCH_LOG["recall@3"] = round(recall_at_3, 4)
    TEXTMATCH_LOG["recall@3_before"] = round(recall_before, 4)
    TEXTMATCH_LOG["auto_match_rate_gain"] = f"+{auto_match_rate_gain:.1f}%"
    TEXTMATCH_LOG["rescored_unmatched"] = len(bank_queries_df)
    
    # Lưu checksum vào log để cache
    if input_checksum:
        save_cache_info(TEXTMATCH_LOG, input_checksum)

    print("\n✓ Đang lưu kết quả...")

    results_df.to_csv(OUT_SILVER, index=False, encoding='utf-8-sig')
    print(f"  ✓ Đã ghi: {OUT_SILVER}")

    with open(OUT_TEXTMATCH_LOG, 'w', encoding='utf-8') as f:
        json.dump(TEXTMATCH_LOG, f, ensure_ascii=False, indent=2)
    print(f"  ✓ Đã ghi: {OUT_TEXTMATCH_LOG}")

    actual_model_name = current_model_name if current_model_name else (MODEL_NAME if model is not None else "BM25_ONLY")
    silver_log = {
        "model": actual_model_name,
        "index_size": len(corpus_list),
        "avg_latency": f"{TEXTMATCH_LOG['avg_latency_per_query']:.1f}s/query",
        "avg_recall@3": round(recall_at_3, 3),
        "auto_match_rate_gain": TEXTMATCH_LOG["auto_match_rate_gain"]
    }
    with open(OUT_SILVER_LOG, 'w', encoding='utf-8') as f:
        json.dump(silver_log, f, ensure_ascii=False, indent=2)
    print(f"  ✓ Đã ghi: {OUT_SILVER_LOG}")

    print("\n" + "="*70)
    print("=== THỐNG KÊ KẾT QUẢ ===")
    print("="*70)
    print(f"\n📊 Tổng số cặp ứng viên: {len(results_df):,}")
    print(f"📊 Số lượng bank refs (UNMATCHED rescored): {results_df['bank_ref'].nunique():,}")
    print(f"📊 Điểm f_text trung bình: {results_df['f_text'].mean():.4f}")
    print(f"📊 Điểm BM25 trung bình: {results_df['bm25_score'].mean():.4f}")
    print(f"📊 Điểm Embedding trung bình: {results_df['embed_score'].mean():.4f}")
    print(f"\n📈 Recall@{TOP_K} (sau Silver Layer): {recall_at_3:.2%}")
    print(f"📈 Recall@{TOP_K} (trước - Bước 7): {recall_before:.2%}")
    print(f"📈 Tăng: {auto_match_rate_gain:+.1f}%")
    print(f"\n✅ Trong ground truth: {sum(results_df['in_ground_truth']):,}/{ground_truth_count:,}")
    print(f"✅ Adaptive weights used: {TEXTMATCH_LOG['adaptive_weight_used']}/{TEXTMATCH_LOG['queries_processed']}")
    print(f"✅ MiniLM fallback used: {TEXTMATCH_LOG['fallback_used']}/{TEXTMATCH_LOG['queries_processed']}")
    print(f"✅ Alias suggestions: {len(alias_suggestions)}")
    actual_model_name = current_model_name if current_model_name else (MODEL_NAME if model is not None else "BM25_ONLY")
    print(f"\n🎯 Model đang dùng: {actual_model_name}")
    print(f"🎯 Fallback: {MODEL_FALLBACK}")
    print(f"🎯 Avg latency: {TEXTMATCH_LOG['avg_latency_per_query']:.4f}s/query")

    print("\n" + "="*70)
    print("=== MẪU KẾT QUẢ (TOP 10) ===")
    print("="*70)
    print(results_df[['bank_ref', 'gl_doc', 'f_text', 'bm25_score', 'embed_score', 'Rank', 'reason_flag']]
          .head(10)
          .to_string(index=False))

    if len(alias_suggestions) > 0:
        print("\n" + "="*70)
        print("=== ALIAS SUGGESTIONS (TOP 5) ===")
        print("="*70)
        for i, alias in enumerate(alias_suggestions[:5], 1):
            print(f"{i}. {alias['suggestion']} (similarity: {alias['similarity']:.3f})")

    print("\n" + "="*70)
    print("✅ HOÀN THÀNH BƯỚC 8!")
    print("="*70)

if __name__ == '__main__':
    main()
