<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Kiểm Tra Tiến Trình Backend</title>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css">
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 40px 20px;
        }
        
        .container {
            max-width: 1000px;
            margin: 0 auto;
        }
        
        .card {
            background: white;
            border-radius: 16px;
            padding: 30px;
            margin-bottom: 20px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }
        
        h1 {
            color: #2c3e50;
            margin-bottom: 20px;
        }
        
        h2 {
            color: #667eea;
            margin: 20px 0 10px 0;
            padding-bottom: 10px;
            border-bottom: 2px solid #e0e0e0;
        }
        
        .status-box {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin: 15px 0;
            border-left: 4px solid #667eea;
        }
        
        .status-box.success {
            border-left-color: #10b981;
            background: #d1fae5;
        }
        
        .status-box.error {
            border-left-color: #ef4444;
            background: #fee2e2;
        }
        
        .status-box.warning {
            border-left-color: #f59e0b;
            background: #fef3c7;
        }
        
        .progress-bar {
            width: 100%;
            height: 30px;
            background: #e0e0e0;
            border-radius: 15px;
            overflow: hidden;
            margin: 15px 0;
        }
        
        .progress-fill {
            height: 100%;
            background: linear-gradient(135deg, #10b981 0%, #059669 100%);
            transition: width 0.3s ease;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: bold;
        }
        
        .file-list {
            list-style: none;
            padding: 0;
        }
        
        .file-list li {
            padding: 10px;
            margin: 5px 0;
            background: #f8f9fa;
            border-radius: 4px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        
        .file-list li.exists {
            background: #d1fae5;
        }
        
        .file-list li.missing {
            background: #fee2e2;
        }
        
        .btn {
            display: inline-block;
            padding: 12px 24px;
            border-radius: 8px;
            text-decoration: none;
            font-weight: 600;
            margin: 5px;
            transition: all 0.3s;
            border: none;
            cursor: pointer;
            font-size: 14px;
        }
        
        .btn-primary {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }
        
        .btn-success {
            background: linear-gradient(135deg, #10b981 0%, #059669 100%);
            color: white;
        }
        
        .btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(0,0,0,0.3);
        }
        
        code {
            background: #2d3748;
            color: #e2e8f0;
            padding: 2px 6px;
            border-radius: 4px;
            font-family: 'Courier New', monospace;
        }
        
        .timestamp {
            color: #666;
            font-size: 12px;
            margin-top: 10px;
        }
        
        pre {
            background: #2d3748;
            color: #e2e8f0;
            padding: 15px;
            border-radius: 8px;
            overflow-x: auto;
            font-size: 12px;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="card">
            <h1><i class="fas fa-tasks"></i> Kiểm Tra Tiến Trình Backend</h1>
            <p style="color: #666;">Xem Python backend đang chạy đến bước nào</p>
            
            <div style="margin: 20px 0;">
                <button onclick="checkProgress()" class="btn btn-primary">
                    <i class="fas fa-sync"></i> Refresh
                </button>
                <a href="page/upload.php" class="btn btn-success">
                    <i class="fas fa-upload"></i> Đến Upload
                </a>
                <a href="page/report.php" class="btn btn-success">
                    <i class="fas fa-chart-bar"></i> Đến Báo cáo
                </a>
            </div>
        </div>
        
        <div class="card">
            <h2><i class="fas fa-spinner"></i> Tiến Trình Hiện Tại</h2>
            <div id="progressInfo">Đang tải...</div>
        </div>
        
        <div class="card">
            <h2><i class="fas fa-folder"></i> File Output</h2>
            <div id="filesInfo">Đang tải...</div>
        </div>
        
        <div class="card">
            <h2><i class="fas fa-file-alt"></i> Log Mới Nhất</h2>
            <div id="logInfo">Đang tải...</div>
        </div>
    </div>
    
    <script>
        async function checkProgress() {
            try {
                const response = await fetch('api/check_backend_progress.php');
                const data = await response.json();
                
                // Hiển thị progress
                displayProgress(data.progress);
                
                // Hiển thị files
                displayFiles(data.files);
                
                // Hiển thị log
                displayLog(data.log);
                
            } catch (error) {
                console.error('Error:', error);
                document.getElementById('progressInfo').innerHTML = `
                    <div class="status-box error">
                        <strong>❌ Lỗi:</strong> ${error.message}
                    </div>
                `;
            }
        }
        
        function displayProgress(progress) {
            const container = document.getElementById('progressInfo');
            
            if (!progress || !progress.exists) {
                container.innerHTML = `
                    <div class="status-box warning">
                        <strong>⚠️ Chưa có tiến trình</strong><br>
                        File progress.json không tồn tại. Hãy chạy pipeline từ trang Upload.
                    </div>
                `;
                return;
            }
            
            const percent = progress.data.progress || 0;
            const statusClass = percent >= 100 ? 'success' : '';
            
            container.innerHTML = `
                <div class="status-box ${statusClass}">
                    <strong>Bước ${progress.data.step}/${progress.data.total_steps}:</strong> ${progress.data.message}<br>
                    <div class="progress-bar">
                        <div class="progress-fill" style="width: ${percent}%">
                            ${percent.toFixed(1)}%
                        </div>
                    </div>
                    <div class="timestamp">
                        <i class="fas fa-clock"></i> ${progress.data.timestamp}
                    </div>
                </div>
            `;
        }
        
        function displayFiles(files) {
            const container = document.getElementById('filesInfo');
            
            if (!files || files.length === 0) {
                container.innerHTML = `
                    <div class="status-box warning">
                        <strong>⚠️ Chưa có file output</strong>
                    </div>
                `;
                return;
            }
            
            let html = '<ul class="file-list">';
            files.forEach(file => {
                const icon = file.exists ? '✅' : '❌';
                const className = file.exists ? 'exists' : 'missing';
                const size = file.size ? `(${formatBytes(file.size)})` : '';
                html += `
                    <li class="${className}">
                        <span>${icon}</span>
                        <strong>${file.name}</strong>
                        <span style="color: #666;">${size}</span>
                    </li>
                `;
            });
            html += '</ul>';
            
            container.innerHTML = html;
        }
        
        function displayLog(log) {
            const container = document.getElementById('logInfo');
            
            if (!log || !log.exists) {
                container.innerHTML = `
                    <div class="status-box warning">
                        <strong>⚠️ Chưa có log</strong>
                    </div>
                `;
                return;
            }
            
            container.innerHTML = `
                <div class="status-box">
                    <strong>File:</strong> <code>${log.file}</code><br>
                    <strong>Kích thước:</strong> ${formatBytes(log.size)}
                </div>
                <pre>${log.content}</pre>
            `;
        }
        
        function formatBytes(bytes) {
            if (bytes === 0) return '0 Bytes';
            const k = 1024;
            const sizes = ['Bytes', 'KB', 'MB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
        }
        
        // Auto refresh mỗi 2 giây
        setInterval(checkProgress, 2000);
        
        // Load lần đầu
        checkProgress();
    </script>
</body>
</html>

