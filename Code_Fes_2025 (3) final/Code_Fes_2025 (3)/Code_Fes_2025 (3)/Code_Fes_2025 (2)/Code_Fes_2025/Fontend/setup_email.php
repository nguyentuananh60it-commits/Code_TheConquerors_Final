<?php
session_start();

$message = '';
$messageType = '';
$testResult = '';

// Xử lý form cấu hình
if ($_SERVER["REQUEST_METHOD"] == "POST") {
    if (isset($_POST['action']) && $_POST['action'] == 'configure') {
        $smtpUsername = $_POST['smtp_username'];
        $smtpPassword = $_POST['smtp_password'];
        $fromName = $_POST['from_name'];
        
        // Đọc file email_config.php
        $configFile = __DIR__ . '/email_config.php';
        $content = file_get_contents($configFile);
        
        // Thay thế các giá trị
        $content = preg_replace(
            "/define\('SMTP_USERNAME', '.*?'\);/",
            "define('SMTP_USERNAME', '$smtpUsername');",
            $content
        );
        
        $content = preg_replace(
            "/define\('SMTP_PASSWORD', '.*?'\);/",
            "define('SMTP_PASSWORD', '$smtpPassword');",
            $content
        );
        
        $content = preg_replace(
            "/define\('FROM_EMAIL', '.*?'\);/",
            "define('FROM_EMAIL', '$smtpUsername');",
            $content
        );
        
        $content = preg_replace(
            "/define\('FROM_NAME', '.*?'\);/",
            "define('FROM_NAME', '$fromName');",
            $content
        );
        
        // Lưu file
        if (file_put_contents($configFile, $content)) {
            $message = 'Cấu hình email đã được lưu thành công!';
            $messageType = 'success';
        } else {
            $message = 'Không thể lưu cấu hình. Vui lòng kiểm tra quyền ghi file.';
            $messageType = 'error';
        }
    } elseif (isset($_POST['action']) && $_POST['action'] == 'test') {
        // Test gửi email
        require_once 'email_config.php';
        
        $testEmail = $_POST['test_email'];
        $result = sendOTPEmail($testEmail, '123456', 'Test User');
        
        if ($result['success']) {
            $testResult = '<div class="alert success"><i class="fas fa-check-circle"></i> ' . $result['message'] . '</div>';
        } else {
            $testResult = '<div class="alert error"><i class="fas fa-exclamation-circle"></i> ' . $result['message'] . '</div>';
        }
    }
}

// Đọc cấu hình hiện tại
require_once 'email_config.php';
$isConfigured = isEmailConfigured();
?>

<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cấu hình Email - The Conquerors</title>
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
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            padding: 40px;
            margin-bottom: 30px;
            animation: slideIn 0.5s ease;
        }
        
        @keyframes slideIn {
            from {
                opacity: 0;
                transform: translateY(-30px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }
        
        .header {
            text-align: center;
            margin-bottom: 40px;
        }
        
        .header-icon {
            width: 80px;
            height: 80px;
            margin: 0 auto 20px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-size: 36px;
        }
        
        h1 {
            color: #2c3e50;
            margin-bottom: 10px;
        }
        
        .subtitle {
            color: #6c757d;
            font-size: 14px;
        }
        
        .alert {
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        
        .alert.success {
            background: #d1fae5;
            color: #065f46;
            border-left: 4px solid #10b981;
        }
        
        .alert.error {
            background: #fee2e2;
            color: #991b1b;
            border-left: 4px solid #ef4444;
        }
        
        .alert.info {
            background: #dbeafe;
            color: #1e40af;
            border-left: 4px solid #3b82f6;
        }
        
        .alert.warning {
            background: #fef3c7;
            color: #92400e;
            border-left: 4px solid #f59e0b;
        }
        
        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 14px;
            font-weight: 600;
        }
        
        .status-badge.configured {
            background: #d1fae5;
            color: #065f46;
        }
        
        .status-badge.not-configured {
            background: #fee2e2;
            color: #991b1b;
        }
        
        .form-group {
            margin-bottom: 20px;
        }
        
        label {
            display: block;
            margin-bottom: 8px;
            color: #495057;
            font-weight: 500;
            font-size: 14px;
        }
        
        .input-group {
            position: relative;
        }
        
        .input-icon {
            position: absolute;
            left: 15px;
            top: 50%;
            transform: translateY(-50%);
            color: #6c757d;
        }
        
        input[type="text"],
        input[type="email"],
        input[type="password"] {
            width: 100%;
            padding: 12px 15px 12px 45px;
            border: 2px solid #e9ecef;
            border-radius: 8px;
            font-size: 14px;
            transition: all 0.3s ease;
        }
        
        input:focus {
            outline: none;
            border-color: #667eea;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }
        
        .btn {
            padding: 12px 24px;
            border: none;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            display: inline-flex;
            align-items: center;
            gap: 8px;
        }
        
        .btn-primary {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }
        
        .btn-primary:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(102, 126, 234, 0.4);
        }
        
        .btn-success {
            background: linear-gradient(135deg, #10b981 0%, #059669 100%);
            color: white;
        }
        
        .btn-success:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(16, 185, 129, 0.4);
        }
        
        .btn-secondary {
            background: #6c757d;
            color: white;
        }
        
        .btn-secondary:hover {
            background: #5a6268;
        }
        
        .instructions {
            background: #f8f9fa;
            border-left: 4px solid #667eea;
            padding: 20px;
            border-radius: 8px;
            margin-bottom: 30px;
        }
        
        .instructions h3 {
            color: #2c3e50;
            margin-bottom: 15px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        
        .instructions ol {
            margin-left: 20px;
            line-height: 1.8;
        }
        
        .instructions li {
            margin-bottom: 10px;
        }
        
        .instructions code {
            background: #e9ecef;
            padding: 2px 6px;
            border-radius: 4px;
            font-family: 'Courier New', monospace;
            color: #e83e8c;
        }
        
        .instructions a {
            color: #667eea;
            text-decoration: none;
            font-weight: 600;
        }
        
        .instructions a:hover {
            text-decoration: underline;
        }
        
        .divider {
            height: 1px;
            background: #e9ecef;
            margin: 30px 0;
        }
        
        .footer-links {
            text-align: center;
            margin-top: 30px;
        }
        
        .footer-links a {
            color: white;
            text-decoration: none;
            margin: 0 15px;
            font-weight: 500;
        }
        
        .footer-links a:hover {
            text-decoration: underline;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="card">
            <div class="header">
                <div class="header-icon">
                    <i class="fas fa-envelope"></i>
                </div>
                <h1>Cấu hình Email</h1>
                <p class="subtitle">Thiết lập gửi email OTP qua Gmail</p>
                <div style="margin-top: 15px;">
                    <?php if ($isConfigured): ?>
                        <span class="status-badge configured">
                            <i class="fas fa-check-circle"></i>
                            Đã cấu hình
                        </span>
                    <?php else: ?>
                        <span class="status-badge not-configured">
                            <i class="fas fa-exclamation-circle"></i>
                            Chưa cấu hình
                        </span>
                    <?php endif; ?>
                </div>
            </div>
            
            <?php if (!empty($message)): ?>
                <div class="alert <?php echo $messageType; ?>">
                    <i class="fas fa-<?php echo $messageType == 'success' ? 'check-circle' : 'exclamation-circle'; ?>"></i>
                    <span><?php echo $message; ?></span>
                </div>
            <?php endif; ?>
            
            <!-- Hướng dẫn -->
            <div class="instructions">
                <h3><i class="fas fa-book"></i> Hướng dẫn cấu hình Gmail</h3>
                <ol>
                    <li>
                        <strong>Bật xác minh 2 bước:</strong><br>
                        Truy cập <a href="https://myaccount.google.com/security" target="_blank">https://myaccount.google.com/security</a><br>
                        Tìm "2-Step Verification" và bật nó
                    </li>
                    <li>
                        <strong>Tạo App Password (Mật khẩu ứng dụng):</strong><br>
                        Truy cập <a href="https://myaccount.google.com/apppasswords" target="_blank">https://myaccount.google.com/apppasswords</a><br>
                        Chọn "Mail" và "Other (Custom name)"<br>
                        Nhập tên: <code>The Conquerors</code><br>
                        Nhấn "Generate" và copy mật khẩu 16 ký tự
                    </li>
                    <li>
                        <strong>Điền thông tin vào form bên dưới</strong>
                    </li>
                </ol>
            </div>
            
            <!-- Form cấu hình -->
            <form method="POST" action="">
                <input type="hidden" name="action" value="configure">
                
                <div class="form-group">
                    <label for="smtp_username">Email Gmail của bạn</label>
                    <div class="input-group">
                        <i class="fas fa-envelope input-icon"></i>
                        <input type="email" id="smtp_username" name="smtp_username" 
                               value="<?php echo SMTP_USERNAME; ?>" 
                               placeholder="your-email@gmail.com" required>
                    </div>
                </div>
                
                <div class="form-group">
                    <label for="smtp_password">App Password (16 ký tự)</label>
                    <div class="input-group">
                        <i class="fas fa-key input-icon"></i>
                        <input type="password" id="smtp_password" name="smtp_password" 
                               value="<?php echo SMTP_PASSWORD; ?>" 
                               placeholder="xxxx xxxx xxxx xxxx" required>
                    </div>
                    <small style="color: #6c757d;">Không phải mật khẩu Gmail thông thường, mà là App Password từ bước 2</small>
                </div>
                
                <div class="form-group">
                    <label for="from_name">Tên hiển thị khi gửi email</label>
                    <div class="input-group">
                        <i class="fas fa-user input-icon"></i>
                        <input type="text" id="from_name" name="from_name" 
                               value="<?php echo FROM_NAME; ?>" 
                               placeholder="The Conquerors" required>
                    </div>
                </div>
                
                <button type="submit" class="btn btn-primary">
                    <i class="fas fa-save"></i>
                    Lưu cấu hình
                </button>
            </form>
            
            <?php if ($isConfigured): ?>
            <div class="divider"></div>
            
            <!-- Test email -->
            <h3 style="margin-bottom: 20px;"><i class="fas fa-paper-plane"></i> Test gửi email</h3>
            
            <?php echo $testResult; ?>
            
            <form method="POST" action="">
                <input type="hidden" name="action" value="test">
                
                <div class="form-group">
                    <label for="test_email">Email nhận test</label>
                    <div class="input-group">
                        <i class="fas fa-envelope input-icon"></i>
                        <input type="email" id="test_email" name="test_email" 
                               placeholder="test@example.com" required>
                    </div>
                </div>
                
                <button type="submit" class="btn btn-success">
                    <i class="fas fa-paper-plane"></i>
                    Gửi email test
                </button>
            </form>
            <?php endif; ?>
        </div>
        
        <div class="footer-links">
            <a href="login.php"><i class="fas fa-arrow-left"></i> Quay lại đăng nhập</a>
            <a href="forgot_password.php"><i class="fas fa-key"></i> Quên mật khẩu</a>
        </div>
    </div>
</body>
</html>

