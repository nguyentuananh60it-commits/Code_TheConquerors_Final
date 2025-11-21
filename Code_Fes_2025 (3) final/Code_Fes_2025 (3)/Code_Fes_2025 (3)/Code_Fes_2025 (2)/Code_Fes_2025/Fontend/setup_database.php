<?php
/**
 * Script tự động tạo database và tables
 * Chạy file này 1 lần để setup database
 */

// Kết nối MySQL
$conn = mysqli_connect('localhost', 'root', '');

if (!$conn) {
    die("Kết nối thất bại: " . mysqli_connect_error());
}

echo "<h2>🚀 Đang setup database...</h2>";

// Tạo database
$sql = "CREATE DATABASE IF NOT EXISTS the_conquerors CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci";
if (mysqli_query($conn, $sql)) {
    echo "<p>✅ Database 'the_conquerors' đã được tạo!</p>";
} else {
    echo "<p>❌ Lỗi tạo database: " . mysqli_error($conn) . "</p>";
}

// Chọn database
mysqli_select_db($conn, 'the_conquerors');

// Tạo bảng ql_nd (quản lý người dùng)
$sql = "CREATE TABLE IF NOT EXISTS ql_nd (
    id INT AUTO_INCREMENT PRIMARY KEY,
    tk VARCHAR(50) NOT NULL UNIQUE,
    mk VARCHAR(255) NOT NULL,
    email VARCHAR(100),
    role VARCHAR(20) DEFAULT 'user',
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci";

if (mysqli_query($conn, $sql)) {
    echo "<p>✅ Bảng 'ql_nd' đã được tạo!</p>";
} else {
    echo "<p>❌ Lỗi tạo bảng: " . mysqli_error($conn) . "</p>";
}

// Thêm dữ liệu mẫu
$sql = "INSERT IGNORE INTO ql_nd (tk, mk, email, role) VALUES
    ('admin', 'admin', 'admin@theconquerors.com', 'admin'),
    ('giamdoc', '1111', 'giamdoc@theconquerors.com', 'manager'),
    ('user1', '1234', 'user1@theconquerors.com', 'user'),
    ('user2', '1234', 'user2@theconquerors.com', 'user')";

if (mysqli_query($conn, $sql)) {
    echo "<p>✅ Dữ liệu mẫu đã được thêm!</p>";
} else {
    echo "<p>⚠️ Dữ liệu đã tồn tại hoặc lỗi: " . mysqli_error($conn) . "</p>";
}

// Tạo bảng reconcile_history (lịch sử đối soát)
$sql = "CREATE TABLE IF NOT EXISTS reconcile_history (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    bank_file VARCHAR(255),
    gl_file VARCHAR(255),
    total_matched INT DEFAULT 0,
    total_unmatched INT DEFAULT 0,
    match_rate DECIMAL(5,2) DEFAULT 0,
    status VARCHAR(20) DEFAULT 'processing',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    FOREIGN KEY (user_id) REFERENCES ql_nd(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci";

if (mysqli_query($conn, $sql)) {
    echo "<p>✅ Bảng 'reconcile_history' đã được tạo!</p>";
} else {
    echo "<p>❌ Lỗi tạo bảng: " . mysqli_error($conn) . "</p>";
}

mysqli_close($conn);

echo "<hr>";
echo "<h3>🎉 Setup hoàn tất!</h3>";
echo "<p><strong>Tài khoản đăng nhập:</strong></p>";
echo "<ul>";
echo "<li>Admin: <code>admin</code> / <code>admin</code></li>";
echo "<li>Giám đốc: <code>giamdoc</code> / <code>1111</code></li>";
echo "<li>User: <code>user1</code> / <code>1234</code></li>";
echo "</ul>";
echo "<p><a href='login.php' style='display:inline-block; padding:10px 20px; background:#667eea; color:white; text-decoration:none; border-radius:5px;'>Đăng nhập ngay →</a></p>";
?>

<style>
body {
    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    max-width: 800px;
    margin: 50px auto;
    padding: 20px;
    background: #f5f7fa;
}
h2 {
    color: #2c3e50;
}
p {
    padding: 10px;
    margin: 5px 0;
    border-radius: 5px;
}
code {
    background: #f8f9fa;
    padding: 2px 6px;
    border-radius: 3px;
    color: #e83e8c;
}
</style>

