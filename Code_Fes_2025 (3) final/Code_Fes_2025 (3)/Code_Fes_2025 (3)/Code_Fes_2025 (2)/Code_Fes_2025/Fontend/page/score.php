<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập
checkPagePermission();

$username = getUsername();

// Xác định thư mục output (chứa scored_candidates_full.csv)
$currentDir = realpath(__DIR__);        // Fontend/page/
$fontendDir = dirname($currentDir);     // Fontend/
$rootDir    = dirname($fontendDir);     // Root dự án
$outputDir  = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;

if (!is_dir($outputDir)) {
    // Thử một số đường dẫn dự phòng (phòng khi deploy khác cấu trúc)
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

$scoreFile = $outputDir ? $outputDir . 'scored_candidates_full.csv' : null;
$headers   = [];
$rows      = [];
$errorMsg  = null;

// Phân trang đơn giản
$perPage = 50;
$page    = isset($_GET['page']) ? max(1, (int)$_GET['page']) : 1;
$totalRows = 0;

if (!$scoreFile || !file_exists($scoreFile)) {
    $errorMsg = 'Không tìm thấy file scored_candidates_full.csv trong thư mục output. Hãy chạy hệ thống đối soát để sinh file này.';
} else {
    if (($fp = fopen($scoreFile, 'r')) !== false) {
        // Đọc header
        $headers = fgetcsv($fp);
        if (!$headers) {
            $errorMsg = 'File scored_candidates_full.csv không có header hợp lệ.';
        } else {
            $start = ($page - 1) * $perPage;
            $end   = $start + $perPage - 1;

            $index = 0;
            while (($row = fgetcsv($fp)) !== false) {
                // Bỏ qua dòng rỗng
                if (count(array_filter($row, 'strlen')) === 0) {
                    continue;
                }
                if (count($row) < count($headers)) {
                    // Bổ sung cho đủ cột nếu thiếu
                    $row = array_pad($row, count($headers), '');
                }

                if ($index >= $start && $index <= $end) {
                    $rows[] = $row;
                }
                $index++;
            }
            $totalRows = $index;
        }
        fclose($fp);
    } else {
        $errorMsg = 'Không thể mở file scored_candidates_full.csv.';
    }
}

// Nếu file đọc được nhưng không có dòng dữ liệu nào
if (!$errorMsg && $totalRows === 0) {
    $errorMsg = 'Không có dữ liệu trong scored_candidates_full.csv.';
}

$totalPages = $totalRows > 0 ? (int)ceil($totalRows / $perPage) : 1;

$pageTitle = 'Chấm điểm - Scored Candidates';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>Chấm điểm ứng viên khớp</h1>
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
                <h2>Bảng scored_candidates_full</h2>
                <p style="color:#6b7280;margin-top:4px;">
                    Dữ liệu được đọc trực tiếp từ file <code>output/scored_candidates_full.csv</code> mỗi khi hệ thống chạy xong.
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
                    <a href="<?php echo '../output/scored_candidates_full.csv'; ?>" class="btn primary" download>
                        <i class="fas fa-download"></i> Tải file CSV
                    </a>
                </div>

                <div style="overflow:auto;max-height:70vh;border:1px solid #e5e7eb;border-radius:8px;">
                    <table class="table" style="width:100%;border-collapse:collapse;font-size:13px;min-width:1200px;">
                        <thead style="position:sticky;top:0;background:#f9fafb;z-index:1;">
                            <tr>
                                <?php foreach ($headers as $col): ?>
                                    <th style="padding:8px 10px;border-bottom:1px solid #e5e7eb;text-align:left;white-space:nowrap;">
                                        <?php echo htmlspecialchars($col); ?>
                                    </th>
                                <?php endforeach; ?>
                            </tr>
                        </thead>
                        <tbody>
                            <?php foreach ($rows as $row): ?>
                                <?php
                                // Tô màu dòng theo match_label nếu có
                                $rowAssoc = array_combine($headers, $row);
                                $matchLabel = $rowAssoc['match_label'] ?? '';
                                $rowBg = '';
                                if ($matchLabel === 'matched') {
                                    $rowBg = 'background:#ecfdf3;'; // xanh nhạt
                                } elseif ($matchLabel === 'review') {
                                    $rowBg = 'background:#fffbeb;'; // vàng nhạt
                                } elseif ($matchLabel === 'unmatched') {
                                    $rowBg = 'background:#fef2f2;'; // đỏ nhạt
                                }
                                ?>
                                <tr style="<?php echo $rowBg; ?>">
                                    <?php foreach ($row as $cell): ?>
                                        <td style="padding:6px 10px;border-bottom:1px solid #f3f4f6;max-width:260px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                                            <?php echo htmlspecialchars($cell); ?>
                                        </td>
                                    <?php endforeach; ?>
                                </tr>
                            <?php endforeach; ?>

                            <?php if (empty($rows)): ?>
                                <tr>
                                    <td colspan="<?php echo count($headers); ?>" style="padding:16px;text-align:center;color:#6b7280;">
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
