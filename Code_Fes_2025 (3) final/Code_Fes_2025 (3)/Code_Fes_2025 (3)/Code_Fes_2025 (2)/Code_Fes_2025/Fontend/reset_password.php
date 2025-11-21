<?php
session_start();
require_once __DIR__ . '/db.php';

$error = '';
$success = '';

if (!isset($_SESSION['reset_email'])) {
    header('Location: forgot_password.php');
    exit();
}

$email = $_SESSION['reset_email'];

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $otp = isset($_POST['otp']) ? trim($_POST['otp']) : '';
    $password = isset($_POST['password']) ? trim($_POST['password']) : '';
    $confirm = isset($_POST['confirm_password']) ? trim($_POST['confirm_password']) : '';
    
    try {
        $pdo = connectDB();
        
        if (empty($otp)) {
            $error = 'Vui lòng nhập mã xác nhận.';
        } elseif (strlen($password) < 8) {
            $error = 'Mật khẩu phải có ít nhất 8 ký tự.';
        } elseif ($password !== $confirm) {
            $error = 'Mật khẩu xác nhận không khớp.';
        } else {
            // Verify OTP
            $stmt = $pdo->prepare('SELECT id, reset_token FROM users WHERE email = ? AND reset_token_expires > NOW() LIMIT 1');
            $stmt->execute([$email]);
            $user = $stmt->fetch();
            
            if ($user && password_verify($otp, $user['reset_token'])) {
                // Update password and clear token
                $hash = password_hash($password, PASSWORD_DEFAULT);
                $stmt = $pdo->prepare('UPDATE users SET password = ?, reset_token = NULL, reset_token_expires = NULL WHERE id = ?');
                $stmt->execute([$hash, $user['id']]);
                
                unset($_SESSION['reset_email']);
                $success = 'Mật khẩu đã được cập nhật. <a href="login.php">Đăng nhập</a>';
            } else {
                $error = 'Mã xác nhận không đúng hoặc đã hết hạn.';
            }
        }
    } catch (Exception $e) {
        $error = 'Có lỗi xảy ra. Vui lòng thử lại sau.';
    }
}
?>
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Đặt lại mật khẩu</title>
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
            <h2>Đặt lại mật khẩu</h2>
            <?php if ($error): ?>
                <div class="error"><?php echo htmlspecialchars($error); ?></div>
            <?php endif; ?>
            <?php if ($success): ?>
                <div class="success"><?php echo $success; ?></div>
            <?php else: ?>
                <form method="post" action="">
                    <div class="form-row">
                        <label for="otp">Mã xác nhận</label>
                        <input type="text" id="otp" name="otp" required autofocus 
                               pattern="[0-9]{6}" maxlength="6" 
                               placeholder="Nhập mã 6 số từ email">
                    </div>
                    <div class="form-row">
                        <label for="password">Mật khẩu mới</label>
                        <input type="password" id="password" name="password" 
                               required minlength="8">
                    </div>
                    <div class="form-row">
                        <label for="confirm_password">Xác nhận mật khẩu</label>
                        <input type="password" id="confirm_password" name="confirm_password" 
                               required minlength="8">
                    </div>
                    <div class="login-actions">
                        <button type="submit" class="btn primary">Cập nhật mật khẩu</button>
                        <a href="login.php" class="btn">Hủy</a>
                    </div>
                </form>
            <?php endif; ?>
        </div>
    </div>
</body>
</html>