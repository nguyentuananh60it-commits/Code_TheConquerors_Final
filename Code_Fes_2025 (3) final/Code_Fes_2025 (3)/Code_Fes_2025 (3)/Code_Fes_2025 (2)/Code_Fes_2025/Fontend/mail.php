<?php
use PHPMailer\PHPMailer\PHPMailer;
use PHPMailer\PHPMailer\Exception;

require_once __DIR__ . '/vendor/phpmailer/phpmailer/src/Exception.php';
require_once __DIR__ . '/vendor/phpmailer/phpmailer/src/PHPMailer.php';
require_once __DIR__ . '/vendor/phpmailer/phpmailer/src/SMTP.php';

// Cấu hình SMTP - thay đổi thông tin cho phù hợp
function sendResetEmail($toEmail, $resetLink) {
    $mail = new PHPMailer(true);
    
    try {
        // Cấu hình server
        $mail->isSMTP();
        $mail->Host = 'smtp.gmail.com';  // Gmail SMTP server
        $mail->SMTPAuth = true;
        $mail->Username = 'your.email@gmail.com'; // Gmail address
        $mail->Password = 'your-app-specific-password'; // Gmail App Password
        $mail->SMTPSecure = PHPMailer::ENCRYPTION_STARTTLS;
        $mail->Port = 587;
        $mail->CharSet = 'UTF-8';

        // Người nhận
        $mail->setFrom('your.email@gmail.com', 'The Conquerors System');
        $mail->addAddress($toEmail);

        // Nội dung
        $mail->isHTML(true);
        $mail->Subject = 'Yêu cầu đặt lại mật khẩu';
        $mail->Body = '
            <h2>Yêu cầu đặt lại mật khẩu</h2>
            <p>Bạn đã yêu cầu đặt lại mật khẩu cho tài khoản của mình.</p>
            <p>Click vào link bên dưới để đặt lại mật khẩu:</p>
            <p><a href="' . $resetLink . '">' . $resetLink . '</a></p>
            <p>Link này sẽ hết hạn sau 1 giờ.</p>
            <p>Nếu bạn không yêu cầu đặt lại mật khẩu, vui lòng bỏ qua email này.</p>
        ';

        $mail->send();
        return true;
    } catch (Exception $e) {
        error_log('Mail send error: ' . $e->getMessage());
        return false;
    }
}