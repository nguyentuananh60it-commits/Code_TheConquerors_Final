<?php
require_once 'db.php';

echo "=== TEST TÌM KIẾM USERNAME ===\n\n";

// Lấy danh sách user
echo "Danh sách user trong database:\n";
$result = mysqli_query($conn, "SELECT id, tk, email FROM ql_nd");
while($row = mysqli_fetch_assoc($result)) {
    echo "  ID: " . $row['id'] . " | Username: '" . $row['tk'] . "' | Email: '" . ($row['email'] ?? 'NULL') . "'\n";
}

echo "\n--- Test tìm kiếm ---\n\n";

// Test các username
$testUsernames = ['admin', 'Admin', 'ADMIN', ' admin', 'admin ', 'giamdoc', 'user1', 'user2', 'abc'];

foreach ($testUsernames as $testUsername) {
    $username = mysqli_real_escape_string($conn, $testUsername);
    $sql = "SELECT * FROM ql_nd WHERE tk = '$username' OR email = '$username'";
    $result = mysqli_query($conn, $sql);
    $count = mysqli_num_rows($result);
    
    echo "Tìm kiếm: '" . $testUsername . "' → ";
    if ($count > 0) {
        $row = mysqli_fetch_assoc($result);
        echo "✓ TÌM THẤY (ID: " . $row['id'] . ", Username: " . $row['tk'] . ", Email: " . ($row['email'] ?? 'NULL') . ")\n";
    } else {
        echo "✗ KHÔNG TÌM THẤY\n";
    }
}

echo "\n--- Test với TRIM và LOWER ---\n\n";

foreach ($testUsernames as $testUsername) {
    $username = mysqli_real_escape_string($conn, trim($testUsername));
    $sql = "SELECT * FROM ql_nd WHERE LOWER(tk) = LOWER('$username') OR LOWER(email) = LOWER('$username')";
    $result = mysqli_query($conn, $sql);
    $count = mysqli_num_rows($result);
    
    echo "Tìm kiếm (TRIM+LOWER): '" . $testUsername . "' → ";
    if ($count > 0) {
        $row = mysqli_fetch_assoc($result);
        echo "✓ TÌM THẤY (ID: " . $row['id'] . ", Username: " . $row['tk'] . ", Email: " . ($row['email'] ?? 'NULL') . ")\n";
    } else {
        echo "✗ KHÔNG TÌM THẤY\n";
    }
}

