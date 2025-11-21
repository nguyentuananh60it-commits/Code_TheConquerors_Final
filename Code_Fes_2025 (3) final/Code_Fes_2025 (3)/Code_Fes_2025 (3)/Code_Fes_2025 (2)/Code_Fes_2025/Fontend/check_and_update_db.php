<?php
/**
 * Script kiểm tra và tự động cập nhật database
 * Chạy file này để đảm bảo database có đầy đủ các cột cần thiết
 */

require_once 'db.php';

$errors = [];
$success = [];
$warnings = [];

// Kiểm tra kết nối database
if (!$conn) {
    die("❌ Không thể kết nối database!");
}

echo "<h2>🔍 Kiểm tra và cập nhật Database</h2>";
echo "<hr>";

// Kiểm tra bảng ql_nd có tồn tại không
$checkTable = mysqli_query($conn, "SHOW TABLES LIKE 'ql_nd'");
if (mysqli_num_rows($checkTable) == 0) {
    echo "<p style='color: red;'>❌ Bảng 'ql_nd' không tồn tại!</p>";
    echo "<p>Vui lòng chạy file setup_database.php hoặc import file the_conquerors.sql</p>";
    exit;
}

echo "<p style='color: green;'>✅ Bảng 'ql_nd' tồn tại</p>";

// Lấy danh sách các cột hiện có
$columns = [];
$result = mysqli_query($conn, "SHOW COLUMNS FROM ql_nd");
while ($row = mysqli_fetch_assoc($result)) {
    $columns[] = $row['Field'];
}

echo "<p><strong>Các cột hiện có:</strong> " . implode(', ', $columns) . "</p>";
echo "<hr>";

// Danh sách các cột cần thiết
$requiredColumns = [
    'id' => [
        'sql' => "ALTER TABLE `ql_nd` ADD COLUMN `id` INT(11) UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY FIRST",
        'check' => "SELECT COUNT(*) as count FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'the_conquerors' AND TABLE_NAME = 'ql_nd' AND COLUMN_NAME = 'id'"
    ],
    'email' => [
        'sql' => "ALTER TABLE `ql_nd` ADD COLUMN `email` VARCHAR(255) NULL AFTER `mk`",
        'check' => "SELECT COUNT(*) as count FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'the_conquerors' AND TABLE_NAME = 'ql_nd' AND COLUMN_NAME = 'email'"
    ],
    'reset_token' => [
        'sql' => "ALTER TABLE `ql_nd` ADD COLUMN `reset_token` VARCHAR(255) NULL AFTER `email`",
        'check' => "SELECT COUNT(*) as count FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'the_conquerors' AND TABLE_NAME = 'ql_nd' AND COLUMN_NAME = 'reset_token'"
    ],
    'reset_token_expires' => [
        'sql' => "ALTER TABLE `ql_nd` ADD COLUMN `reset_token_expires` DATETIME NULL AFTER `reset_token`",
        'check' => "SELECT COUNT(*) as count FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'the_conquerors' AND TABLE_NAME = 'ql_nd' AND COLUMN_NAME = 'reset_token_expires'"
    ],
    'role' => [
        'sql' => "ALTER TABLE `ql_nd` ADD COLUMN `role` VARCHAR(50) DEFAULT 'user' AFTER `reset_token_expires`",
        'check' => "SELECT COUNT(*) as count FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'the_conquerors' AND TABLE_NAME = 'ql_nd' AND COLUMN_NAME = 'role'"
    ],
    'created_at' => [
        'sql' => "ALTER TABLE `ql_nd` ADD COLUMN `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP AFTER `role`",
        'check' => "SELECT COUNT(*) as count FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'the_conquerors' AND TABLE_NAME = 'ql_nd' AND COLUMN_NAME = 'created_at'"
    ],
    'last_login' => [
        'sql' => "ALTER TABLE `ql_nd` ADD COLUMN `last_login` DATETIME NULL AFTER `created_at`",
        'check' => "SELECT COUNT(*) as count FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = 'the_conquerors' AND TABLE_NAME = 'ql_nd' AND COLUMN_NAME = 'last_login'"
    ]
];

// Kiểm tra và thêm các cột
foreach ($requiredColumns as $columnName => $columnInfo) {
    if (!in_array($columnName, $columns)) {
        echo "<p style='color: orange;'>⚠️ Cột '$columnName' chưa tồn tại. Đang thêm...</p>";
        
        // Xử lý đặc biệt cho cột id (cần xóa primary key cũ nếu có)
        if ($columnName == 'id') {
            // Kiểm tra xem có primary key nào không
            $pkResult = mysqli_query($conn, "SHOW KEYS FROM ql_nd WHERE Key_name = 'PRIMARY'");
            if (mysqli_num_rows($pkResult) > 0) {
                $pkRow = mysqli_fetch_assoc($pkResult);
                $oldPkColumn = $pkRow['Column_name'];
                
                if ($oldPkColumn != 'id') {
                    echo "<p style='color: orange;'>⚠️ Đang xóa primary key cũ trên cột '$oldPkColumn'...</p>";
                    mysqli_query($conn, "ALTER TABLE `ql_nd` DROP PRIMARY KEY");
                }
            }
        }
        
        if (mysqli_query($conn, $columnInfo['sql'])) {
            echo "<p style='color: green;'>✅ Đã thêm cột '$columnName' thành công!</p>";
            $success[] = "Thêm cột '$columnName'";
        } else {
            echo "<p style='color: red;'>❌ Lỗi khi thêm cột '$columnName': " . mysqli_error($conn) . "</p>";
            $errors[] = "Thêm cột '$columnName'";
        }
    } else {
        echo "<p style='color: green;'>✅ Cột '$columnName' đã tồn tại</p>";
    }
}

echo "<hr>";

// Cập nhật email cho các user mẫu (nếu chưa có)
echo "<h3>📧 Cập nhật email cho users</h3>";

$users = [
    ['tk' => 'admin', 'email' => 'admin@theconquerors.com', 'role' => 'admin'],
    ['tk' => 'giamdoc', 'email' => 'giamdoc@theconquerors.com', 'role' => 'manager'],
    ['tk' => 'user1', 'email' => 'user1@theconquerors.com', 'role' => 'user']
];

foreach ($users as $user) {
    // Kiểm tra user có tồn tại không
    $checkUser = mysqli_query($conn, "SELECT * FROM ql_nd WHERE tk = '{$user['tk']}'");
    if (mysqli_num_rows($checkUser) > 0) {
        $userData = mysqli_fetch_assoc($checkUser);
        
        // Cập nhật email nếu chưa có
        if (empty($userData['email']) || $userData['email'] == NULL) {
            $updateSql = "UPDATE ql_nd SET email = '{$user['email']}'";
            
            // Thêm role nếu cột tồn tại
            if (in_array('role', $columns) || in_array('role', array_keys($requiredColumns))) {
                $updateSql .= ", role = '{$user['role']}'";
            }
            
            $updateSql .= " WHERE tk = '{$user['tk']}'";
            
            if (mysqli_query($conn, $updateSql)) {
                echo "<p style='color: green;'>✅ Đã cập nhật email cho user '{$user['tk']}': {$user['email']}</p>";
            } else {
                echo "<p style='color: red;'>❌ Lỗi khi cập nhật email cho '{$user['tk']}': " . mysqli_error($conn) . "</p>";
            }
        } else {
            echo "<p style='color: blue;'>ℹ️ User '{$user['tk']}' đã có email: {$userData['email']}</p>";
        }
    } else {
        echo "<p style='color: orange;'>⚠️ User '{$user['tk']}' không tồn tại trong database</p>";
    }
}

echo "<hr>";

// Kiểm tra bảng reconcile_history
echo "<h3>📊 Kiểm tra bảng reconcile_history</h3>";

$checkHistoryTable = mysqli_query($conn, "SHOW TABLES LIKE 'reconcile_history'");
if (mysqli_num_rows($checkHistoryTable) == 0) {
    echo "<p style='color: orange;'>⚠️ Bảng 'reconcile_history' chưa tồn tại. Đang tạo...</p>";
    
    $createHistorySql = "CREATE TABLE IF NOT EXISTS `reconcile_history` (
        `id` INT(11) UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `user_id` INT(11) UNSIGNED NOT NULL,
        `filename` VARCHAR(255) NOT NULL,
        `file_type` VARCHAR(50) NOT NULL,
        `file_size` INT(11) NOT NULL,
        `upload_time` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        `status` VARCHAR(50) DEFAULT 'uploaded',
        `result` TEXT NULL,
        INDEX `idx_user_id` (`user_id`),
        INDEX `idx_upload_time` (`upload_time`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci";
    
    if (mysqli_query($conn, $createHistorySql)) {
        echo "<p style='color: green;'>✅ Đã tạo bảng 'reconcile_history' thành công!</p>";
    } else {
        echo "<p style='color: red;'>❌ Lỗi khi tạo bảng 'reconcile_history': " . mysqli_error($conn) . "</p>";
    }
} else {
    echo "<p style='color: green;'>✅ Bảng 'reconcile_history' đã tồn tại</p>";
}

echo "<hr>";

// Tổng kết
echo "<h3>📋 Tổng kết</h3>";

if (count($errors) > 0) {
    echo "<p style='color: red;'><strong>❌ Có " . count($errors) . " lỗi:</strong></p>";
    echo "<ul>";
    foreach ($errors as $error) {
        echo "<li style='color: red;'>$error</li>";
    }
    echo "</ul>";
} else {
    echo "<p style='color: green;'><strong>✅ Không có lỗi!</strong></p>";
}

if (count($success) > 0) {
    echo "<p style='color: green;'><strong>✅ Đã thực hiện " . count($success) . " thay đổi:</strong></p>";
    echo "<ul>";
    foreach ($success as $item) {
        echo "<li style='color: green;'>$item</li>";
    }
    echo "</ul>";
}

echo "<hr>";
echo "<h3>🎉 Hoàn thành!</h3>";
echo "<p>Database đã sẵn sàng để sử dụng tính năng quên mật khẩu với OTP qua email.</p>";
echo "<p><a href='forgot_password.php' style='padding: 10px 20px; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; text-decoration: none; border-radius: 8px; display: inline-block; margin-top: 10px;'>Thử tính năng quên mật khẩu</a></p>";
echo "<p><a href='setup_email.php' style='padding: 10px 20px; background: linear-gradient(135deg, #10b981 0%, #059669 100%); color: white; text-decoration: none; border-radius: 8px; display: inline-block; margin-top: 10px;'>Cấu hình Email</a></p>";
echo "<p><a href='login.php' style='padding: 10px 20px; background: #6c757d; color: white; text-decoration: none; border-radius: 8px; display: inline-block; margin-top: 10px;'>Quay lại đăng nhập</a></p>";

mysqli_close($conn);
?>

<style>
    body {
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
        max-width: 800px;
        margin: 50px auto;
        padding: 20px;
        background: #f5f5f5;
    }
    h2, h3 {
        color: #2c3e50;
    }
    hr {
        border: none;
        border-top: 2px solid #e0e0e0;
        margin: 20px 0;
    }
    p {
        line-height: 1.6;
    }
</style>

