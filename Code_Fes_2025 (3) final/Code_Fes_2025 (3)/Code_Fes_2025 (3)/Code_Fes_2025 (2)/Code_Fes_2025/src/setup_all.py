# -*- coding: utf-8 -*-
"""
Script tự động thiết lập tất cả cho Chat Bot
- Kiểm tra Ollama
- Kiểm tra dependencies
- Thiết lập database
- Thiết lập vector store
"""
import sys
import subprocess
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

def check_ollama():
    """Kiểm tra Ollama"""
    print("\n" + "="*70)
    print("=== KIỂM TRA OLLAMA ===")
    print("="*70)
    
    try:
        import requests
        response = requests.get("http://localhost:11434/api/tags", timeout=2)
        if response.status_code == 200:
            print("✓ Ollama đang chạy")
            models = response.json().get('models', [])
            model_names = [m.get('name', '') for m in models]
            print(f"  → Tìm thấy {len(model_names)} model(s): {', '.join(model_names)}")
            
            if 'qwen2:7b' in model_names:
                print("✓ Model qwen2:7b đã sẵn sàng")
                return True
            else:
                print("⚠️ Model qwen2:7b chưa được tải")
                print("  → Chạy lệnh: ollama pull qwen2:7b")
                return False
        else:
            print("❌ Ollama không phản hồi đúng")
            return False
    except Exception as e:
        print(f"❌ Không thể kết nối Ollama: {e}")
        print("  → Vui lòng khởi động Ollama trước")
        return False

def check_dependencies():
    """Kiểm tra Python dependencies"""
    print("\n" + "="*70)
    print("=== KIỂM TRA DEPENDENCIES ===")
    print("="*70)
    
    required_packages = {
        'streamlit': 'streamlit',
        'langchain': 'langchain',
        'langchain_community': 'langchain-community',
        'faiss': 'faiss-cpu',  # Sử dụng FAISS thay vì ChromaDB (tương thích Python 3.14)
        'sqlalchemy': 'sqlalchemy',
        'pandas': 'pandas',
        'requests': 'requests',
    }
    
    missing = []
    for module, package in required_packages.items():
        try:
            __import__(module)
            print(f"✓ {package}")
        except ImportError:
            print(f"❌ {package} - CHƯA CÀI")
            missing.append(package)
    
    if missing:
        print(f"\n⚠️ Thiếu {len(missing)} package(s): {', '.join(missing)}")
        print("  → Chạy lệnh: pip install -r requirements_chatbot.txt")
        return False
    else:
        print("\n✓ Tất cả dependencies đã được cài đặt")
        return True

def setup_database():
    """Thiết lập database"""
    print("\n" + "="*70)
    print("=== THIẾT LẬP DATABASE ===")
    print("="*70)
    
    try:
        # Import và chạy setup_database
        from setup_database import setup_database as run_setup_db
        run_setup_db()
        return True
    except Exception as e:
        print(f"❌ Lỗi khi thiết lập database: {e}")
        import traceback
        traceback.print_exc()
        return False

def setup_vectorstore():
    """Thiết lập vector store"""
    print("\n" + "="*70)
    print("=== THIẾT LẬP VECTOR STORE ===")
    print("="*70)
    
    # Kiểm tra file docs
    docs_file = script_dir / "pipeline_docs.txt"
    if not docs_file.exists():
        print(f"❌ Không tìm thấy file: {docs_file}")
        return False
    
    # Tự động tạo lại nếu cần
    vectorstore_dir = root_dir / "vectorstore"
    if vectorstore_dir.exists():
        print(f"ℹ️ Vector store đã tồn tại: {vectorstore_dir}")
        print("  → Tự động tạo lại...")
        import shutil
        try:
            shutil.rmtree(vectorstore_dir)
            print("  ✓ Đã xóa vector store cũ")
        except Exception as e:
            print(f"  ⚠️ Không thể xóa: {e}")
    
    try:
        # Import và chạy setup_vectorstore
        from setup_vectorstore import setup_vectorstore as run_setup_vs
        return run_setup_vs()
    except Exception as e:
        print(f"❌ Lỗi khi thiết lập vector store: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Hàm chính"""
    print("\n" + "="*70)
    print("=== TỰ ĐỘNG THIẾT LẬP CHAT BOT ===")
    print("="*70)
    
    results = {
        'ollama': False,
        'dependencies': False,
        'database': False,
        'vectorstore': False
    }
    
    # Kiểm tra Ollama
    results['ollama'] = check_ollama()
    
    # Kiểm tra dependencies
    results['dependencies'] = check_dependencies()
    
    # Thiết lập database
    if results['dependencies']:
        results['database'] = setup_database()
    
    # Thiết lập vector store
    if results['dependencies'] and results['ollama']:
        results['vectorstore'] = setup_vectorstore()
    elif results['dependencies']:
        print("\n⚠️ Bỏ qua thiết lập vector store vì Ollama chưa sẵn sàng")
        print("  → Vector store sẽ được tạo khi chạy app.py")
    
    # Tổng kết
    print("\n" + "="*70)
    print("=== TỔNG KẾT ===")
    print("="*70)
    
    all_ok = all([
        results['ollama'],
        results['dependencies'],
        results['database'],
        results['vectorstore']
    ])
    
    for component, status in results.items():
        icon = "✓" if status else "❌"
        print(f"{icon} {component.upper()}: {'Sẵn sàng' if status else 'Chưa sẵn sàng'}")
    
    if all_ok:
        print("\n" + "="*70)
        print("🎉 TẤT CẢ ĐÃ SẴN SÀNG!")
        print("="*70)
        print("\nBạn có thể chạy ứng dụng chat bot bằng lệnh:")
        print("  streamlit run app.py")
        print("\nỨng dụng sẽ mở tại: http://localhost:8501")
        print("="*70)
    else:
        print("\n" + "="*70)
        print("⚠️ MỘT SỐ THÀNH PHẦN CHƯA SẴN SÀNG")
        print("="*70)
        print("\nVui lòng:")
        if not results['ollama']:
            print("  1. Khởi động Ollama")
            print("  2. Chạy: ollama pull qwen2:7b")
        if not results['dependencies']:
            print("  3. Chạy: pip install -r requirements_chatbot.txt")
        if not results['database']:
            print("  4. Kiểm tra các file CSV output có tồn tại")
        if not results['vectorstore']:
            print("  5. Thiết lập vector store (sẽ tự động khi chạy app.py)")
        print("="*70)

if __name__ == '__main__':
    main()

