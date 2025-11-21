<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập
checkPagePermission();

$username  = getUsername();
$userRole  = getUserRole();
$userId    = $_SESSION['user_id'] ?? 0;

// Đọc dữ liệu lịch sử từ thư mục logs
$historyData = [];
$maxLogs = 30; // Tối đa 30 bộ dữ liệu

// Tìm thư mục logs
$possibleLogsDirs = [
    __DIR__ . '/../../logs/',
    __DIR__ . '/../../../logs/',
    __DIR__ . '/../../../../logs/',
    __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/logs/',
    __DIR__ . '/../../../../Code_Fes_2025 (2)/Code_Fes_2025/logs/'
];

$logsDir = null;
foreach ($possibleLogsDirs as $dir) {
    if (is_dir($dir)) {
        $logsDir = $dir;
        break;
    }
}

if ($logsDir && is_dir($logsDir)) {
    // Lấy tất cả thư mục logs
    $logDirs = [];
    $dirs = scandir($logsDir);
    foreach ($dirs as $dir) {
        if ($dir !== '.' && $dir !== '..' && is_dir($logsDir . $dir)) {
            // Kiểm tra xem có file audit_log.json hoặc reconcile_summary.json không
            if (file_exists($logsDir . $dir . '/audit_log.json') || 
                file_exists($logsDir . $dir . '/reconcile_summary.json')) {
                $logDirs[] = $dir;
            }
        }
    }
    
    // Sắp xếp theo tên giảm dần (mới nhất trước)
    rsort($logDirs);
    
    // Xóa các thư mục cũ nếu có hơn 30 thư mục (chỉ giữ 30 gần nhất)
    if (count($logDirs) > $maxLogs) {
        $dirsToDelete = array_slice($logDirs, $maxLogs);
        foreach ($dirsToDelete as $dirToDelete) {
            $fullPath = $logsDir . $dirToDelete;
            if (is_dir($fullPath)) {
                // Xóa toàn bộ thư mục và nội dung
                $files = new RecursiveIteratorIterator(
                    new RecursiveDirectoryIterator($fullPath, RecursiveDirectoryIterator::SKIP_DOTS),
                    RecursiveIteratorIterator::CHILD_FIRST
                );
                
                foreach ($files as $fileinfo) {
                    $todo = ($fileinfo->isDir() ? 'rmdir' : 'unlink');
                    @$todo($fileinfo->getRealPath());
                }
                @rmdir($fullPath);
            }
        }
        // Cập nhật lại danh sách sau khi xóa
        $logDirs = array_slice($logDirs, 0, $maxLogs);
    }
    
    // Đọc dữ liệu từ các thư mục logs (tối đa 30)
    foreach ($logDirs as $logDir) {
        $logPath = $logsDir . $logDir . DIRECTORY_SEPARATOR;
        $auditLogFile = $logPath . 'audit_log.json';
        $summaryFile = $logPath . 'reconcile_summary.json';
        
        $matched = 0;
        $unmatched = 0;
        $duration = 0;
        $date = null;
        $status = 'success';
        $runId = $logDir;
        
        // Đọc từ audit_log.json (ưu tiên)
        if (file_exists($auditLogFile)) {
            $auditLog = json_decode(file_get_contents($auditLogFile), true);
            if ($auditLog) {
                $kpiData = $auditLog['kpi'] ?? [];
                $matched = intval($kpiData['matched'] ?? $kpiData['Matched'] ?? 0);
                $unmatched = intval($kpiData['unmatched'] ?? $kpiData['Unmatched'] ?? 0);
                
                // Lấy latency từ audit log
                if (isset($auditLog['latency'])) {
                    $latencyStr = str_replace('s', '', $auditLog['latency']);
                    $duration = floatval($latencyStr);
                }
                
                // Lấy thời gian
                if (isset($auditLog['created_at'])) {
                    try {
                        $dateObj = new DateTime($auditLog['created_at']);
                        $date = $dateObj->format('Y-m-d H:i:s');
                    } catch (Exception $e) {
                        $date = date('Y-m-d H:i:s', filemtime($auditLogFile));
                    }
                } else {
                    $date = date('Y-m-d H:i:s', filemtime($auditLogFile));
                }
                
                // Kiểm tra drift alert
                if (isset($auditLog['drift_alert']) && $auditLog['drift_alert']) {
                    $status = 'warning';
                }
            }
        }
        
        // Nếu không có từ audit_log.json, đọc từ reconcile_summary.json
        if (!$date && file_exists($summaryFile)) {
            $summary = json_decode(file_get_contents($summaryFile), true);
            if ($summary) {
                $kpiData = $summary['kpi'] ?? [];
                $matched = intval($kpiData['matched'] ?? 0);
                $unmatched = intval($kpiData['unmatched'] ?? 0);
                
                if (isset($summary['generated_at'])) {
                    try {
                        $dateObj = new DateTime($summary['generated_at']);
                        $date = $dateObj->format('Y-m-d H:i:s');
                    } catch (Exception $e) {
                        $date = date('Y-m-d H:i:s', filemtime($summaryFile));
                    }
                } else {
                    $date = date('Y-m-d H:i:s', filemtime($summaryFile));
                }
            }
        }
        
        // Nếu vẫn chưa có date, dùng thời gian tạo thư mục
        if (!$date) {
            $date = date('Y-m-d H:i:s', filemtime($logPath));
        }
        
        // Định dạng thời gian chạy
        $durationStr = 'N/A';
        if ($duration > 0) {
            $minutes = floor($duration);
            $seconds = round(($duration - $minutes) * 60);
            if ($minutes > 0) {
                $durationStr = "{$minutes}m {$seconds}s";
            } else {
                $durationStr = "{$seconds}s";
            }
        }
        
        // Lấy thông tin file từ input hash nếu có
        $files = 'N/A';
        if (file_exists($auditLogFile)) {
            $auditLog = json_decode(file_get_contents($auditLogFile), true);
            if ($auditLog && isset($auditLog['input_files_hash'])) {
                $fileHashes = $auditLog['input_files_hash'];
                $fileNames = array_keys($fileHashes);
                $files = implode(', ', $fileNames);
            }
        }
        
        $historyData[] = [
            'id'        => $runId,
            'date'      => $date,
            'user'      => $username, // Dùng user hiện tại vì logs không lưu user
            'action'    => 'Pipeline Processing',
            'files'     => $files,
            'status'    => $status,
            'matched'   => $matched,
            'unmatched' => $unmatched,
            'duration'  => $durationStr,
            'can_edit'  => false,
            'can_view'  => true,
        ];
    }
}

// Sắp xếp lại theo date giảm dần (mới nhất trước)
usort($historyData, function($a, $b) {
    return strtotime($b['date']) - strtotime($a['date']);
});

$totalRecords = count($historyData);
$totalPages = 1; // Không cần phân trang vì chỉ hiển thị tối đa 30 bộ

// Lấy ngày từ lần chạy gần nhất để điền vào filter
$latestDate = null;
$earliestDate = null;
if (!empty($historyData)) {
    $latestDate = $historyData[0]['date']; // Mới nhất (đã sắp xếp)
    $earliestDate = end($historyData)['date']; // Cũ nhất
}

// Chuyển đổi sang format YYYY-MM-DD cho input date
$latestDateFormatted = $latestDate ? date('Y-m-d', strtotime($latestDate)) : date('Y-m-d');
$earliestDateFormatted = $earliestDate ? date('Y-m-d', strtotime($earliestDate)) : date('Y-m-d', strtotime('-30 days'));

$pageTitle = 'Lịch sử đối soát';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>Lịch sử đối soát</h1>
        <div class="user-menu">
            <div class="user-info">
                <div class="user-avatar"><?php echo strtoupper(substr($username, 0, 1)); ?></div>
                <span class="user-name"><?php echo htmlspecialchars($username); ?></span>
            </div>
            <a href="../logout.php" class="logout-btn">
                <i class="fas fa-sign-out-alt"></i> Đăng xuất
            </a>
        </div>
    </div>

    <div class="page-content">
        <div class="history-container">
            <div class="history-header">
                <h2>
                    Lịch sử xử lý đối soát
                    <span style="color:#60a5fa;font-size:18px;text-shadow:0 0 10px rgba(96, 165, 250, 0.4);">
                        (<?php echo (int)$totalRecords; ?> bản ghi)
                    </span>
                </h2>
                <div class="filter-group">
                    <input type="date" id="filter-from-date" class="filter-input" placeholder="Từ ngày" 
                           value="<?php echo htmlspecialchars($earliestDateFormatted); ?>">
                    <input type="date" id="filter-to-date" class="filter-input" placeholder="Đến ngày" 
                           value="<?php echo htmlspecialchars($latestDateFormatted); ?>">
                    <select id="filter-status" class="filter-input">
                        <option value="">Tất cả trạng thái</option>
                        <option value="success">Thành công</option>
                        <option value="warning">Cảnh báo</option>
                        <option value="error">Lỗi</option>
                    </select>
                    <button class="btn-filter" onclick="applyFilter()">
                        <i class="fas fa-filter"></i> Lọc
                    </button>
                    <button class="btn-filter" onclick="resetFilter()" style="background: linear-gradient(135deg, rgba(100, 116, 139, 0.8) 0%, rgba(71, 85, 105, 0.8) 100%); box-shadow: 0 2px 4px rgba(0, 0, 0, 0.3), 0 0 15px rgba(100, 116, 139, 0.3);">
                        <i class="fas fa-redo"></i> Đặt lại
                    </button>
                </div>
            </div>

            <div class="history-grid" id="history-grid">
                <?php if (empty($historyData)): ?>
                    <div class="empty-state">
                        <i class="fas fa-inbox"></i>
                        <p>Chưa có bản ghi lịch sử nào trong thư mục logs.</p>
                        <p style="color: rgba(147, 197, 253, 0.7); font-size: 14px; margin-top: 10px;">Hãy chạy pipeline để tạo dữ liệu.</p>
                    </div>
                <?php else: ?>
                    <?php foreach ($historyData as $item): ?>
                        <div class="history-card" 
                             data-date="<?php echo date('Y-m-d', strtotime($item['date'])); ?>"
                             data-status="<?php echo htmlspecialchars($item['status']); ?>"
                             data-matched="<?php echo (int)$item['matched']; ?>"
                             data-unmatched="<?php echo (int)$item['unmatched']; ?>">
                            <div class="card-header">
                                <div class="card-status-badge status-<?php echo $item['status']; ?>">
                                    <i class="fas fa-<?php echo $item['status'] === 'success' ? 'check-circle' : ($item['status'] === 'warning' ? 'exclamation-triangle' : 'times-circle'); ?>"></i>
                                    <span><?php echo ucfirst($item['status']); ?></span>
                                </div>
                                <div class="card-date">
                                    <i class="fas fa-clock"></i>
                                    <?php echo date('d/m/Y H:i', strtotime($item['date'])); ?>
                                </div>
                            </div>
                            
                            <div class="card-body">
                                <div class="card-title-section">
                                    <h3 class="card-title">
                                        <i class="fas fa-cogs"></i>
                                        <?php echo htmlspecialchars($item['action']); ?>
                                    </h3>
                                    <div class="card-run-id">
                                        <i class="fas fa-hashtag"></i>
                                        <?php echo htmlspecialchars($item['id']); ?>
                                    </div>
                                </div>
                                
                                <div class="card-stats">
                                    <div class="stat-box stat-success">
                                        <div class="stat-icon">
                                            <i class="fas fa-check-double"></i>
                                        </div>
                                        <div class="stat-content">
                                            <div class="stat-label">Matched</div>
                                            <div class="stat-value"><?php echo number_format((int)$item['matched']); ?></div>
                                        </div>
                                    </div>
                                    
                                    <div class="stat-box stat-warning">
                                        <div class="stat-icon">
                                            <i class="fas fa-exclamation-circle"></i>
                                        </div>
                                        <div class="stat-content">
                                            <div class="stat-label">Unmatched</div>
                                            <div class="stat-value"><?php echo number_format((int)$item['unmatched']); ?></div>
                                        </div>
                                    </div>
                                    
                                    <div class="stat-box stat-info">
                                        <div class="stat-icon">
                                            <i class="fas fa-stopwatch"></i>
                                        </div>
                                        <div class="stat-content">
                                            <div class="stat-label">Thời gian</div>
                                            <div class="stat-value"><?php echo htmlspecialchars($item['duration']); ?></div>
                                        </div>
                                    </div>
                                </div>
                                
                                <div class="card-details">
                                    <div class="detail-item">
                                        <i class="fas fa-user"></i>
                                        <span class="detail-label">Người thực hiện:</span>
                                        <span class="detail-value"><?php echo htmlspecialchars($item['user']); ?></span>
                                    </div>
                                    <div class="detail-item">
                                        <i class="fas fa-file-alt"></i>
                                        <span class="detail-label">Files:</span>
                                        <span class="detail-value"><?php echo htmlspecialchars($item['files']); ?></span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    <?php endforeach; ?>
                <?php endif; ?>
            </div>

            <?php if ($totalPages > 1): ?>
                <div class="pagination">
                    <?php for ($i = 1; $i <= $totalPages; $i++): ?>
                        <a href="?page=<?php echo $i; ?>"
                           class="page-link <?php echo $i === $page ? 'active' : ''; ?>">
                            <?php echo $i; ?>
                        </a>
                    <?php endfor; ?>
                </div>
            <?php endif; ?>
        </div>
    </div>
</div>

<style>
/* History Page Styles - Dark Theme */
.history-container {
    max-width: 1400px;
    margin: 0 auto;
}

.history-header {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 25px 30px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2),
        inset 0 1px 0 rgba(255, 255, 255, 0.05);
    margin-bottom: 30px;
    border: 1px solid rgba(59, 130, 246, 0.3);
    backdrop-filter: blur(10px);
    position: relative;
}

.history-header::before {
    content: '';
    position: absolute;
    top: 0;
    left: 0;
    right: 0;
    height: 2px;
    background: linear-gradient(90deg, transparent, rgba(59, 130, 246, 0.6), transparent);
    border-radius: 16px 16px 0 0;
}

.history-header h2 {
    font-size: 24px;
    color: #60a5fa;
    margin-bottom: 20px;
    font-weight: 600;
    text-shadow: 0 0 15px rgba(96, 165, 250, 0.4);
}

.filter-group {
    display: flex;
    gap: 15px;
    flex-wrap: wrap;
    align-items: center;
}

.filter-input {
    padding: 10px 15px;
    border: 2px solid rgba(59, 130, 246, 0.3);
    border-radius: 12px;
    font-size: 14px;
    transition: all 0.3s ease;
    background: rgba(30, 41, 59, 0.6);
    color: #e0e7ff;
    backdrop-filter: blur(10px);
}

.filter-input:focus {
    outline: none;
    border-color: rgba(59, 130, 246, 0.6);
    box-shadow: 
        0 0 0 4px rgba(59, 130, 246, 0.15),
        0 0 20px rgba(59, 130, 246, 0.3);
    background: rgba(59, 130, 246, 0.1);
}

.btn-filter {
    padding: 10px 20px;
    background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
    color: white;
    border: none;
    border-radius: 12px;
    cursor: pointer;
    font-weight: 500;
    transition: all 0.3s ease;
    display: flex;
    align-items: center;
    gap: 8px;
    box-shadow: 
        0 2px 4px rgba(0, 0, 0, 0.3),
        0 0 20px rgba(59, 130, 246, 0.4);
}

.btn-filter:hover {
    transform: translateY(-2px);
    box-shadow: 
        0 4px 8px rgba(0, 0, 0, 0.4),
        0 0 30px rgba(59, 130, 246, 0.6);
    background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
}

/* History Grid */
.history-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(380px, 1fr));
    gap: 25px;
    margin-bottom: 30px;
}

/* History Card - Dark Theme */
.history-card {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    overflow: hidden;
    transition: all 0.3s ease;
    border-left: 5px solid #3b82f6;
    border: 1px solid rgba(59, 130, 246, 0.3);
    backdrop-filter: blur(10px);
}

.history-card:hover {
    transform: translateY(-6px);
    box-shadow: 
        0 12px 32px rgba(0, 0, 0, 0.5),
        0 0 30px rgba(59, 130, 246, 0.3);
    border-left-color: #60a5fa;
    border-color: rgba(59, 130, 246, 0.5);
}

.card-header {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(99, 102, 241, 0.1) 100%);
    padding: 15px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 2px solid rgba(59, 130, 246, 0.2);
}

.card-status-badge {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 6px 12px;
    border-radius: 20px;
    font-size: 13px;
    font-weight: 600;
}

.card-status-badge.status-success {
    background: linear-gradient(135deg, rgba(16, 185, 129, 0.2) 0%, rgba(5, 150, 105, 0.15) 100%);
    color: #34d399;
    box-shadow: 
        0 2px 8px rgba(16, 185, 129, 0.3),
        0 0 15px rgba(16, 185, 129, 0.2);
    border: 1px solid rgba(16, 185, 129, 0.3);
}

.card-status-badge.status-warning {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.2) 0%, rgba(217, 119, 6, 0.15) 100%);
    color: #fbbf24;
    box-shadow: 
        0 2px 8px rgba(245, 158, 11, 0.3),
        0 0 15px rgba(245, 158, 11, 0.2);
    border: 1px solid rgba(245, 158, 11, 0.3);
}

.card-status-badge.status-error {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.2) 0%, rgba(220, 38, 38, 0.15) 100%);
    color: #f87171;
    box-shadow: 
        0 2px 8px rgba(239, 68, 68, 0.3),
        0 0 15px rgba(239, 68, 68, 0.2);
    border: 1px solid rgba(239, 68, 68, 0.3);
}

.card-date {
    display: flex;
    align-items: center;
    gap: 6px;
    color: #60a5fa;
    font-size: 13px;
    font-weight: 500;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.card-body {
    padding: 20px;
}

.card-title-section {
    margin-bottom: 20px;
    padding-bottom: 15px;
    border-bottom: 2px solid #dbeafe;
}

.card-title {
    font-size: 18px;
    color: #ffffff;
    margin-bottom: 8px;
    display: flex;
    align-items: center;
    gap: 10px;
    font-weight: 600;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.card-title i {
    color: #60a5fa;
    text-shadow: 0 0 15px rgba(96, 165, 250, 0.5);
}

.card-run-id {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 14px;
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(99, 102, 241, 0.1) 100%);
    border-radius: 8px;
    font-size: 12px;
    color: #60a5fa;
    font-family: 'Courier New', monospace;
    font-weight: 600;
    border: 1px solid rgba(59, 130, 246, 0.3);
    box-shadow: 0 0 10px rgba(59, 130, 246, 0.2);
}

.card-stats {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-bottom: 20px;
    min-width: 0;
}

.card-stats > * {
    min-width: 0;
}

.stat-box {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.6) 0%, rgba(15, 23, 42, 0.5) 100%);
    padding: 15px 12px;
    border-radius: 12px;
    display: flex;
    align-items: center;
    gap: 10px;
    transition: all 0.3s ease;
    border: 1px solid rgba(59, 130, 246, 0.2);
    backdrop-filter: blur(10px);
    min-width: 0;
    overflow: visible;
    flex-shrink: 1;
}

.stat-box:hover {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.15) 0%, rgba(99, 102, 241, 0.1) 100%);
    transform: translateY(-3px);
    box-shadow: 
        0 4px 12px rgba(0, 0, 0, 0.3),
        0 0 20px rgba(59, 130, 246, 0.2);
    border-color: rgba(59, 130, 246, 0.4);
}

.stat-box.stat-success {
    border-left: 4px solid #22c55e;
    border-color: rgba(34, 197, 94, 0.2);
}

.stat-box.stat-warning {
    border-left: 4px solid #facc15;
    border-color: rgba(250, 204, 21, 0.2);
}

.stat-box.stat-info {
    border-left: 4px solid #3b82f6;
    border-color: rgba(59, 130, 246, 0.2);
}

.stat-icon {
    width: 38px;
    height: 38px;
    border-radius: 10px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    flex-shrink: 0;
}

.stat-box.stat-success .stat-icon {
    background: linear-gradient(135deg, #10b981 0%, #059669 100%);
    color: #ffffff;
    box-shadow: 
        0 0 25px rgba(16, 185, 129, 0.5),
        0 4px 12px rgba(0, 0, 0, 0.3);
}

.stat-box.stat-warning .stat-icon {
    background: linear-gradient(135deg, #f59e0b 0%, #d97706 100%);
    color: #ffffff;
    box-shadow: 
        0 0 25px rgba(245, 158, 11, 0.5),
        0 4px 12px rgba(0, 0, 0, 0.3);
}

.stat-box.stat-info .stat-icon {
    background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
    color: #ffffff;
    box-shadow: 
        0 0 25px rgba(59, 130, 246, 0.5),
        0 4px 12px rgba(0, 0, 0, 0.3);
}

.stat-content {
    flex: 1;
    min-width: 0;
    overflow: visible;
}

.stat-label {
    font-size: 11px;
    color: rgba(147, 197, 253, 0.7);
    text-transform: uppercase;
    letter-spacing: 0.5px;
    margin-bottom: 4px;
    font-weight: 600;
    white-space: nowrap;
    overflow: visible;
}

.stat-value {
    font-size: 18px;
    font-weight: 700;
    color: #ffffff;
    white-space: nowrap;
    overflow: visible;
    text-overflow: clip;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
    word-break: keep-all;
    line-height: 1.2;
}

.card-details {
    display: flex;
    flex-direction: column;
    gap: 12px;
}

.detail-item {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    padding: 12px;
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.6) 0%, rgba(15, 23, 42, 0.5) 100%);
    border-radius: 10px;
    font-size: 13px;
    border: 1px solid rgba(59, 130, 246, 0.2);
    backdrop-filter: blur(10px);
}

.detail-item i {
    color: #60a5fa;
    margin-top: 2px;
    flex-shrink: 0;
    font-size: 16px;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.detail-label {
    color: #60a5fa;
    font-weight: 600;
    min-width: 120px;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.2);
}

.detail-value {
    color: rgba(224, 231, 255, 0.9);
    flex: 1;
    word-break: break-word;
    font-weight: 500;
}

/* Empty State - Dark Theme */
.empty-state {
    grid-column: 1 / -1;
    text-align: center;
    padding: 60px 20px;
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    border: 2px dashed rgba(59, 130, 246, 0.3);
    backdrop-filter: blur(10px);
}

.empty-state i {
    font-size: 64px;
    color: rgba(96, 165, 250, 0.5);
    margin-bottom: 20px;
    text-shadow: 0 0 20px rgba(96, 165, 250, 0.3);
}

.empty-state p {
    font-size: 16px;
    color: rgba(147, 197, 253, 0.8);
    font-weight: 500;
}

/* Responsive */
@media (max-width: 768px) {
    .history-grid {
        grid-template-columns: 1fr;
    }
    
    .card-stats {
        grid-template-columns: 1fr;
    }
    
    .filter-group {
        flex-direction: column;
    }
    
    .filter-input,
    .btn-filter {
        width: 100%;
    }
}

@media (max-width: 480px) {
    .history-header {
        padding: 20px;
    }
    
    .card-body {
        padding: 15px;
    }
    
    .card-stats {
        gap: 10px;
    }
    
    .stat-box {
        padding: 12px;
    }
}
</style>

<script>
// Dữ liệu lịch sử từ PHP
const historyData = <?php echo json_encode($historyData, JSON_UNESCAPED_UNICODE); ?>;

// Hàm lọc dữ liệu
function applyFilter() {
    const fromDate = document.getElementById('filter-from-date').value;
    const toDate = document.getElementById('filter-to-date').value;
    const status = document.getElementById('filter-status').value;
    
    const cards = document.querySelectorAll('.history-card');
    let visibleCount = 0;
    
    cards.forEach(card => {
        const cardDate = card.getAttribute('data-date');
        const cardStatus = card.getAttribute('data-status');
        
        let show = true;
        
        // Lọc theo ngày
        if (fromDate && cardDate < fromDate) {
            show = false;
        }
        if (toDate && cardDate > toDate) {
            show = false;
        }
        
        // Lọc theo trạng thái
        if (status && cardStatus !== status) {
            show = false;
        }
        
        if (show) {
            card.style.display = 'block';
            visibleCount++;
        } else {
            card.style.display = 'none';
        }
    });
    
    // Hiển thị thông báo nếu không có kết quả
    const emptyState = document.querySelector('.empty-state');
    if (visibleCount === 0 && cards.length > 0) {
        if (!emptyState || emptyState.parentElement !== document.getElementById('history-grid')) {
            const grid = document.getElementById('history-grid');
            const emptyMsg = document.createElement('div');
            emptyMsg.className = 'empty-state';
            emptyMsg.innerHTML = `
                <i class="fas fa-search"></i>
                <p>Không tìm thấy bản ghi nào phù hợp với bộ lọc.</p>
                <p style="color: #64748b; font-size: 14px; margin-top: 10px;">Vui lòng thử lại với tiêu chí khác.</p>
            `;
            grid.appendChild(emptyMsg);
        }
    } else if (emptyState && emptyState.parentElement === document.getElementById('history-grid')) {
        emptyState.remove();
    }
    
    // Cập nhật số lượng bản ghi
    const countSpan = document.querySelector('.history-header h2 span');
    if (countSpan) {
        countSpan.textContent = `(${visibleCount} bản ghi)`;
    }
}

// Hàm đặt lại bộ lọc
function resetFilter() {
    document.getElementById('filter-from-date').value = '<?php echo htmlspecialchars($earliestDateFormatted); ?>';
    document.getElementById('filter-to-date').value = '<?php echo htmlspecialchars($latestDateFormatted); ?>';
    document.getElementById('filter-status').value = '';
    
    // Hiển thị tất cả cards
    const cards = document.querySelectorAll('.history-card');
    cards.forEach(card => {
        card.style.display = 'block';
    });
    
    // Xóa empty state nếu có
    const emptyState = document.querySelector('.empty-state');
    if (emptyState && emptyState.parentElement === document.getElementById('history-grid')) {
        emptyState.remove();
    }
    
    // Cập nhật số lượng bản ghi
    const countSpan = document.querySelector('.history-header h2 span');
    if (countSpan) {
        countSpan.textContent = '(<?php echo (int)$totalRecords; ?> bản ghi)';
    }
}

// Tự động lọc khi thay đổi input
document.addEventListener('DOMContentLoaded', function() {
    const filterInputs = document.querySelectorAll('#filter-from-date, #filter-to-date, #filter-status');
    filterInputs.forEach(input => {
        input.addEventListener('change', applyFilter);
    });
    
    // Áp dụng filter ban đầu nếu có giá trị
    if (document.getElementById('filter-from-date').value || 
        document.getElementById('filter-to-date').value || 
        document.getElementById('filter-status').value) {
        applyFilter();
    }
});
</script>

<?php include '../includes/footer.php'; ?>

