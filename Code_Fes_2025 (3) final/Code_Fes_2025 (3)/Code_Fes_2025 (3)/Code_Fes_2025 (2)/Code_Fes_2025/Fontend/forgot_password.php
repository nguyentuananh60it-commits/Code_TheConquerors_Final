<?php
session_start();
require_once 'db.php';
require_once 'email_config.php';

$message = '';
$messageType = '';
$step = 1; // Bước 1: Nhập username/email, Bước 2: Nhập OTP, Bước 3: Nhập mật khẩu mới

// Kiểm tra xem database đã có các cột cần thiết chưa
$checkColumns = mysqli_query($conn, "SHOW COLUMNS FROM ql_nd");
$columns = [];
while ($row = mysqli_fetch_assoc($checkColumns)) {
    $columns[] = $row['Field'];
}

$hasEmailColumn = in_array('email', $columns);
$hasResetTokenColumn = in_array('reset_token', $columns);
$hasResetTokenExpiresColumn = in_array('reset_token_expires', $columns);
$hasIdColumn = in_array('id', $columns);

// Nếu thiếu cột, hiển thị thông báo
if (!$hasEmailColumn || !$hasResetTokenColumn || !$hasResetTokenExpiresColumn || !$hasIdColumn) {
    $message = 'Database chưa được cập nhật. Vui lòng chạy file <a href="check_and_update_db.php" style="color: #667eea; font-weight: bold;">check_and_update_db.php</a> để cập nhật database.';
    $messageType = 'error';
    $step = 0; // Bước lỗi
}

// Xử lý form
if ($_SERVER["REQUEST_METHOD"] == "POST" && $step != 0) {
    if (isset($_POST['step']) && $_POST['step'] == '1') {
        // Bước 1: Kiểm tra username/email và gửi OTP
        $username = mysqli_real_escape_string($conn, trim($_POST['username']));

        // Tìm kiếm không phân biệt hoa thường và có email
        $sql = "SELECT * FROM ql_nd WHERE (LOWER(tk) = LOWER('$username') OR LOWER(email) = LOWER('$username')) AND email IS NOT NULL AND email != '' ORDER BY id ASC LIMIT 1";
        $result = mysqli_query($conn, $sql);

        if (mysqli_num_rows($result) >= 1) {
            $row = mysqli_fetch_assoc($result);

            // Tạo OTP
            $otp = sprintf("%06d", rand(0, 999999));
            $otpHash = password_hash($otp, PASSWORD_DEFAULT);
            $expires = date('Y-m-d H:i:s', strtotime('+5 minutes'));

            // Lưu OTP vào database
            $updateSql = "UPDATE ql_nd SET reset_token = '$otpHash', reset_token_expires = '$expires' WHERE id = " . $row['id'];
            mysqli_query($conn, $updateSql);

            // Gửi OTP qua email
            if (isEmailConfigured()) {
                $emailResult = sendOTPEmail($row['email'], $otp, $row['tk']);

                if ($emailResult['success']) {
                    $_SESSION['reset_user_id'] = $row['id'];
                    $_SESSION['reset_username'] = $row['tk'];
                    $_SESSION['reset_email'] = $row['email'];
                    $step = 2;
                    $message = 'Mã OTP đã được gửi đến email: ' . substr($row['email'], 0, 3) . '***@' . substr(strrchr($row['email'], "@"), 1);
                    $messageType = 'success';
                } else {
                    $message = 'Không thể gửi email. ' . $emailResult['message'];
                    $messageType = 'error';
                    $step = 1;
                }
            } else {
                // Chế độ test: Hiển thị OTP trực tiếp
                $_SESSION['reset_user_id'] = $row['id'];
                $_SESSION['reset_username'] = $row['tk'];
                $_SESSION['reset_email'] = $row['email'];
                $step = 2;
                $message = 'Mã OTP của bạn là: <strong style="font-size: 20px; color: #667eea;">' . $otp . '</strong><br><small>(Email chưa được cấu hình, OTP hiển thị trực tiếp)</small>';
                $messageType = 'success';
            }
        } else {
            $message = 'Không tìm thấy tài khoản với thông tin này hoặc tài khoản chưa có email!<br><small>Vui lòng kiểm tra lại username/email hoặc liên hệ quản trị viên.</small>';
            $messageType = 'error';
            $step = 1;
        }
    } elseif (isset($_POST['step']) && $_POST['step'] == '2') {
        // Bước 2: Xác thực OTP
        $otp = mysqli_real_escape_string($conn, $_POST['otp']);
        $userId = $_SESSION['reset_user_id'];

        $sql = "SELECT * FROM ql_nd WHERE id = $userId";
        $result = mysqli_query($conn, $sql);
        $row = mysqli_fetch_assoc($result);

        // Kiểm tra OTP có hết hạn không
        if (strtotime($row['reset_token_expires']) < time()) {
            $message = 'Mã OTP đã hết hạn. Vui lòng yêu cầu mã mới!';
            $messageType = 'error';
            $step = 1;
            unset($_SESSION['reset_user_id']);
            unset($_SESSION['reset_username']);
            unset($_SESSION['reset_email']);
        } elseif (password_verify($otp, $row['reset_token'])) {
            // OTP đúng
            $_SESSION['otp_verified'] = true;
            $step = 3;
            $message = 'Mã OTP chính xác! Vui lòng nhập mật khẩu mới.';
            $messageType = 'success';
        } else {
            $message = 'Mã OTP không chính xác!';
            $messageType = 'error';
            $step = 2;
        }
    } elseif (isset($_POST['step']) && $_POST['step'] == '3') {
        // Bước 3: Đổi mật khẩu
        if (!isset($_SESSION['otp_verified']) || !$_SESSION['otp_verified']) {
            $message = 'Vui lòng xác thực OTP trước!';
            $messageType = 'error';
            $step = 2;
        } else {
            $newPassword = mysqli_real_escape_string($conn, $_POST['new_password']);
            $confirmPassword = mysqli_real_escape_string($conn, $_POST['confirm_password']);

            if (empty($newPassword) || empty($confirmPassword)) {
                $message = 'Vui lòng nhập đầy đủ thông tin!';
                $messageType = 'error';
                $step = 3;
            } elseif ($newPassword !== $confirmPassword) {
                $message = 'Mật khẩu xác nhận không khớp!';
                $messageType = 'error';
                $step = 3;
            } elseif (strlen($newPassword) < 4) {
                $message = 'Mật khẩu phải có ít nhất 4 ký tự!';
                $messageType = 'error';
                $step = 3;
            } else {
                // Cập nhật mật khẩu
                $userId = $_SESSION['reset_user_id'];
                $sql = "UPDATE ql_nd SET mk = '$newPassword', reset_token = NULL, reset_token_expires = NULL WHERE id = $userId";

                if (mysqli_query($conn, $sql)) {
                    // Gửi email thông báo (nếu đã cấu hình)
                    if (isEmailConfigured() && isset($_SESSION['reset_email'])) {
                        sendPasswordChangedEmail($_SESSION['reset_email'], $_SESSION['reset_username']);
                    }

                    $message = 'Đổi mật khẩu thành công! Bạn có thể đăng nhập với mật khẩu mới.';
                    $messageType = 'success';
                    $step = 4; // Hoàn thành

                    // Xóa session reset
                    unset($_SESSION['reset_user_id']);
                    unset($_SESSION['reset_username']);
                    unset($_SESSION['reset_email']);
                    unset($_SESSION['otp_verified']);
                } else {
                    $message = 'Lỗi khi cập nhật mật khẩu. Vui lòng thử lại!';
                    $messageType = 'error';
                    $step = 3;
                }
            }
        }
    }
} else {
    // Kiểm tra session để xác định bước hiện tại
    if (isset($_SESSION['otp_verified']) && $_SESSION['otp_verified']) {
        $step = 3;
    } elseif (isset($_SESSION['reset_user_id'])) {
        $step = 2;
    }
}
?>
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Quên mật khẩu - The Conquerors</title>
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
            display: flex;
            justify-content: center;
            align-items: center;
            padding: 20px;
        }

        .forgot-container {
            background: white;
            padding: 40px;
            border-radius: 16px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            width: 100%;
            max-width: 450px;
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
            margin-bottom: 30px;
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

        h2 {
            color: #2c3e50;
            margin-bottom: 10px;
            font-size: 24px;
        }

        .subtitle {
            color: #6c757d;
            font-size: 14px;
            line-height: 1.5;
        }

        .steps {
            display: flex;
            justify-content: center;
            margin-bottom: 30px;
            gap: 10px;
        }

        .step {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: #e9ecef;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 600;
            color: #6c757d;
            position: relative;
        }

        .step.active {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }

        .step.completed {
            background: #10b981;
            color: white;
        }

        .step::after {
            content: '';
            position: absolute;
            width: 30px;
            height: 2px;
            background: #e9ecef;
            left: 100%;
            top: 50%;
            transform: translateY(-50%);
        }

        .step:last-child::after {
            display: none;
        }

        .message {
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
            display: flex;
            align-items: center;
            gap: 10px;
            animation: fadeIn 0.3s ease;
        }

        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }

        .message.success {
            background: #d1fae5;
            color: #065f46;
            border-left: 4px solid #10b981;
        }

        .message.error {
            background: #fee2e2;
            color: #991b1b;
            border-left: 4px solid #ef4444;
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

        .password-strength {
            margin-top: 8px;
            font-size: 12px;
        }

        .strength-bar {
            height: 4px;
            background: #e9ecef;
            border-radius: 2px;
            margin-top: 5px;
            overflow: hidden;
        }

        .strength-fill {
            height: 100%;
            width: 0%;
            transition: all 0.3s ease;
        }

        .strength-weak { background: #ef4444; width: 33%; }
        .strength-medium { background: #f59e0b; width: 66%; }
        .strength-strong { background: #10b981; width: 100%; }

        .btn {
            width: 100%;
            padding: 14px;
            border: none;
            border-radius: 8px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            display: flex;
            align-items: center;
            justify-content: center;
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
            text-decoration: none;
        }

        .btn-success:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(16, 185, 129, 0.4);
        }

        .form-footer {
            margin-top: 20px;
            text-align: center;
        }

        .form-footer a {
            color: #667eea;
            text-decoration: none;
            font-size: 14px;
            font-weight: 500;
            display: inline-flex;
            align-items: center;
            gap: 5px;
        }

        .form-footer a:hover {
            text-decoration: underline;
        }

        .success-icon {
            width: 100px;
            height: 100px;
            margin: 0 auto 20px;
            background: linear-gradient(135deg, #10b981 0%, #059669 100%);
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-size: 48px;
            animation: scaleIn 0.5s ease;
        }

        @keyframes scaleIn {
            from {
                transform: scale(0);
            }
            to {
                transform: scale(1);
            }
        }
    </style>
</head>
<body>
    <div class="forgot-container">
        <div class="header">
            <div class="header-icon">
                <i class="fas fa-key"></i>
            </div>
            <h2>Quên mật khẩu</h2>
            <p class="subtitle">
                <?php if ($step == 1): ?>
                    Nhập tên đăng nhập hoặc email để khôi phục mật khẩu
                <?php elseif ($step == 2): ?>
                    Nhập mã OTP đã được gửi đến email của bạn
                <?php elseif ($step == 3): ?>
                    Tạo mật khẩu mới cho tài khoản: <strong><?php echo $_SESSION['reset_username']; ?></strong>
                <?php else: ?>
                    Mật khẩu đã được đổi thành công!
                <?php endif; ?>
            </p>
        </div>

        <!-- Progress Steps -->
        <div class="steps">
            <div class="step <?php echo $step >= 1 ? 'active' : ''; ?> <?php echo $step > 1 ? 'completed' : ''; ?>">
                <?php echo $step > 1 ? '<i class="fas fa-check"></i>' : '1'; ?>
            </div>
            <div class="step <?php echo $step >= 2 ? 'active' : ''; ?> <?php echo $step > 2 ? 'completed' : ''; ?>">
                <?php echo $step > 2 ? '<i class="fas fa-check"></i>' : '2'; ?>
            </div>
            <div class="step <?php echo $step >= 3 ? 'active' : ''; ?> <?php echo $step > 3 ? 'completed' : ''; ?>">
                <?php echo $step > 3 ? '<i class="fas fa-check"></i>' : '3'; ?>
            </div>
            <div class="step <?php echo $step >= 4 ? 'active' : ''; ?>">
                <i class="fas fa-check"></i>
            </div>
        </div>

        <!-- Messages -->
        <?php if (!empty($message)): ?>
            <div class="message <?php echo $messageType; ?>">
                <i class="fas fa-<?php echo $messageType == 'success' ? 'check-circle' : 'exclamation-circle'; ?>"></i>
                <span><?php echo $message; ?></span>
            </div>
        <?php endif; ?>

        <!-- Step 0: Database Error -->
        <?php if ($step == 0): ?>
        <div style="text-align: center; padding: 30px;">
            <i class="fas fa-database" style="font-size: 64px; color: #ef4444; margin-bottom: 20px;"></i>
            <h3 style="color: #2c3e50; margin-bottom: 15px;">Database chưa sẵn sàng</h3>
            <p style="color: #6c757d; margin-bottom: 30px;">Vui lòng cập nhật database trước khi sử dụng tính năng này.</p>

            <a href="check_and_update_db.php" class="btn btn-primary" style="text-decoration: none;">
                <i class="fas fa-tools"></i>
                Cập nhật Database
            </a>

            <div class="form-footer" style="margin-top: 20px;">
                <a href="login.php">
                    <i class="fas fa-arrow-left"></i>
                    Quay lại đăng nhập
                </a>
            </div>
        </div>
        <?php endif; ?>

        <!-- Step 1: Enter Username/Email -->
        <?php if ($step == 1): ?>
        <form method="POST" action="">
            <input type="hidden" name="step" value="1">

            <div class="form-group">
                <label for="username">Tên đăng nhập hoặc Email</label>
                <div class="input-group">
                    <i class="fas fa-user input-icon"></i>
                    <input type="text" id="username" name="username" placeholder="Nhập tên đăng nhập hoặc email" required autofocus>
                </div>
            </div>

            <button type="submit" class="btn btn-primary">
                <i class="fas fa-arrow-right"></i>
                Tiếp tục
            </button>

            <div class="form-footer">
                <a href="login.php">
                    <i class="fas fa-arrow-left"></i>
                    Quay lại đăng nhập
                </a>
            </div>
        </form>
        <?php endif; ?>

        <!-- Step 2: Enter OTP -->
        <?php if ($step == 2): ?>
        <form method="POST" action="">
            <input type="hidden" name="step" value="2">

            <div class="form-group">
                <label for="otp">Mã OTP (6 số)</label>
                <div class="input-group">
                    <i class="fas fa-shield-alt input-icon"></i>
                    <input type="text" id="otp" name="otp" placeholder="Nhập mã OTP" maxlength="6" pattern="[0-9]{6}" required autofocus>
                </div>
                <small style="color: #6c757d;">Mã OTP đã được gửi đến email: <?php echo isset($_SESSION['reset_email']) ? substr($_SESSION['reset_email'], 0, 3) . '***@' . substr(strrchr($_SESSION['reset_email'], "@"), 1) : ''; ?></small>
            </div>

            <button type="submit" class="btn btn-primary">
                <i class="fas fa-arrow-right"></i>
                Xác nhận OTP
            </button>

            <div class="form-footer">
                <a href="forgot_password.php" onclick="return confirm('Bạn có muốn hủy và bắt đầu lại?')">
                    <i class="fas fa-arrow-left"></i>
                    Quay lại
                </a>
            </div>
        </form>
        <?php endif; ?>

        <!-- Step 3: Enter New Password -->
        <?php if ($step == 3): ?>
        <form method="POST" action="" id="resetForm">
            <input type="hidden" name="step" value="3">

            <div class="form-group">
                <label for="new_password">Mật khẩu mới</label>
                <div class="input-group">
                    <i class="fas fa-lock input-icon"></i>
                    <input type="password" id="new_password" name="new_password" placeholder="Nhập mật khẩu mới" required autofocus>
                </div>
                <div class="password-strength">
                    <div class="strength-bar">
                        <div class="strength-fill" id="strengthFill"></div>
                    </div>
                    <span id="strengthText"></span>
                </div>
            </div>

            <div class="form-group">
                <label for="confirm_password">Xác nhận mật khẩu</label>
                <div class="input-group">
                    <i class="fas fa-lock input-icon"></i>
                    <input type="password" id="confirm_password" name="confirm_password" placeholder="Nhập lại mật khẩu mới" required>
                </div>
            </div>

            <button type="submit" class="btn btn-primary">
                <i class="fas fa-check"></i>
                Đổi mật khẩu
            </button>

            <div class="form-footer">
                <a href="forgot_password.php" onclick="return confirm('Bạn có muốn hủy và bắt đầu lại?')">
                    <i class="fas fa-arrow-left"></i>
                    Quay lại
                </a>
            </div>
        </form>
        <?php endif; ?>

        <!-- Step 4: Success -->
        <?php if ($step == 4): ?>
        <div style="text-align: center;">
            <div class="success-icon">
                <i class="fas fa-check"></i>
            </div>
            <p style="color: #6c757d; margin-bottom: 20px;">
                Mật khẩu của bạn đã được thay đổi thành công!<br>
                Bạn có thể đăng nhập với mật khẩu mới ngay bây giờ.
            </p>
            <a href="login.php" class="btn btn-success">
                <i class="fas fa-sign-in-alt"></i>
                Đăng nhập ngay
            </a>
        </div>
        <?php endif; ?>
    </div>

    <script>
    // Password strength checker
    const passwordInput = document.getElementById('new_password');
    if (passwordInput) {
        passwordInput.addEventListener('input', function() {
            const password = this.value;
            const strengthFill = document.getElementById('strengthFill');
            const strengthText = document.getElementById('strengthText');

            let strength = 0;
            if (password.length >= 4) strength++;
            if (password.length >= 8) strength++;
            if (/[A-Z]/.test(password)) strength++;
            if (/[0-9]/.test(password)) strength++;
            if (/[^A-Za-z0-9]/.test(password)) strength++;

            strengthFill.className = 'strength-fill';
            if (strength <= 2) {
                strengthFill.classList.add('strength-weak');
                strengthText.textContent = 'Yếu';
                strengthText.style.color = '#ef4444';
            } else if (strength <= 3) {
                strengthFill.classList.add('strength-medium');
                strengthText.textContent = 'Trung bình';
                strengthText.style.color = '#f59e0b';
            } else {
                strengthFill.classList.add('strength-strong');
                strengthText.textContent = 'Mạnh';
                strengthText.style.color = '#10b981';
            }
        });
    }

    // Confirm password validation
    const resetForm = document.getElementById('resetForm');
    if (resetForm) {
        resetForm.addEventListener('submit', function(e) {
            const newPassword = document.getElementById('new_password').value;
            const confirmPassword = document.getElementById('confirm_password').value;

            if (newPassword !== confirmPassword) {
                e.preventDefault();
                alert('Mật khẩu xác nhận không khớp!');
                document.getElementById('confirm_password').focus();
            }
        });
    }
    </script>
</body>
</html>