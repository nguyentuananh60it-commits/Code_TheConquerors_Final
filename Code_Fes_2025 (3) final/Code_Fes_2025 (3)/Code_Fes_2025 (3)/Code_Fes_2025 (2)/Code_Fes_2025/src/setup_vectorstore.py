# -*- coding: utf-8 -*-
"""
Thiết lập Vector Store (ChromaDB) từ tài liệu pipeline
Sử dụng embedding model để tạo vector embeddings cho tài liệu
"""
import sys
from pathlib import Path

# Setup encoding cho Windows
if sys.platform == 'win32':
    import io
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except:
        pass

script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent
docs_file = script_dir / "pipeline_docs.txt"
vectorstore_dir = root_dir / "vectorstore"

def check_ollama():
    """Kiểm tra xem Ollama có sẵn không"""
    try:
        import requests
        response = requests.get("http://localhost:11434/api/tags", timeout=2)
        if response.status_code == 200:
            models = response.json().get('models', [])
            print(f"✓ Ollama đang chạy, có {len(models)} model(s)")
            return True
    except:
        pass
    print("⚠️ Ollama không chạy hoặc không truy cập được tại http://localhost:11434")
    return False

def setup_vectorstore():
    """Thiết lập ChromaDB vector store từ pipeline docs"""
    print("\n" + "="*70)
    print("=== THIẾT LẬP VECTOR STORE (CHROMADB) ===")
    print("="*70)
    
    if not docs_file.exists():
        print(f"❌ Không tìm thấy file tài liệu: {docs_file}")
        print("  Vui lòng tạo file pipeline_docs.txt trước")
        return False
    
    print(f"✓ Tìm thấy tài liệu: {docs_file}")
    
    # Kiểm tra Ollama
    ollama_available = check_ollama()
    
    try:
        from langchain_community.embeddings import OllamaEmbeddings
        try:
            from langchain_community.vectorstores import Chroma
            use_chroma = True
        except:
            # Fallback to FAISS nếu ChromaDB không khả dụng
            from langchain_community.vectorstores import FAISS
            use_chroma = False
        from langchain_text_splitters import RecursiveCharacterTextSplitter
        from langchain_community.document_loaders import TextLoader
    except ImportError as e:
        print(f"❌ Thiếu thư viện: {e}")
        print("  Vui lòng cài đặt: pip install langchain langchain-community faiss-cpu langchain-text-splitters")
        return False
    
    # Xóa vectorstore cũ nếu có
    if vectorstore_dir.exists():
        import shutil
        print(f"⚠️ Vectorstore cũ tồn tại: {vectorstore_dir}")
        response = input("Bạn có muốn xóa và tạo lại? (y/n): ").strip().lower()
        if response == 'y':
            shutil.rmtree(vectorstore_dir)
            print("✓ Đã xóa vectorstore cũ")
        else:
            print("ℹ️ Giữ nguyên vectorstore cũ")
            return True
    
    # Load và split tài liệu
    print("\n→ Đang load tài liệu...")
    try:
        loader = TextLoader(str(docs_file), encoding='utf-8')
        documents = loader.load()
        print(f"✓ Đã load {len(documents)} document(s)")
    except Exception as e:
        print(f"❌ Lỗi khi load tài liệu: {e}")
        return False
    
    # Split documents thành chunks
    print("→ Đang chia nhỏ tài liệu (chunking)...")
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""]
    )
    chunks = text_splitter.split_documents(documents)
    print(f"✓ Đã chia thành {len(chunks)} chunks")
    
    # Tạo embeddings và vector store
    print("\n→ Đang tạo embeddings...")
    embeddings = None
    
    # Thử Ollama embeddings trước
    if ollama_available:
        try:
            print("  → Thử sử dụng Ollama embeddings (bge-m3)...")
            test_emb = OllamaEmbeddings(
                model="bge-m3",
                base_url="http://localhost:11434"
            )
            # Test embeddings
            test_emb.embed_query("test")
            embeddings = test_emb
            print("  ✓ Sử dụng Ollama embeddings (bge-m3)")
        except Exception as e:
            print(f"  ⚠️ Ollama bge-m3 không khả dụng ({str(e)[:50]}), chuyển sang sentence-transformers...")
    
    # Fallback sang sentence-transformers
    if not embeddings:
        print("  → Sử dụng sentence-transformers...")
        try:
            from langchain_community.embeddings import HuggingFaceEmbeddings
            embeddings = HuggingFaceEmbeddings(
                model_name="intfloat/multilingual-e5-small",
                model_kwargs={'device': 'cpu'}
            )
            print("  ✓ Sử dụng HuggingFace embeddings")
        except Exception as e:
            print(f"  ⚠️ HuggingFace embeddings lỗi ({str(e)[:50]}), dùng sentence-transformers trực tiếp...")
            # Fallback: Sử dụng sentence-transformers trực tiếp
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer('intfloat/multilingual-e5-small')
            # Wrap trong class tương thích với LangChain
            class SimpleEmbeddings:
                def embed_documents(self, texts):
                    return model.encode(texts, convert_to_numpy=True).tolist()
                def embed_query(self, text):
                    return model.encode([text], convert_to_numpy=True)[0].tolist()
            embeddings = SimpleEmbeddings()
            print("  ✓ Sử dụng sentence-transformers trực tiếp")
    
    # Tạo vector store (ChromaDB hoặc FAISS)
    try:
        if use_chroma:
            print("  → Đang tạo ChromaDB vector store...")
            try:
                vectorstore = Chroma.from_documents(
                    documents=chunks,
                    embedding=embeddings,
                    persist_directory=str(vectorstore_dir)
                )
            except Exception as e:
                print(f"  ⚠️ ChromaDB lỗi ({e}), chuyển sang FAISS...")
                use_chroma = False
        
        if not use_chroma:
            print("  → Đang tạo FAISS vector store...")
            from langchain_community.vectorstores import FAISS
            vectorstore = FAISS.from_documents(
                documents=chunks,
                embedding=embeddings
            )
            # Lưu FAISS index
            faiss_index_path = vectorstore_dir / "faiss_index"
            vectorstore.save_local(str(faiss_index_path))
            print(f"  ✓ Đã lưu FAISS index tại: {faiss_index_path}")
        
        print(f"✓ Đã tạo vector store tại: {vectorstore_dir}")
        print(f"  → Số chunks: {len(chunks)}")
        print(f"  → Loại: {'ChromaDB' if use_chroma else 'FAISS'}")
        
        # Test query
        print("\n→ Đang test query...")
        test_results = vectorstore.similarity_search("Bước 9 Gold Layer làm gì?", k=2)
        print(f"✓ Test thành công, tìm thấy {len(test_results)} kết quả")
        
        return True
        
    except Exception as e:
        print(f"❌ Lỗi khi tạo vector store: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = setup_vectorstore()
    if success:
        print("\n" + "="*70)
        print("=== HOÀN THÀNH ===")
        print("="*70)
        print(f"✓ Vector store đã sẵn sàng tại: {vectorstore_dir}")
        print("  Bạn có thể sử dụng vector store này với doc_tool trong LangChain Agent.")
        print("="*70)
    else:
        print("\n❌ Không thể tạo vector store. Vui lòng kiểm tra lỗi ở trên.")

