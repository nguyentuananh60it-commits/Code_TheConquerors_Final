<?php
header('Content-Type: application/json');

// Tìm thư mục output - từ Fontend/api/ lên Fontend/ lên root/ vào output/
$currentDir = realpath(__DIR__); // Fontend/api/
$fontendDir = dirname($currentDir); // Fontend/
$rootDir = dirname($fontendDir); // Root (Code_Fes_2025)
$outputDir = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;

// Kiểm tra và tìm đường dẫn đúng nếu không tìm thấy
if (!is_dir($outputDir)) {
    // Thử các đường dẫn khác
    $possibleOutputDirs = [
        $outputDir,
        __DIR__ . '/../../../output/',
        __DIR__ . '/../../output/',
        __DIR__ . '/../output/',
        realpath(__DIR__ . '/../../..') . '/output/',
        realpath(__DIR__ . '/../../') . '/output/',
        __DIR__ . '/../python_demo/output/',
        __DIR__ . '/../../Code_Fes_2025 (2)/Code_Fes_2025/Code_Fes_2025/output/',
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

if (!$outputDir || !is_dir($outputDir)) {
    echo json_encode([
        'error' => 'Output directory not found',
        'tried_path' => $outputDir,
        'current_dir' => $currentDir,
        'root_dir' => $rootDir
    ]);
    exit();
}

// Đọc progress.json
$progressFile = $outputDir . 'progress.json';
$progressData = null;
if (file_exists($progressFile)) {
    $progressData = [
        'exists' => true,
        'data' => json_decode(file_get_contents($progressFile), true),
        'modified' => date('Y-m-d H:i:s', filemtime($progressFile))
    ];
} else {
    $progressData = [
        'exists' => false
    ];
}

// Kiểm tra các file output (các file thực tế từ pipeline)
$expectedFiles = [
    'reconcile_result.csv',  // Bước 11 - File cuối cùng
    'kpi_summary.json',  // Bước 10
    'reconcile_summary.json',  // Bước 11
    'kpi_log.csv',  // Bước 10
    'gold_layer_output.json',  // Bước 9
    'silver_candidates.csv',  // Bước 8
    'adjusted_pairs.csv',  // Bước 7
    'matched_pairs.csv',  // Bước 6
    'scored_candidates_full.csv',  // Bước 5
    'candidate_pairs.csv',  // Bước 4
    'bank_fx.csv',  // Bước 3
    'bank_clean.csv',  // Bước 2
    'DQ_report.csv',  // Bước 1
    'progress.json'
];

$filesInfo = [];
foreach ($expectedFiles as $filename) {
    $filepath = $outputDir . $filename;
    $filesInfo[] = [
        'name' => $filename,
        'exists' => file_exists($filepath),
        'size' => file_exists($filepath) ? filesize($filepath) : 0,
        'modified' => file_exists($filepath) ? date('Y-m-d H:i:s', filemtime($filepath)) : null
    ];
}

// Đọc log file mới nhất
$logFiles = glob($outputDir . 'pipeline_log_*.txt');
$latestLog = null;
if (count($logFiles) > 0) {
    // Sắp xếp theo thời gian modified
    usort($logFiles, function($a, $b) {
        return filemtime($b) - filemtime($a);
    });
    
    $latestLogFile = $logFiles[0];
    $logContent = file_get_contents($latestLogFile);
    
    // Lấy 50 dòng cuối
    $lines = explode("\n", $logContent);
    $lastLines = array_slice($lines, -50);
    
    $latestLog = [
        'exists' => true,
        'file' => basename($latestLogFile),
        'size' => filesize($latestLogFile),
        'modified' => date('Y-m-d H:i:s', filemtime($latestLogFile)),
        'content' => implode("\n", $lastLines)
    ];
} else {
    $latestLog = [
        'exists' => false
    ];
}

// Trả về kết quả
echo json_encode([
    'success' => true,
    'output_dir' => $outputDir,
    'progress' => $progressData,
    'files' => $filesInfo,
    'log' => $latestLog,
    'timestamp' => date('Y-m-d H:i:s')
], JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE);

