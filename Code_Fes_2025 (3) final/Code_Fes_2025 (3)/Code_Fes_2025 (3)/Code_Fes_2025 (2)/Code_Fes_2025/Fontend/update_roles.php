<?php
/**
 * Script cập nhật role cho các user trong database
 */

require_once 'db.php';

echo "<!DOCTYPE html>
<html lang='vi'>
<head>
    <meta charset='UTF-8'>
    <meta name='viewport' content='width=device-width, initial-scale=1.0'>
    <title>Cập nhật Role - The Conquerors</title>
    <link rel='stylesheet' href='https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0/css/all.min.css'>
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
            padding: 40px 20px;
        }
        
        .container {
            max-width: 800px;
            margin: 0 auto;
            background: white;
            border-radius: 16px;
            padding: 40px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.2);
        }
        
        h1 {
            color: #2c3e50;
            margin-bottom: 30px;
            text-align: center;
        }
        
        .success {
            background: #d1fae5;
            color: #065f46;
            padding: 15px;
            border-radius: 8px;
            margin: 10px 0;
            border-left: 4px solid #10b981;
        }
        
        .error {
            background: #fee2e2;
            color: #991b1b;
            padding: 15px;
            border-radius: 8px;
            margin: 10px 0;
            border-left: 4px solid #ef4444;
        }
        
        .info {
            background: #dbeafe;
            color: #1e40af;
            padding: 15px;
            border-radius: 8px;
            margin: 10px 0;
            border-left: 4px solid #3b82f6;
        }
        
        table {
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }
        
        th, td {
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid #e9ecef;
        }
        
        th {
            background: #f8f9fa;
            font-weight: 600;
        }
        
        .btn {
            display: inline-block;
            padding: 12px 24px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            text-decoration: none;
            border-radius: 8px;
            margin: 10px 5px;
            transition: all 0.3s;
        }
        
        .btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 20px rgba(102, 126, 234, 0.4);
        }
        
        .role-badge {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
            color: white;
        }
        
        .role-admin { background: #e74c3c; }
        .role-manager { background: #f39c12; }
        .role-user { background: #3498db; }
    </style>
</head>
<body>
    <div class='container'>
        <h1><i class='fas fa-database'></i> Cập nhật Role cho Users</h1>";

try {
    $pdo = connectDB();
    
    echo "<div class='info'><i class='fas fa-info-circle'></i> Đang kiểm tra và cập nhật role...</div>";
    
    // Kiểm tra cột role có tồn tại không
    $checkColumn = $pdo->query("SHOW COLUMNS FROM ql_nd LIKE 'role'");
    if ($checkColumn->rowCount() == 0) {
        echo "<div class='error'><i class='fas fa-exclamation-triangle'></i> Cột 'role' chưa tồn tại! Đang tạo...</div>";
        $pdo->exec("ALTER TABLE ql_nd ADD COLUMN role VARCHAR(50) DEFAULT 'user' AFTER reset_token_expires");
        echo "<div class='success'><i class='fas fa-check'></i> Đã tạo cột 'role' thành công!</div>";
    }
    
    // Cập nhật role cho các user
    $updates = [
        ['tk' => 'admin', 'role' => 'admin'],
        ['tk' => 'giamdoc', 'role' => 'manager'],
        ['tk' => 'user1', 'role' => 'user'],
    ];
    
    echo "<h2 style='margin-top: 30px;'>Kết quả cập nhật:</h2>";
    echo "<table>";
    echo "<thead><tr><th>Username</th><th>Role mới</th><th>Trạng thái</th></tr></thead>";
    echo "<tbody>";
    
    foreach ($updates as $update) {
        $stmt = $pdo->prepare("UPDATE ql_nd SET role = :role WHERE tk = :tk");
        $stmt->execute([
            ':role' => $update['role'],
            ':tk' => $update['tk']
        ]);
        
        $roleClass = 'role-' . $update['role'];
        $roleDisplay = [
            'admin' => 'Admin',
            'manager' => 'Giám đốc',
            'user' => 'User'
        ];
        
        echo "<tr>";
        echo "<td><strong>" . htmlspecialchars($update['tk']) . "</strong></td>";
        echo "<td><span class='role-badge $roleClass'>" . $roleDisplay[$update['role']] . "</span></td>";
        echo "<td><i class='fas fa-check' style='color: #10b981;'></i> Thành công</td>";
        echo "</tr>";
    }
    
    echo "</tbody></table>";
    
    // Hiển thị tất cả users hiện tại
    echo "<h2 style='margin-top: 30px;'>Danh sách Users hiện tại:</h2>";
    $users = $pdo->query("SELECT id, tk, email, role FROM ql_nd ORDER BY id")->fetchAll(PDO::FETCH_ASSOC);
    
    echo "<table>";
    echo "<thead><tr><th>ID</th><th>Username</th><th>Email</th><th>Role</th></tr></thead>";
    echo "<tbody>";
    
    foreach ($users as $user) {
        $role = $user['role'] ?? 'user';
        $roleClass = 'role-' . $role;
        $roleDisplay = [
            'admin' => 'Admin',
            'manager' => 'Giám đốc',
            'user' => 'User'
        ];
        
        echo "<tr>";
        echo "<td>" . $user['id'] . "</td>";
        echo "<td><strong>" . htmlspecialchars($user['tk']) . "</strong></td>";
        echo "<td>" . htmlspecialchars($user['email'] ?? '-') . "</td>";
        echo "<td><span class='role-badge $roleClass'>" . ($roleDisplay[$role] ?? 'Unknown') . "</span></td>";
        echo "</tr>";
    }
    
    echo "</tbody></table>";
    
    echo "<div class='success' style='margin-top: 30px;'>";
    echo "<i class='fas fa-check-circle'></i> <strong>Hoàn thành!</strong> Tất cả users đã được cập nhật role.";
    echo "</div>";
    
} catch (PDOException $e) {
    echo "<div class='error'><i class='fas fa-times-circle'></i> Lỗi: " . htmlspecialchars($e->getMessage()) . "</div>";
}

echo "
        <div style='text-align: center; margin-top: 30px;'>
            <a href='demo_phan_quyen.html' class='btn'>
                <i class='fas fa-shield-alt'></i> Xem Demo Phân Quyền
            </a>
            <a href='login.php' class='btn'>
                <i class='fas fa-sign-in-alt'></i> Đăng nhập
            </a>
        </div>
    </div>
</body>
</html>";
?>

