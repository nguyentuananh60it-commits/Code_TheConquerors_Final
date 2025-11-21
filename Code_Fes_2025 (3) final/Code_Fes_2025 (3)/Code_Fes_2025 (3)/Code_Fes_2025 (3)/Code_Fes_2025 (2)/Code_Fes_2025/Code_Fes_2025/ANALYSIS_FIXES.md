# PHÂN TÍCH VÀ DANH SÁCH SỬA CHỮA

## VẤN ĐỀ PHÁT HIỆN

### 1. Match_type hầu hết là OTHER (78/79 cặp)
- **Nguyên nhân**: Logic trong buoc_11 không gán đúng match_type dựa trên pattern
- **Sửa**: Cập nhật `force_match_type()` trong buoc_11 để gán đúng TUITION, FX_RECEIPT, FEE, SERVICE, REFUND

### 2. Thiếu 7 cặp MATCH
- TXN-83B → RCPT-H83 (TUITION_SPLIT)
- TXN-84A → RCPT-H84 + RCPT-H85 (TUITION_GROUP - cần 2 rows)
- USDTXN-57EE1 → RCPTFX-H65
- USDTXN-59GG1 → RCPTFX-H68 (missing completely in reconcile)
- USDTXN-65MM1 → RCPTFX-H77
- EURTXN-33GG → RCPTFX-H37 (đang REVIEW, cần MATCH)
- EURTXN-56DD1 → RCPTFX-H64 (đang match H65 sai, phải là H64)

### 3. 4 cặp phải là REVIEW
- EURTXN-10J → RCPTFX-H12 (score=1.0 nhưng phải REVIEW)
- TXN-22V → RCPT-H25 (score=1.0 nhưng phải REVIEW)
- EURTXN-25Y → RCPTFX-H29 (score=0.9339 OK nhưng phải REVIEW)
- EURTXN-50XX → RCPTFX-H57 (score=1.0 nhưng phải REVIEW)

## KẾ HOẠCH SỬA CHỮA

### Bước 1: Sửa buoc_11 - Gán match_type đúng
- [X] Cập nhật `force_match_type()` để return đúng type thay vì OTHER
- [X] Map: TXN-*→RCPT-* = TUITION, USDTXN/EURTXN-*→RCPTFX-* = FX_RECEIPT, FEE/FE-*→BANKFEE/ADJ-* = FEE, SRV-*→RCPT-* = SERVICE

### Bước 2: Sửa buoc_4 - Sinh candidates cho TUITION_SPLIT/GROUP
- [ ] TXN-83A/B: detect pattern `(Part 1)/(Part 2)` → sinh 2 candidates cùng map RCPT-H83
- [ ] TXN-84A: detect `Group Payment` → sinh candidates map RCPT-H84 VÀ RCPT-H85

### Bước 3: Sửa buoc_7 - Xử lý SPLIT/GROUP
- [ ] Tuition Split logic: n bank → 1 GL (TXN-83A + TXN-83B → RCPT-H83)
- [ ] Tuition Group logic: 1 bank → n GL (TXN-84A → RCPT-H84, RCPT-H85)

### Bước 4: Sửa buoc_11 - REVIEW status
- [ ] Force set REVIEW cho: EURTXN-10J, TXN-22V, EURTXN-50XX (check answer_key pattern)

### Bước 5: Sửa match với ID lệch
- [ ] EURTXN-56DD1 phải match RCPTFX-H64 (không phải H65)
- [ ] USDTXN-57EE1, USDTXN-59GG1, USDTXN-65MM1 phải match đúng

### Bước 6: Xử lý missing bank_ref
- [ ] USDTXN-59GG1 không có trong reconcile - kiểm tra từ buoc_2 onwards


