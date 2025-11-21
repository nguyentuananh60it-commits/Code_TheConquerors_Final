# 🤖 Pipeline Q&A Chat Bot

Ứng dụng chat bot sử dụng Streamlit + LangChain + Ollama để trả lời câu hỏi về Pipeline và kết quả đối soát.

## 🎯 Tính năng

1. **Trả lời câu hỏi về Pipeline**: Hỏi về 12 bước pipeline, file input/output, logic xử lý
2. **Trả lời câu hỏi về Dữ liệu**: Hỏi về KPI, kết quả chạy, trạng thái giao dịch
3. **Trả lời câu hỏi chung**: Chào hỏi, kiến thức phổ thông (không cần dùng công cụ)

## 📋 Yêu cầu

### 1. Cài đặt Ollama
```bash
# Tải Ollama từ https://ollama.ai
# Sau đó pull model Qwen2
ollama pull qwen2:7b
ollama pull bge-m3  # Cho embeddings (optional)
```

### 2. Cài đặt Python dependencies
```bash
cd src
pip install -r requirements_chatbot.txt
```

### 3. Thiết lập Database
```bash
# Tạo SQLite database từ các file CSV output
python setup_database.py
```

### 4. Thiết lập Vector Store
```bash
# Tạo ChromaDB vector store từ pipeline_docs.txt
python setup_vectorstore.py
```

## 🚀 Chạy ứng dụng

```bash
cd src
streamlit run app.py
```

Ứng dụng sẽ mở tại: `http://localhost:8501`

## 📁 Cấu trúc Files

```
src/
├── app.py                      # Streamlit app chính
├── pipeline_docs.txt           # Tài liệu về 12 bước pipeline
├── setup_database.py           # Script thiết lập SQLite database
├── setup_vectorstore.py        # Script thiết lập ChromaDB vector store
├── requirements_chatbot.txt    # Python dependencies
└── README_CHATBOT.md           # File này

root/
├── pipeline_results.db         # SQLite database (được tạo bởi setup_database.py)
└── vectorstore/                # ChromaDB vector store (được tạo bởi setup_vectorstore.py)
```

## 🔧 Kiến trúc

### 1. Giao diện (Streamlit)
- **File**: `app.py`
- **Vai trò**: Giao diện web chat bot
- **Port**: 8501 (mặc định)

### 2. Cầu nối Logic (LangChain Agent)
- **File**: `app.py` - hàm `create_master_agent()`
- **Vai trò**: Điều phối các công cụ dựa trên quyết định của LLM

### 3. Bộ não AI (Ollama - Qwen2:7b)
- **Model**: `qwen2:7b`
- **Vai trò**: Phân tích câu hỏi và quyết định dùng công cụ nào

### 4. Các công cụ

#### 🦾 Công cụ 1: Pipeline Documentation (`doc_tool`)
- **Nguồn**: ChromaDB vector store từ `pipeline_docs.txt`
- **Embedding**: Ollama `bge-m3` hoặc `multilingual-e5-small`
- **Mục đích**: Trả lời câu hỏi về tài liệu pipeline

#### 🦾 Công cụ 2: Pipeline Results Database (`sql_tool`)
- **Nguồn**: SQLite database `pipeline_results.db`
- **Tables**: reconcile_result, kpi_log, adjusted_pairs, etc.
- **Mục đích**: Trả lời câu hỏi về dữ liệu output và KPI

## 💬 Các loại câu hỏi

### Câu hỏi về Pipeline
- "Bước 9 làm gì?"
- "File output của Bước 7 là gì?"
- "Match_type TUITION là gì?"
- "Gold Layer sử dụng model gì?"

### Câu hỏi về Dữ liệu
- "Tỷ lệ precision là bao nhiêu?"
- "TXN-004 có trạng thái gì?"
- "Có bao nhiêu giao dịch MATCH?"
- "Auto-match rate của run mới nhất là gì?"

### Câu hỏi chung
- "Chào bạn!"
- "Viết một bài thơ"
- "Thủ đô của Việt Nam là gì?"
- "Giải thích machine learning là gì"

## 🐛 Troubleshooting

### Ollama không kết nối được
```bash
# Kiểm tra Ollama đang chạy
curl http://localhost:11434/api/tags

# Nếu không chạy, khởi động Ollama
# Windows: Chạy Ollama app
# Linux/Mac: ollama serve
```

### Model chưa được tải
```bash
# Pull model Qwen2
ollama pull qwen2:7b

# Pull embedding model (optional)
ollama pull bge-m3
```

### Database chưa được thiết lập
```bash
# Đảm bảo đã chạy pipeline để có output files
# Sau đó chạy:
python setup_database.py
```

### Vector store chưa được thiết lập
```bash
# Đảm bảo có file pipeline_docs.txt
# Sau đó chạy:
python setup_vectorstore.py
```

## 📝 Lưu ý

1. **Offline Mode**: Tất cả hoạt động 100% offline (không cần internet)
2. **Model**: Sử dụng Qwen2:7b (local via Ollama)
3. **Database**: SQLite (file-based, không cần server)
4. **Vector Store**: ChromaDB (local, embedded)

## 🔄 Cập nhật dữ liệu

### Cập nhật Database
Khi có output mới từ pipeline:
```bash
python setup_database.py
# Script sẽ tự động cập nhật database
```

### Cập nhật Vector Store
Khi có thay đổi trong `pipeline_docs.txt`:
```bash
python setup_vectorstore.py
# Chọn 'y' để xóa và tạo lại
```

## 📚 Tài liệu tham khảo

- [Streamlit Documentation](https://docs.streamlit.io/)
- [LangChain Documentation](https://python.langchain.com/)
- [Ollama Documentation](https://github.com/ollama/ollama)
- [ChromaDB Documentation](https://docs.trychroma.com/)

## ✅ Checklist

Trước khi chạy, đảm bảo:

- [ ] Ollama đã được cài đặt và đang chạy
- [ ] Model `qwen2:7b` đã được pull
- [ ] Python dependencies đã được cài đặt
- [ ] Database đã được thiết lập (`python setup_database.py`)
- [ ] Vector store đã được thiết lập (`python setup_vectorstore.py`)
- [ ] Pipeline đã chạy ít nhất 1 lần để có output files

## 🎉 Sử dụng

1. Khởi động Streamlit: `streamlit run app.py`
2. Mở trình duyệt: `http://localhost:8501`
3. Bắt đầu chat!

