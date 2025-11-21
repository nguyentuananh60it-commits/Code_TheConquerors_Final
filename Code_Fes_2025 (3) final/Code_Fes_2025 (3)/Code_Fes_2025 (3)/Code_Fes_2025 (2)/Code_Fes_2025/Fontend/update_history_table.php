<?php
require_once 'db.php';

echo "<!DOCTYPE html>
<html>
<head>
    <meta charset='UTF-8'>
    <title>Cập nhật bảng reconcile_history</title>
    <style>
        body { font-family: Arial; padding: 20px; background: #f5f5f5; }
        .container { max-width: 800px; margin: 0 auto; background: white; padding: 30px; border-radius: 10px; }
        h1 { color: #2c3e50; }
        .success { color: #10b981; padding: 10px; background: #d1fae5; border-radius: 5px; margin: 10px 0; }
        .error { color: #ef4444; padding: 10px; background: #fee2e2; border-radius: 5px; margin: 10px 0; }
        .info { color: #3b82f6; padding: 10px; background: #dbeafe; border-radius: 5px; margin: 10px 0; }
        pre { background: #f8f9fa; padding: 15px; border-radius: 5px; overflow-x: auto; }
    </style>
</head>
<body>
<div class='container'>
<h1>🔧 Cập nhật bảng reconcile_history</h1>";

// Kiểm tra bảng tồn tại
$checkTable = mysqli_query($conn, "SHOW TABLES LIKE 'reconcile_history'");
if (mysqli_num_rows($checkTable) == 0) {
    echo "<div class='error'>❌ Bảng 'reconcile_history' không tồn tại! Đang tạo mới...</div>";
    
    $createSql = "CREATE TABLE `reconcile_history` (
        `id` INT(11) UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
        `user_id` INT(11) UNSIGNED NOT NULL,
        `bank_file` VARCHAR(255) NOT NULL,
        `gl_file` VARCHAR(255) NOT NULL,
        `fx_file` VARCHAR(255) NULL,
        `status` VARCHAR(50) DEFAULT 'uploaded',
        `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        `processed_at` DATETIME NULL,
        `result_summary` TEXT NULL,
        INDEX `idx_user_id` (`user_id`),
        INDEX `idx_status` (`status`),
        INDEX `idx_created_at` (`created_at`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci";
    
    if (mysqli_query($conn, $createSql)) {
        echo "<div class='success'>✅ Đã tạo bảng 'reconcile_history' thành công!</div>";
    } else {
        echo "<div class='error'>❌ Lỗi tạo bảng: " . mysqli_error($conn) . "</div>";
        exit;
    }
} else {
    echo "<div class='info'>ℹ️ Bảng 'reconcile_history' đã tồn tại. Đang kiểm tra cấu trúc...</div>";
    
    // Kiểm tra và thêm các cột cần thiết
    $columns = mysqli_query($conn, "SHOW COLUMNS FROM reconcile_history");
    $existingColumns = [];
    while ($col = mysqli_fetch_assoc($columns)) {
        $existingColumns[] = $col['Field'];
    }
    
    echo "<div class='info'>Các cột hiện có: " . implode(', ', $existingColumns) . "</div>";
    
    // Thêm cột bank_file nếu chưa có
    if (!in_array('bank_file', $existingColumns)) {
        echo "<div class='info'>Đang thêm cột 'bank_file'...</div>";
        mysqli_query($conn, "ALTER TABLE reconcile_history ADD COLUMN bank_file VARCHAR(255) NULL AFTER user_id");
        echo "<div class='success'>✅ Đã thêm cột 'bank_file'</div>";
    }
    
    // Thêm cột gl_file nếu chưa có
    if (!in_array('gl_file', $existingColumns)) {
        echo "<div class='info'>Đang thêm cột 'gl_file'...</div>";
        mysqli_query($conn, "ALTER TABLE reconcile_history ADD COLUMN gl_file VARCHAR(255) NULL AFTER bank_file");
        echo "<div class='success'>✅ Đã thêm cột 'gl_file'</div>";
    }
    
    // Thêm cột fx_file nếu chưa có
    if (!in_array('fx_file', $existingColumns)) {
        echo "<div class='info'>Đang thêm cột 'fx_file'...</div>";
        mysqli_query($conn, "ALTER TABLE reconcile_history ADD COLUMN fx_file VARCHAR(255) NULL AFTER gl_file");
        echo "<div class='success'>✅ Đã thêm cột 'fx_file'</div>";
    }
    
    // Thêm cột created_at nếu chưa có
    if (!in_array('created_at', $existingColumns)) {
        echo "<div class='info'>Đang thêm cột 'created_at'...</div>";
        mysqli_query($conn, "ALTER TABLE reconcile_history ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP AFTER status");
        echo "<div class='success'>✅ Đã thêm cột 'created_at'</div>";
    }
    
    // Thêm cột processed_at nếu chưa có
    if (!in_array('processed_at', $existingColumns)) {
        echo "<div class='info'>Đang thêm cột 'processed_at'...</div>";
        mysqli_query($conn, "ALTER TABLE reconcile_history ADD COLUMN processed_at DATETIME NULL AFTER created_at");
        echo "<div class='success'>✅ Đã thêm cột 'processed_at'</div>";
    }
    
    // Thêm cột result_summary nếu chưa có
    if (!in_array('result_summary', $existingColumns)) {
        echo "<div class='info'>Đang thêm cột 'result_summary'...</div>";
        mysqli_query($conn, "ALTER TABLE reconcile_history ADD COLUMN result_summary TEXT NULL AFTER processed_at");
        echo "<div class='success'>✅ Đã thêm cột 'result_summary'</div>";
    }
}

// Hiển thị cấu trúc cuối cùng
echo "<h2>📊 Cấu trúc bảng sau khi cập nhật:</h2>";
echo "<pre>";
$columns = mysqli_query($conn, "SHOW COLUMNS FROM reconcile_history");
while ($col = mysqli_fetch_assoc($columns)) {
    echo $col['Field'] . " - " . $col['Type'] . " - " . $col['Null'] . " - " . $col['Default'] . "\n";
}
echo "</pre>";

// Thêm dữ liệu mẫu nếu bảng trống
$count = mysqli_query($conn, "SELECT COUNT(*) as total FROM reconcile_history");
$row = mysqli_fetch_assoc($count);

if ($row['total'] == 0) {
    echo "<div class='info'>ℹ️ Bảng trống. Đang thêm dữ liệu mẫu...</div>";
    
    // Lấy user_id đầu tiên
    $userResult = mysqli_query($conn, "SELECT id FROM ql_nd LIMIT 1");
    $user = mysqli_fetch_assoc($userResult);
    $userId = $user['id'] ?? 1;
    
    $sampleData = [
        [
            'user_id' => $userId,
            'bank_file' => 'bank_statement_sample.csv',
            'gl_file' => 'gl_transactions_sample.csv',
            'fx_file' => NULL,
            'status' => 'completed',
            'result_summary' => json_encode([
                'total_matched' => 74,
                'total_unmatched' => 38,
                'match_rate' => 66.07,
                'duration_seconds' => 3
            ])
        ],
        [
            'user_id' => $userId,
            'bank_file' => 'bank_statement_2024.csv',
            'gl_file' => 'gl_transactions_2024.csv',
            'fx_file' => 'fx_rates_2024.csv',
            'status' => 'completed',
            'result_summary' => json_encode([
                'total_matched' => 85,
                'total_unmatched' => 27,
                'match_rate' => 75.89,
                'duration_seconds' => 5
            ])
        ]
    ];
    
    foreach ($sampleData as $data) {
        $sql = "INSERT INTO reconcile_history (user_id, bank_file, gl_file, fx_file, status, result_summary, created_at, processed_at) 
                VALUES (?, ?, ?, ?, ?, ?, NOW(), NOW())";
        $stmt = $conn->prepare($sql);
        $stmt->bind_param('isssss', 
            $data['user_id'], 
            $data['bank_file'], 
            $data['gl_file'], 
            $data['fx_file'], 
            $data['status'], 
            $data['result_summary']
        );
        $stmt->execute();
        $stmt->close();
    }
    
    echo "<div class='success'>✅ Đã thêm " . count($sampleData) . " dữ liệu mẫu!</div>";
}

echo "<h2>✅ Hoàn thành!</h2>";
echo "<p>Bảng 'reconcile_history' đã sẵn sàng sử dụng.</p>";
echo "<p><a href='page/history.php' style='background: #667eea; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;'>Xem trang Lịch sử</a></p>";

echo "</div></body></html>";

