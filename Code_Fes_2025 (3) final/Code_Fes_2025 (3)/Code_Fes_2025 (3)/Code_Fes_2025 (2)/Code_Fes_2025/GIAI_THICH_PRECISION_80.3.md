# Giải thích tại sao Precision = 80.33%

## 📊 Tổng quan

**Kết quả hiện tại:**
- **Precision: 80.33%** (49/61 cặp đúng)
- **False Positives: 12 cặp** (19.67%)
- **Target: ≥ 90%** ❌ Chưa đạt

---

## 🔍 Nguyên nhân chính

### 1. **Pattern Matching Không Khớp (9/12 FP = 75%)**

**Vấn đề:** Hệ thống đang khớp `TXN-XXX` với `RCPT-YYY` mà `XXX ≠ YYY`

**Ví dụ:**
- ❌ `TXN-5O7UU` → `RCPT-1FPK` (ID không khớp)
- ❌ `TXN-6WZS3` → `RCPT-5NQ4` (ID không khớp)
- ❌ `TXN-G65KX` → `RCPT-EPQ8` (ID không khớp)
- ❌ `TXN-GCX19` → `RCPT-QF5Q` (ID không khớp)

**Nguyên nhân:**
- Hệ thống đang dựa vào **text similarity** hoặc **amount matching** thay vì **pattern matching chính xác**
- Không kiểm tra `TXN-XXX` phải khớp với `RCPT-XXX` (cùng ID)

**Giải pháp:**
```python
# Trong core_matching hoặc scoring, thêm validation:
if bank_ref.startswith('TXN-') and gl_doc.startswith('RCPT-'):
    txn_id = bank_ref.replace('TXN-', '')
    rcp_id = gl_doc.replace('RCPT-', '')
    if txn_id != rcp_id:
        # Giảm score hoặc reject match này
        match_score *= 0.5  # Hoặc reject hoàn toàn
```

---

### 2. **TUITION_GROUP Matching Sai (3/12 FP = 25%)**

**Vấn đề:** Hệ thống đang khớp 1 `bank_ref` với nhiều `gl_doc` khác nhau

**Ví dụ:**
- ❌ `TXN-LA753` → `SRVRCPT-IZL` (match_score: 0.82)
- ❌ `TXN-LA753` → `SRVRCPT-OIX` (match_score: 0.82)
- ❌ `TXN-LA753` → `SRVRCPT-ECR` (match_score: 0.82)

**Nguyên nhân:**
- Logic TUITION_GROUP đang cho phép 1 bank_ref khớp với nhiều gl_doc
- Không kiểm tra xem các gl_doc này có thực sự thuộc cùng 1 group không
- Match score thấp (0.82) nhưng vẫn được chấp nhận là MATCH

**Giải pháp:**
```python
# Trong buoc_7_hau_xu_ly_v2.py, kiểm tra TUITION_GROUP:
# 1. Chỉ chấp nhận TUITION_GROUP khi match_score >= 0.9
# 2. Kiểm tra các gl_doc có cùng root_ref hoặc cùng group_id
# 3. Nếu không chắc chắn → đặt status = REVIEW thay vì MATCH
```

---

### 3. **Bank_ref Khớp với GL_doc Sai (12/12 FP = 100%)**

**Vấn đề:** Mỗi `bank_ref` có 1 `gl_doc` đúng trong answer_key, nhưng hệ thống khớp với `gl_doc` khác

**Ví dụ:**
- `TXN-FPZUE`: Dự đoán `RCPT-P7Y6`, **Đúng là** `RCPT-T4UF`
- `TXN-ZHWJR`: Dự đoán `RCPT-HNF8`, **Đúng là** `RCPT-DPJA`
- `TXN-G65KX`: Dự đoán `RCPT-EPQ8`, **Đúng là** `RCPT-HNF8`

**Nguyên nhân:**
- Hệ thống đang ưu tiên **text similarity** hoặc **amount matching** hơn **pattern matching**
- Không có validation để đảm bảo pattern khớp chính xác

---

## 📈 Phân tích chi tiết

### Phân bố False Positives:

| Loại | Số lượng | Tỷ lệ | Nguyên nhân |
|------|----------|-------|-------------|
| Pattern không khớp | 9 | 75% | TXN-XXX → RCPT-YYY (XXX ≠ YYY) |
| TUITION_GROUP | 3 | 25% | 1 bank_ref → nhiều gl_doc sai |
| **Tổng** | **12** | **100%** | |

### Match Score phân bố:

- **Trung bình:** 0.955
- **Min:** 0.820
- **Max:** 1.000
- **Số cặp có score < 0.9:** 3 cặp (25%)

**Nhận xét:** 
- Hầu hết FP có score cao (≥ 0.9), nhưng vẫn sai
- → **Vấn đề không phải ở score, mà ở logic matching**

---

## 💡 Giải pháp cụ thể

### 1. **Thêm Pattern Validation**

**File:** `src/core_matching.py` hoặc `src/buoc_7_hau_xu_ly_v2.py`

```python
def validate_pattern_match(bank_ref: str, gl_doc: str) -> bool:
    """Kiểm tra pattern matching có đúng không"""
    bank_ref = str(bank_ref).strip().upper()
    gl_doc = str(gl_doc).strip().upper()
    
    # TXN-XXX → RCPT-XXX
    if bank_ref.startswith('TXN-') and gl_doc.startswith('RCPT-'):
        txn_id = bank_ref.replace('TXN-', '')
        rcp_id = gl_doc.replace('RCPT-', '')
        return txn_id == rcp_id
    
    # FEE-XXX → ADJ-XXX
    if bank_ref.startswith('FEE-') and gl_doc.startswith('ADJ-'):
        fee_id = bank_ref.replace('FEE-', '')
        adj_id = gl_doc.replace('ADJ-', '')
        return fee_id == adj_id
    
    # SRV-XXX → SRVRCPT-XXX
    if bank_ref.startswith('SRV-') and gl_doc.startswith('SRVRCPT-'):
        srv_id = bank_ref.replace('SRV-', '')
        srvrcpt_id = gl_doc.replace('SRVRCPT-', '')
        return srv_id == srvrcpt_id
    
    # USDTXN-XXX → RCPTFX-XXX
    if bank_ref.startswith('USDTXN-') and gl_doc.startswith('RCPTFX-'):
        usd_id = bank_ref.replace('USDTXN-', '')
        fx_id = gl_doc.replace('RCPTFX-', '')
        return usd_id == fx_id
    
    # Nếu không match pattern nào → cho phép (có thể là OTHER)
    return True

# Sử dụng trong matching:
if not validate_pattern_match(bank_ref, gl_doc):
    # Reject match hoặc giảm score
    match_score = 0.0  # Hoặc match_score * 0.1
    match_status = 'UNMATCHED'
```

---

### 2. **Tăng Threshold cho TUITION_GROUP**

**File:** `src/buoc_7_hau_xu_ly_v2.py`

```python
# Trong hàm xử lý TUITION_GROUP:
TUITION_GROUP_MIN_SCORE = 0.9  # Tăng từ 0.82

if match_type == 'TUITION_GROUP' and match_score < TUITION_GROUP_MIN_SCORE:
    match_status = 'REVIEW'  # Thay vì MATCH
```

---

### 3. **Kiểm tra Duplicate GL_doc**

**File:** `src/buoc_10_KPI.py` hoặc `src/buoc_11_tong_hop_ket_qua_v2.py`

```python
# Trước khi chấp nhận MATCH, kiểm tra:
# - Mỗi bank_ref chỉ được khớp với 1 gl_doc
# - Mỗi gl_doc chỉ được khớp với 1 bank_ref

def check_duplicate_matches(df: pd.DataFrame) -> pd.DataFrame:
    """Kiểm tra và loại bỏ duplicate matches"""
    # Tìm các bank_ref bị duplicate
    bank_ref_counts = df[df['match_status'] == 'MATCH']['bank_ref'].value_counts()
    duplicate_refs = bank_ref_counts[bank_ref_counts > 1].index
    
    # Với mỗi duplicate, chỉ giữ cặp có score cao nhất
    for ref in duplicate_refs:
        matches = df[(df['bank_ref'] == ref) & (df['match_status'] == 'MATCH')]
        if len(matches) > 1:
            # Giữ cặp có score cao nhất
            best_match = matches.loc[matches['match_score'].idxmax()]
            # Đặt các cặp khác thành UNMATCHED
            df.loc[(df['bank_ref'] == ref) & (df['match_status'] == 'MATCH') & 
                   (df.index != best_match.name), 'match_status'] = 'UNMATCHED'
    
    return df
```

---

### 4. **Cải thiện Scoring Algorithm**

**Ưu tiên Pattern Matching hơn Text Similarity:**

```python
def calculate_match_score(bank_ref, gl_doc, text_sim, amount_diff):
    """Tính match score với ưu tiên pattern matching"""
    base_score = text_sim * 0.3 + (1 - amount_diff) * 0.7
    
    # Bonus cho pattern match chính xác
    if validate_pattern_match(bank_ref, gl_doc):
        base_score = min(1.0, base_score + 0.2)  # +20% bonus
    
    # Penalty cho pattern không khớp
    else:
        base_score = base_score * 0.5  # -50% penalty
    
    return base_score
```

---

## 🎯 Kết quả mong đợi

Sau khi áp dụng các giải pháp:

| Metric | Hiện tại | Mục tiêu | Dự kiến sau fix |
|--------|----------|----------|-----------------|
| **Precision** | 80.33% | ≥ 90% | **≥ 92%** |
| **False Positive Rate** | 19.67% | ≤ 10% | **≤ 8%** |
| **TP** | 49 | - | **≥ 55** |
| **FP** | 12 | - | **≤ 5** |

---

## 📝 Checklist cải thiện

- [ ] Thêm `validate_pattern_match()` function
- [ ] Áp dụng validation trong core_matching
- [ ] Tăng threshold cho TUITION_GROUP (≥ 0.9)
- [ ] Kiểm tra duplicate matches
- [ ] Cải thiện scoring algorithm (ưu tiên pattern)
- [ ] Test lại với dữ liệu hiện tại
- [ ] Đảm bảo Precision ≥ 90%

---

## 🔗 Files cần sửa

1. **`src/core_matching.py`** - Thêm pattern validation
2. **`src/buoc_7_hau_xu_ly_v2.py`** - Tăng threshold TUITION_GROUP
3. **`src/buoc_10_KPI.py`** - Kiểm tra duplicate matches
4. **`src/buoc_11_tong_hop_ket_qua_v2.py`** - Validation trước khi lưu

---

## 📊 Tóm tắt

**Nguyên nhân chính Precision = 80.33%:**

1. **75% False Positives** do pattern không khớp (TXN-XXX → RCPT-YYY)
2. **25% False Positives** do TUITION_GROUP matching sai
3. **Vấn đề:** Hệ thống ưu tiên text/amount similarity hơn pattern matching

**Giải pháp:**
- Thêm pattern validation
- Tăng threshold cho TUITION_GROUP
- Kiểm tra duplicate matches
- Cải thiện scoring algorithm

**Kết quả mong đợi:** Precision ≥ 92%, False Positive Rate ≤ 8%



