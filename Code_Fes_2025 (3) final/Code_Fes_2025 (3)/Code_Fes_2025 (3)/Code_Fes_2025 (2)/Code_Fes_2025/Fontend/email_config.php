<?php
/**
 * Cấu hình Email - PHPMailer với Gmail
 * 
 * HƯỚNG DẪN CẤU HÌNH GMAIL:
 * 
 * 1. Bật xác minh 2 bước cho tài khoản Gmail của bạn:
 *    - Vào: https://myaccount.google.com/security
 *    - Tìm "2-Step Verification" và bật nó
 * 
 * 2. Tạo App Password (Mật khẩu ứng dụng):
 *    - Vào: https://myaccount.google.com/apppasswords
 *    - Chọn "Mail" và "Other (Custom name)"
 *    - Nhập tên: "PHP Mailer" hoặc "The Conquerors"
 *    - Nhấn "Generate"
 *    - Copy mật khẩu 16 ký tự (không có khoảng trắng)
 * 
 * 3. Điền thông tin vào file này:
 *    - SMTP_USERNAME: Email Gmail của bạn
 *    - SMTP_PASSWORD: App Password vừa tạo (16 ký tự)
 *    - FROM_EMAIL: Email Gmail của bạn
 *    - FROM_NAME: Tên hiển thị khi gửi email
 */

// ==================== CẤU HÌNH EMAIL ====================

// Thông tin Gmail của bạn
define('SMTP_HOST', 'smtp.gmail.com');
define('SMTP_PORT', 587); // Hoặc 465 cho SSL
define('SMTP_SECURE', 'tls'); // 'tls' hoặc 'ssl'

// ⚠️ QUAN TRỌNG: Thay đổi thông tin này
define('SMTP_USERNAME', 'your-email@gmail.com'); // Email Gmail của bạn
define('SMTP_PASSWORD', 'your-app-password-here'); // App Password (16 ký tự)

// Thông tin người gửi
define('FROM_EMAIL', 'your-email@gmail.com'); // Email Gmail của bạn
define('FROM_NAME', 'The Conquerors - Smart Bank Reconcile'); // Tên hiển thị

// Cấu hình khác
define('SMTP_DEBUG', 0); // 0 = tắt debug, 2 = bật debug chi tiết
define('CHARSET', 'UTF-8');

// ==================== KIỂM TRA CẤU HÌNH ====================

function isEmailConfigured() {
    return SMTP_USERNAME !== 'your-email@gmail.com' && 
           SMTP_PASSWORD !== 'your-app-password-here';
}

// ==================== HÀM GỬI EMAIL ====================

/**
 * Gửi email sử dụng PHPMailer
 * 
 * @param string $to Email người nhận
 * @param string $subject Tiêu đề email
 * @param string $body Nội dung email (HTML)
 * @param string $altBody Nội dung email (Plain text)
 * @return array ['success' => bool, 'message' => string]
 */
function sendEmail($to, $subject, $body, $altBody = '') {
    // Kiểm tra xem đã cấu hình email chưa
    if (!isEmailConfigured()) {
        return [
            'success' => false,
            'message' => 'Email chưa được cấu hình. Vui lòng cập nhật file email_config.php'
        ];
    }

    // Kiểm tra xem PHPMailer đã được cài đặt chưa
    $autoloadPath = __DIR__ . '/vendor/autoload.php';
    if (!file_exists($autoloadPath)) {
        return [
            'success' => false,
            'message' => 'PHPMailer chưa được cài đặt. Vui lòng chạy: composer require phpmailer/phpmailer'
        ];
    }

    require_once $autoloadPath;

    try {
        $mail = new PHPMailer\PHPMailer\PHPMailer(true);

        // Cấu hình SMTP
        $mail->isSMTP();
        $mail->Host       = SMTP_HOST;
        $mail->SMTPAuth   = true;
        $mail->Username   = SMTP_USERNAME;
        $mail->Password   = SMTP_PASSWORD;
        $mail->SMTPSecure = SMTP_SECURE;
        $mail->Port       = SMTP_PORT;
        $mail->CharSet    = CHARSET;

        // Debug (nếu cần)
        $mail->SMTPDebug = SMTP_DEBUG;

        // Người gửi
        $mail->setFrom(FROM_EMAIL, FROM_NAME);

        // Người nhận
        $mail->addAddress($to);

        // Nội dung email
        $mail->isHTML(true);
        $mail->Subject = $subject;
        $mail->Body    = $body;
        $mail->AltBody = $altBody ?: strip_tags($body);

        // Gửi email
        $mail->send();

        return [
            'success' => true,
            'message' => 'Email đã được gửi thành công!'
        ];

    } catch (Exception $e) {
        return [
            'success' => false,
            'message' => "Không thể gửi email. Lỗi: " . (isset($mail) ? $mail->ErrorInfo : $e->getMessage())
        ];
    }
}

/**
 * Gửi OTP qua email
 * 
 * @param string $to Email người nhận
 * @param string $otp Mã OTP
 * @param string $username Tên đăng nhập
 * @return array ['success' => bool, 'message' => string]
 */
function sendOTPEmail($to, $otp, $username) {
    $subject = 'Mã xác nhận đặt lại mật khẩu - The Conquerors';
    
    $body = '
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <style>
            body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
            .container { max-width: 600px; margin: 0 auto; padding: 20px; }
            .header { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }
            .content { background: #f9fafb; padding: 30px; border-radius: 0 0 10px 10px; }
            .otp-box { background: white; border: 2px dashed #667eea; padding: 20px; text-align: center; margin: 20px 0; border-radius: 8px; }
            .otp-code { font-size: 36px; font-weight: bold; color: #667eea; letter-spacing: 8px; }
            .footer { text-align: center; margin-top: 20px; color: #6b7280; font-size: 12px; }
            .warning { background: #fef3c7; border-left: 4px solid #f59e0b; padding: 15px; margin: 20px 0; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🔐 Đặt lại mật khẩu</h1>
                <p>The Conquerors - Smart Bank Reconcile AI</p>
            </div>
            <div class="content">
                <p>Xin chào <strong>' . htmlspecialchars($username) . '</strong>,</p>
                <p>Bạn đã yêu cầu đặt lại mật khẩu cho tài khoản của mình. Vui lòng sử dụng mã OTP bên dưới để tiếp tục:</p>
                
                <div class="otp-box">
                    <div style="color: #6b7280; font-size: 14px; margin-bottom: 10px;">MÃ XÁC NHẬN CỦA BẠN</div>
                    <div class="otp-code">' . $otp . '</div>
                    <div style="color: #6b7280; font-size: 12px; margin-top: 10px;">Mã có hiệu lực trong 5 phút</div>
                </div>
                
                <div class="warning">
                    <strong>⚠️ Lưu ý bảo mật:</strong>
                    <ul style="margin: 10px 0 0 0; padding-left: 20px;">
                        <li>Không chia sẻ mã này với bất kỳ ai</li>
                        <li>Mã chỉ có hiệu lực trong 5 phút</li>
                        <li>Nếu bạn không yêu cầu đặt lại mật khẩu, vui lòng bỏ qua email này</li>
                    </ul>
                </div>
                
                <p>Nếu bạn gặp vấn đề, vui lòng liên hệ với bộ phận hỗ trợ.</p>
                
                <p>Trân trọng,<br><strong>The Conquerors Team</strong></p>
            </div>
            <div class="footer">
                <p>Email này được gửi tự động, vui lòng không trả lời.</p>
                <p>&copy; 2025 The Conquerors. All rights reserved.</p>
            </div>
        </div>
    </body>
    </html>
    ';
    
    $altBody = "Xin chào $username,\n\n"
             . "Mã OTP của bạn là: $otp\n\n"
             . "Mã có hiệu lực trong 5 phút.\n\n"
             . "Trân trọng,\nThe Conquerors Team";
    
    return sendEmail($to, $subject, $body, $altBody);
}

/**
 * Gửi email thông báo đổi mật khẩu thành công
 * 
 * @param string $to Email người nhận
 * @param string $username Tên đăng nhập
 * @return array ['success' => bool, 'message' => string]
 */
function sendPasswordChangedEmail($to, $username) {
    $subject = 'Mật khẩu đã được thay đổi - The Conquerors';
    
    $body = '
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <style>
            body { font-family: Arial, sans-serif; line-height: 1.6; color: #333; }
            .container { max-width: 600px; margin: 0 auto; padding: 20px; }
            .header { background: linear-gradient(135deg, #10b981 0%, #059669 100%); color: white; padding: 30px; text-align: center; border-radius: 10px 10px 0 0; }
            .content { background: #f9fafb; padding: 30px; border-radius: 0 0 10px 10px; }
            .success-box { background: #d1fae5; border-left: 4px solid #10b981; padding: 15px; margin: 20px 0; }
            .footer { text-align: center; margin-top: 20px; color: #6b7280; font-size: 12px; }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>✅ Mật khẩu đã được thay đổi</h1>
                <p>The Conquerors - Smart Bank Reconcile AI</p>
            </div>
            <div class="content">
                <p>Xin chào <strong>' . htmlspecialchars($username) . '</strong>,</p>
                
                <div class="success-box">
                    <strong>✓ Mật khẩu của bạn đã được thay đổi thành công!</strong>
                </div>
                
                <p>Mật khẩu cho tài khoản của bạn đã được cập nhật vào lúc <strong>' . date('d/m/Y H:i:s') . '</strong>.</p>
                
                <p>Nếu bạn không thực hiện thay đổi này, vui lòng liên hệ ngay với bộ phận hỗ trợ để bảo vệ tài khoản của bạn.</p>
                
                <p>Trân trọng,<br><strong>The Conquerors Team</strong></p>
            </div>
            <div class="footer">
                <p>Email này được gửi tự động, vui lòng không trả lời.</p>
                <p>&copy; 2025 The Conquerors. All rights reserved.</p>
            </div>
        </div>
    </body>
    </html>
    ';
    
    $altBody = "Xin chào $username,\n\n"
             . "Mật khẩu của bạn đã được thay đổi thành công vào lúc " . date('d/m/Y H:i:s') . ".\n\n"
             . "Nếu bạn không thực hiện thay đổi này, vui lòng liên hệ ngay với bộ phận hỗ trợ.\n\n"
             . "Trân trọng,\nThe Conquerors Team";
    
    return sendEmail($to, $subject, $body, $altBody);
}
?>

