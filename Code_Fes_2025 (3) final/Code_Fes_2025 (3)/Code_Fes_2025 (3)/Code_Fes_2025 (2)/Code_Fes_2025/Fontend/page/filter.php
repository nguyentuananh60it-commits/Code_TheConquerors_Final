<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập
checkPagePermission();

$username = getUsername();

// Đọc kết quả từ Python output - tìm thư mục output (giống report.php)
$currentDir = realpath(__DIR__); // Fontend/page/
$fontendDir = dirname($currentDir); // Fontend/
$rootDir = dirname($fontendDir); // Root (Code_Fes_2025)
$outputDir = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;

// Kiểm tra và tìm đường dẫn đúng nếu không tìm thấy
if (!is_dir($outputDir)) {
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

// Đảm bảo outputDir có DIRECTORY_SEPARATOR ở cuối
if ($outputDir && substr($outputDir, -1) !== DIRECTORY_SEPARATOR) {
    $outputDir .= DIRECTORY_SEPARATOR;
}

// Đọc tất cả dữ liệu từ reconcile_result.csv
$allData = [];
$matchTypes = [];
$mismatchTypes = [];
$notes = [];

if ($outputDir) {
    // Ưu tiên: Đọc reconcile_result.csv từ thư mục logs gần nhất
    $reconcileFile = null;
    
    // Tìm thư mục logs và lấy file reconcile_result.csv gần nhất
    $possibleLogsDirs = [
        dirname($outputDir) . DIRECTORY_SEPARATOR . 'logs' . DIRECTORY_SEPARATOR,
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
    
    // Tìm file reconcile_result.csv gần nhất trong logs
    if ($logsDir && is_dir($logsDir)) {
        $logDirs = [];
        $dirs = scandir($logsDir);
        foreach ($dirs as $dir) {
            if ($dir !== '.' && $dir !== '..' && is_dir($logsDir . $dir)) {
                $reconcileInLog = $logsDir . $dir . DIRECTORY_SEPARATOR . 'reconcile_result.csv';
                if (file_exists($reconcileInLog)) {
                    $logDirs[] = $dir;
                }
            }
        }
        
        // Sắp xếp theo tên (giảm dần để lấy mới nhất)
        rsort($logDirs);
        
        if (!empty($logDirs)) {
            $latestLogDir = $logsDir . $logDirs[0] . DIRECTORY_SEPARATOR;
            $reconcileFile = $latestLogDir . 'reconcile_result.csv';
        }
    }
    
    // Fallback: Đọc từ output directory nếu không có trong logs
    if (!$reconcileFile || !file_exists($reconcileFile)) {
        $reconcileFile = $outputDir . 'reconcile_result.csv';
    }
    
    // Đọc reconcile_result.csv
    if (file_exists($reconcileFile)) {
        $file = fopen($reconcileFile, 'r');
        if ($file) {
            // Bỏ qua BOM nếu có
            $bom = fread($file, 3);
            if ($bom !== "\xEF\xBB\xBF") {
                rewind($file);
            }
            
            $headers = fgetcsv($file);
            // Normalize header names (trim spaces)
            if ($headers) {
                $headers = array_map('trim', $headers);
            }
            
            while (($row = fgetcsv($file)) !== false) {
                // Bỏ qua dòng trống
                if (empty(array_filter($row))) {
                    continue;
                }
                
                // Đảm bảo số cột khớp với header
                if (count($row) >= count($headers)) {
                    $row = array_slice($row, 0, count($headers));
                    $data = array_combine($headers, $row);
                } elseif (count($row) > 0) {
                    $row = array_pad($row, count($headers), '');
                    $data = array_combine($headers, $row);
                } else {
                    continue;
                }
                
                // Normalize dữ liệu (trim spaces)
                foreach ($data as $key => $value) {
                    $data[$key] = trim($value ?? '');
                }
                
                $matchStatus = strtoupper(trim($data['match_status'] ?? ''));
                $matchType = trim($data['match_type'] ?? '');
                $mismatchType = trim($data['mismatch_type'] ?? '');
                $note = trim($data['note'] ?? '');
                
                // Thu thập các giá trị unique
                if (!empty($matchType) && !in_array($matchType, $matchTypes)) {
                    $matchTypes[] = $matchType;
                }
                if (!empty($mismatchType) && !in_array($mismatchType, $mismatchTypes)) {
                    $mismatchTypes[] = $mismatchType;
                }
                if (!empty($note) && !in_array($note, $notes)) {
                    $notes[] = $note;
                }
                
                // Chuyển đổi match_status sang format hiển thị
                $status = 'Unmatched';
                if ($matchStatus === 'MATCH') {
                    $status = 'Matched';
                } elseif ($matchStatus === 'REVIEW') {
                    $status = 'Review';
                }
                
                // Lấy amount từ các cột có thể có
                $amount = 0;
                if (isset($data['amount_vnd']) && !empty($data['amount_vnd'])) {
                    $amount = floatval(str_replace([',', '"'], '', $data['amount_vnd']));
                }
                
                $allData[] = [
                    'bank_ref' => trim($data['bank_ref'] ?? ''),
                    'gl_doc' => trim($data['gl_doc'] ?? ''),
                    'amount' => $amount,
                    'status' => $status,
                    'match_score' => isset($data['match_score']) && $data['match_score'] !== '' && is_numeric($data['match_score']) ? floatval($data['match_score']) : 0,
                    'match_type' => $matchType,
                    'mismatch_type' => $mismatchType,
                    'note' => $note,
                    'explanation' => trim($data['explanation'] ?? ''),
                    'business_type' => trim($data['business_type'] ?? '')
                ];
            }
            fclose($file);
        }
    }
}

// Sắp xếp các mảng để hiển thị đẹp
sort($matchTypes);
sort($mismatchTypes);
sort($notes);

$pageTitle = 'Bảng lọc - Đối soát';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1><i class="fas fa-filter"></i> Bảng lọc</h1>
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
        <div class="filter-container">
            <!-- Filter Controls -->
            <div class="filter-controls">
                <div class="filter-group">
                    <label><i class="fas fa-check-circle"></i> Trạng thái:</label>
                    <div class="filter-buttons">
                        <button class="filter-btn active" data-filter="status" data-value="all">
                            All <span class="count" id="count-all">0</span>
                        </button>
                        <button class="filter-btn" data-filter="status" data-value="Matched">
                            Matched <span class="count" id="count-matched">0</span>
                        </button>
                        <button class="filter-btn" data-filter="status" data-value="Unmatched">
                            Unmatched <span class="count" id="count-unmatched">0</span>
                        </button>
                        <button class="filter-btn" data-filter="status" data-value="Review">
                            Review <span class="count" id="count-review">0</span>
                        </button>
                    </div>
                </div>

                <div class="filter-group">
                    <label><i class="fas fa-tags"></i> Match Type:</label>
                    <div class="filter-buttons" id="match-type-buttons">
                        <button class="filter-btn active" data-filter="match_type" data-value="all">
                            All <span class="count" id="count-match-type-all">0</span>
                        </button>
                        <?php foreach ($matchTypes as $mt): ?>
                        <button class="filter-btn" data-filter="match_type" data-value="<?php echo htmlspecialchars($mt); ?>">
                            <?php echo htmlspecialchars($mt); ?> <span class="count" id="count-match-type-<?php echo htmlspecialchars(str_replace([' ', '/', '_'], ['-', '-', '-'], $mt)); ?>">0</span>
                        </button>
                        <?php endforeach; ?>
                    </div>
                </div>

                <div class="filter-group">
                    <label><i class="fas fa-exclamation-triangle"></i> Mismatch Type:</label>
                    <div class="filter-buttons" id="mismatch-type-buttons">
                        <button class="filter-btn active" data-filter="mismatch_type" data-value="all">
                            All <span class="count" id="count-mismatch-type-all">0</span>
                        </button>
                        <?php foreach ($mismatchTypes as $mmt): ?>
                        <button class="filter-btn" data-filter="mismatch_type" data-value="<?php echo htmlspecialchars($mmt); ?>">
                            <?php echo htmlspecialchars($mmt); ?> <span class="count" id="count-mismatch-type-<?php echo htmlspecialchars(str_replace([' ', '/', '_'], ['-', '-', '-'], $mmt)); ?>">0</span>
                        </button>
                        <?php endforeach; ?>
                    </div>
                </div>

                <div class="filter-group">
                    <label><i class="fas fa-sticky-note"></i> Note:</label>
                    <div class="filter-buttons" id="note-buttons">
                        <button class="filter-btn active" data-filter="note" data-value="all">
                            All <span class="count" id="count-note-all">0</span>
                        </button>
                        <?php foreach ($notes as $note): ?>
                        <?php 
                        $noteShort = strlen($note) > 30 ? substr($note, 0, 30) . '...' : $note;
                        $noteId = preg_replace('/[^a-zA-Z0-9]/', '-', $note);
                        ?>
                        <button class="filter-btn" data-filter="note" data-value="<?php echo htmlspecialchars($note); ?>" title="<?php echo htmlspecialchars($note); ?>">
                            <?php echo htmlspecialchars($noteShort); ?> <span class="count" id="count-note-<?php echo htmlspecialchars($noteId); ?>">0</span>
                        </button>
                        <?php endforeach; ?>
                    </div>
                </div>

                <div class="filter-actions">
                    <button onclick="resetFilters()" class="btn-reset">
                        <i class="fas fa-redo"></i> Reset
                    </button>
                    <button onclick="exportFiltered()" class="btn-export">
                        <i class="fas fa-download"></i> Xuất dữ liệu
                    </button>
                </div>
            </div>

            <!-- Results Summary -->
            <div class="results-summary">
                <div class="summary-item">
                    <i class="fas fa-list"></i>
                    <span>Hiển thị: <strong id="showing-count">0</strong> / <strong id="total-count">0</strong></span>
                </div>
                <div class="summary-item">
                    <i class="fas fa-filter"></i>
                    <span>Bộ lọc: <strong id="active-filters">Không có</strong></span>
                </div>
            </div>

            <!-- Data Table -->
            <div class="table-container">
                <?php if (count($allData) > 0): ?>
                <div class="table-wrapper">
                    <table class="filter-table">
                        <thead>
                            <tr>
                                <th>STT</th>
                                <th>Bank Ref</th>
                                <th>GL Doc</th>
                                <th>Số tiền</th>
                                <th>Trạng thái</th>
                                <th>Match Type</th>
                                <th>Mismatch Type</th>
                                <th>Note</th>
                                <th>Điểm khớp</th>
                                <th>Giải thích</th>
                            </tr>
                        </thead>
                        <tbody id="data-tbody">
                            <?php foreach ($allData as $index => $row): ?>
                            <tr data-status="<?php echo htmlspecialchars($row['status']); ?>" 
                                data-match-type="<?php echo htmlspecialchars($row['match_type']); ?>" 
                                data-mismatch-type="<?php echo htmlspecialchars($row['mismatch_type']); ?>" 
                                data-note="<?php echo htmlspecialchars($row['note']); ?>">
                                <td><?php echo $index + 1; ?></td>
                                <td><?php echo htmlspecialchars($row['bank_ref']); ?></td>
                                <td><?php echo htmlspecialchars($row['gl_doc']); ?></td>
                                <td class="amount"><?php echo number_format($row['amount'], 0); ?></td>
                                <td>
                                    <span class="status-badge status-<?php echo strtolower($row['status']); ?>">
                                        <?php echo htmlspecialchars($row['status']); ?>
                                    </span>
                                </td>
                                <td>
                                    <span class="type-badge type-<?php echo strtolower(str_replace('_', '-', $row['match_type'])); ?>">
                                        <?php echo htmlspecialchars($row['match_type'] ?: '-'); ?>
                                    </span>
                                </td>
                                <td><?php echo htmlspecialchars($row['mismatch_type'] ?: '-'); ?></td>
                                <td class="note-cell" title="<?php echo htmlspecialchars($row['note']); ?>">
                                    <?php echo htmlspecialchars(strlen($row['note']) > 50 ? substr($row['note'], 0, 50) . '...' : ($row['note'] ?: '-')); ?>
                                </td>
                                <td><?php echo number_format($row['match_score'], 2); ?></td>
                                <td class="explanation-cell" title="<?php echo htmlspecialchars($row['explanation']); ?>">
                                    <?php echo htmlspecialchars(strlen($row['explanation']) > 80 ? substr($row['explanation'], 0, 80) . '...' : ($row['explanation'] ?: '-')); ?>
                                </td>
                            </tr>
                            <?php endforeach; ?>
                        </tbody>
                    </table>
                </div>
                <?php else: ?>
                <div class="no-data">
                    <i class="fas fa-inbox"></i>
                    <p>Chưa có dữ liệu. Vui lòng <a href="upload.php">upload file</a> và chạy pipeline.</p>
                </div>
                <?php endif; ?>
            </div>
        </div>
    </div>
</div>

<style>
.filter-container {
    max-width: 1400px;
    margin: 0 auto;
}

.filter-controls {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 25px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    margin-bottom: 20px;
    backdrop-filter: blur(10px);
    border: 1px solid rgba(59, 130, 246, 0.3);
}

.filter-group {
    margin-bottom: 20px;
}

.filter-group:last-child {
    margin-bottom: 0;
}

.filter-group label {
    display: block;
    font-weight: 600;
    color: #60a5fa;
    margin-bottom: 12px;
    font-size: 14px;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.filter-group label i {
    margin-right: 8px;
    color: #60a5fa;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.4);
}

.filter-buttons {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
}

.filter-btn {
    padding: 10px 20px;
    border: 2px solid rgba(59, 130, 246, 0.3);
    background: rgba(30, 41, 59, 0.6);
    border-radius: 12px;
    cursor: pointer;
    transition: all 0.3s;
    font-weight: 500;
    font-size: 14px;
    color: rgba(224, 231, 255, 0.9);
    display: flex;
    align-items: center;
    gap: 8px;
    backdrop-filter: blur(10px);
}

.filter-btn:hover {
    border-color: rgba(59, 130, 246, 0.6);
    background: rgba(59, 130, 246, 0.15);
    box-shadow: 0 0 15px rgba(59, 130, 246, 0.2);
}

.filter-btn.active {
    background: linear-gradient(135deg, #3b82f6 0%, #6366f1 100%);
    color: white;
    border-color: #3b82f6;
    box-shadow: 
        0 2px 4px rgba(0, 0, 0, 0.3),
        0 0 20px rgba(59, 130, 246, 0.4);
}

.filter-btn .count {
    background: rgba(0,0,0,0.2);
    padding: 2px 8px;
    border-radius: 10px;
    font-size: 12px;
}

.filter-btn.active .count {
    background: rgba(255,255,255,0.3);
}

.filter-actions {
    display: flex;
    gap: 10px;
    margin-top: 20px;
    padding-top: 20px;
    border-top: 1px solid rgba(59, 130, 246, 0.2);
}

.btn-reset, .btn-export {
    padding: 10px 20px;
    border: none;
    border-radius: 12px;
    cursor: pointer;
    font-weight: 600;
    font-size: 14px;
    transition: all 0.3s;
    box-shadow: 
        0 2px 4px rgba(0, 0, 0, 0.3),
        0 0 15px rgba(0, 0, 0, 0.2);
}

.btn-reset {
    background: linear-gradient(135deg, rgba(100, 116, 139, 0.8) 0%, rgba(71, 85, 105, 0.8) 100%);
    color: white;
}

.btn-reset:hover {
    background: linear-gradient(135deg, rgba(71, 85, 105, 0.9) 0%, rgba(51, 65, 85, 0.9) 100%);
    transform: translateY(-2px);
    box-shadow: 
        0 4px 8px rgba(0, 0, 0, 0.4),
        0 0 20px rgba(100, 116, 139, 0.3);
}

.btn-export {
    background: linear-gradient(135deg, #10b981 0%, #059669 100%);
    color: white;
    box-shadow: 
        0 2px 4px rgba(0, 0, 0, 0.3),
        0 0 20px rgba(16, 185, 129, 0.4);
}

.btn-export:hover {
    transform: translateY(-2px);
    box-shadow: 
        0 4px 8px rgba(0, 0, 0, 0.4),
        0 0 30px rgba(16, 185, 129, 0.6);
    background: linear-gradient(135deg, #059669 0%, #047857 100%);
}

.results-summary {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 15px 25px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    margin-bottom: 20px;
    display: flex;
    gap: 30px;
    align-items: center;
    backdrop-filter: blur(10px);
    border: 1px solid rgba(59, 130, 246, 0.3);
}

.summary-item {
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 14px;
    color: rgba(224, 231, 255, 0.9);
}

.summary-item i {
    color: #60a5fa;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.4);
}

.summary-item strong {
    color: #60a5fa;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.table-container {
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    padding: 25px;
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(59, 130, 246, 0.3);
}

.filter-table {
    width: 100%;
    border-collapse: collapse;
}

.filter-table thead {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.3) 0%, rgba(99, 102, 241, 0.2) 100%);
    color: #60a5fa;
}

.filter-table th {
    padding: 15px;
    text-align: left;
    font-weight: 600;
    font-size: 13px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
    border-bottom: 2px solid rgba(59, 130, 246, 0.3);
}

.filter-table td {
    padding: 12px 15px;
    border-bottom: 1px solid rgba(59, 130, 246, 0.15);
    font-size: 13px;
    color: rgba(224, 231, 255, 0.9);
}

.filter-table tbody tr {
    transition: all 0.2s;
}

.filter-table tbody tr:hover {
    background: rgba(59, 130, 246, 0.1);
    box-shadow: 0 0 15px rgba(59, 130, 246, 0.1);
}

.filter-table tbody tr.hidden {
    display: none;
}

.status-badge {
    padding: 4px 12px;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
}

.status-matched {
    background: linear-gradient(135deg, rgba(16, 185, 129, 0.2) 0%, rgba(5, 150, 105, 0.15) 100%);
    color: #34d399;
    border: 1px solid rgba(16, 185, 129, 0.3);
    box-shadow: 
        0 2px 6px rgba(16, 185, 129, 0.3),
        0 0 15px rgba(16, 185, 129, 0.2);
}

.status-unmatched {
    background: linear-gradient(135deg, rgba(239, 68, 68, 0.2) 0%, rgba(220, 38, 38, 0.15) 100%);
    color: #f87171;
    border: 1px solid rgba(239, 68, 68, 0.3);
    box-shadow: 
        0 2px 6px rgba(239, 68, 68, 0.3),
        0 0 15px rgba(239, 68, 68, 0.2);
}

.status-review {
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.2) 0%, rgba(217, 119, 6, 0.15) 100%);
    color: #fbbf24;
    border: 1px solid rgba(245, 158, 11, 0.3);
    box-shadow: 
        0 2px 6px rgba(245, 158, 11, 0.3),
        0 0 15px rgba(245, 158, 11, 0.2);
}

.type-badge {
    padding: 4px 12px;
    border-radius: 12px;
    font-size: 11px;
    font-weight: 600;
}

.type-fx-receipt {
    background: linear-gradient(135deg, rgba(59, 130, 246, 0.2) 0%, rgba(99, 102, 241, 0.15) 100%);
    color: #60a5fa;
    border: 1px solid rgba(59, 130, 246, 0.3);
    box-shadow: 0 0 10px rgba(59, 130, 246, 0.2);
}

.type-tuition {
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.2) 0%, rgba(139, 92, 246, 0.15) 100%);
    color: #a78bfa;
    border: 1px solid rgba(99, 102, 241, 0.3);
    box-shadow: 0 0 10px rgba(99, 102, 241, 0.2);
}

.type-service {
    background: linear-gradient(135deg, rgba(236, 72, 153, 0.2) 0%, rgba(219, 39, 119, 0.15) 100%);
    color: #f472b6;
    border: 1px solid rgba(236, 72, 153, 0.3);
    box-shadow: 0 0 10px rgba(236, 72, 153, 0.2);
}

.type-bank-filters {
    background: linear-gradient(135deg, rgba(139, 92, 246, 0.2) 0%, rgba(124, 58, 237, 0.15) 100%);
    color: #c084fc;
    border: 1px solid rgba(139, 92, 246, 0.3);
    box-shadow: 0 0 10px rgba(139, 92, 246, 0.2);
}

.amount {
    font-weight: 600;
    color: #ffffff;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.3);
}

.note-cell, .explanation-cell {
    max-width: 200px;
    word-wrap: break-word;
    font-size: 12px;
    color: rgba(147, 197, 253, 0.8);
    cursor: help;
}

.no-data {
    text-align: center;
    padding: 60px 20px;
    color: rgba(147, 197, 253, 0.7);
    background: linear-gradient(135deg, rgba(30, 41, 59, 0.9) 0%, rgba(15, 23, 42, 0.95) 100%);
    border-radius: 16px;
    box-shadow: 
        0 4px 6px rgba(0, 0, 0, 0.3),
        0 10px 25px rgba(0, 0, 0, 0.4),
        0 0 0 1px rgba(59, 130, 246, 0.2);
    border: 2px dashed rgba(59, 130, 246, 0.3);
    backdrop-filter: blur(10px);
}

.no-data i {
    font-size: 64px;
    margin-bottom: 20px;
    opacity: 0.5;
    color: rgba(96, 165, 250, 0.5);
    text-shadow: 0 0 20px rgba(96, 165, 250, 0.3);
}

.no-data p {
    font-size: 16px;
}

.no-data a {
    color: #60a5fa;
    font-weight: 600;
    text-shadow: 0 0 10px rgba(96, 165, 250, 0.5);
}
</style>

<script>
// Dữ liệu từ PHP
const allData = <?php echo json_encode($allData); ?>;

// Bộ lọc hiện tại
let currentFilters = {
    status: 'all',
    match_type: 'all',
    mismatch_type: 'all',
    note: 'all'
};

// Khởi tạo
document.addEventListener('DOMContentLoaded', function() {
    updateCounts();
    applyFilters();
    
    // Gắn sự kiện cho các nút filter
    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', function() {
            const filterType = this.dataset.filter;
            const value = this.dataset.value;
            
            // Bỏ active khỏi các nút cùng nhóm
            document.querySelectorAll(`[data-filter="${filterType}"]`).forEach(b => {
                b.classList.remove('active');
            });
            
            // Thêm active cho nút được chọn
            this.classList.add('active');
            
            // Cập nhật filter
            currentFilters[filterType] = value;
            
            // Áp dụng filter
            applyFilters();
            updateCounts();
        });
    });
});

function updateCounts() {
    // Đếm theo status
    const statusCounts = {
        all: allData.length,
        Matched: allData.filter(d => d.status === 'Matched').length,
        Unmatched: allData.filter(d => d.status === 'Unmatched').length,
        Review: allData.filter(d => d.status === 'Review').length
    };
    
    document.getElementById('count-all').textContent = statusCounts.all;
    document.getElementById('count-matched').textContent = statusCounts.Matched;
    document.getElementById('count-unmatched').textContent = statusCounts.Unmatched;
    document.getElementById('count-review').textContent = statusCounts.Review;
    
    // Đếm theo match_type
    const matchTypeCounts = {};
    allData.forEach(d => {
        const mt = d.match_type || '';
        matchTypeCounts[mt] = (matchTypeCounts[mt] || 0) + 1;
    });
    
    document.getElementById('count-match-type-all').textContent = allData.length;
    document.querySelectorAll('[data-filter="match_type"]').forEach(btn => {
        if (btn.dataset.value !== 'all') {
            const countId = 'count-match-type-' + btn.dataset.value.replace(/[^a-zA-Z0-9]/g, '-');
            const countEl = document.getElementById(countId);
            if (countEl) {
                countEl.textContent = matchTypeCounts[btn.dataset.value] || 0;
            }
        }
    });
    
    // Đếm theo mismatch_type
    const mismatchTypeCounts = {};
    allData.forEach(d => {
        const mmt = d.mismatch_type || '';
        mismatchTypeCounts[mmt] = (mismatchTypeCounts[mmt] || 0) + 1;
    });
    
    document.getElementById('count-mismatch-type-all').textContent = allData.length;
    document.querySelectorAll('[data-filter="mismatch_type"]').forEach(btn => {
        if (btn.dataset.value !== 'all') {
            const countId = 'count-mismatch-type-' + btn.dataset.value.replace(/[^a-zA-Z0-9]/g, '-');
            const countEl = document.getElementById(countId);
            if (countEl) {
                countEl.textContent = mismatchTypeCounts[btn.dataset.value] || 0;
            }
        }
    });
    
    // Đếm theo note
    const noteCounts = {};
    allData.forEach(d => {
        const note = d.note || '';
        noteCounts[note] = (noteCounts[note] || 0) + 1;
    });
    
    document.getElementById('count-note-all').textContent = allData.length;
    document.querySelectorAll('[data-filter="note"]').forEach(btn => {
        if (btn.dataset.value !== 'all') {
            const noteId = btn.dataset.value.replace(/[^a-zA-Z0-9]/g, '-');
            const countId = 'count-note-' + noteId;
            const countEl = document.getElementById(countId);
            if (countEl) {
                countEl.textContent = noteCounts[btn.dataset.value] || 0;
            }
        }
    });
    
    document.getElementById('total-count').textContent = allData.length;
}

function applyFilters() {
    const rows = document.querySelectorAll('#data-tbody tr');
    let visibleCount = 0;
    
    rows.forEach(row => {
        const status = row.getAttribute('data-status') || '';
        const matchType = row.getAttribute('data-match-type') || '';
        const mismatchType = row.getAttribute('data-mismatch-type') || '';
        const note = row.getAttribute('data-note') || '';
        
        const statusMatch = currentFilters.status === 'all' || status === currentFilters.status;
        const matchTypeMatch = currentFilters.match_type === 'all' || matchType === currentFilters.match_type;
        const mismatchTypeMatch = currentFilters.mismatch_type === 'all' || mismatchType === currentFilters.mismatch_type;
        const noteMatch = currentFilters.note === 'all' || note === currentFilters.note;
        
        if (statusMatch && matchTypeMatch && mismatchTypeMatch && noteMatch) {
            row.classList.remove('hidden');
            visibleCount++;
        } else {
            row.classList.add('hidden');
        }
    });
    
    // Cập nhật summary
    document.getElementById('showing-count').textContent = visibleCount;
    
    // Cập nhật active filters
    const filters = [];
    if (currentFilters.status !== 'all') filters.push('Trạng thái: ' + currentFilters.status);
    if (currentFilters.match_type !== 'all') filters.push('Match Type: ' + currentFilters.match_type);
    if (currentFilters.mismatch_type !== 'all') filters.push('Mismatch Type: ' + currentFilters.mismatch_type);
    if (currentFilters.note !== 'all') {
        const noteShort = currentFilters.note.length > 30 ? currentFilters.note.substring(0, 30) + '...' : currentFilters.note;
        filters.push('Note: ' + noteShort);
    }
    
    document.getElementById('active-filters').textContent = filters.length > 0 ? filters.join(', ') : 'Không có';
}

function resetFilters() {
    currentFilters = {
        status: 'all',
        match_type: 'all',
        mismatch_type: 'all',
        note: 'all'
    };
    
    // Reset active buttons
    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.classList.remove('active');
        if (btn.dataset.value === 'all') {
            btn.classList.add('active');
        }
    });
    
    applyFilters();
    updateCounts();
}

function exportFiltered() {
    const visibleRows = document.querySelectorAll('#data-tbody tr:not(.hidden)');
    
    if (visibleRows.length === 0) {
        alert('Không có dữ liệu để xuất!');
        return;
    }
    
    let csv = [];
    csv.push('"STT","Bank Ref","GL Doc","Số tiền","Trạng thái","Match Type","Mismatch Type","Note","Điểm khớp","Giải thích"');
    
    visibleRows.forEach((row, index) => {
        const cells = row.querySelectorAll('td');
        const rowData = [
            index + 1,
            cells[0].textContent.trim(), // Bank Ref
            cells[1].textContent.trim(), // GL Doc
            cells[2].textContent.trim(), // Số tiền
            cells[3].textContent.trim(), // Trạng thái
            cells[4].textContent.trim(), // Match Type
            cells[5].textContent.trim(), // Mismatch Type
            cells[6].textContent.trim(), // Note
            cells[7].textContent.trim(), // Điểm khớp
            cells[8].textContent.trim()  // Giải thích
        ];
        csv.push('"' + rowData.join('","') + '"');
    });
    
    const csvContent = '\uFEFF' + csv.join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    const url = URL.createObjectURL(blob);
    
    const timestamp = new Date().toISOString().slice(0, 10);
    link.setAttribute('href', url);
    link.setAttribute('download', `filtered_data_${timestamp}.csv`);
    link.style.visibility = 'hidden';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    
    alert('✅ Đã xuất ' + visibleRows.length + ' dòng dữ liệu!');
}
</script>

<?php include '../includes/footer.php'; ?>

