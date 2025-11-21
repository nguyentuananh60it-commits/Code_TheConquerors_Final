# -*- coding: utf-8 -*-
"""
Streamlit Chat Bot - Pipeline Q&A System
Sử dụng LangChain Agent với Ollama (Qwen2) để trả lời câu hỏi về pipeline và dữ liệu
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

import streamlit as st
from langchain_community.llms import Ollama
from langchain.agents import AgentExecutor, create_react_agent
from langchain.prompts import PromptTemplate
from langchain_community.vectorstores import Chroma
from langchain_community.embeddings import OllamaEmbeddings
from langchain_community.tools import Tool
from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits import create_sql_agent
import sqlite3
import time
import threading
from functools import wraps
from queue import Queue
import gc

# Đường dẫn
script_dir = Path(__file__).resolve().parent
root_dir = script_dir.parent
vectorstore_dir = root_dir / "vectorstore"
db_path = root_dir / "pipeline_results.db"

# Page config - Tối ưu performance
st.set_page_config(
    page_title="Pipeline Q&A Chat Bot",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Tối ưu Streamlit performance
import os
os.environ['STREAMLIT_SERVER_MAX_UPLOAD_SIZE'] = '200'  # Giảm max upload size
os.environ['STREAMLIT_BROWSER_GATHER_USAGE_STATS'] = 'false'  # Tắt usage stats
os.environ['STREAMLIT_SERVER_ENABLE_CORS'] = 'false'  # Tắt CORS để nhanh hơn
os.environ['STREAMLIT_SERVER_ENABLE_XSRF_PROTECTION'] = 'false'  # Tắt XSRF protection
os.environ['STREAMLIT_LOGGER_LEVEL'] = 'error'  # Chỉ log errors

# Custom CSS
st.markdown("""
<style>
    .stChatMessage {
        padding: 1rem;
    }
    .chat-container {
        max-width: 1200px;
        margin: 0 auto;
    }
</style>
""", unsafe_allow_html=True)

# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "agent" not in st.session_state:
    st.session_state.agent = None
if "initialized" not in st.session_state:
    st.session_state.initialized = False
if "processing" not in st.session_state:
    st.session_state.processing = False
if "error_count" not in st.session_state:
    st.session_state.error_count = 0

# Configuration - Tối ưu để chạy độc lập
OLLAMA_TIMEOUT = 30  # Timeout cho Ollama calls (giây)
MAX_RETRIES = 2  # Số lần retry tối đa
RETRY_DELAY = 1  # Delay giữa các retry (giây)
MAX_MESSAGE_LENGTH = 5000  # Giới hạn độ dài message
AGENT_TIMEOUT = 60  # Timeout cho agent execution (giây)

@st.cache_resource
def load_embeddings():
    """Load embeddings model (cached)"""
    try:
        # Ưu tiên dùng sentence-transformers local (nhanh hơn Ollama)
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer('intfloat/multilingual-e5-small', device='cpu')
        
        class SimpleEmbeddings:
            def __init__(self, model):
                self.model = model
            
            def embed_documents(self, texts):
                # Batch encode để tăng tốc
                if isinstance(texts, str):
                    texts = [texts]
                return self.model.encode(texts, convert_to_numpy=True, show_progress_bar=False).tolist()
            
            def embed_query(self, text):
                return self.model.encode([text], convert_to_numpy=True, show_progress_bar=False)[0].tolist()
        
        return SimpleEmbeddings(model)
    except Exception as e:
        st.warning(f"⚠️ Không thể load embeddings local: {e}")
        # Fallback sang Ollama (chậm hơn)
        try:
            return OllamaEmbeddings(
                model="bge-m3",
                base_url="http://localhost:11434"
            )
        except:
            return None

@st.cache_resource
def load_vectorstore():
    """Load vector store (ChromaDB hoặc FAISS) - Tối ưu với cache"""
    if not vectorstore_dir.exists():
        st.error(f"⚠️ Vector store chưa được thiết lập tại: {vectorstore_dir}")
        st.info("Vui lòng chạy: python setup_vectorstore.py")
        return None
    
    try:
        # Load embeddings (cached)
        embeddings = load_embeddings()
        if not embeddings:
            return None
        
        # Ưu tiên FAISS (nhanh hơn ChromaDB)
        try:
            from langchain_community.vectorstores import FAISS
            faiss_index_path = vectorstore_dir / "faiss_index"
            if faiss_index_path.exists():
                vectorstore = FAISS.load_local(
                    str(faiss_index_path),
                    embeddings,
                    allow_dangerous_deserialization=True
                )
                return vectorstore
        except Exception as e:
            st.warning(f"⚠️ Không thể load FAISS: {e}")
        
        # Fallback sang ChromaDB
        try:
            from langchain_community.vectorstores import Chroma
            vectorstore = Chroma(
                persist_directory=str(vectorstore_dir),
                embedding_function=embeddings
            )
            return vectorstore
        except Exception as e:
            st.warning(f"⚠️ Không thể load ChromaDB: {e}")
            return None
    except Exception as e:
        st.error(f"❌ Lỗi khi load vector store: {e}")
        return None

@st.cache_resource
def load_database():
    """Load SQLite database - Tối ưu với cache"""
    if not db_path.exists():
        st.error(f"⚠️ Database chưa được thiết lập tại: {db_path}")
        st.info("Vui lòng chạy: python setup_database.py")
        return None
    
    try:
        # Tối ưu: Chỉ load schema một lần
        db = SQLDatabase.from_uri(
            f"sqlite:///{db_path}",
            sample_rows_in_table_info=0  # Không load sample rows để nhanh hơn
        )
        return db
    except Exception as e:
        st.error(f"❌ Lỗi khi load database: {e}")
        return None

def timeout_handler(func, timeout_duration, default_return=None):
    """Wrapper để thêm timeout cho function"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        result = [default_return]
        exception = [None]
        
        def target():
            try:
                result[0] = func(*args, **kwargs)
            except Exception as e:
                exception[0] = e
        
        thread = threading.Thread(target=target)
        thread.daemon = True
        thread.start()
        thread.join(timeout=timeout_duration)
        
        if thread.is_alive():
            return default_return
        
        if exception[0]:
            raise exception[0]
        
        return result[0]
    
    return wrapper

@st.cache_resource
def load_llm():
    """Load LLM (cached để tránh tạo lại mỗi lần) - Tối ưu với timeout"""
    try:
        # Kiểm tra Ollama có sẵn sàng không
        import requests
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=2)
            if response.status_code != 200:
                return None
        except:
            return None
        
        llm = Ollama(
            model="qwen2:7b",
            base_url="http://localhost:11434",
            temperature=0.1,  # Giảm temperature để nhanh hơn
            num_predict=1024,  # Giảm max tokens để nhanh hơn
            num_ctx=2048,  # Context window
            repeat_penalty=1.1,
            timeout=OLLAMA_TIMEOUT  # Timeout cho mỗi call
        )
        return llm
    except Exception as e:
        return None

def create_doc_tool(vectorstore):
    """Tạo tool để query tài liệu pipeline - Tối ưu với error handling"""
    def doc_search(query: str) -> str:
        """Tìm kiếm trong tài liệu pipeline với timeout và error handling"""
        try:
            # Giới hạn độ dài query
            if len(query) > 500:
                query = query[:500]
            
            # Giảm k từ 3 xuống 2 để nhanh hơn
            results = vectorstore.similarity_search(query, k=2)
            if not results:
                return "Không tìm thấy thông tin liên quan trong tài liệu."
            
            # Giới hạn độ dài context để nhanh hơn và tránh memory issues
            context_parts = []
            total_length = 0
            max_total_length = 1000  # Tổng tối đa 1000 ký tự
            
            for doc in results:
                content = doc.page_content[:500]  # Giới hạn 500 ký tự mỗi doc
                if total_length + len(content) > max_total_length:
                    remaining = max_total_length - total_length
                    if remaining > 50:  # Chỉ thêm nếu còn đủ chỗ
                        context_parts.append(content[:remaining])
                    break
                context_parts.append(content)
                total_length += len(content)
            
            context = "\n\n".join(context_parts)
            return f"Thông tin từ tài liệu:\n\n{context}"
        except Exception as e:
            # Error handling - không crash
            error_msg = str(e)[:200]  # Giới hạn error message
            return f"Lỗi khi tìm kiếm tài liệu: {error_msg}"
    
    return Tool(
        name="pipeline_documentation",
        func=doc_search,
        description="""Dùng công cụ này để trả lời câu hỏi về:
        - 12 bước pipeline (Bước 1-12 làm gì, file đầu vào/đầu ra)
        - Các file output và ý nghĩa của chúng
        - Các match_type (TUITION, FEE, SERVICE, etc.)
        - Các match_status (MATCH, REVIEW, UNMATCHED)
        - Cấu trúc và luồng xử lý của hệ thống
        - Mục tiêu và logic của từng bước
        
        Input: Câu hỏi về pipeline hoặc tài liệu hệ thống
        """
    )

@st.cache_resource
def create_sql_agent_cached(_db, _llm):
    """Tạo SQL agent (cached)"""
    try:
        from langchain_community.agent_toolkits import create_sql_agent
        agent_executor = create_sql_agent(
            llm=_llm,
            db=_db,
            verbose=False,
            agent_type="openai-tools" if hasattr(create_sql_agent, "__defaults__") else "zero-shot-react-description",
            max_iterations=3  # Giảm số lần lặp để nhanh hơn
        )
        return agent_executor
    except Exception as e:
        return None

def create_sql_tool(db):
    """Tạo tool để query SQL database - Tối ưu với cached agent và timeout"""
    def sql_search(query: str) -> str:
        """Tìm kiếm trong database bằng SQL với timeout và error handling"""
        try:
            # Giới hạn độ dài query
            if len(query) > 500:
                query = query[:500]
            
            # Load LLM (cached)
            llm = load_llm()
            if not llm:
                return "Lỗi: Không thể kết nối Ollama. Vui lòng kiểm tra Ollama server."
            
            # Tạo SQL agent (cached)
            agent_executor = create_sql_agent_cached(db, llm)
            if not agent_executor:
                return "Lỗi: Không thể tạo SQL agent"
            
            # Chạy query với timeout
            try:
                # Sử dụng timeout wrapper
                def run_sql_agent():
                    return agent_executor.invoke({"input": query})
                
                result = timeout_handler(
                    run_sql_agent,
                    timeout_duration=AGENT_TIMEOUT,
                    default_return={"output": "Timeout: Query mất quá nhiều thời gian. Vui lòng thử lại với câu hỏi đơn giản hơn."}
                )
                
                # Xử lý kết quả
                if isinstance(result, dict):
                    output = result.get("output", str(result))
                    # Giới hạn độ dài output
                    if len(output) > MAX_MESSAGE_LENGTH:
                        output = output[:MAX_MESSAGE_LENGTH] + "... (kết quả đã được rút gọn)"
                    return output
                elif isinstance(result, str):
                    if len(result) > MAX_MESSAGE_LENGTH:
                        result = result[:MAX_MESSAGE_LENGTH] + "... (kết quả đã được rút gọn)"
                    return result
                else:
                    output = str(result)
                    if len(output) > MAX_MESSAGE_LENGTH:
                        output = output[:MAX_MESSAGE_LENGTH] + "... (kết quả đã được rút gọn)"
                    return output
            except Exception as e:
                # Timeout hoặc lỗi khác
                error_msg = str(e)[:200]
                return f"Lỗi khi thực thi query: {error_msg}"
        except Exception as e:
            # Không hiển thị full traceback để tránh lag
            error_msg = str(e)[:200]
            return f"Lỗi khi query database: {error_msg}"
    
    return Tool(
        name="pipeline_results_database",
        func=sql_search,
        description="""Dùng công cụ này để trả lời câu hỏi về:
        - Kết quả chạy pipeline (KPI, metrics, statistics)
        - Chi tiết các cặp matched/unmatched
        - Tỷ lệ precision, recall, auto-match rate
        - Trạng thái các giao dịch (match_status)
        - Loại giao dịch (match_type, business_type)
        - Explanation và note của các cặp
        - Dữ liệu trong các bảng: reconcile_result, kpi_log, adjusted_pairs, etc.
        
        Input: Câu hỏi về dữ liệu output hoặc KPI
        """
    )

@st.cache_resource
def create_master_agent():
    """Tạo LangChain Agent chính với 2 công cụ - Tối ưu với cache"""
    
    # Load tools
    vectorstore = load_vectorstore()
    db = load_database()
    
    tools = []
    
    if vectorstore:
        doc_tool = create_doc_tool(vectorstore)
        tools.append(doc_tool)
    
    if db:
        sql_tool = create_sql_tool(db)
        tools.append(sql_tool)
    
    if not tools:
        st.error("❌ Không có công cụ nào khả dụng. Vui lòng thiết lập database và vector store.")
        return None
    
    # Load LLM (cached)
    llm = load_llm()
    if not llm:
        st.error("❌ Không thể kết nối Ollama")
        st.info("Vui lòng đảm bảo Ollama đang chạy và model 'qwen2:7b' đã được tải.")
        return None
    
    # Prompt template
    prompt_template = """Bạn là một trợ lý AI thông minh chuyên trả lời câu hỏi về hệ thống Pipeline đối soát ngân hàng - GL.

Bạn có các công cụ sau để tìm thông tin:
{tools}

**QUAN TRỌNG**: 
- Nếu câu hỏi là về pipeline, tài liệu, 12 bước xử lý → Dùng công cụ "pipeline_documentation"
- Nếu câu hỏi là về dữ liệu output, KPI, kết quả chạy, trạng thái giao dịch → Dùng công cụ "pipeline_results_database"
- Nếu câu hỏi là một câu hỏi chung (chào hỏi, kiến thức phổ thông, yêu cầu sáng tạo) và KHÔNG liên quan đến pipeline hay dữ liệu → Trả lời trực tiếp mà KHÔNG cần dùng công cụ

Khi sử dụng công cụ, hãy phân tích kết quả và trả lời một cách tự nhiên, dễ hiểu bằng tiếng Việt.

Các bước suy nghĩ:
1. Phân tích câu hỏi để xác định loại thông tin cần tìm
2. Chọn công cụ phù hợp (hoặc trả lời trực tiếp nếu là câu hỏi chung)
3. Sử dụng công cụ để tìm thông tin
4. Tổng hợp và trả lời một cách rõ ràng, chi tiết

Question: {input}

Thought: {agent_scratchpad}
"""

    prompt = PromptTemplate.from_template(prompt_template)
    
    # Tạo agent
    agent = create_react_agent(
        llm=llm,
        tools=tools,
        prompt=prompt
    )
    
    # Tạo executor - Tối ưu để nhanh hơn và ổn định
    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=False,  # Tắt verbose để nhanh hơn
        handle_parsing_errors=True,
        max_iterations=3,  # Giảm số lần lặp để nhanh hơn
        return_intermediate_steps=False,  # Không return intermediate steps để nhanh hơn
        max_execution_time=AGENT_TIMEOUT,  # Timeout cho toàn bộ execution
        early_stopping_method="force"  # Dừng sớm nếu cần
    )
    
    return agent_executor

# Sidebar
with st.sidebar:
    st.title("⚙️ Cài đặt")
    
    st.subheader("Trạng thái")
    
    # Kiểm tra Ollama
    try:
        import requests
        response = requests.get("http://localhost:11434/api/tags", timeout=2)
        if response.status_code == 200:
            st.success("✓ Ollama đang chạy")
            models = response.json().get('models', [])
            model_names = [m.get('name', '') for m in models]
            if 'qwen2:7b' in model_names:
                st.success("✓ Model qwen2:7b đã sẵn sàng")
            else:
                st.warning("⚠️ Model qwen2:7b chưa được tải")
                st.info("Chạy: ollama pull qwen2:7b")
        else:
            st.error("❌ Ollama không phản hồi")
    except:
        st.error("❌ Không thể kết nối Ollama")
        st.info("Vui lòng khởi động Ollama")
    
    # Kiểm tra Vector Store
    if vectorstore_dir.exists():
        st.success("✓ Vector store đã sẵn sàng")
    else:
        st.warning("⚠️ Vector store chưa được thiết lập")
        st.info("Chạy: python setup_vectorstore.py")
    
    # Kiểm tra Database
    if db_path.exists():
        st.success("✓ Database đã sẵn sàng")
    else:
        st.warning("⚠️ Database chưa được thiết lập")
        st.info("Chạy: python setup_database.py")
    
    st.divider()
    
    if st.button("🔄 Khởi tạo lại Agent", use_container_width=True):
        st.cache_resource.clear()
        st.session_state.agent = None
        st.session_state.initialized = False
        st.rerun()
    
    st.divider()
    st.markdown("### 📖 Hướng dẫn")
    st.markdown("""
    **Câu hỏi về Pipeline:**
    - "Bước 9 làm gì?"
    - "File output của Bước 7 là gì?"
    - "Match_type TUITION là gì?"
    
    **Câu hỏi về Dữ liệu:**
    - "Tỷ lệ precision là bao nhiêu?"
    - "TXN-004 có trạng thái gì?"
    - "Có bao nhiêu giao dịch MATCH?"
    
    **Câu hỏi chung:**
    - "Chào bạn!"
    - "Viết một bài thơ"
    """)

# Main content
st.title("🤖 Pipeline Q&A Chat Bot")
st.markdown("Trợ lý AI để trả lời câu hỏi về Pipeline và Kết quả đối soát")

# Khởi tạo agent nếu chưa có - Tối ưu với cache
if not st.session_state.initialized:
    with st.spinner("🔄 Đang khởi tạo agent (lần đầu có thể mất vài giây)..."):
        # Agent được cache tự động bởi @st.cache_resource
        st.session_state.agent = create_master_agent()
        st.session_state.initialized = True

# Hiển thị chat history
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Chat input - Tối ưu với error handling và timeout
if prompt := st.chat_input("Nhập câu hỏi của bạn...", disabled=st.session_state.get("processing", False)):
    # Kiểm tra nếu đang xử lý
    if st.session_state.get("processing", False):
        st.warning("⏳ Đang xử lý câu hỏi trước đó, vui lòng đợi...")
        st.stop()
    
    # Giới hạn độ dài prompt
    if len(prompt) > 1000:
        prompt = prompt[:1000]
        st.warning("⚠️ Câu hỏi quá dài, đã được rút gọn.")
    
    # Đánh dấu đang xử lý
    st.session_state.processing = True
    
    # Thêm user message vào history
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    
    # Hiển thị assistant response - Tối ưu với streaming placeholder và error handling
    with st.chat_message("assistant"):
        if st.session_state.agent:
            try:
                # Sử dụng placeholder để hiển thị ngay
                placeholder = st.empty()
                placeholder.markdown("🤔 Đang suy nghĩ...")
                
                # Chạy agent với timeout và retry logic
                answer = None
                last_error = None
                
                for attempt in range(MAX_RETRIES + 1):
                    try:
                        if attempt > 0:
                            placeholder.markdown(f"🔄 Đang thử lại lần {attempt + 1}...")
                            time.sleep(RETRY_DELAY * attempt)
                        
                        # Chạy agent với timeout
                        def run_agent():
                            return st.session_state.agent.invoke({"input": prompt})
                        
                        response = timeout_handler(
                            run_agent,
                            timeout_duration=AGENT_TIMEOUT,
                            default_return={"output": "Timeout: Câu hỏi mất quá nhiều thời gian để xử lý. Vui lòng thử lại với câu hỏi đơn giản hơn hoặc chia nhỏ câu hỏi."}
                        )
                        
                        answer = response.get("output", "Xin lỗi, tôi không thể trả lời câu hỏi này.")
                        
                        # Giới hạn độ dài answer
                        if len(answer) > MAX_MESSAGE_LENGTH:
                            answer = answer[:MAX_MESSAGE_LENGTH] + "\n\n... (câu trả lời đã được rút gọn do quá dài)"
                        
                        # Reset error count nếu thành công
                        st.session_state.error_count = 0
                        break
                        
                    except Exception as e:
                        last_error = e
                        if attempt < MAX_RETRIES:
                            continue
                        else:
                            # Hết retry
                            error_msg = str(e)[:200]
                            answer = f"❌ Lỗi sau {MAX_RETRIES + 1} lần thử: {error_msg}\n\nVui lòng thử lại hoặc kiểm tra kết nối Ollama."
                            st.session_state.error_count = st.session_state.get("error_count", 0) + 1
                
                # Cập nhật với kết quả
                if answer:
                    placeholder.markdown(answer)
                    st.session_state.messages.append({"role": "assistant", "content": answer})
                else:
                    placeholder.markdown("❌ Không thể tạo phản hồi. Vui lòng thử lại.")
                    
            except Exception as e:
                # Lỗi không mong đợi
                error_msg = str(e)[:200]
                answer = f"❌ Lỗi không mong đợi: {error_msg}"
                placeholder = st.empty()
                placeholder.markdown(answer)
                st.session_state.messages.append({"role": "assistant", "content": answer})
                st.session_state.error_count = st.session_state.get("error_count", 0) + 1
                
                # Nếu quá nhiều lỗi, đề xuất restart
                if st.session_state.error_count >= 5:
                    st.error("⚠️ Đã có nhiều lỗi liên tiếp. Vui lòng thử khởi tạo lại Agent từ sidebar.")
        else:
            answer = "⚠️ Agent chưa được khởi tạo. Vui lòng kiểm tra cài đặt."
            st.markdown(answer)
            st.session_state.messages.append({"role": "assistant", "content": answer})
    
    # Đánh dấu hoàn thành xử lý
    st.session_state.processing = False
    
    # Cleanup memory sau mỗi request
    gc.collect()

if __name__ == "__main__":
    pass

