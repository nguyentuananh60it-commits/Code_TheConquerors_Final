<?php
require_once 'db.php';

echo "=== KIỂM TRA LỊCH SỬ ===\n\n";

// Kiểm tra bảng tồn tại
$checkTable = mysqli_query($conn, "SHOW TABLES LIKE 'reconcile_history'");
if (mysqli_num_rows($checkTable) == 0) {
    echo "❌ Bảng 'reconcile_history' không tồn tại!\n";
    echo "Cần chạy update_fx_column.php để tạo bảng.\n";
    exit;
}

echo "✅ Bảng 'reconcile_history' tồn tại\n\n";

// Kiểm tra cấu trúc
echo "Cấu trúc bảng:\n";
$columns = mysqli_query($conn, "SHOW COLUMNS FROM reconcile_history");
while ($col = mysqli_fetch_assoc($columns)) {
    echo "  - " . $col['Field'] . " (" . $col['Type'] . ")\n";
}

echo "\n";

// Đếm số record
$count = mysqli_query($conn, "SELECT COUNT(*) as total FROM reconcile_history");
$row = mysqli_fetch_assoc($count);
echo "Tổng số record: " . $row['total'] . "\n\n";

// Hiển thị 5 record mới nhất
echo "5 record mới nhất:\n";
$result = mysqli_query($conn, "SELECT h.*, u.tk as username 
                                FROM reconcile_history h 
                                LEFT JOIN ql_nd u ON h.user_id = u.id 
                                ORDER BY h.created_at DESC 
                                LIMIT 5");

if (mysqli_num_rows($result) == 0) {
    echo "  (Chưa có dữ liệu)\n";
} else {
    while ($row = mysqli_fetch_assoc($result)) {
        echo "  ID: " . $row['id'] . "\n";
        echo "  User: " . ($row['username'] ?? 'NULL') . " (ID: " . $row['user_id'] . ")\n";
        echo "  Files: " . $row['bank_file'] . ", " . $row['gl_file'] . "\n";
        echo "  Status: " . $row['status'] . "\n";
        echo "  Created: " . $row['created_at'] . "\n";
        echo "  Result: " . substr($row['result_summary'] ?? 'NULL', 0, 50) . "...\n";
        echo "  ---\n";
    }
}

echo "\n=== KIỂM TRA USER ===\n\n";
$users = mysqli_query($conn, "SELECT id, tk FROM ql_nd LIMIT 5");
while ($user = mysqli_fetch_assoc($users)) {
    echo "  ID: " . $user['id'] . " - Username: " . $user['tk'] . "\n";
}

