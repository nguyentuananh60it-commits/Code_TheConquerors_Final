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
                
                // DEBUG MODE: Hiển thị OTP trực tiếp
                $_SESSION['reset_email'] = $email;
                $success = sprintf('Mã xác nhận của bạn là: <strong style="color: #4338ca; font-size: 24px;">%s</strong><br>
                                  <small style="color: #6b7280">(Trong môi trường thực tế, mã này sẽ được gửi qua email)</small>', $otp);
            } else {
                $error = 'Email không tồn tại trong hệ thống. Vui lòng kiểm tra lại email hoặc đăng ký tài khoản mới.';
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
        .form-row{margin-bottom:12px}
        .form-row label{display:block;margin-bottom:6px;color:#374151}
        .form-row input{width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:6px}
        .error{color:#b91c1c;margin-bottom:12px}
        .success{color:#15803d;margin-bottom:12px}
        .login-actions{display:flex;gap:12px;align-items:center}
    </style>
</head>
<body>
    <div class="container">
        <div class="login-box">
            <h2>Quên mật khẩu</h2>
            <?php if ($error): ?>
                <div class="error"><?php echo htmlspecialchars($error); ?></div>
            <?php endif; ?>
            <?php if ($success): ?>
                <div class="success"><?php echo $success; ?></div>
            <?php endif; ?>
            <?php if (!$success): ?>
                <form method="post" action="">
                    <div class="form-row">
                        <label for="email">Email</label>
                        <input type="email" id="email" name="email" required autofocus>
                    </div>
                    <div class="login-actions">
                        <button type="submit" class="btn primary">Gửi mã xác nhận</button>
                        <a href="login.php" class="btn">Quay lại</a>
                    </div>
                </form>
            <?php endif; ?>
        </div>
    </div>
</body>
</html>