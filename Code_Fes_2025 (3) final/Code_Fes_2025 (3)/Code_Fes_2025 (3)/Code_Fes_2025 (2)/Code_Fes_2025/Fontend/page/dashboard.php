<?php
require_once '../includes/auth.php';
require_once '../db.php';

// Kiểm tra quyền truy cập trang
checkPagePermission();

// Lấy thông tin user
$username = getUsername();
$userRole = getUserRole();
$userId = getUserId();

// Khởi tạo dữ liệu mặc định
$matchingStats = [
    'auto_match_rate' => 0,
    'precision' => 0,
    'recall' => 0,
    'latency' => 0,
    'f1_score' => 0
];

$totalMatched = 0;
$totalUnmatched = 0;
$totalDiscrepancies = 0;
$totalBank = 0;
$totalGL = 0;
$latestRunDate = null;
$latestRunDuration = 0;
$latestRunId = null;

// Ưu tiên: Lấy dữ liệu từ thư mục logs gần nhất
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

// Tìm thư mục logs gần nhất
if ($logsDir && is_dir($logsDir)) {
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
    
    // Sắp xếp theo tên (tên thư mục có format YYYY-MM-DD_XXX, sắp xếp giảm dần để lấy mới nhất)
    rsort($logDirs);
    
    if (!empty($logDirs)) {
        $latestLogDir = $logsDir . $logDirs[0] . '/';
        $latestRunId = $logDirs[0];
        
        // Đọc từ audit_log.json (ưu tiên)
        $auditLogFile = $latestLogDir . 'audit_log.json';
        if (file_exists($auditLogFile)) {
            $auditLog = json_decode(file_get_contents($auditLogFile), true);
            if ($auditLog) {
                $kpiData = $auditLog['kpi'] ?? [];
                
                // Lấy thông tin từ audit log
                $matchingStats = [
                    'auto_match_rate' => floatval($auditLog['auto_match_rate'] ?? 0) * 100,
                    'precision' => floatval($auditLog['precision'] ?? 0) * 100,
                    'recall' => floatval($auditLog['recall'] ?? 0) * 100,
                    'latency' => floatval(str_replace('s', '', $auditLog['latency'] ?? '0')) * 1000,
                    'f1_score' => 0
                ];
                
                // Tính F1 score nếu có precision và recall
                if ($matchingStats['precision'] > 0 && $matchingStats['recall'] > 0) {
                    $matchingStats['f1_score'] = 2 * ($matchingStats['precision'] * $matchingStats['recall']) / 
                                                  ($matchingStats['precision'] + $matchingStats['recall']);
                }
                
                // Lấy thông tin từ KPI
                if (!empty($kpiData)) {
                    $totalMatched = intval($kpiData['matched'] ?? $kpiData['Matched'] ?? 0);
                    $totalUnmatched = intval($kpiData['unmatched'] ?? $kpiData['Unmatched'] ?? 0);
                    $totalBank = intval($kpiData['total_bank'] ?? $kpiData['Total bank'] ?? 0);
                    $totalGL = intval($kpiData['total_gl'] ?? $kpiData['Total GL'] ?? 0);
                    
                    // Cập nhật lại từ KPI nếu có
                    if (isset($kpiData['Precision'])) {
                        $matchingStats['precision'] = floatval($kpiData['Precision']) * 100;
                    }
                    if (isset($kpiData['Recall'])) {
                        $matchingStats['recall'] = floatval($kpiData['Recall']) * 100;
                    }
                    if (isset($kpiData['Latency_500rows'])) {
                        $matchingStats['latency'] = floatval($kpiData['Latency_500rows']) * 1000;
                    }
                }
                
                // Lấy thời gian từ created_at
                if (isset($auditLog['created_at'])) {
                    $latestRunDate = $auditLog['created_at'];
                    // Chuyển đổi từ ISO format sang DateTime
                    try {
                        $date = new DateTime($latestRunDate);
                        $latestRunDate = $date->format('Y-m-d H:i:s');
                    } catch (Exception $e) {
                        // Giữ nguyên nếu không parse được
                    }
                }
                
                // Lấy latency từ audit log
                if (isset($auditLog['latency'])) {
                    $latencyStr = str_replace('s', '', $auditLog['latency']);
                    $latestRunDuration = floatval($latencyStr);
                }
            }
        }
        
        // Nếu không có audit_log.json, thử đọc từ reconcile_summary.json
        if ($totalMatched == 0 && $totalUnmatched == 0) {
            $summaryFile = $latestLogDir . 'reconcile_summary.json';
            if (file_exists($summaryFile)) {
                $summary = json_decode(file_get_contents($summaryFile), true);
                if ($summary) {
                    $kpiData = $summary['kpi'] ?? [];
                    if (!empty($kpiData)) {
                        $totalMatched = intval($kpiData['matched'] ?? 0);
                        $totalUnmatched = intval($kpiData['unmatched'] ?? 0);
                        
                        $matchingStats['auto_match_rate'] = floatval($kpiData['auto_match_rate'] ?? 0) * 100;
                        
                        if (isset($summary['generated_at'])) {
                            try {
                                $date = new DateTime($summary['generated_at']);
                                $latestRunDate = $date->format('Y-m-d H:i:s');
                            } catch (Exception $e) {
                                // Giữ nguyên
                            }
                        }
                    }
                }
            }
        }
    }
}

// Fallback: Lấy dữ liệu từ bộ dữ liệu gần nhất trong database (nếu chưa có từ logs)
if ($totalMatched == 0 && $totalUnmatched == 0) {
    $latestResult = null;
    if ($userRole === 'admin') {
    // Admin xem tất cả bản ghi
    $sql = "SELECT * FROM reconcile_history 
            WHERE status = 'completed' 
            ORDER BY processed_at DESC, created_at DESC 
            LIMIT 1";
    $result = mysqli_query($conn, $sql);
} else {
    // User chỉ xem bản ghi của mình
    $sql = "SELECT * FROM reconcile_history 
            WHERE user_id = ? AND status = 'completed' 
            ORDER BY processed_at DESC, created_at DESC 
            LIMIT 1";
    $stmt = $conn->prepare($sql);
    if ($stmt) {
        $stmt->bind_param('i', $userId);
        $stmt->execute();
        $result = $stmt->get_result();
        $stmt->close();
    } else {
        $result = null;
    }
}

// Đọc dữ liệu từ bản ghi gần nhất
if ($result && mysqli_num_rows($result) > 0) {
    $latestResult = mysqli_fetch_assoc($result);
    $resultSummary = json_decode($latestResult['result_summary'] ?? '{}', true);
    
    if ($resultSummary) {
        // Lấy thông tin cơ bản
        $totalMatched = intval($resultSummary['total_matched'] ?? 0);
        $totalUnmatched = intval($resultSummary['total_unmatched'] ?? 0);
        $latestRunDuration = intval($resultSummary['duration_seconds'] ?? 0);
        $latestRunDate = $latestResult['processed_at'] ?? $latestResult['created_at'] ?? null;
        
        // Lấy KPI từ result_summary
        $kpiData = $resultSummary['kpi'] ?? [];
        
        if (!empty($kpiData)) {
            // Tính auto_match_rate từ match_rate hoặc từ matched/unmatched
            $matchRate = floatval($resultSummary['match_rate'] ?? 0);
            if ($matchRate == 0 && ($totalMatched + $totalUnmatched) > 0) {
                $matchRate = ($totalMatched / ($totalMatched + $totalUnmatched)) * 100;
            }
            
            $matchingStats = [
                'auto_match_rate' => $matchRate,
                'precision' => floatval($kpiData['precision'] ?? $kpiData['Precision'] ?? 0),
                'recall' => floatval($kpiData['recall'] ?? $kpiData['Recall'] ?? 0),
                'latency' => floatval($kpiData['latency_ms'] ?? $kpiData['latency'] ?? $latestRunDuration * 1000),
                'f1_score' => floatval($kpiData['f1_score'] ?? $kpiData['F1 Score'] ?? 0)
            ];
            
            $totalDiscrepancies = intval($kpiData['total_discrepancies'] ?? $kpiData['Total discrepancies'] ?? 0);
            $totalBank = intval($kpiData['total_bank'] ?? $kpiData['Total bank'] ?? 0);
            $totalGL = intval($kpiData['total_gl'] ?? $kpiData['Total GL'] ?? 0);
        } else {
            // Nếu không có KPI chi tiết, tính từ match_rate
            $matchRate = floatval($resultSummary['match_rate'] ?? 0);
            if ($matchRate == 0 && ($totalMatched + $totalUnmatched) > 0) {
                $matchRate = ($totalMatched / ($totalMatched + $totalUnmatched)) * 100;
            }
            $matchingStats['auto_match_rate'] = $matchRate;
        }
    }
    }
}

// Fallback: Nếu không có dữ liệu từ DB, đọc từ file (giữ lại logic cũ)
if ($totalMatched == 0 && $totalUnmatched == 0) {
    $possibleOutputDirs = [
        __DIR__ . '/../python_demo/output/',
        __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/Code_Fes_2025/output/',
        __DIR__ . '/../output/'
    ];
    
    $outputDir = null;
    foreach ($possibleOutputDirs as $dir) {
        if (is_dir($dir)) {
            $outputDir = $dir;
            break;
        }
    }
    
    if ($outputDir) {
        $kpiFile = $outputDir . 'kpi_metrics.json';
        if (file_exists($kpiFile)) {
            $kpiData = json_decode(file_get_contents($kpiFile), true);
            if ($kpiData) {
                $matchingStats = [
                    'auto_match_rate' => $kpiData['auto_match_rate'] ?? 0,
                    'precision' => $kpiData['precision'] ?? 0,
                    'recall' => $kpiData['recall'] ?? 0,
                    'latency' => $kpiData['latency_ms'] ?? 0,
                    'f1_score' => $kpiData['f1_score'] ?? 0
                ];
                
                $totalMatched = $kpiData['total_matched'] ?? 0;
                $totalUnmatched = ($kpiData['total_unmatched_bank'] ?? 0) + ($kpiData['total_unmatched_gl'] ?? 0);
                $totalDiscrepancies = $kpiData['total_discrepancies'] ?? 0;
                $totalBank = $kpiData['total_bank'] ?? 0;
                $totalGL = $kpiData['total_gl'] ?? 0;
            }
        }
    }
}

// Lấy dữ liệu từ các lần chạy pipeline để tạo biểu đồ
$pipelineRuns = [];
$maxRunsForCharts = 12; // Lấy 12 lần chạy gần nhất cho biểu đồ

if ($logsDir && is_dir($logsDir)) {
    $logDirs = [];
    $dirs = scandir($logsDir);
    foreach ($dirs as $dir) {
        if ($dir !== '.' && $dir !== '..' && is_dir($logsDir . $dir)) {
            if (file_exists($logsDir . $dir . '/audit_log.json') || 
                file_exists($logsDir . $dir . '/reconcile_summary.json')) {
                $logDirs[] = $dir;
            }
        }
    }
    
    rsort($logDirs);
    $logDirs = array_slice($logDirs, 0, $maxRunsForCharts);
    
    foreach ($logDirs as $logDir) {
        $logPath = $logsDir . $logDir . DIRECTORY_SEPARATOR;
        $auditLogFile = $logPath . 'audit_log.json';
        $summaryFile = $logPath . 'reconcile_summary.json';
        $reconcileFile = $logPath . 'reconcile_result.csv';
        
        $runData = [
            'date' => null,
            'matched' => 0,
            'unmatched' => 0,
            'month' => null,
            'day' => null
        ];
        
        // Đọc từ audit_log.json
        if (file_exists($auditLogFile)) {
            $auditLog = json_decode(file_get_contents($auditLogFile), true);
            if ($auditLog) {
                $kpiData = $auditLog['kpi'] ?? [];
                $runData['matched'] = intval($kpiData['matched'] ?? $kpiData['Matched'] ?? 0);
                $runData['unmatched'] = intval($kpiData['unmatched'] ?? $kpiData['Unmatched'] ?? 0);
                
                if (isset($auditLog['created_at'])) {
                    try {
                        $dateObj = new DateTime($auditLog['created_at']);
                        $runData['date'] = $dateObj;
                        $runData['month'] = (int)$dateObj->format('n'); // 1-12
                        $runData['day'] = (int)$dateObj->format('w'); // 0-6 (CN=0)
                    } catch (Exception $e) {
                        $runData['date'] = new DateTime('@' . filemtime($auditLogFile));
                        $runData['month'] = (int)$runData['date']->format('n');
                        $runData['day'] = (int)$runData['date']->format('w');
                    }
                }
            }
        }
        
        // Fallback: đọc từ reconcile_summary.json
        if (!$runData['date'] && file_exists($summaryFile)) {
            $summary = json_decode(file_get_contents($summaryFile), true);
            if ($summary) {
                $kpiData = $summary['kpi'] ?? [];
                $runData['matched'] = intval($kpiData['matched'] ?? 0);
                $runData['unmatched'] = intval($kpiData['unmatched'] ?? 0);
                
                if (isset($summary['generated_at'])) {
                    try {
                        $dateObj = new DateTime($summary['generated_at']);
                        $runData['date'] = $dateObj;
                        $runData['month'] = (int)$dateObj->format('n');
                        $runData['day'] = (int)$dateObj->format('w');
                    } catch (Exception $e) {
                        $runData['date'] = new DateTime('@' . filemtime($summaryFile));
                        $runData['month'] = (int)$runData['date']->format('n');
                        $runData['day'] = (int)$runData['date']->format('w');
                    }
                }
            }
        }
        
        if ($runData['date']) {
            $pipelineRuns[] = $runData;
        }
    }
}

// Sắp xếp theo ngày
usort($pipelineRuns, function($a, $b) {
    return $b['date']->getTimestamp() - $a['date']->getTimestamp();
});

// Tạo dữ liệu biểu đồ theo tháng từ các lần chạy
$monthlyData = [
    'labels' => ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12'],
    'matched' => array_fill(0, 12, 0),
    'unmatched' => array_fill(0, 12, 0)
];

foreach ($pipelineRuns as $run) {
    if ($run['month'] && $run['month'] >= 1 && $run['month'] <= 12) {
        $monthIndex = $run['month'] - 1;
        $monthlyData['matched'][$monthIndex] += $run['matched'];
        $monthlyData['unmatched'][$monthIndex] += $run['unmatched'];
    }
}

// Cập nhật tháng hiện tại với dữ liệu mới nhất
$currentMonth = (int)date('n') - 1;
if ($totalMatched > 0 || $totalUnmatched > 0) {
    $monthlyData['matched'][$currentMonth] = $totalMatched;
    $monthlyData['unmatched'][$currentMonth] = $totalUnmatched;
}

// Đọc dữ liệu phân loại giao dịch và tiền tệ từ reconcile_result.csv gần nhất
$transactionCategories = [];
$currencyDistribution = [];
$dailyAmounts = ['labels' => ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'], 'amounts' => array_fill(0, 7, 0)];

if ($latestLogDir && file_exists($latestLogDir . 'reconcile_result.csv')) {
    $reconcileFile = $latestLogDir . 'reconcile_result.csv';
    $file = fopen($reconcileFile, 'r');
    if ($file) {
        // Bỏ qua BOM
        $bom = fread($file, 3);
        if ($bom !== "\xEF\xBB\xBF") {
            rewind($file);
        }
        
        $headers = fgetcsv($file);
        if ($headers) {
            $headers = array_map('trim', $headers);
            
            // Đếm phân loại giao dịch
            $categoryCounts = [];
            $currencyCounts = [];
            $dailyAmountsByDay = array_fill(0, 7, 0);
            
            while (($row = fgetcsv($file)) !== false) {
                if (count($row) >= count($headers)) {
                    $data = array_combine($headers, array_slice($row, 0, count($headers)));
                    
                    // Phân loại giao dịch từ business_type hoặc match_type
                    $category = trim($data['business_type'] ?? $data['match_type'] ?? 'Khác');
                    if (empty($category) || $category === '-') {
                        $category = 'Khác';
                    }
                    $categoryCounts[$category] = ($categoryCounts[$category] ?? 0) + 1;
                }
            }
            
            $transactionCategories = $categoryCounts;
            fclose($file);
        }
    }
}

// Đọc dữ liệu tiền tệ và số tiền từ bank_fx.csv hoặc bank_stmt.csv
$possibleDataDirs = [
    dirname($logsDir) . DIRECTORY_SEPARATOR . 'Fontend' . DIRECTORY_SEPARATOR . 'data' . DIRECTORY_SEPARATOR,
    dirname($logsDir) . DIRECTORY_SEPARATOR . 'data' . DIRECTORY_SEPARATOR,
    __DIR__ . '/../../data/',
    __DIR__ . '/../../../data/'
];

$dataDir = null;
foreach ($possibleDataDirs as $dir) {
    if (is_dir($dir)) {
        $dataDir = $dir;
        break;
    }
}

// Thử đọc từ bank_fx.csv trong output hoặc logs trước
$bankDataFile = null;
if ($latestLogDir && file_exists($latestLogDir . 'bank_fx.csv')) {
    $bankDataFile = $latestLogDir . 'bank_fx.csv';
} elseif ($dataDir && file_exists($dataDir . 'bank_stmt.csv')) {
    $bankDataFile = $dataDir . 'bank_stmt.csv';
}

if ($bankDataFile && file_exists($bankDataFile)) {
    $bankFile = fopen($bankDataFile, 'r');
    if ($bankFile) {
        $bom = fread($bankFile, 3);
        if ($bom !== "\xEF\xBB\xBF") {
            rewind($bankFile);
        }
        
        $bankHeaders = fgetcsv($bankFile);
        if ($bankHeaders) {
            $bankHeaders = array_map('trim', $bankHeaders);
            $currencyCounts = [];
            $dailyAmountsByDay = array_fill(0, 7, 0);
            
            while (($row = fgetcsv($bankFile)) !== false) {
                if (count($row) >= count($bankHeaders)) {
                    $bankData = array_combine($bankHeaders, array_slice($row, 0, count($bankHeaders)));
                    
                    // Đếm tiền tệ
                    $currency = trim($bankData['currency'] ?? $bankData['currency_std'] ?? 'VND');
                    $currencyCounts[$currency] = ($currencyCounts[$currency] ?? 0) + 1;
                    
                    // Tính tổng số tiền theo ngày trong tuần
                    if (isset($bankData['date']) || isset($bankData['transaction_date'])) {
                        $dateStr = $bankData['date'] ?? $bankData['transaction_date'] ?? '';
                        if ($dateStr) {
                            try {
                                $txnDate = new DateTime($dateStr);
                                $dayOfWeek = (int)$txnDate->format('w'); // 0=CN, 1=T2, ...
                                $amount = floatval($bankData['amount'] ?? $bankData['amount_vnd'] ?? 0);
                                if ($dayOfWeek >= 0 && $dayOfWeek <= 6) {
                                    // Chuyển từ 0-6 (CN-T7) sang 1-7 (T2-CN) cho biểu đồ
                                    $chartDay = $dayOfWeek == 0 ? 6 : $dayOfWeek - 1;
                                    $dailyAmountsByDay[$chartDay] += abs($amount);
                                }
                            } catch (Exception $e) {
                                // Bỏ qua nếu không parse được ngày
                            }
                        }
                    }
                }
            }
            
            // Tính phần trăm phân bố tiền tệ
            $totalCurrency = array_sum($currencyCounts);
            if ($totalCurrency > 0) {
                foreach ($currencyCounts as $curr => $count) {
                    $currencyDistribution[$curr] = round(($count / $totalCurrency) * 100, 1);
                }
            }
            
            // Cập nhật dailyAmounts
            $dailyAmounts['amounts'] = $dailyAmountsByDay;
        }
        fclose($bankFile);
    }
}

// Nếu không có dữ liệu, dùng giá trị mặc định
if (empty($transactionCategories)) {
    $transactionCategories = [
        'FEE' => $totalMatched > 0 ? max(1, intval($totalMatched * 0.3)) : 0,
        'Khác' => $totalMatched > 0 ? max(1, intval($totalMatched * 0.7)) : 0
    ];
}

if (empty($currencyDistribution)) {
    $currencyDistribution = ['VND' => 100];
}

// Dữ liệu tổng tích lũy theo thời gian (từ các lần chạy)
$cumulativeData = [
    'labels' => ['T1', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'T8', 'T9', 'T10', 'T11', 'T12'],
    'cumulative' => array_fill(0, 12, 0)
];

$cumulativeTotal = 0;
foreach ($pipelineRuns as $run) {
    if ($run['month'] && $run['month'] >= 1 && $run['month'] <= 12) {
        $monthIndex = $run['month'] - 1;
        $cumulativeTotal += $run['matched'];
        $cumulativeData['cumulative'][$monthIndex] = $cumulativeTotal;
    }
}

// Điền các tháng trống với giá trị tích lũy
for ($i = 1; $i < 12; $i++) {
    if ($cumulativeData['cumulative'][$i] == 0) {
        $cumulativeData['cumulative'][$i] = $cumulativeData['cumulative'][$i - 1];
    }
}

// Tính tổng số cases và tỷ lệ match
$totalCases = $totalMatched + $totalUnmatched;
$matchRate = ($totalCases > 0) ? ($totalMatched / $totalCases * 100) : 0;

// Lấy 3 hoạt động gần nhất để hiển thị
$recentActivities = [];
if ($userRole === 'admin') {
    $activitySql = "SELECT * FROM reconcile_history 
                    ORDER BY created_at DESC 
                    LIMIT 3";
    $activityResult = mysqli_query($conn, $activitySql);
} else {
    $activitySql = "SELECT * FROM reconcile_history 
                    WHERE user_id = ? 
                    ORDER BY created_at DESC 
                    LIMIT 3";
    $activityStmt = $conn->prepare($activitySql);
    if ($activityStmt) {
        $activityStmt->bind_param('i', $userId);
        $activityStmt->execute();
        $activityResult = $activityStmt->get_result();
        $activityStmt->close();
    } else {
        $activityResult = null;
    }
}

if ($activityResult && mysqli_num_rows($activityResult) > 0) {
    while ($activity = mysqli_fetch_assoc($activityResult)) {
        $activitySummary = json_decode($activity['result_summary'] ?? '{}', true);
        $activityMatched = intval($activitySummary['total_matched'] ?? 0);
        
        // Tính thời gian đã trôi qua
        $createdTime = new DateTime($activity['created_at']);
        $now = new DateTime();
        $diff = $now->diff($createdTime);
        
        $timeAgo = '';
        if ($diff->days > 0) {
            $timeAgo = $diff->days . ' ngày trước';
        } elseif ($diff->h > 0) {
            $timeAgo = $diff->h . ' giờ trước';
        } elseif ($diff->i > 0) {
            $timeAgo = $diff->i . ' phút trước';
        } else {
            $timeAgo = 'Vừa xong';
        }
        
        // Xác định icon và màu sắc
        $icon = 'fa-upload';
        $iconClass = 'info';
        $title = 'Upload file ' . $activity['bank_file'];
        
        if ($activity['status'] === 'completed') {
            $icon = 'fa-check';
            $iconClass = 'success';
            $title = 'Đối soát thành công ' . $activityMatched . ' giao dịch';
        } elseif ($activity['status'] === 'error' || $activity['status'] === 'failed') {
            $icon = 'fa-exclamation-triangle';
            $iconClass = 'error';
            $title = 'Lỗi khi xử lý file ' . $activity['bank_file'];
        } elseif ($activity['status'] === 'uploaded') {
            $icon = 'fa-clock';
            $iconClass = 'warning';
            $title = 'Đang chờ xử lý file ' . $activity['bank_file'];
        }
        
        $recentActivities[] = [
            'icon' => $icon,
            'iconClass' => $iconClass,
            'title' => $title,
            'time' => $timeAgo
        ];
    }
}

$pageTitle = 'Dashboard - Phân tích đối soát';
include '../includes/header.php';
include '../includes/sidebar.php';
?>

<div class="content-wrapper">
    <div class="top-navbar">
        <h1>📊 Dashboard</h1>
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
        <div class="dashboard">
            <!-- Dashboard Header -->
            <div class="dashboard-header">
                <h2>Chào mừng trở lại, <?php echo htmlspecialchars($username); ?>! 👋</h2>
                <p>Tổng quan về hệ thống đối soát ngân hàng - GL</p>
                <?php if ($latestRunDate): ?>
                    <p style="font-size: 18px; color: #93c5fd; margin-top: 10px; font-weight: 700; text-shadow: 0 0 20px rgba(147, 197, 253, 0.7), 0 0 40px rgba(147, 197, 253, 0.4), 0 1px 3px rgba(0, 0, 0, 0.5), 0 2px 6px rgba(0, 0, 0, 0.3), 0 3px 8px rgba(0, 0, 0, 0.2);">
                        📊 Dữ liệu từ lần chạy gần nhất: 
                        <?php 
                        $date = new DateTime($latestRunDate);
                        echo $date->format('d/m/Y H:i:s');
                        if ($latestRunId) {
                            echo " (Run ID: " . htmlspecialchars($latestRunId) . ")";
                        }
                        if ($latestRunDuration > 0) {
                            $minutes = floor($latestRunDuration / 60);
                            $seconds = $latestRunDuration % 60;
                            echo " - Thời gian xử lý: " . ($minutes > 0 ? "{$minutes}m {$seconds}s" : "{$seconds}s");
                        }
                        ?>
                    </p>
                <?php else: ?>
                    <p style="font-size: 18px; color: #93c5fd; margin-top: 10px; font-weight: 700; text-shadow: 0 0 20px rgba(147, 197, 253, 0.7), 0 0 40px rgba(147, 197, 253, 0.4), 0 1px 3px rgba(0, 0, 0, 0.5), 0 2px 6px rgba(0, 0, 0, 0.3), 0 3px 8px rgba(0, 0, 0, 0.2);">
                        ℹ️ Chưa có dữ liệu từ lần chạy nào. Hãy upload file và chạy pipeline để xem kết quả.
                    </p>
                <?php endif; ?>
            </div>

            <!-- Quick Actions -->
            <div class="quick-actions">
                <a href="upload.php" class="action-btn">
                    <i class="fas fa-cloud-upload-alt"></i>
                    <span>Upload File</span>
                </a>
                <a href="report.php" class="action-btn">
                    <i class="fas fa-file-alt"></i>
                    <span>Xem Báo cáo</span>
                </a>
                <a href="ai_chat.php" class="action-btn">
                    <i class="fas fa-robot"></i>
                    <span>AI Chat</span>
                </a>
                <a href="history.php" class="action-btn">
                    <i class="fas fa-history"></i>
                    <span>Lịch sử</span>
                </a>
            </div>

            <!-- Thống kê chính -->
            <div class="stats-grid">
                <div class="stat-card primary">
                    <div class="stat-header">
                        <div class="stat-title">Auto Match Rate</div>
                        <div class="stat-icon primary">
                            <i class="fas fa-percentage"></i>
                        </div>
                    </div>
                    <div class="stat-value"><?php echo number_format($matchingStats['auto_match_rate'], 1); ?>%</div>
                    <div class="stat-trend up">
                        <i class="fas fa-arrow-up"></i> 2.1% so với tháng trước
                    </div>
                </div>

                <div class="stat-card success">
                    <div class="stat-header">
                        <div class="stat-title">Precision</div>
                        <div class="stat-icon success">
                            <i class="fas fa-bullseye"></i>
                        </div>
                    </div>
                    <div class="stat-value"><?php echo number_format($matchingStats['precision'], 1); ?>%</div>
                    <div class="stat-trend up">
                        <i class="fas fa-arrow-up"></i> 1.5% so với tháng trước
                    </div>
                </div>

                <div class="stat-card warning">
                    <div class="stat-header">
                        <div class="stat-title">Recall</div>
                        <div class="stat-icon warning">
                            <i class="fas fa-chart-line"></i>
                        </div>
                    </div>
                    <div class="stat-value"><?php echo number_format($matchingStats['recall'], 1); ?>%</div>
                    <div class="stat-trend up">
                        <i class="fas fa-arrow-up"></i> 0.8% so với tháng trước
                    </div>
                </div>

                <div class="stat-card danger">
                    <div class="stat-header">
                        <div class="stat-title">Latency</div>
                        <div class="stat-icon danger">
                            <i class="fas fa-tachometer-alt"></i>
                        </div>
                    </div>
                    <div class="stat-value"><?php echo $matchingStats['latency']; ?>ms</div>
                    <div class="stat-trend down">
                        <i class="fas fa-arrow-down"></i> 15ms so với tháng trước
                    </div>
                </div>
            </div>

            <!-- Biểu đồ -->
            <div class="chart-grid">
                <!-- Biểu đồ cột phân bố đối soát -->
                <div class="chart-container">
                    <h3>📈 Phân bố đối soát theo tháng</h3>
                    <canvas id="matchingChart"></canvas>
                </div>

                <!-- Biểu đồ tròn tỷ lệ match -->
                <div class="chart-container">
                    <h3>🎯 Tỷ lệ đối soát thành công</h3>
                    <canvas id="matchRateChart"></canvas>
                </div>
            </div>

            <!-- Biểu đồ bổ sung -->
            <div class="chart-grid">
                <!-- Biểu đồ phân loại giao dịch -->
                <div class="chart-container">
                    <h3>📊 Phân bố giao dịch theo loại</h3>
                    <canvas id="categoryChart"></canvas>
                </div>

                <!-- Biểu đồ tổng số tiền theo ngày -->
                <div class="chart-container">
                    <h3>💰 Tổng số tiền theo ngày</h3>
                    <canvas id="dailyAmountChart"></canvas>
                </div>
            </div>

            <!-- Biểu đồ tiền tệ và tích lũy -->
            <div class="chart-grid">
                <!-- Biểu đồ phân bố tiền tệ -->
                <div class="chart-container">
                    <h3>💱 Phân bố tiền tệ</h3>
                    <canvas id="currencyChart"></canvas>
                </div>

                <!-- Biểu đồ tổng tích lũy theo thời gian -->
                <div class="chart-container">
                    <h3>📈 Tổng tích lũy theo thời gian</h3>
                    <canvas id="cumulativeChart"></canvas>
                </div>
            </div>

            <!-- Recent Activity -->
            <div class="recent-activity">
                <h3>🕒 Hoạt động gần đây</h3>
                <ul class="activity-list">
                    <?php if (empty($recentActivities)): ?>
                        <li class="activity-item">
                            <div class="activity-icon info">
                                <i class="fas fa-info-circle"></i>
                            </div>
                            <div class="activity-content">
                                <div class="activity-title">Chưa có hoạt động nào</div>
                                <div class="activity-time">Hãy upload file và chạy pipeline để bắt đầu</div>
                            </div>
                        </li>
                    <?php else: ?>
                        <?php foreach ($recentActivities as $activity): ?>
                            <li class="activity-item">
                                <div class="activity-icon <?php echo $activity['iconClass']; ?>">
                                    <i class="fas <?php echo $activity['icon']; ?>"></i>
                                </div>
                                <div class="activity-content">
                                    <div class="activity-title"><?php echo htmlspecialchars($activity['title']); ?></div>
                                    <div class="activity-time"><?php echo htmlspecialchars($activity['time']); ?></div>
                                </div>
                            </li>
                        <?php endforeach; ?>
                    <?php endif; ?>
                </ul>
            </div>
        </div>

<script>
// Biểu đồ cột phân bố đối soát
new Chart(document.getElementById('matchingChart'), {
    type: 'bar',
    data: {
        labels: <?php echo json_encode($monthlyData['labels']); ?>,
        datasets: [{
            label: 'Matched',
            data: <?php echo json_encode($monthlyData['matched']); ?>,
            backgroundColor: 'rgba(102, 126, 234, 0.8)',
            borderColor: '#667eea',
            borderWidth: 2,
            borderRadius: 8
        }, {
            label: 'Unmatched',
            data: <?php echo json_encode($monthlyData['unmatched']); ?>,
            backgroundColor: 'rgba(239, 68, 68, 0.8)',
            borderColor: '#ef4444',
            borderWidth: 2,
            borderRadius: 8
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: true,
        plugins: {
            legend: {
                position: 'top',
                labels: {
                    usePointStyle: true,
                    padding: 15,
                    font: {
                        size: 12,
                        weight: '500'
                    }
                }
            },
            tooltip: {
                backgroundColor: 'rgba(0, 0, 0, 0.8)',
                padding: 12,
                borderRadius: 8,
                titleFont: {
                    size: 14,
                    weight: 'bold'
                },
                bodyFont: {
                    size: 13
                }
            }
        },
        scales: {
            y: {
                beginAtZero: true,
                grid: {
                    color: 'rgba(0, 0, 0, 0.05)'
                },
                ticks: {
                    font: {
                        size: 11
                    }
                }
            },
            x: {
                grid: {
                    display: false
                },
                ticks: {
                    font: {
                        size: 11
                    }
                }
            }
        }
    }
});

// Biểu đồ tròn tỷ lệ match
new Chart(document.getElementById('matchRateChart'), {
    type: 'doughnut',
    data: {
        labels: ['Matched', 'Unmatched'],
        datasets: [{
            data: [<?php echo $totalMatched; ?>, <?php echo $totalUnmatched; ?>],
            backgroundColor: [
                'rgba(16, 185, 129, 0.8)',
                'rgba(239, 68, 68, 0.8)'
            ],
            borderColor: ['#10b981', '#ef4444'],
            borderWidth: 3
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: true,
        plugins: {
            legend: {
                position: 'bottom',
                labels: {
                    usePointStyle: true,
                    padding: 15,
                    font: {
                        size: 12,
                        weight: '500'
                    }
                }
            },
            tooltip: {
                backgroundColor: 'rgba(0, 0, 0, 0.8)',
                padding: 12,
                borderRadius: 8,
                callbacks: {
                    label: function(context) {
                        let label = context.label || '';
                        let value = context.parsed || 0;
                        let total = context.dataset.data.reduce((a, b) => a + b, 0);
                        let percentage = ((value / total) * 100).toFixed(1);
                        return label + ': ' + value + ' (' + percentage + '%)';
                    }
                }
            }
        },
        cutout: '70%'
    }
});

// Biểu đồ phân loại giao dịch theo loại
new Chart(document.getElementById('categoryChart'), {
    type: 'doughnut',
    data: {
        labels: <?php echo json_encode(array_keys($transactionCategories)); ?>,
        datasets: [{
            data: <?php echo json_encode(array_values($transactionCategories)); ?>,
            backgroundColor: [
                'rgba(102, 126, 234, 0.8)',
                'rgba(239, 68, 68, 0.8)',
                'rgba(16, 185, 129, 0.8)',
                'rgba(251, 191, 36, 0.8)',
                'rgba(59, 130, 246, 0.8)',
                'rgba(236, 72, 153, 0.8)',
                'rgba(139, 92, 246, 0.8)'
            ],
            borderColor: [
                '#667eea',
                '#ef4444',
                '#10b981',
                '#fbbf24',
                '#3b82f6',
                '#ec4899',
                '#8b5cf6'
            ],
            borderWidth: 2
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: true,
        plugins: {
            legend: {
                position: 'right',
                labels: {
                    padding: 12,
                    font: {
                        size: 11
                    }
                }
            },
            tooltip: {
                backgroundColor: 'rgba(0, 0, 0, 0.8)',
                padding: 12,
                borderRadius: 8,
                callbacks: {
                    label: function(context) {
                        let label = context.label || '';
                        let value = context.parsed || 0;
                        let total = context.dataset.data.reduce((a, b) => a + b, 0);
                        let percentage = total > 0 ? ((value / total) * 100).toFixed(1) : 0;
                        return label + ': ' + value + ' (' + percentage + '%)';
                    }
                }
            }
        },
        cutout: '60%'
    }
});

// Biểu đồ tổng số tiền theo ngày
new Chart(document.getElementById('dailyAmountChart'), {
    type: 'line',
    data: {
        labels: <?php echo json_encode($dailyAmounts['labels']); ?>,
        datasets: [{
            label: 'Tổng số tiền (VND)',
            data: <?php echo json_encode($dailyAmounts['amounts']); ?>,
            backgroundColor: 'rgba(102, 126, 234, 0.2)',
            borderColor: '#667eea',
            borderWidth: 3,
            fill: true,
            tension: 0.4,
            pointRadius: 5,
            pointBackgroundColor: '#667eea',
            pointBorderColor: '#fff',
            pointBorderWidth: 2,
            pointHoverRadius: 7
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: true,
        scales: {
            y: {
                beginAtZero: true,
                grid: {
                    color: 'rgba(0, 0, 0, 0.05)'
                },
                ticks: {
                    font: {
                        size: 11
                    },
                    callback: function(value) {
                        return (value / 1000000).toFixed(1) + 'M';
                    }
                }
            },
            x: {
                grid: {
                    display: false
                },
                ticks: {
                    font: {
                        size: 11
                    }
                }
            }
        },
        plugins: {
            legend: {
                display: false
            },
            tooltip: {
                backgroundColor: 'rgba(0, 0, 0, 0.8)',
                padding: 12,
                borderRadius: 8,
                callbacks: {
                    label: function(context) {
                        return 'Số tiền: ' + context.parsed.y.toLocaleString('vi-VN') + ' VND';
                    }
                }
            }
        }
    }
});

// Biểu đồ phân bố tiền tệ
new Chart(document.getElementById('currencyChart'), {
    type: 'pie',
    data: {
        labels: <?php echo json_encode(array_keys($currencyDistribution)); ?>,
        datasets: [{
            data: <?php echo json_encode(array_values($currencyDistribution)); ?>,
            backgroundColor: [
                'rgba(102, 126, 234, 0.8)',
                'rgba(16, 185, 129, 0.8)',
                'rgba(251, 191, 36, 0.8)',
                'rgba(239, 68, 68, 0.8)',
                'rgba(59, 130, 246, 0.8)'
            ],
            borderColor: [
                '#667eea',
                '#10b981',
                '#fbbf24',
                '#ef4444',
                '#3b82f6'
            ],
            borderWidth: 2
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: true,
        plugins: {
            legend: {
                position: 'bottom',
                labels: {
                    padding: 15,
                    font: {
                        size: 11
                    }
                }
            },
            tooltip: {
                backgroundColor: 'rgba(0, 0, 0, 0.8)',
                padding: 12,
                borderRadius: 8,
                callbacks: {
                    label: function(context) {
                        let label = context.label || '';
                        let value = context.parsed || 0;
                        let total = context.dataset.data.reduce((a, b) => a + b, 0);
                        let percentage = total > 0 ? ((value / total) * 100).toFixed(1) : 0;
                        return label + ': ' + percentage + '%';
                    }
                }
            }
        }
    }
});

// Biểu đồ tổng tích lũy theo thời gian
new Chart(document.getElementById('cumulativeChart'), {
    type: 'line',
    data: {
        labels: <?php echo json_encode($cumulativeData['labels']); ?>,
        datasets: [{
            label: 'Tổng tích lũy',
            data: <?php echo json_encode($cumulativeData['cumulative']); ?>,
            backgroundColor: 'rgba(16, 185, 129, 0.2)',
            borderColor: '#10b981',
            borderWidth: 3,
            fill: true,
            tension: 0.4,
            pointRadius: 4,
            pointBackgroundColor: '#10b981',
            pointBorderColor: '#fff',
            pointBorderWidth: 2,
            pointHoverRadius: 6
        }]
    },
    options: {
        responsive: true,
        maintainAspectRatio: true,
        scales: {
            y: {
                beginAtZero: true,
                grid: {
                    color: 'rgba(0, 0, 0, 0.05)'
                },
                ticks: {
                    font: {
                        size: 11
                    }
                }
            },
            x: {
                grid: {
                    display: false
                },
                ticks: {
                    font: {
                        size: 11
                    }
                }
            }
        },
        plugins: {
            legend: {
                display: false
            },
            tooltip: {
                backgroundColor: 'rgba(0, 0, 0, 0.8)',
                padding: 12,
                borderRadius: 8,
                callbacks: {
                    label: function(context) {
                        return 'Tổng tích lũy: ' + context.parsed.y + ' giao dịch';
                    }
                }
            }
        }
    }
});
</script>

<?php include '../includes/footer.php'; ?>
