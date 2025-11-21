<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập
checkPagePermission();

$username = getUsername();

// Xác định thư mục output (chứa gold_layer_output.csv)
$currentDir = realpath(__DIR__);        // Fontend/page/
$fontendDir = dirname($currentDir);     // Fontend/
$rootDir    = dirname($fontendDir);     // Root dự án
$outputDir  = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;

if (!is_dir($outputDir)) {
    // Thử một số đường dẫn dự phòng
    $possibleOutputDirs = [
        $outputDir,
        __DIR__ . '/../../../output/',
        __DIR__ . '/../../output/',
        __DIR__ . '/../output/',
        realpath(__DIR__ . '/../../..') . '/output/',
        realpath(__DIR__ . '/../../') . '/output/',
    ];

    foreach ($possibleOutputDirs as $dir) {
        $dir = realpath($dir);
        if ($dir && is_dir($dir)) {
            $outputDir = $dir . DIRECTORY_SEPARATOR;
            break;
        }
    }
}

if ($outputDir && substr($outputDir, -1) !== DIRECTORY_SEPARATOR) {
    $outputDir .= DIRECTORY_SEPARATOR;
}

$goldFile = $outputDir ? $outputDir . 'reconcile_result.csv' : null;
$headers  = [];
$rows     = [];
$errorMsg = null;

// Phân trang đơn giản
$perPage   = 50;
$page      = isset($_GET['page']) ? max(1, (int)$_GET['page']) : 1;
$totalRows = 0;

if (!$goldFile || !file_exists($goldFile)) {
    $errorMsg = 'Không có dữ liệu!.';
} else {
    if (($fp = fopen($goldFile, 'r')) !== false) {
        // Đọc header
        $headers = fgetcsv($fp);
        if (!$headers) {
            $errorMsg = 'File gold_layer_output.csv không có header hợp lệ.';
        } else {
            // Các cột cần hiển thị
            $colsNeeded = ['bank_ref', 'gl_doc', 'match_type', 'explanation'];
            $colIndex   = [];
            foreach ($colsNeeded as $col) {
                $idx = array_search($col, $headers, true);
                $colIndex[$col] = $idx === false ? null : $idx;
            }

            $start = ($page - 1) * $perPage;
            $end   = $start + $perPage - 1;

            $index = 0;
            while (($row = fgetcsv($fp)) !== false) {
                // Bỏ qua dòng trống
                if (count(array_filter($row, 'strlen')) === 0) {
                    continue;
                }
                if (count($row) < count($headers)) {
                    $row = array_pad($row, count($headers), '');
                }

                if ($index >= $start && $index <= $end) {
                    $displayRow = [];
                    foreach ($colsNeeded as $col) {
                        $idx = $colIndex[$col];
                        $displayRow[$col] = $idx === null ? '' : ($row[$idx] ?? '');
                    }
                    $rows[] = $displayRow;
                }
                $index++;
            }
            $totalRows = $index;
            if ($totalRows === 0) {
                $errorMsg = 'Không có dữ liệu trong gold_layer_output.csv.';
            }
        }
        fclose($fp);
    } else {
        $errorMsg = 'Không thể mở file gold_layer_output.csv.';
    }
}

$totalPages = $totalRows > 0 ? (int)ceil($totalRows / $perPage) : 1;

$pageTitle = 'Gold Layer - Phân loại cuối cùng';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>Gold Layer - Phân loại cuối cùng</h1>
        <div class="user-menu">
            <div class="user-info">
                <div class="user-avatar"><?php echo strtoupper(substr($username, 0, 1)); ?></div>
                <span class="user-name"><?php echo htmlspecialchars($username); ?></span>
            </div>
            <a href="../logout.php" class="logout-btn">
                <i class="fas fa-sign-out-alt"></i>
                <span>Đăng xuất</span>
            </a>
        </div>
    </div>

    <main class="content-main">
        <div class="page-header">
            <div>
                <h2>Bảng Gold Layer (kết quả phân loại)</h2>
                <p style="color:#6b7280;margin-top:4px;">
                    Dữ liệu được đọc trực tiếp từ file <code>output/gold_layer_output.csv</code> sau khi chạy bước Gold Layer.
                </p>
            </div>
        </div>

        <?php if ($errorMsg): ?>
            <div class="alert-message alert-error">
                <i class="fas fa-exclamation-circle"></i>
                <span><?php echo htmlspecialchars($errorMsg); ?></span>
            </div>
        <?php else: ?>
            <div class="card" style="margin:20px 24px;">
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                    <div>
                        <strong>Tổng dòng:</strong> <?php echo number_format($totalRows); ?>
                        &nbsp;&nbsp;|&nbsp;&nbsp;
                        <strong>Trang:</strong> <?php echo $page . '/' . $totalPages; ?>
                    </div>
                    <a href="<?php echo '../output/gold_layer_output.csv'; ?>" class="btn primary" download>
                        <i class="fas fa-download"></i> Tải file CSV
                    </a>
                </div>

                <div style="overflow:auto;max-height:70vh;border:1px solid #e5e7eb;border-radius:8px;">
                    <table class="table" style="width:100%;border-collapse:collapse;font-size:13px;min-width:900px;">
                        <thead style="position:sticky;top:0;background:#f9fafb;z-index:1;">
                            <tr>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">bank_ref</th>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">gl_doc</th>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">match_type</th>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">explanation</th>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($rows as $row): ?>
                                <tr>
                                    <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px;">
                                        <?php echo htmlspecialchars($row['bank_ref']); ?>
                                    </td>
                                    <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:160px;">
                                        <?php echo htmlspecialchars($row['gl_doc']); ?>
                                    </td>
                                    <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:120px;">
                                        <?php echo htmlspecialchars($row['match_type']); ?>
                                    </td>
                                    <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:420px;">
                                        <?php echo htmlspecialchars($row['explanation']); ?>
                                    </td>
                                </tr>
                            <?php endforeach; ?>

                            <?php if (empty($rows)): ?>
                                <tr>
                                    <td colspan="4" style="padding:16px;text-align:center;color:#6b7280;">
                                        Không có dữ liệu trên trang này.
                                    </td>
                                </tr>
                            <?php endif; ?>
                        </tbody>
                    </table>
                </div>

                <?php if ($totalPages > 1): ?>
                    <div style="margin-top:12px;display:flex;justify-content:flex-end;gap:6px;align-items:center;">
                        <?php if ($page > 1): ?>
                            <a class="btn" href="?page=<?php echo $page - 1; ?>">&laquo; Trang trước</a>
                        <?php endif; ?>
                        <span style="font-size:13px;color:#6b7280;">Trang <?php echo $page; ?> / <?php echo $totalPages; ?></span>
                        <?php if ($page < $totalPages): ?>
                            <a class="btn" href="?page=<?php echo $page + 1; ?>">Trang sau &raquo;</a>
                        <?php endif; ?>
                    </div>
                <?php endif; ?>
            </div>
        <?php endif; ?>
    </main>
</div>

<?php include '../includes/footer.php'; ?>
