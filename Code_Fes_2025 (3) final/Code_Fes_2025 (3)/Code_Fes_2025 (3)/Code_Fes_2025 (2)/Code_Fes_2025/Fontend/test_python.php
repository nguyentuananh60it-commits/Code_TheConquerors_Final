<?php
/**
 * Test Python Integration
 * Kiểm tra xem Python có hoạt động không
 */
?>
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Test Python Integration</title>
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
            max-width: 900px;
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
        
        .btn {
            padding: 12px 24px;
            border: none;
            border-radius: 8px;
            font-size: 15px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
            margin: 5px;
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
        
        .result {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 8px;
            margin-top: 20px;
            font-family: 'Courier New', monospace;
            white-space: pre-wrap;
            max-height: 400px;
            overflow-y: auto;
        }
        
        .success {
            color: #10b981;
        }
        
        .error {
            color: #ef4444;
        }
        
        .info {
            background: #e0f2fe;
            padding: 15px;
            border-radius: 8px;
            margin: 15px 0;
            border-left: 4px solid #0284c7;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="card">
            <h1><i class="fas fa-flask"></i> Test Python Integration</h1>
            
            <div class="info">
                <strong>Mục đích:</strong> Kiểm tra xem Python có được cài đặt và hoạt động đúng không.
            </div>
            
            <button class="btn btn-primary" onclick="testPython()">
                <i class="fas fa-play"></i> Test Python Version
            </button>
            
            <button class="btn btn-success" onclick="testPipeline()">
                <i class="fas fa-rocket"></i> Test Run Pipeline
            </button>
            
            <button class="btn btn-primary" onclick="checkFiles()">
                <i class="fas fa-folder"></i> Check Files
            </button>
            
            <div id="result" class="result" style="display: none;"></div>
        </div>
    </div>
    
    <script>
        async function testPython() {
            const resultDiv = document.getElementById('result');
            resultDiv.style.display = 'block';
            resultDiv.innerHTML = '⏳ Đang kiểm tra Python...';
            
            try {
                const response = await fetch('api/test_python.php', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        action: 'test_python'
                    })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    resultDiv.innerHTML = `<span class="success">✅ Python đã được cài đặt!</span>\n\n${data.output}`;
                } else {
                    resultDiv.innerHTML = `<span class="error">❌ Lỗi:</span>\n\n${data.error}`;
                }
            } catch (error) {
                resultDiv.innerHTML = `<span class="error">❌ Lỗi kết nối:</span>\n\n${error.message}`;
            }
        }
        
        async function testPipeline() {
            const resultDiv = document.getElementById('result');
            resultDiv.style.display = 'block';
            resultDiv.innerHTML = '⏳ Đang chạy pipeline test...';
            
            try {
                const response = await fetch('api/test_python.php', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        action: 'test_pipeline'
                    })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    resultDiv.innerHTML = `<span class="success">✅ Pipeline chạy thành công!</span>\n\n${data.output}`;
                } else {
                    resultDiv.innerHTML = `<span class="error">❌ Lỗi:</span>\n\n${data.error}\n\n${data.output || ''}`;
                }
            } catch (error) {
                resultDiv.innerHTML = `<span class="error">❌ Lỗi kết nối:</span>\n\n${error.message}`;
            }
        }
        
        async function checkFiles() {
            const resultDiv = document.getElementById('result');
            resultDiv.style.display = 'block';
            resultDiv.innerHTML = '⏳ Đang kiểm tra files...';
            
            try {
                const response = await fetch('api/test_python.php', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        action: 'check_files'
                    })
                });
                
                const data = await response.json();
                
                let output = '<strong>📁 Cấu trúc thư mục:</strong>\n\n';
                output += `Python Dir: ${data.python_dir}\n`;
                output += `Data Dir: ${data.data_dir}\n`;
                output += `Output Dir: ${data.output_dir}\n\n`;
                
                output += '<strong>📄 Input Files:</strong>\n';
                data.input_files.forEach(file => {
                    output += `${file.exists ? '✅' : '❌'} ${file.name}\n`;
                });
                
                output += '\n<strong>📊 Output Files:</strong>\n';
                data.output_files.forEach(file => {
                    output += `${file.exists ? '✅' : '❌'} ${file.name}\n`;
                });
                
                resultDiv.innerHTML = output;
            } catch (error) {
                resultDiv.innerHTML = `<span class="error">❌ Lỗi kết nối:</span>\n\n${error.message}`;
            }
        }
    </script>
</body>
</html>

