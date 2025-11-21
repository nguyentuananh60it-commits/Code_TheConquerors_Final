<?php
session_start();
require_once __DIR__ . '/db.php';

$error = '';
$success = '';

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $email = isset($_POST['email']) ? trim($_POST['email']) : '';
    
    if (!filter_var($email, FILTER_VALIDATE_EMAIL)) {
        $error = 'Vui lòng nhập một địa chỉ email hợp lệ.';
    } else {
        try {
            $pdo = connectDB();
            
            // Check if email exists
            $stmt = $pdo->prepare('SELECT id, username, email FROM users WHERE email = :email LIMIT 1');
            $stmt->execute([':email' => $email]);
            $user = $stmt->fetch();
            
            if ($user) {
                // Generate OTP
                $otp = sprintf("%06d", random_int(0, 999999));
                $expires = date('Y-m-d H:i:s', strtotime('+5 minutes'));
                
                // Save OTP
                $stmt = $pdo->prepare('UPDATE users SET reset_token = :otp, reset_token_expires = :expires WHERE id = :id');
                $stmt->execute([
                    ':otp' => password_hash($otp, PASSWORD_DEFAULT),
                    ':expires' => $expires,
                    ':id' => $user['id']
                ]);
                
                // DEBUG MODE: Hiển thị OTP trực tiếp (chỉ dùng cho test)
                $_SESSION['reset_email'] = $email;
                $success = sprintf('
                    <div style="text-align: center; padding: 20px; background: #f8fafc; border-radius: 8px; margin-bottom: 20px;">
                        <div style="font-size: 16px; color: #047857; margin-bottom: 10px;">Mã xác thực của bạn là:</div>
                        <div style="font-size: 32px; letter-spacing: 5px; color: #4338ca; font-weight: bold; 
                             background: #e0e7ff; padding: 15px; border-radius: 6px; margin: 10px 0;">%s</div>
                        <div style="font-size: 13px; color: #6b7280;">Mã này có hiệu lực trong 5 phút</div>
                    </div>
                    <div style="font-size: 14px; color: #6b7280; text-align: center;">
                        (Trong môi trường thực tế, mã này sẽ được gửi qua email)
                    </div>', $otp);
            } else {
                $error = 'Email không tồn tại trong hệ thống. Vui lòng kiểm tra lại hoặc đăng ký tài khoản mới.';
            }
        } catch (Exception $e) {
            $error = 'Có lỗi xảy ra. Vui lòng thử lại sau.';
        }
    }
}
?>
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Quên mật khẩu</title>
    <link rel="stylesheet" href="assets/css/style.css">
    <style>
        .login-box{max-width:420px;margin:48px auto;padding:24px;background:#fff;border-radius:10px;box-shadow:0 6px 18px rgba(16,24,40,0.08)}
        .login-box h2{margin:0 0 12px}
        .login-box p{color:#6b7280;margin-bottom:24px}
        .form-row{margin-bottom:12px}
        .form-row label{display:block;margin-bottom:6px;color:#374151}
        .form-row input{width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:6px}
        .error{color:#b91c1c;margin-bottom:12px;padding:12px;background:#fee2e2;border-radius:6px}
        .success{color:#15803d;margin-bottom:12px}
        .login-actions{display:flex;gap:12px;align-items:center;margin-top:24px}
        .btn.primary{background:#4338ca;color:white;padding:10px 20px;border-radius:6px;border:none;cursor:pointer}
        .btn.primary:hover{background:#3730a3}
        .btn{color:#4b5563;text-decoration:none}
        .btn:hover{color:#111827}
        .otp-notice{font-size:14px;color:#6b7280;margin-top:8px}
        .otp-steps{list-style:none;padding:0;margin:24px 0;counter-reset:step}
        .otp-steps li{position:relative;padding-left:32px;margin-bottom:12px;counter-increment:step}
        .otp-steps li:before{content:counter(step);position:absolute;left:0;width:24px;height:24px;background:#e0e7ff;color:#4338ca;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:14px}
    </style>
</head>
<body>
    <div class="container">
        <div class="login-box">
            <h2>Quên mật khẩu</h2>
            <?php if (!$success): ?>
                <p>Nhập email của bạn để nhận mã xác thực OTP</p>
                <ol class="otp-steps">
                    <li>Nhập email đã đăng ký</li>
                    <li>Nhận mã xác thực gồm 6 chữ số</li>
                    <li>Đặt lại mật khẩu mới</li>
                </ol>
            <?php endif; ?>
            
            <?php if ($error): ?>
                <div class="error"><?php echo htmlspecialchars($error); ?></div>
            <?php endif; ?>
            
            <?php if ($success): ?>
                <div class="success"><?php echo $success; ?></div>
            <?php endif; ?>
            
            <?php if (!$success): ?>
                <form method="post" action="">
                    <div class="form-row">
                        <label for="email">Email của bạn</label>
                        <input type="email" id="email" name="email" 
                               required autofocus 
                               placeholder="Nhập địa chỉ email">
                        <div class="otp-notice">Mã xác thực sẽ được gửi đến email này</div>
                    </div>
                    <div class="login-actions">
                        <button type="submit" class="btn primary">Gửi mã xác thực</button>
                        <a href="login.php" class="btn">Quay lại đăng nhập</a>
                    </div>
                </form>
            <?php endif; ?>
        </div>
    </div>
</body>
</html>