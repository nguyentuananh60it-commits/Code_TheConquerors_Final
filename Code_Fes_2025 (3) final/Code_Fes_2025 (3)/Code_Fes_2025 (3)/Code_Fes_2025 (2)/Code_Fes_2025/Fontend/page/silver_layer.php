<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập
checkPagePermission();

$username = getUsername();

// Xác định thư mục output (chứa silver_candidates.csv)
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

$silverFile = $outputDir ? $outputDir . 'silver_candidates.csv' : null;
$headers    = [];
$rows       = [];
$errorMsg   = null;

// Phân trang đơn giản
$perPage   = 50;
$page      = isset($_GET['page']) ? max(1, (int)$_GET['page']) : 1;
$totalRows = 0;

if (!$silverFile || !file_exists($silverFile)) {
    $errorMsg = 'Không có dữ liệu!.';
} else {
    if (($fp = fopen($silverFile, 'r')) !== false) {
        // Đọc header
        $headers = fgetcsv($fp);
        if (!$headers) {
            $errorMsg = 'File silver_candidates.csv không có header hợp lệ.';
        } else {
            // Lấy index các cột cần hiển thị
            $colsNeeded = ['bank_ref', 'gl_doc', 'f_text', 'Recall@3', 'Rank'];
            $colIndex   = [];
            foreach ($colsNeeded as $col) {
                $idx = array_search($col, $headers, true);
                if ($idx === false) {
                    $colIndex[$col] = null;
                } else {
                    $colIndex[$col] = $idx;
                }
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
                    // Chỉ lưu lại 5 cột cần thiết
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
            // Nếu file có header nhưng không có dòng dữ liệu
            if ($totalRows === 0) {
                $errorMsg = 'Không có dữ liệu trong silver_candidates.csv.';
            }
        }
        fclose($fp);
    } else {
        $errorMsg = 'Không thể mở file silver_candidates.csv.';
    }
}

$totalPages = $totalRows > 0 ? (int)ceil($totalRows / $perPage) : 1;

$pageTitle = 'Silver Layer - Text Matching';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>Silver Layer - Text Matching</h1>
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
                <h2>Bảng Silver Layer (top-3 ứng viên)</h2>
                <p style="color:#6b7280;margin-top:4px;">
                    Dữ liệu được đọc trực tiếp từ file <code>output/silver_candidates.csv</code> sau khi chạy bước Silver Layer.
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
                    <a href="<?php echo '../output/silver_candidates.csv'; ?>" class="btn primary" download>
                        <i class="fas fa-download"></i> Tải file CSV
                    </a>
                </div>

                <div style="overflow:auto;max-height:70vh;border:1px solid #e5e7eb;border-radius:8px;">
                    <table class="table" style="width:100%;border-collapse:collapse;font-size:13px;min-width:800px;">
                        <thead style="position:sticky;top:0;background:#f9fafb;z-index:1;">
                            <tr>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">bank_ref</th>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">gl_doc</th>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">f_text</th>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">Recall@3</th>
                                <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">Rank</th>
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
                                    <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:140px;">
                                        <?php echo htmlspecialchars($row['f_text']); ?>
                                    </td>
                                    <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:120px;">
                                        <?php echo htmlspecialchars($row['Recall@3']); ?>
                                    </td>
                                    <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:80px;">
                                        <?php echo htmlspecialchars($row['Rank']); ?>
                                    </td>
                                </tr>
                            <?php endforeach; ?>

                            <?php if (empty($rows)): ?>
                                <tr>
                                    <td colspan="5" style="padding:16px;text-align:center;color:#6b7280;">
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

