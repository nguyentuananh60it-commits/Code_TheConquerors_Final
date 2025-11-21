# Giải thích cách tính Precision trong KPI

## 📊 Công thức tổng quát

```
Precision = TP / (TP + FP)
```

Trong đó:
- **TP (True Positive)**: Số cặp (bank_ref, gl_doc) được hệ thống dự đoán là MATCH **VÀ** có trong answer_key (ground truth)
- **FP (False Positive)**: Số cặp (bank_ref, gl_doc) được hệ thống dự đoán là MATCH **NHƯNG KHÔNG** có trong answer_key
- **FN (False Negative)**: Số cặp có trong answer_key **NHƯNG** hệ thống không dự đoán là MATCH

---

## 🔍 Cách tính trong `buoc_10_KPI.py`

### Vị trí: Hàm `calculate_core_metrics()` (dòng 456-521)

### Bước 1: Merge adjusted_df với answer_key
```python
merged = adjusted_df.merge(
    answer_key_df[['bank_ref', 'gl_doc']],
    on=['bank_ref', 'gl_doc'],
    how='left',          # Left join: giữ tất cả rows từ adjusted_df
    indicator=True       # Thêm cột '_merge' để biết row từ đâu
)
```

**Kết quả merge:**
- `_merge == 'both'`: Cặp có trong cả adjusted_df VÀ answer_key
- `_merge == 'left_only'`: Cặp chỉ có trong adjusted_df, KHÔNG có trong answer_key

### Bước 2: Tính TP (True Positive)
```python
tp = len(merged[
    (merged['match_status'].str.upper() == 'MATCH') &  # Hệ thống dự đoán MATCH
    (merged['_merge'] == 'both')                        # VÀ có trong answer_key
])
```

**Ý nghĩa:** Số cặp được dự đoán đúng là MATCH (có trong ground truth)

### Bước 3: Tính FP (False Positive)
```python
fp = len(merged[
    (merged['match_status'].str.upper() == 'MATCH') &  # Hệ thống dự đoán MATCH
    (merged['_merge'] == 'left_only')                   # NHƯNG KHÔNG có trong answer_key
])
```

**Ý nghĩa:** Số cặp được dự đoán sai là MATCH (không có trong ground truth)

### Bước 4: Tính Precision
```python
precision = tp / (tp + fp) if (tp + fp) > 0 else 0
```

**Kết quả:** Tỷ lệ các cặp được dự đoán là MATCH mà thực sự đúng

---

## 🔍 Cách tính trong `buoc_11_tong_hop_ket_qua_v2.py`

### Vị trí: Hàm `evaluate_against_answer_key()` (dòng 588-611)

### Bước 1: Lấy các predictions (các cặp được dự đoán là MATCH)
```python
preds = df[df["match_status"] == "MATCH"][["bank_ref", "gl_doc"]].dropna()
```

**Kết quả:** DataFrame chứa tất cả các cặp (bank_ref, gl_doc) có match_status = 'MATCH'

### Bước 2: Inner join với answer_key để tìm TP
```python
merged = preds.merge(answer_key, on=["bank_ref", "gl_doc"], how="inner")
tp = len(merged)
```

**Ý nghĩa:** 
- Inner join chỉ giữ các cặp có trong CẢ predictions VÀ answer_key
- `tp` = số cặp được dự đoán đúng

### Bước 3: Tính Precision
```python
total_pred = len(preds)  # Tổng số predictions
precision = tp / total_pred if total_pred else 0.0
```

**Công thức tương đương:**
- `precision = TP / (TP + FP)`
- Vì `total_pred = TP + FP` (tổng số cặp được dự đoán là MATCH)

---

## 📝 Ví dụ minh họa

### Dữ liệu mẫu:

**adjusted_df (kết quả từ hệ thống):**
| bank_ref | gl_doc | match_status |
|----------|--------|--------------|
| TXN-001  | RCPT-001 | MATCH |
| TXN-002  | RCPT-002 | MATCH |
| TXN-003  | RCPT-003 | MATCH |
| TXN-004  | RCPT-004 | MATCH |

**answer_key (ground truth):**
| bank_ref | gl_doc |
|----------|--------|
| TXN-001  | RCPT-001 |
| TXN-002  | RCPT-002 |
| TXN-003  | RCPT-999 | ← Khác với hệ thống |

### Tính toán:

**TP (True Positive):**
- TXN-001 + RCPT-001: ✅ Có trong answer_key → TP = 1
- TXN-002 + RCPT-002: ✅ Có trong answer_key → TP = 2
- TXN-003 + RCPT-003: ❌ Không có trong answer_key
- TXN-004 + RCPT-004: ❌ Không có trong answer_key
- **TP = 2**

**FP (False Positive):**
- TXN-003 + RCPT-003: ❌ Không có trong answer_key → FP = 1
- TXN-004 + RCPT-004: ❌ Không có trong answer_key → FP = 2
- **FP = 2**

**Precision:**
```
Precision = TP / (TP + FP) = 2 / (2 + 2) = 0.5 = 50%
```

**Giải thích:** Trong 4 cặp được hệ thống dự đoán là MATCH, chỉ có 2 cặp thực sự đúng → Precision = 50%

---

## ⚠️ Lưu ý quan trọng

1. **Precision chỉ tính khi có answer_key:**
   - Nếu không có `answer_key_sample.csv`, Precision sẽ là `None`
   - Precision cần ground truth để so sánh

2. **Precision khác với Auto-match rate:**
   - **Auto-match rate**: Tỷ lệ cặp được hệ thống tự động khớp (không cần answer_key)
   - **Precision**: Tỷ lệ cặp được khớp mà thực sự đúng (cần answer_key)

3. **Precision cao = ít lỗi dự đoán sai:**
   - Precision = 90% → Trong 100 cặp được dự đoán MATCH, có 90 cặp đúng
   - Precision = 50% → Trong 100 cặp được dự đoán MATCH, chỉ có 50 cặp đúng

4. **Mục tiêu KPI:**
   - Target Precision: **≥ 90%** (theo TARGETS trong buoc_10_KPI.py)

---

## 🔄 So sánh 2 cách tính

| Tiêu chí | `buoc_10_KPI.py` | `buoc_11_tong_hop_ket_qua_v2.py` |
|----------|------------------|----------------------------------|
| **Cách tiếp cận** | Merge left với indicator | Inner join trực tiếp |
| **Độ phức tạp** | Phức tạp hơn (2 lần merge) | Đơn giản hơn (1 lần merge) |
| **Kết quả** | Giống nhau | Giống nhau |
| **Tính FN** | Có (để tính Recall) | Không (chỉ tính Precision) |
| **Sử dụng** | Tính KPI chính | Tính metric phụ trong summary |

**Kết luận:** Cả 2 cách đều đúng và cho kết quả giống nhau, chỉ khác cách triển khai.



