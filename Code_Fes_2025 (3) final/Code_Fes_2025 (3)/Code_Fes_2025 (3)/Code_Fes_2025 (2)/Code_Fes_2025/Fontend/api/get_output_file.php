<?php
/**
 * API endpoint để serve các file từ output/ directory
 * Sử dụng để hiển thị biểu đồ và các file output khác trong report.php
 */

header('Content-Type: application/json; charset=utf-8');

// Chỉ cho phép GET request
if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    http_response_code(405);
    echo json_encode(['error' => 'Method not allowed']);
    exit;
}

// Lấy tham số file
$file = $_GET['file'] ?? '';
if (empty($file)) {
    http_response_code(400);
    echo json_encode(['error' => 'File parameter is required']);
    exit;
}

// Tìm thư mục output
$currentDir = realpath(__DIR__); // Fontend/api/
$fontendDir = dirname($currentDir); // Fontend/
$rootDir = dirname($fontendDir); // Root
$outputDir = $rootDir . DIRECTORY_SEPARATOR . 'output' . DIRECTORY_SEPARATOR;

// Kiểm tra và tìm đường dẫn đúng nếu không tìm thấy
if (!is_dir($outputDir)) {
    $possibleOutputDirs = [
        $outputDir,
        realpath(__DIR__ . '/../../output/'),
        realpath(__DIR__ . '/../../../output/'),
    ];
    
    foreach ($possibleOutputDirs as $dir) {
        if ($dir && is_dir($dir)) {
            $outputDir = $dir . DIRECTORY_SEPARATOR;
            break;
        }
    }
}

// Đảm bảo file chỉ nằm trong output directory (bảo mật)
$requestedFile = $outputDir . basename($file);

// Kiểm tra nếu file có trong subdirectory (ví dụ: dashboard_charts/)
if (strpos($file, 'dashboard_charts/') === 0) {
    $requestedFile = $outputDir . 'dashboard_charts' . DIRECTORY_SEPARATOR . basename(str_replace('dashboard_charts/', '', $file));
}

// Kiểm tra file có tồn tại và nằm trong output directory
if (!file_exists($requestedFile) || strpos(realpath($requestedFile), realpath($outputDir)) !== 0) {
    http_response_code(404);
    echo json_encode(['error' => 'File not found']);
    exit;
}

// Xác định content type
$extension = strtolower(pathinfo($requestedFile, PATHINFO_EXTENSION));
$contentTypes = [
    'png' => 'image/png',
    'jpg' => 'image/jpeg',
    'jpeg' => 'image/jpeg',
    'gif' => 'image/gif',
    'csv' => 'text/csv',
    'json' => 'application/json',
    'txt' => 'text/plain',
    'pdf' => 'application/pdf'
];

$contentType = $contentTypes[$extension] ?? 'application/octet-stream';

// Serve file
header('Content-Type: ' . $contentType);
header('Content-Length: ' . filesize($requestedFile));
header('Cache-Control: public, max-age=3600');

readfile($requestedFile);
exit;

