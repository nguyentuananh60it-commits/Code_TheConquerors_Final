# 🤖 Hướng dẫn sử dụng AI Chatbot

## Cách truy cập Chatbot

1. **Đăng nhập vào hệ thống** (nếu chưa đăng nhập)
2. **Vào menu "AI & Hỗ trợ"** ở sidebar bên trái
3. **Click vào "AI Chat"** (có badge "New")

## ✨ Tính năng tự động khởi động

🎉 **TIN MỚI**: Hệ thống sẽ **TỰ ĐỘNG** khởi động Streamlit server khi bạn mở trang AI Chat!

- ✅ Không cần chạy thủ công Streamlit server
- ✅ Chỉ cần vào trang AI Chat, hệ thống tự động làm phần còn lại
- ✅ Server sẽ được khởi động ở background, không cản trở sử dụng

### Khởi động thủ công (nếu cần):

Nếu hệ thống không thể tự động khởi động, bạn có thể khởi động thủ công:

**Cách 1: Sử dụng file batch**
- Double-click file: `src/start_chatbot.bat`

**Cách 2: Chạy thủ công**
```bash
cd "Code_Fes_2025 (3)\Code_Fes_2025 (3)\Code_Fes_2025 (2)\Code_Fes_2025\src"
streamlit run app.py
```

### Kiểm tra server đã chạy:
- Mở trình duyệt: `http://localhost:8501`
- Nếu thấy giao diện Streamlit chat → Server đã sẵn sàng ✅

## Sử dụng Chatbot

### 1. Trong giao diện PHP
- Vào trang **AI Chat** từ menu
- **Hệ thống tự động kiểm tra và khởi động Streamlit server** (nếu chưa chạy)
- Chờ 3-5 giây để server khởi động
- Chatbot sẽ tự động load trong iframe
- Nếu thấy thông báo "Không thể kết nối" → Hệ thống đã tự động thử khởi động nhưng không thành công (xem phần "Xử lý lỗi")

### 2. Các tính năng
- **Chat trực tiếp**: Gõ câu hỏi và nhấn Enter
- **Làm mới**: Click nút 🔄 để reload chatbot
- **Toàn màn hình**: Click nút ⛶ để mở fullscreen
- **Mở tab mới**: Click nút ⛶ sẽ mở `http://localhost:8501` trong tab mới (nếu fullscreen không hoạt động)

### 3. Câu hỏi mẫu

**Về Pipeline:**
- "Giải thích 12 bước pipeline"
- "Bước 8 Silver Layer làm gì?"
- "Gold Layer sử dụng LLM như thế nào?"

**Về Dữ liệu:**
- "Tỷ lệ precision của run_001 là bao nhiêu?"
- "Tại sao TXN-004 bị 'Fee Adjustment'?"
- "Có bao nhiêu giao dịch không khớp?"

**Về KPI:**
- "Giải thích chỉ số Precision và Recall"
- "F1 Score được tính như thế nào?"

## Xử lý lỗi

### Lỗi: "Không thể kết nối đến Chatbot"
**Nguyên nhân**: Streamlit server chưa chạy

**Giải pháp**:
1. Kiểm tra terminal có đang chạy `streamlit run app.py` không
2. Nếu chưa, khởi động lại server (xem phần "Trước khi sử dụng")
3. Click nút "Thử lại" trên giao diện

### Lỗi: "Connection refused"
**Nguyên nhân**: Port 8501 bị chiếm hoặc server chưa khởi động xong

**Giải pháp**:
1. Đợi thêm 10-15 giây
2. Kiểm tra terminal có lỗi gì không
3. Thử restart server

### Lỗi: "Ollama không hoạt động"
**Nguyên nhân**: Ollama server chưa chạy hoặc model `qwen2:7b` chưa được tải

**Giải pháp**:
1. Kiểm tra Ollama: `ollama list` (trong terminal)
2. Nếu chưa có `qwen2:7b`, tải về: `ollama pull qwen2:7b`
3. Khởi động Ollama nếu chưa chạy

## Lưu ý

- ✅ Chatbot hoạt động **100% offline** (không cần internet)
- ✅ Dữ liệu được lưu trong SQLite database và FAISS vector store
- ✅ Chatbot có thể trả lời cả câu hỏi chung (không chỉ về pipeline)
- ✅ **Tự động khởi động**: Hệ thống tự động start Streamlit server khi cần
- ⚠️ Streamlit server cần chạy liên tục khi sử dụng chatbot
- ⚠️ Nếu đóng terminal chạy Streamlit (nếu start thủ công), chatbot sẽ ngừng hoạt động
- ⚠️ Server tự động khởi động sẽ chạy ở background (có thể không thấy terminal)

## Hỗ trợ

Nếu gặp vấn đề, kiểm tra:
1. Streamlit server đang chạy (`http://localhost:8501`)
2. Ollama đang chạy và có model `qwen2:7b`
3. Database và vector store đã được setup (chạy `setup_all.py`)

