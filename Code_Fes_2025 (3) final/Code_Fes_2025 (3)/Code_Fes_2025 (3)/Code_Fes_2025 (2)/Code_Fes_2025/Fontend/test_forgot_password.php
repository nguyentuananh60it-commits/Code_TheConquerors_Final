<?php
require_once 'db.php';

echo "=== KIỂM TRA CHỨC NĂNG QUÊN MẬT KHẨU ===\n\n";

// 1. Kiểm tra các cột trong database
echo "1. Kiểm tra cấu trúc database:\n";
$result = mysqli_query($conn, 'SHOW COLUMNS FROM ql_nd');
$columns = [];
while($row = mysqli_fetch_assoc($result)) {
    $columns[] = $row['Field'];
    echo "   ✓ " . $row['Field'] . " (" . $row['Type'] . ")\n";
}

$hasEmail = in_array('email', $columns);
$hasResetToken = in_array('reset_token', $columns);
$hasResetTokenExpires = in_array('reset_token_expires', $columns);
$hasId = in_array('id', $columns);

echo "\n2. Kiểm tra các cột cần thiết:\n";
echo "   " . ($hasEmail ? "✓" : "✗") . " email\n";
echo "   " . ($hasResetToken ? "✓" : "✗") . " reset_token\n";
echo "   " . ($hasResetTokenExpires ? "✓" : "✗") . " reset_token_expires\n";
echo "   " . ($hasId ? "✓" : "✗") . " id\n";

if (!$hasEmail || !$hasResetToken || !$hasResetTokenExpires || !$hasId) {
    echo "\n❌ Database chưa đầy đủ! Cần chạy check_and_update_db.php\n";
} else {
    echo "\n✅ Database đã đầy đủ!\n";
}

// 3. Kiểm tra user có email
echo "\n3. Kiểm tra user có email:\n";
$result = mysqli_query($conn, 'SELECT id, tk, email FROM ql_nd LIMIT 5');
while($row = mysqli_fetch_assoc($result)) {
    $hasEmailValue = !empty($row['email']);
    echo "   " . ($hasEmailValue ? "✓" : "✗") . " User: " . $row['tk'] . " - Email: " . ($row['email'] ?? 'CHƯA CÓ') . "\n";
}

// 4. Kiểm tra email_config.php
echo "\n4. Kiểm tra cấu hình email:\n";
if (file_exists('email_config.php')) {
    require_once 'email_config.php';
    echo "   ✓ File email_config.php tồn tại\n";
    
    if (function_exists('isEmailConfigured')) {
        $configured = isEmailConfigured();
        echo "   " . ($configured ? "✓" : "✗") . " Email đã được cấu hình: " . ($configured ? "CÓ" : "CHƯA") . "\n";
    }
    
    // Kiểm tra PHPMailer
    if (file_exists('vendor/autoload.php')) {
        echo "   ✓ PHPMailer đã được cài đặt\n";
    } else {
        echo "   ✗ PHPMailer chưa được cài đặt (cần chạy: composer require phpmailer/phpmailer)\n";
    }
} else {
    echo "   ✗ File email_config.php không tồn tại\n";
}

// 5. Test tạo OTP
echo "\n5. Test tạo OTP:\n";
$otp = sprintf("%06d", rand(0, 999999));
echo "   OTP mẫu: " . $otp . "\n";
$otpHash = password_hash($otp, PASSWORD_DEFAULT);
echo "   OTP hash: " . substr($otpHash, 0, 30) . "...\n";
$verify = password_verify($otp, $otpHash);
echo "   " . ($verify ? "✓" : "✗") . " Verify OTP: " . ($verify ? "THÀNH CÔNG" : "THẤT BẠI") . "\n";

// 6. Test thời gian hết hạn
echo "\n6. Test thời gian hết hạn:\n";
$expires = date('Y-m-d H:i:s', strtotime('+5 minutes'));
echo "   Thời gian hết hạn: " . $expires . "\n";
$isExpired = strtotime($expires) < time();
echo "   " . ($isExpired ? "✗" : "✓") . " Còn hạn: " . ($isExpired ? "HẾT HẠN" : "CÒN HẠN") . "\n";

echo "\n=== KẾT THÚC KIỂM TRA ===\n";

