<?php
/**
 * API tính lại KPI tự động
 * Gọi buoc_10_KPI.py để tính KPI và cập nhật file kpi_summary.json
 */

session_start();
require_once '../db.php';

header('Content-Type: application/json; charset=utf-8');

// Kiểm tra đăng nhập
if (!isset($_SESSION['logged_in']) || $_SESSION['logged_in'] !== true) {
    echo json_encode(['error' => 'Unauthorized'], JSON_UNESCAPED_UNICODE);
    exit();
}

// Tìm đường dẫn output và script
$currentDir = realpath(__DIR__); // Fontend/api/
$fontendDir = dirname($currentDir); // Fontend/
$rootDir = dirname($fontendDir); // Root
$outputDir = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;
$srcDir = $rootDir . DIRECTORY_SEPARATOR . 'src' . DIRECTORY_SEPARATOR;
$kpiScript = $srcDir . 'buoc_10_KPI.py';

// Kiểm tra file script
if (!file_exists($kpiScript)) {
    echo json_encode([
        'error' => 'Không tìm thấy script tính KPI',
        'path' => $kpiScript
    ], JSON_UNESCAPED_UNICODE);
    exit();
}

// Kiểm tra file reconcile_result.csv
$reconcileFile = $outputDir . 'reconcile_result.csv';
if (!file_exists($reconcileFile)) {
    echo json_encode([
        'error' => 'Không tìm thấy file reconcile_result.csv',
        'path' => $reconcileFile
    ], JSON_UNESCAPED_UNICODE);
    exit();
}

// Tìm Python executable
$pythonCmd = 'python';
$possiblePython = ['python', 'python3', 'py', 'C:\\Python313\\python.exe', 'C:\\Python312\\python.exe'];
foreach ($possiblePython as $py) {
    $testCmd = $py . ' --version 2>&1';
    $output = [];
    $returnVar = 0;
    exec($testCmd, $output, $returnVar);
    if ($returnVar === 0) {
        $pythonCmd = $py;
        break;
    }
}

// Chạy script tính KPI
$command = escapeshellarg($pythonCmd) . ' ' . escapeshellarg($kpiScript) . ' 2>&1';
$output = [];
$returnVar = 0;

// Chạy với timeout 60 giây
$startTime = time();
exec($command, $output, $returnVar);

$duration = time() - $startTime;

if ($returnVar !== 0) {
    echo json_encode([
        'error' => 'Lỗi khi chạy script tính KPI',
        'return_code' => $returnVar,
        'output' => implode("\n", array_slice($output, -10)), // Chỉ lấy 10 dòng cuối
        'command' => $command
    ], JSON_UNESCAPED_UNICODE);
    exit();
}

// Kiểm tra file kpi_summary.json đã được tạo chưa
$kpiSummaryFile = $outputDir . 'kpi_summary.json';
$kpiMetricsFile = $outputDir . 'kpi_metrics.json';

$kpiData = null;
if (file_exists($kpiSummaryFile)) {
    $kpiData = json_decode(file_get_contents($kpiSummaryFile), true);
} elseif (file_exists($kpiMetricsFile)) {
    $kpiData = json_decode(file_get_contents($kpiMetricsFile), true);
}

if ($kpiData) {
    echo json_encode([
        'success' => true,
        'message' => 'KPI đã được tính toán thành công',
        'duration' => $duration,
        'kpi' => $kpiData,
        'timestamp' => date('Y-m-d H:i:s')
    ], JSON_UNESCAPED_UNICODE);
} else {
    // Thử đọc từ kpi_log.csv
    $kpiLogFile = $outputDir . 'kpi_log.csv';
    if (file_exists($kpiLogFile)) {
        $file = fopen($kpiLogFile, 'r');
        if ($file) {
            $headers = fgetcsv($file);
            $lastRow = null;
            while (($row = fgetcsv($file)) !== false) {
                $lastRow = $row;
            }
            fclose($file);
            
            if ($lastRow && $headers) {
                $kpiData = array_combine($headers, $lastRow);
                echo json_encode([
                    'success' => true,
                    'message' => 'KPI đã được tính toán từ CSV',
                    'duration' => $duration,
                    'kpi' => $kpiData,
                    'timestamp' => date('Y-m-d H:i:s')
                ], JSON_UNESCAPED_UNICODE);
                exit();
            }
        }
    }
    
    echo json_encode([
        'error' => 'Không tìm thấy file KPI sau khi tính toán',
        'output' => implode("\n", array_slice($output, -20))
    ], JSON_UNESCAPED_UNICODE);
}


