<?php
/**
 * Floating Chat Widget Component
 * Hiển thị ở mọi trang sau khi đăng nhập
 */
// Chỉ hiển thị nếu đã đăng nhập
if (isset($_SESSION['logged_in']) && $_SESSION['logged_in'] === true):
?>
<!-- Floating Chat Widget -->
<div id="chat-widget-container" class="chat-widget-container">
    <!-- Floating Button -->
    <button id="chat-toggle-btn" class="chat-toggle-btn" onclick="toggleChatWidget()" title="Mở AI Chat">
        <i class="fas fa-robot" id="chat-icon"></i>
        <span class="chat-badge" id="chat-badge" style="display: none;">1</span>
    </button>
    
    <!-- Chat Widget Panel -->
    <div id="chat-widget-panel" class="chat-widget-panel">
        <div class="chat-widget-header">
            <div class="chat-widget-header-info">
                <div class="ai-avatar-small">
                    <i class="fas fa-robot"></i>
                </div>
                <div>
                    <h4>🤖 AI Chatbot</h4>
                    <p class="ai-status-small">
                        <span class="status-dot-small"></span> 
                        <span id="streamlit-status">Đang kết nối...</span>
                    </p>
                </div>
            </div>
            <div class="chat-widget-header-actions">
                <button class="btn-icon-small" onclick="resetChat()" title="Reset cuộc trò chuyện">
                    <i class="fas fa-redo"></i>
                </button>
                <button class="btn-icon-small" onclick="refreshStreamlit()" title="Làm mới">
                    <i class="fas fa-sync-alt"></i>
                </button>
                <button class="btn-icon-small" onclick="toggleChatWidget()" title="Thu gọn">
                    <i class="fas fa-times"></i>
                </button>
            </div>
        </div>
        
        <div class="chat-widget-body">
            <!-- Chat Messages Area -->
            <div id="chat-messages" class="chat-messages">
                <!-- Welcome message -->
                <div class="message ai-message">
                    <div class="message-avatar">
                        <i class="fas fa-robot"></i>
                    </div>
                    <div class="message-content">
                        <p>Xin chào! Tôi là AI trợ lý của bạn. Tôi có thể trả lời các câu hỏi về:</p>
                        <ul style="margin: 8px 0 0 0; padding-left: 20px; font-size: 12px;">
                            <li>12 bước pipeline đối chiếu</li>
                            <li>KPI và metrics (precision, recall, F1-score)</li>
                            <li>Các loại giao dịch và trạng thái</li>
                            <li>Dữ liệu trong hệ thống</li>
                        </ul>
                        <p style="margin-top: 8px; font-size: 11px; color: #6c757d;">Chọn một câu hỏi gợi ý bên dưới hoặc gõ câu hỏi của bạn!</p>
                    </div>
                </div>
            </div>
            
            <!-- Quick Suggestions -->
            <div id="quick-suggestions" class="quick-suggestions">
                <div class="suggestions-grid">
                    <button class="suggestion-chip" onclick="sendMessage('Bước 9 Gold Layer làm gì?')">
                        <i class="fas fa-crown"></i>
                        <span>Bước 9 làm gì?</span>
                    </button>
                    <button class="suggestion-chip" onclick="sendMessage('Tỷ lệ precision là bao nhiêu?')">
                        <i class="fas fa-chart-line"></i>
                        <span>Precision là bao nhiêu?</span>
                    </button>
                    <button class="suggestion-chip" onclick="sendMessage('Giải thích 12 bước pipeline')">
                        <i class="fas fa-list-ol"></i>
                        <span>12 bước pipeline</span>
                    </button>
                    <button class="suggestion-chip" onclick="sendMessage('Có bao nhiêu giao dịch MATCH?')">
                        <i class="fas fa-check-circle"></i>
                        <span>Số giao dịch MATCH</span>
                    </button>
                </div>
            </div>
            
            <!-- Chat Input Area -->
            <div class="chat-input-area">
                <div class="chat-input-wrapper">
                    <input 
                        type="text" 
                        id="chat-input" 
                        class="chat-input" 
                        placeholder="Nhập câu hỏi của bạn..."
                        onkeypress="handleInputKeyPress(event)"
                    />
                    <button 
                        id="chat-send-btn" 
                        class="chat-send-btn" 
                        onclick="sendCurrentMessage()"
                        title="Gửi tin nhắn"
                    >
                        <i class="fas fa-paper-plane"></i>
                    </button>
                </div>
            </div>
            
            <!-- Loading indicator -->
            <div id="chat-loading" class="chat-loading" style="display: none;">
                <div class="loading-dots">
                    <span></span>
                    <span></span>
                    <span></span>
                </div>
                <span class="loading-text">AI đang suy nghĩ...</span>
            </div>
        </div>
    </div>
</div>

<style>
/* Floating Chat Widget */
.chat-widget-container {
    position: fixed;
    bottom: 20px;
    right: 20px;
    z-index: 9999;
    font-family: inherit;
}

/* Floating Toggle Button */
.chat-toggle-btn {
    width: 70px;
    height: 70px;
    border-radius: 50%;
    background: radial-gradient(circle at 30% 30%, rgba(139, 92, 246, 0.9) 0%, rgba(99, 102, 241, 0.8) 30%, rgba(59, 130, 246, 0.7) 60%, rgba(30, 58, 138, 0.9) 100%);
    color: #ffffff;
    border: 3px solid rgba(255, 255, 255, 0.3);
    outline: 2px solid rgba(0, 0, 0, 0.2);
    outline-offset: -1px;
    cursor: pointer;
    box-shadow: 
        0 0 30px rgba(139, 92, 246, 0.6),
        0 0 60px rgba(99, 102, 241, 0.4),
        0 4px 20px rgba(0, 0, 0, 0.4),
        0 8px 30px rgba(0, 0, 0, 0.3),
        inset 0 1px 0 rgba(255, 255, 255, 0.3),
        inset 0 -1px 0 rgba(0, 0, 0, 0.2);
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 28px;
    transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
    position: relative;
    overflow: visible;
}

.chat-toggle-btn::before {
    content: '';
    position: absolute;
    top: -2px;
    left: -2px;
    right: -2px;
    bottom: -2px;
    border-radius: 50%;
    background: radial-gradient(circle at 30% 30%, rgba(139, 92, 246, 0.4) 0%, transparent 70%);
    opacity: 0;
    transition: opacity 0.4s ease;
    z-index: -1;
}

.chat-toggle-btn:hover {
    transform: scale(1.15);
    box-shadow: 
        0 0 40px rgba(139, 92, 246, 0.8),
        0 0 80px rgba(99, 102, 241, 0.6),
        0 0 120px rgba(59, 130, 246, 0.4),
        0 6px 25px rgba(0, 0, 0, 0.5),
        0 12px 40px rgba(0, 0, 0, 0.4),
        inset 0 1px 0 rgba(255, 255, 255, 0.4),
        inset 0 -1px 0 rgba(0, 0, 0, 0.3);
    border-color: rgba(255, 255, 255, 0.5);
    outline-color: rgba(0, 0, 0, 0.3);
}

.chat-toggle-btn:hover::before {
    opacity: 1;
}

.chat-toggle-btn:active {
    transform: scale(1.05);
}

.chat-toggle-btn i {
    text-shadow: 
        0 0 20px rgba(255, 255, 255, 0.8),
        0 0 40px rgba(255, 255, 255, 0.4),
        0 2px 4px rgba(0, 0, 0, 0.3);
    filter: drop-shadow(0 0 10px rgba(255, 255, 255, 0.5));
    transition: all 0.3s ease;
}

.chat-toggle-btn:hover i {
    transform: scale(1.1);
    text-shadow: 
        0 0 25px rgba(255, 255, 255, 1),
        0 0 50px rgba(255, 255, 255, 0.6),
        0 0 75px rgba(255, 255, 255, 0.3),
        0 2px 4px rgba(0, 0, 0, 0.4);
    filter: drop-shadow(0 0 15px rgba(255, 255, 255, 0.7));
}

.chat-badge {
    position: absolute;
    top: -5px;
    right: -5px;
    background: #ef4444;
    color: white;
    border-radius: 50%;
    width: 20px;
    height: 20px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 11px;
    font-weight: bold;
    border: 2px solid white;
}

/* Chat Widget Panel */
.chat-widget-panel {
    position: absolute;
    bottom: 80px;
    right: 0;
    width: 400px;
    height: 600px;
    background: white;
    border-radius: 16px;
    box-shadow: 0 8px 32px rgba(0, 0, 0, 0.2);
    display: none;
    flex-direction: column;
    overflow: hidden;
    animation: slideUp 0.3s ease;
}

.chat-widget-panel.open {
    display: flex;
}

@keyframes slideUp {
    from {
        opacity: 0;
        transform: translateY(20px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

.chat-widget-header {
    padding: 15px;
    border-bottom: 1px solid #e9ecef;
    display: flex;
    justify-content: space-between;
    align-items: center;
    background: linear-gradient(135deg, #f8f9fa 0%, #ffffff 100%);
    flex-shrink: 0;
}

.chat-widget-header-info {
    display: flex;
    align-items: center;
    gap: 10px;
}

.ai-avatar-small {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    display: flex;
    align-items: center;
    justify-content: center;
    color: white;
    font-size: 18px;
}

.chat-widget-header-info h4 {
    margin: 0;
    font-size: 16px;
    color: #2c3e50;
}

.ai-status-small {
    font-size: 11px;
    color: #6c757d;
    display: flex;
    align-items: center;
    gap: 4px;
    margin: 0;
}

.status-dot-small {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #10b981;
    animation: pulse 2s infinite;
}

@keyframes pulse {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.5; }
}

.chat-widget-header-actions {
    display: flex;
    gap: 5px;
}

.btn-icon-small {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: transparent;
    border: 1px solid #e9ecef;
    color: #6c757d;
    cursor: pointer;
    transition: all 0.3s ease;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
}

.btn-icon-small:hover {
    background: #f8f9fa;
    color: #667eea;
}

.chat-widget-body {
    flex: 1;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    background: #ffffff;
    position: relative;
}

/* Chat Messages Area */
.chat-messages {
    flex: 1;
    overflow-y: auto;
    padding: 15px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    scroll-behavior: smooth;
}

.chat-messages::-webkit-scrollbar {
    width: 6px;
}

.chat-messages::-webkit-scrollbar-track {
    background: #f1f1f1;
}

.chat-messages::-webkit-scrollbar-thumb {
    background: #ccc;
    border-radius: 3px;
}

.chat-messages::-webkit-scrollbar-thumb:hover {
    background: #999;
}

/* Message Styles */
.message {
    display: flex;
    gap: 10px;
    max-width: 85%;
    animation: fadeIn 0.3s ease;
}

@keyframes fadeIn {
    from {
        opacity: 0;
        transform: translateY(10px);
    }
    to {
        opacity: 1;
        transform: translateY(0);
    }
}

.user-message {
    align-self: flex-end;
    flex-direction: row-reverse;
}

.ai-message {
    align-self: flex-start;
}

.message-avatar {
    width: 32px;
    height: 32px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    font-size: 14px;
}

.user-message .message-avatar {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
}

.ai-message .message-avatar {
    background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
    color: white;
}

.message-content {
    background: #f8f9fa;
    padding: 10px 14px;
    border-radius: 12px;
    font-size: 13px;
    line-height: 1.5;
    color: #2c3e50;
}

.user-message .message-content {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
}

.message-content p {
    margin: 0;
}

.message-content ul, .message-content ol {
    margin: 8px 0;
    padding-left: 20px;
}

/* Quick Suggestions */
.quick-suggestions {
    padding: 10px 15px;
    border-top: 1px solid #e9ecef;
    background: #fafbfc;
    max-height: 150px;
    overflow-y: auto;
}

.quick-suggestions::-webkit-scrollbar {
    width: 4px;
    height: 4px;
}

.suggestions-header {
    text-align: center;
    margin-bottom: 10px;
}

.suggestions-header h5 {
    margin: 0 0 5px 0;
    color: #2c3e50;
    font-size: 16px;
}

.suggestions-header p {
    margin: 0;
    color: #6c757d;
    font-size: 13px;
}

.suggestions-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
}

.suggestion-chip {
    padding: 8px 10px;
    background: white;
    border: 1px solid #e9ecef;
    border-radius: 8px;
    cursor: pointer;
    transition: all 0.2s ease;
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 11px;
    color: #495057;
    text-align: left;
    justify-content: flex-start;
}

.suggestion-chip:hover {
    border-color: #667eea;
    background: linear-gradient(135deg, rgba(102, 126, 234, 0.1) 0%, rgba(118, 75, 162, 0.1) 100%);
    transform: translateY(-1px);
}

.suggestion-chip i {
    font-size: 12px;
    color: #667eea;
    flex-shrink: 0;
}

.suggestion-chip span {
    font-weight: 500;
    line-height: 1.3;
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

/* Chat Input Area */
.chat-input-area {
    padding: 12px;
    border-top: 1px solid #e9ecef;
    background: #ffffff;
    flex-shrink: 0;
}

.chat-input-wrapper {
    display: flex;
    gap: 8px;
    align-items: center;
}

.chat-input {
    flex: 1;
    padding: 10px 14px;
    border: 1px solid #e9ecef;
    border-radius: 20px;
    font-size: 13px;
    outline: none;
    transition: all 0.3s ease;
    font-family: inherit;
}

.chat-input:focus {
    border-color: #667eea;
    box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
}

.chat-send-btn {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    border: none;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 14px;
    transition: all 0.3s ease;
    flex-shrink: 0;
}

.chat-send-btn:hover {
    transform: scale(1.1);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

.chat-send-btn:active {
    transform: scale(0.95);
}

.chat-send-btn:disabled {
    opacity: 0.5;
    cursor: not-allowed;
    transform: none;
}

/* Loading indicator */
.chat-loading {
    position: absolute;
    bottom: 70px;
    left: 15px;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 8px 12px;
    background: white;
    border-radius: 20px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
    font-size: 12px;
    color: #6c757d;
}

.loading-dots {
    display: flex;
    gap: 4px;
}

.loading-dots span {
    width: 6px;
    height: 6px;
    border-radius: 50%;
    background: #667eea;
    animation: bounce 1.4s infinite ease-in-out both;
}

.loading-dots span:nth-child(1) {
    animation-delay: -0.32s;
}

.loading-dots span:nth-child(2) {
    animation-delay: -0.16s;
}

@keyframes bounce {
    0%, 80%, 100% {
        transform: scale(0);
    }
    40% {
        transform: scale(1);
    }
}

.loading-text {
    font-size: 11px;
}

/* Loading indicator */
.streamlit-loading {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #f8f9fa;
    z-index: 2;
}

.loading-content {
    text-align: center;
    padding: 20px;
    background: white;
    border-radius: 12px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.1);
    max-width: 100%;
    max-height: 100%;
    overflow-y: auto;
}

.loading-spinner {
    margin-bottom: 20px;
}

.spinner {
    width: 50px;
    height: 50px;
    border: 4px solid #f3f3f3;
    border-top: 4px solid #667eea;
    border-radius: 50%;
    animation: spin 1s linear infinite;
    margin: 0 auto;
}

@keyframes spin {
    0% { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
}

.loading-content h3 {
    color: #2c3e50;
    margin-bottom: 8px;
    font-size: 16px;
}

.loading-content p {
    color: #6c757d;
    margin-bottom: 15px;
    font-size: 13px;
}

.loading-steps {
    display: flex;
    flex-direction: column;
    gap: 10px;
    margin-top: 20px;
}

.step {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 8px 12px;
    background: #f8f9fa;
    border-radius: 6px;
    font-size: 14px;
    color: #6c757d;
}

.step.active {
    background: #e7f3ff;
    color: #667eea;
}

.step.completed {
    background: #f0fdf4;
    color: #10b981;
}

.step i {
    font-size: 12px;
}

.step.completed i {
    color: #10b981;
}

.step.active i {
    color: #667eea;
}

/* Fallback message */
.streamlit-fallback {
    position: absolute;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    display: flex;
    align-items: center;
    justify-content: center;
    background: #f8f9fa;
    z-index: 10;
    padding: 20px;
    box-sizing: border-box;
}

.fallback-content {
    text-align: center;
    padding: 20px;
    background: white;
    border-radius: 12px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.1);
    max-width: 100%;
    max-height: 100%;
    overflow-y: auto;
}

.fallback-icon {
    font-size: 48px;
    color: #f59e0b;
    margin-bottom: 15px;
}

.fallback-content h3 {
    color: #2c3e50;
    margin-bottom: 10px;
    font-size: 16px;
}

.fallback-content p {
    color: #6c757d;
    margin-bottom: 15px;
    font-size: 13px;
}

.fallback-content ol {
    text-align: left;
    max-width: 500px;
    margin: 20px auto;
    color: #495057;
    font-size: 12px;
}

.fallback-content code {
    background: #f8f9fa;
    padding: 2px 6px;
    border-radius: 4px;
    font-family: 'Courier New', monospace;
    color: #e74c3c;
}

.fallback-actions {
    display: flex;
    gap: 8px;
    justify-content: center;
    margin-top: 15px;
    flex-wrap: wrap;
}

.btn-retry, .btn-manual {
    padding: 8px 16px;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    font-size: 12px;
    font-weight: 500;
    transition: all 0.3s ease;
    display: inline-flex;
    align-items: center;
    gap: 6px;
}

.btn-manual {
    background: linear-gradient(135deg, #6c757d 0%, #495057 100%);
}

.btn-retry:hover, .btn-manual:hover {
    transform: translateY(-2px);
    box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

/* Responsive cho Chat Widget */
@media (max-width: 768px) {
    .chat-widget-panel {
        width: calc(100vw - 40px);
        height: calc(100vh - 100px);
        max-width: 400px;
        max-height: 600px;
        bottom: 80px;
        right: 20px;
        left: 20px;
        margin: 0 auto;
    }
    
    .chat-toggle-btn {
        width: 56px;
        height: 56px;
        font-size: 22px;
    }
    
    .chat-widget-header {
        padding: 12px;
    }
    
    .chat-widget-header-info h4 {
        font-size: 14px;
    }
    
    .ai-avatar-small {
        width: 36px;
        height: 36px;
        font-size: 16px;
    }
    
    .fallback-content {
        padding: 15px;
    }
    
    .fallback-icon {
        font-size: 36px;
    }
    
    .loading-content {
        padding: 15px;
    }
    
    .suggestions-grid {
        grid-template-columns: 1fr;
    }
    
    .suggestion-chip {
        min-height: 60px;
        padding: 10px 8px;
    }
}

@media (max-width: 480px) {
    .chat-widget-panel {
        width: calc(100vw - 20px);
        height: calc(100vh - 80px);
        right: 10px;
        left: 10px;
    }
    
    .chat-toggle-btn {
        width: 50px;
        height: 50px;
        font-size: 20px;
        bottom: 15px;
        right: 15px;
    }
    
    .quick-suggestions-panel {
        padding: 15px;
    }
    
    .suggestion-chip {
        font-size: 11px;
        min-height: 55px;
    }
}
</style>

<script>
// Streamlit iframe management
let streamlitCheckInterval = null;
let streamlitTimeout = null;

// Check if Streamlit is running
function checkStreamlitStatus() {
    const iframe = document.getElementById('streamlit-iframe');
    const fallback = document.getElementById('streamlit-fallback');
    const statusText = document.getElementById('streamlit-status');
    
    if (!iframe || !fallback || !statusText) return;
    
    // Try to access iframe content (will fail if CORS or not loaded)
    try {
        // If iframe loads successfully, hide fallback
        if (iframe.contentWindow) {
            fallback.style.display = 'none';
            statusText.textContent = 'Đang hoạt động';
            statusText.style.color = '#10b981';
            clearInterval(streamlitCheckInterval);
        }
    } catch (e) {
        // CORS error is expected, but iframe might still be loading
    }
}

// On iframe load
function onStreamlitLoad() {
    const statusText = document.getElementById('streamlit-status');
    const fallback = document.getElementById('streamlit-fallback');
    const loading = document.getElementById('streamlit-loading');
    const iframe = document.getElementById('streamlit-iframe');
    const suggestionsPanel = document.getElementById('quick-suggestions-panel');
    
    if (!statusText || !fallback || !loading || !iframe) return;
    
    statusText.textContent = 'Đang hoạt động';
    statusText.style.color = '#10b981';
    fallback.style.display = 'none';
    
    // Hide loading and suggestions, show iframe
    loading.style.display = 'none';
    if (suggestionsPanel) suggestionsPanel.style.display = 'none';
    iframe.style.display = 'block';
    
    // Update step 3 to completed
    const step3 = document.getElementById('step-3');
    if (step3) {
        step3.classList.add('completed');
        step3.classList.remove('active');
    }
    
    // Clear any pending timeout
    if (streamlitTimeout) {
        clearTimeout(streamlitTimeout);
    }
}

// On iframe error
function onStreamlitError() {
    const statusText = document.getElementById('streamlit-status');
    const fallback = document.getElementById('streamlit-fallback');
    
    if (!statusText || !fallback) return;
    
    statusText.textContent = 'Lỗi kết nối';
    statusText.style.color = '#ef4444';
    fallback.style.display = 'flex';
}

// Refresh Streamlit iframe
function refreshStreamlit() {
    const iframe = document.getElementById('streamlit-iframe');
    const statusText = document.getElementById('streamlit-status');
    const fallback = document.getElementById('streamlit-fallback');
    const loading = document.getElementById('streamlit-loading');
    const suggestionsPanel = document.getElementById('quick-suggestions-panel');
    
    if (!iframe || !statusText || !fallback || !loading) return;
    
    // Show loading, hide iframe, fallback and suggestions
    loading.style.display = 'flex';
    iframe.style.display = 'none';
    fallback.style.display = 'none';
    if (suggestionsPanel) suggestionsPanel.style.display = 'none';
    
    // Reset steps
    updateLoadingStep(1, 'active');
    const step2 = document.getElementById('step-2');
    const step3 = document.getElementById('step-3');
    if (step2) {
        step2.classList.remove('active', 'completed');
        step2.querySelector('i').className = 'fas fa-circle';
    }
    if (step3) {
        step3.classList.remove('active', 'completed');
        step3.querySelector('i').className = 'fas fa-circle';
    }
    updateLoadingMessage('Đang kiểm tra lại server...');
    
    statusText.textContent = 'Đang kết nối...';
    statusText.style.color = '#6c757d';
    
    // Try to auto-start again
    autoStartStreamlit();
}

// Chat conversation history
let conversationHistory = [];

// Send message to AI
async function sendMessage(message) {
    if (!message || !message.trim()) return;
    
    const chatInput = document.getElementById('chat-input');
    const sendBtn = document.getElementById('chat-send-btn');
    const chatMessages = document.getElementById('chat-messages');
    const chatLoading = document.getElementById('chat-loading');
    const quickSuggestions = document.getElementById('quick-suggestions');
    
    // Hide suggestions after first message
    if (quickSuggestions) {
        quickSuggestions.style.display = 'none';
    }
    
    // Clear input
    if (chatInput) {
        chatInput.value = '';
    }
    
    // Disable input
    if (chatInput) chatInput.disabled = true;
    if (sendBtn) sendBtn.disabled = true;
    
    // Add user message
    addMessage(message, 'user');
    
    // Show loading
    if (chatLoading) {
        chatLoading.style.display = 'flex';
    }
    
    // Add to history
    conversationHistory.push({
        role: 'user',
        content: message
    });
    
    try {
        // Call Ollama API
        const response = await fetch('../api/ollama_chat.php', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                message: message,
                history: conversationHistory
            })
        });
        
        const data = await response.json();
        
        // Hide loading
        if (chatLoading) {
            chatLoading.style.display = 'none';
        }
        
        if (data.error) {
            // Show error message
            addMessage('Xin lỗi, có lỗi xảy ra: ' + data.error + (data.suggestion ? '\n\n' + data.suggestion : ''), 'ai');
        } else if (data.message) {
            // Add AI response
            addMessage(data.message, 'ai');
            
            // Add to history
            conversationHistory.push({
                role: 'assistant',
                content: data.message
            });
        } else {
            addMessage('Xin lỗi, không nhận được phản hồi từ AI.', 'ai');
        }
    } catch (error) {
        console.error('Error:', error);
        if (chatLoading) {
            chatLoading.style.display = 'none';
        }
        addMessage('Xin lỗi, không thể kết nối đến server. Vui lòng thử lại sau.', 'ai');
    } finally {
        // Re-enable input
        if (chatInput) chatInput.disabled = false;
        if (sendBtn) sendBtn.disabled = false;
        if (chatInput) chatInput.focus();
    }
}

// Add message to chat
function addMessage(text, role) {
    const chatMessages = document.getElementById('chat-messages');
    if (!chatMessages) return;
    
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${role}-message`;
    
    const avatar = document.createElement('div');
    avatar.className = 'message-avatar';
    avatar.innerHTML = role === 'user' ? '<i class="fas fa-user"></i>' : '<i class="fas fa-robot"></i>';
    
    const content = document.createElement('div');
    content.className = 'message-content';
    
    // Format message (preserve line breaks)
    const formattedText = text.replace(/\n/g, '<br>');
    content.innerHTML = `<p>${formattedText}</p>`;
    
    messageDiv.appendChild(avatar);
    messageDiv.appendChild(content);
    chatMessages.appendChild(messageDiv);
    
    // Scroll to bottom
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// Handle input key press
function handleInputKeyPress(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendCurrentMessage();
    }
}

// Send current message from input
function sendCurrentMessage() {
    const chatInput = document.getElementById('chat-input');
    if (!chatInput) return;
    
    const message = chatInput.value.trim();
    if (message) {
        sendMessage(message);
    }
}

// Update loading steps
function updateLoadingStep(stepNum, status) {
    const step = document.getElementById(`step-${stepNum}`);
    if (!step) return;
    
    step.classList.remove('active', 'completed');
    if (status === 'active') {
        step.classList.add('active');
        step.querySelector('i').className = 'fas fa-spinner fa-spin';
    } else if (status === 'completed') {
        step.classList.add('completed');
        step.querySelector('i').className = 'fas fa-check-circle';
    }
}

// Update loading message
function updateLoadingMessage(message) {
    const loadingMsg = document.getElementById('loading-message');
    if (loadingMsg) {
        loadingMsg.textContent = message;
    }
}

// Auto-start Streamlit server
async function autoStartStreamlit() {
    const statusText = document.getElementById('streamlit-status');
    const fallback = document.getElementById('streamlit-fallback');
    const loading = document.getElementById('streamlit-loading');
    const iframe = document.getElementById('streamlit-iframe');
    
    if (!statusText || !fallback || !loading || !iframe) return false;
    
    // Show loading, hide iframe
    loading.style.display = 'flex';
    iframe.style.display = 'none';
    
    statusText.textContent = 'Đang kiểm tra server...';
    statusText.style.color = '#6c757d';
    
    // Step 1: Check server
    updateLoadingStep(1, 'active');
    updateLoadingMessage('Đang kiểm tra Streamlit server...');
    
    try {
        // Kiểm tra và tự động start Streamlit
        const response = await fetch('../api/start_streamlit.php', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                action: 'check_and_start'
            })
        });
        
        const data = await response.json();
        
        updateLoadingStep(1, 'completed');
        
        if (data.running || data.success) {
            // Step 2: Server starting
            updateLoadingStep(2, 'active');
            updateLoadingMessage('Server đang khởi động, vui lòng đợi...');
            
            // Đợi server khởi động hoàn toàn
            setTimeout(() => {
                updateLoadingStep(2, 'completed');
                updateLoadingStep(3, 'active');
                updateLoadingMessage('Đang kết nối với chatbot...');
                
                statusText.textContent = 'Đang hoạt động';
                statusText.style.color = '#10b981';
                fallback.style.display = 'none';
                
                // Hide suggestions, show iframe
                const suggestionsPanel = document.getElementById('quick-suggestions-panel');
                if (suggestionsPanel) suggestionsPanel.style.display = 'none';
                
                // Reload iframe để load Streamlit
                iframe.src = iframe.src;
            }, 2000);
            
            return true;
        } else {
            // Nếu không thể start tự động, hiển thị suggestions thay vì fallback
            updateLoadingStep(2, 'active');
            updateLoadingMessage('Không thể tự động khởi động server...');
            
            setTimeout(() => {
                loading.style.display = 'none';
                statusText.textContent = 'Sử dụng gợi ý bên dưới';
                statusText.style.color = '#6c757d';
                fallback.style.display = 'none';
                
                // Show suggestions panel
                const suggestionsPanel = document.getElementById('quick-suggestions-panel');
                if (suggestionsPanel) suggestionsPanel.style.display = 'flex';
            }, 2000);
            
            return false;
        }
    } catch (error) {
        console.error('Error starting Streamlit:', error);
        
        loading.style.display = 'none';
        statusText.textContent = 'Sử dụng gợi ý bên dưới';
        statusText.style.color = '#6c757d';
        
        // Show suggestions panel
        const suggestionsPanel = document.getElementById('quick-suggestions-panel');
        if (suggestionsPanel) suggestionsPanel.style.display = 'flex';
        
        // Vẫn thử load iframe (có thể server đã chạy)
        setTimeout(() => {
            checkStreamlitStatus();
        }, 2000);
        return false;
    }
}

// Show manual instructions
function showManualInstructions() {
    const instructions = document.getElementById('manual-instructions');
    if (instructions) {
        instructions.style.display = instructions.style.display === 'none' ? 'block' : 'none';
    }
}

// Reset Chat - Xóa lịch sử và reset cuộc trò chuyện
function resetChat() {
    const chatMessages = document.getElementById('chat-messages');
    const quickSuggestions = document.getElementById('quick-suggestions');
    const chatInput = document.getElementById('chat-input');
    
    // Xác nhận với người dùng
    if (!confirm('Bạn có chắc chắn muốn reset cuộc trò chuyện? Tất cả lịch sử sẽ bị xóa.')) {
        return;
    }
    
    // Xóa lịch sử conversation
    conversationHistory = [];
    
    // Xóa tất cả messages (giữ lại welcome message)
    if (chatMessages) {
        // Giữ lại welcome message đầu tiên
        const welcomeMessage = chatMessages.querySelector('.ai-message');
        chatMessages.innerHTML = '';
        
        // Thêm lại welcome message
        if (welcomeMessage) {
            chatMessages.appendChild(welcomeMessage);
        } else {
            // Tạo welcome message nếu không có
            const welcomeDiv = document.createElement('div');
            welcomeDiv.className = 'message ai-message';
            welcomeDiv.innerHTML = `
                <div class="message-avatar">
                    <i class="fas fa-robot"></i>
                </div>
                <div class="message-content">
                    <p>Xin chào! Tôi là AI trợ lý của bạn. Tôi có thể trả lời các câu hỏi về:</p>
                    <ul style="margin: 8px 0 0 0; padding-left: 20px; font-size: 12px;">
                        <li>12 bước pipeline đối chiếu</li>
                        <li>KPI và metrics (precision, recall, F1-score)</li>
                        <li>Các loại giao dịch và trạng thái</li>
                        <li>Dữ liệu trong hệ thống</li>
                    </ul>
                    <p style="margin-top: 8px; font-size: 11px; color: #6c757d;">Chọn một câu hỏi gợi ý bên dưới hoặc gõ câu hỏi của bạn!</p>
                </div>
            `;
            chatMessages.appendChild(welcomeDiv);
        }
    }
    
    // Hiển thị lại quick suggestions
    if (quickSuggestions) {
        quickSuggestions.style.display = 'block';
    }
    
    // Clear input
    if (chatInput) {
        chatInput.value = '';
        chatInput.disabled = false;
    }
    
    // Enable send button
    const sendBtn = document.getElementById('chat-send-btn');
    if (sendBtn) {
        sendBtn.disabled = false;
    }
    
    // Hide loading
    const chatLoading = document.getElementById('chat-loading');
    if (chatLoading) {
        chatLoading.style.display = 'none';
    }
    
    // Scroll to top
    if (chatMessages) {
        chatMessages.scrollTop = 0;
    }
    
    // Focus vào input
    if (chatInput) {
        setTimeout(() => {
            chatInput.focus();
        }, 100);
    }
}

// Toggle Chat Widget
function toggleChatWidget() {
    const panel = document.getElementById('chat-widget-panel');
    const icon = document.getElementById('chat-icon');
    const chatInput = document.getElementById('chat-input');
    
    if (!panel || !icon) return;
    
    if (panel.classList.contains('open')) {
        // Đóng widget
        panel.classList.remove('open');
        icon.className = 'fas fa-robot';
    } else {
        // Mở widget
        panel.classList.add('open');
        icon.className = 'fas fa-times';
        
        // Focus vào input
        setTimeout(() => {
            if (chatInput) {
                chatInput.focus();
            }
        }, 100);
    }
}

// Initialize
document.addEventListener('DOMContentLoaded', function() {
    // Đóng widget khi click bên ngoài
    document.addEventListener('click', function(event) {
        const container = document.getElementById('chat-widget-container');
        const panel = document.getElementById('chat-widget-panel');
        
        if (panel && panel.classList.contains('open')) {
            if (!container.contains(event.target)) {
                toggleChatWidget();
            }
        }
    });
    
    // Update status when widget opens
    const panel = document.getElementById('chat-widget-panel');
    const statusText = document.getElementById('streamlit-status');
    
    if (statusText) {
        statusText.textContent = 'Sẵn sàng';
        statusText.style.color = '#10b981';
    }
});
</script>
<?php endif; ?>

