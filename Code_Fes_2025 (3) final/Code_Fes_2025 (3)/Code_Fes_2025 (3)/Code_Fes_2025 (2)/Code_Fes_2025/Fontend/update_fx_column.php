<?php
/**
 * Script cập nhật cột fx_file vào bảng reconcile_history
 */

require_once 'db.php';

echo "<!DOCTYPE html>
<html lang='vi'>
<head>
    <meta charset='UTF-8'>
    <meta name='viewport' content='width=device-width, initial-scale=1.0'>
    <title>Cập nhật FX Column - The Conquerors</title>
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
        
        code {
            background: #f8f9fa;
            padding: 2px 6px;
            border-radius: 4px;
            font-family: 'Courier New', monospace;
        }
    </style>
</head>
<body>
    <div class='container'>
        <h1><i class='fas fa-exchange-alt'></i> Cập nhật FX Column</h1>";

try {
    $pdo = connectDB();
    
    echo "<div class='info'><i class='fas fa-info-circle'></i> Đang kiểm tra bảng reconcile_history...</div>";
    
    // Kiểm tra bảng có tồn tại không
    $checkTable = $pdo->query("SHOW TABLES LIKE 'reconcile_history'");
    if ($checkTable->rowCount() == 0) {
        echo "<div class='error'><i class='fas fa-exclamation-triangle'></i> Bảng 'reconcile_history' chưa tồn tại! Đang tạo...</div>";
        
        $createTable = "CREATE TABLE `reconcile_history` (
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
        
        $pdo->exec($createTable);
        echo "<div class='success'><i class='fas fa-check'></i> Đã tạo bảng 'reconcile_history' thành công!</div>";
    } else {
        echo "<div class='success'><i class='fas fa-check'></i> Bảng 'reconcile_history' đã tồn tại.</div>";
        
        // Kiểm tra cột fx_file
        $checkColumn = $pdo->query("SHOW COLUMNS FROM reconcile_history LIKE 'fx_file'");
        if ($checkColumn->rowCount() == 0) {
            echo "<div class='info'><i class='fas fa-info-circle'></i> Cột 'fx_file' chưa tồn tại! Đang thêm...</div>";
            $pdo->exec("ALTER TABLE reconcile_history ADD COLUMN fx_file VARCHAR(255) NULL AFTER gl_file");
            echo "<div class='success'><i class='fas fa-check'></i> Đã thêm cột 'fx_file' thành công!</div>";
        } else {
            echo "<div class='success'><i class='fas fa-check'></i> Cột 'fx_file' đã tồn tại.</div>";
        }
    }
    
    // Hiển thị cấu trúc bảng
    echo "<h2 style='margin-top: 30px; color: #2c3e50;'>Cấu trúc bảng reconcile_history:</h2>";
    $columns = $pdo->query("SHOW COLUMNS FROM reconcile_history")->fetchAll(PDO::FETCH_ASSOC);
    
    echo "<table style='width: 100%; border-collapse: collapse; margin: 20px 0;'>";
    echo "<thead><tr style='background: #f8f9fa;'>";
    echo "<th style='padding: 12px; text-align: left; border-bottom: 2px solid #dee2e6;'>Field</th>";
    echo "<th style='padding: 12px; text-align: left; border-bottom: 2px solid #dee2e6;'>Type</th>";
    echo "<th style='padding: 12px; text-align: left; border-bottom: 2px solid #dee2e6;'>Null</th>";
    echo "<th style='padding: 12px; text-align: left; border-bottom: 2px solid #dee2e6;'>Default</th>";
    echo "</tr></thead>";
    echo "<tbody>";
    
    foreach ($columns as $col) {
        echo "<tr>";
        echo "<td style='padding: 10px; border-bottom: 1px solid #e9ecef;'><code>" . htmlspecialchars($col['Field']) . "</code></td>";
        echo "<td style='padding: 10px; border-bottom: 1px solid #e9ecef;'>" . htmlspecialchars($col['Type']) . "</td>";
        echo "<td style='padding: 10px; border-bottom: 1px solid #e9ecef;'>" . htmlspecialchars($col['Null']) . "</td>";
        echo "<td style='padding: 10px; border-bottom: 1px solid #e9ecef;'>" . htmlspecialchars($col['Default'] ?? 'NULL') . "</td>";
        echo "</tr>";
    }
    
    echo "</tbody></table>";
    
    echo "<div class='success' style='margin-top: 30px;'>";
    echo "<i class='fas fa-check-circle'></i> <strong>Hoàn thành!</strong> Database đã sẵn sàng cho tính năng FX Rates.";
    echo "</div>";
    
    echo "<div class='info' style='margin-top: 20px;'>";
    echo "<h3 style='margin-bottom: 10px;'><i class='fas fa-lightbulb'></i> Hướng dẫn sử dụng:</h3>";
    echo "<ol style='margin-left: 20px; line-height: 1.8;'>";
    echo "<li>Vào trang <strong>Upload File</strong></li>";
    echo "<li>Chọn file <strong>Bank Statement</strong> (bắt buộc)</li>";
    echo "<li>Chọn file <strong>GL Transactions</strong> (bắt buộc)</li>";
    echo "<li>Chọn file <strong>FX Rates</strong> (tùy chọn)</li>";
    echo "<li>Nhấn <strong>Upload Files</strong></li>";
    echo "</ol>";
    echo "</div>";
    
    echo "<div class='info' style='margin-top: 20px;'>";
    echo "<h3 style='margin-bottom: 10px;'><i class='fas fa-file-csv'></i> Định dạng file FX Rates:</h3>";
    echo "<p style='margin-bottom: 10px;'>File CSV cần có các cột sau:</p>";
    echo "<ul style='margin-left: 20px; line-height: 1.8;'>";
    echo "<li><code>Date</code> - Ngày áp dụng tỷ giá (YYYY-MM-DD)</li>";
    echo "<li><code>Currency</code> - Mã tiền tệ (USD, EUR, JPY...)</li>";
    echo "<li><code>Rate</code> - Tỷ giá quy đổi</li>";
    echo "</ul>";
    echo "<p style='margin-top: 10px;'><strong>Ví dụ:</strong></p>";
    echo "<pre style='background: #f8f9fa; padding: 15px; border-radius: 8px; overflow-x: auto;'>Date,Currency,Rate
2024-01-15,USD,23500
2024-01-15,EUR,25800
2024-01-15,JPY,165</pre>";
    echo "</div>";
    
} catch (PDOException $e) {
    echo "<div class='error'><i class='fas fa-times-circle'></i> Lỗi: " . htmlspecialchars($e->getMessage()) . "</div>";
}

echo "
        <div style='text-align: center; margin-top: 30px;'>
            <a href='page/upload.php' class='btn'>
                <i class='fas fa-cloud-upload-alt'></i> Đến trang Upload
            </a>
            <a href='index_final.html' class='btn'>
                <i class='fas fa-home'></i> Trang chủ
            </a>
        </div>
    </div>
</body>
</html>";
?>

